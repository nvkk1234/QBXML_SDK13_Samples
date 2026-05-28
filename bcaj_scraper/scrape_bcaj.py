#!/usr/bin/env python3
"""Download Bombay Chartered Accountant Journal (BCAJ) issues for a date range.

Source: https://bcajonline.org  (BCAJ, the monthly journal of the Bombay
Chartered Accountants' Society).

WHAT THIS DOES
--------------
For each month in the requested range (default: January 2026 -> current month)
it tries to download that month's issue PDF and saves it to an output folder,
writing a manifest.json describing the result of every attempt.

IMPORTANT NOTES (please read)
-----------------------------
1. The 2026 issues are MEMBERS-ONLY. To download them you must pass your own
   logged-in BCAS session via --cookie or --cookie-file. This script does NOT
   bypass the paywall; it simply reuses the session you are already entitled to.
   Without a cookie it will only retrieve whatever is publicly accessible.

2. The issue-PDF URL pattern below is inferred from a publicly observed URL
   (".../PDF/BCAJ-Issue-December-2021.pdf"). It is the best available guess but
   has NOT been verified against the live 2026 issues. If downloads fail, open
   the site in your browser, copy the real PDF link, and adjust --url-pattern
   (and/or --index-url to auto-discover links from an archive page).

3. Be polite: this script honours robots.txt by default, rate-limits requests,
   retries transient failures with backoff, and never overwrites existing files.

USAGE EXAMPLES
--------------
  # Public content only, Jan 2026 -> current month:
  python3 scrape_bcaj.py

  # As a subscriber, passing a raw Cookie header copied from your browser:
  python3 scrape_bcaj.py --cookie "ASP.NET_SessionId=abc; .auth=xyz"

  # Using an exported Netscape cookies.txt file and a custom range:
  python3 scrape_bcaj.py --cookie-file cookies.txt --start 2026-01 --end 2026-05

  # See what it WOULD fetch, without downloading anything:
  python3 scrape_bcaj.py --dry-run

  # Auto-discover issue links from an archive/index page:
  python3 scrape_bcaj.py --index-url "https://bcajonline.org/journal/"
"""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

DEFAULT_BASE = "https://bcajonline.org"
# {month} -> full English month name (e.g. "January"); {year} -> 4-digit year.
DEFAULT_URL_PATTERN = DEFAULT_BASE + "/PDF/BCAJ-Issue-{month}-{year}.pdf"
DEFAULT_USER_AGENT = (
    "BCAJ-archive-helper/1.0 (personal subscriber archival; "
    "contact: your-email@example.com)"
)


def parse_year_month(value: str) -> dt.date:
    """Parse a 'YYYY-MM' string into the first day of that month."""
    try:
        year, month = value.split("-")
        return dt.date(int(year), int(month), 1)
    except Exception as exc:  # noqa: BLE001 - argparse surfaces the message
        raise argparse.ArgumentTypeError(
            f"expected YYYY-MM (e.g. 2026-01), got {value!r}"
        ) from exc


def month_range(start: dt.date, end: dt.date) -> list[dt.date]:
    """Inclusive list of month-start dates from start..end."""
    if end < start:
        return []
    out: list[dt.date] = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        out.append(dt.date(year, month, 1))
        month += 1
        if month > 12:
            month = 1
            year += 1
    return out


class _LinkExtractor(HTMLParser):
    """Collect every href on a page (used for archive-page discovery)."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        for name, value in attrs:
            if name == "href" and value:
                self.links.append(value)


def build_opener(cookie_header: str | None, cookie_file: str | None,
                 user_agent: str) -> urllib.request.OpenerDirector:
    jar = http.cookiejar.MozillaCookieJar()
    if cookie_file:
        # Load an exported Netscape-format cookies.txt.
        jar.load(cookie_file, ignore_discard=True, ignore_expires=True)
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    headers = [("User-Agent", user_agent)]
    if cookie_header:
        headers.append(("Cookie", cookie_header))
    opener.addheaders = headers
    return opener


def fetch(opener: urllib.request.OpenerDirector, url: str, *, retries: int,
          timeout: int) -> tuple[int, dict[str, str], bytes]:
    """Fetch a URL, retrying transient failures with exponential backoff.

    Returns (status_code, headers, body). Raises on definitive client errors
    (e.g. 401/403/404) after exhausting retries.
    """
    delay = 2.0
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with opener.open(url, timeout=timeout) as resp:
                return resp.getcode(), dict(resp.headers), resp.read()
        except urllib.error.HTTPError as exc:
            # Retry only on rate-limit / server errors; bail on the rest.
            if exc.code in (429,) or 500 <= exc.code < 600:
                last_exc = exc
            else:
                return exc.code, dict(exc.headers or {}), exc.read() or b""
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_exc = exc
        if attempt < retries:
            time.sleep(delay)
            delay *= 2
    raise RuntimeError(f"failed to fetch {url}: {last_exc}")


def looks_like_pdf(headers: dict[str, str], body: bytes) -> bool:
    ctype = (headers.get("Content-Type") or headers.get("content-type") or "").lower()
    if "application/pdf" in ctype:
        return True
    return body[:5] == b"%PDF-"


class RobotsGate:
    """Thin wrapper around robotparser that fails open with a warning."""

    def __init__(self, base: str, user_agent: str, opener, enabled: bool):
        self.enabled = enabled
        self.user_agent = user_agent
        self.rp: urllib.robotparser.RobotFileParser | None = None
        if not enabled:
            return
        robots_url = urllib.parse.urljoin(base, "/robots.txt")
        rp = urllib.robotparser.RobotFileParser()
        try:
            status, _headers, body = fetch(opener, robots_url, retries=1, timeout=15)
            if status == 200:
                rp.parse(body.decode("utf-8", "replace").splitlines())
                self.rp = rp
            else:
                print(f"  [robots] {robots_url} -> HTTP {status}; assuming allowed")
        except Exception as exc:  # noqa: BLE001
            print(f"  [robots] could not read {robots_url} ({exc}); assuming allowed")

    def allows(self, url: str) -> bool:
        if not self.enabled or self.rp is None:
            return True
        return self.rp.can_fetch(self.user_agent, url)


def discover_from_index(opener, index_url: str, retries: int,
                        timeout: int) -> list[str]:
    """Return absolute links found on an archive/index page."""
    status, _headers, body = fetch(opener, index_url, retries=retries, timeout=timeout)
    if status != 200:
        print(f"  [index] {index_url} -> HTTP {status}; no links discovered")
        return []
    parser = _LinkExtractor()
    parser.feed(body.decode("utf-8", "replace"))
    return [urllib.parse.urljoin(index_url, href) for href in parser.links]


def main(argv: list[str] | None = None) -> int:
    today = dt.date.today()
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--start", type=parse_year_month, default=dt.date(2026, 1, 1),
                    help="first month, YYYY-MM (default: 2026-01)")
    ap.add_argument("--end", type=parse_year_month,
                    default=dt.date(today.year, today.month, 1),
                    help="last month, YYYY-MM (default: current month)")
    ap.add_argument("--out", default="bcaj_issues",
                    help="output directory (default: bcaj_issues)")
    ap.add_argument("--url-pattern", default=DEFAULT_URL_PATTERN,
                    help="PDF URL template using {month} and {year} "
                         f"(default: {DEFAULT_URL_PATTERN})")
    ap.add_argument("--index-url", default=None,
                    help="optional archive page to auto-discover issue links from")
    ap.add_argument("--cookie", default=None,
                    help="raw Cookie header for an authenticated session")
    ap.add_argument("--cookie-file", default=None,
                    help="path to a Netscape-format cookies.txt")
    ap.add_argument("--user-agent", default=DEFAULT_USER_AGENT,
                    help="User-Agent header to send")
    ap.add_argument("--delay", type=float, default=2.0,
                    help="seconds to wait between requests (default: 2.0)")
    ap.add_argument("--retries", type=int, default=3,
                    help="retries for transient failures (default: 3)")
    ap.add_argument("--timeout", type=int, default=60,
                    help="per-request timeout in seconds (default: 60)")
    ap.add_argument("--ignore-robots", action="store_true",
                    help="do not consult robots.txt (use responsibly)")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the URLs that would be fetched, then exit")
    args = ap.parse_args(argv)

    months = month_range(args.start, args.end)
    if not months:
        print("Nothing to do: --end is before --start.", file=sys.stderr)
        return 2

    opener = build_opener(args.cookie, args.cookie_file, args.user_agent)

    # Build the work list: one candidate URL per month.
    targets: list[tuple[dt.date, str]] = []
    for first in months:
        month_name = calendar.month_name[first.month]
        url = args.url_pattern.format(month=month_name, year=first.year)
        targets.append((first, url))

    if args.dry_run:
        print(f"Would attempt {len(targets)} issue(s):")
        for first, url in targets:
            print(f"  {first:%Y-%m}  {url}")
        if args.index_url:
            print(f"Would also scan index page: {args.index_url}")
        return 0

    os.makedirs(args.out, exist_ok=True)
    base = urllib.parse.urlsplit(targets[0][1])
    base_root = f"{base.scheme}://{base.netloc}"
    robots = RobotsGate(base_root, args.user_agent, opener,
                        enabled=not args.ignore_robots)

    # Optional discovery pass over an archive/index page.
    if args.index_url:
        if robots.allows(args.index_url):
            print(f"Scanning index: {args.index_url}")
            found = discover_from_index(opener, args.index_url,
                                        args.retries, args.timeout)
            pdfs = sorted({u for u in found if u.lower().endswith(".pdf")})
            print(f"  discovered {len(pdfs)} PDF link(s):")
            for u in pdfs:
                print(f"    {u}")
            time.sleep(args.delay)
        else:
            print(f"  [robots] disallows {args.index_url}; skipping index scan")

    manifest: list[dict] = []
    ok = 0
    for first, url in targets:
        label = f"{first:%Y-%m}"
        out_path = os.path.join(args.out, f"BCAJ-{first:%Y-%m}.pdf")
        entry: dict = {"month": label, "url": url, "path": out_path}

        if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
            print(f"[{label}] already downloaded -> {out_path} (skip)")
            entry.update(status="skipped-existing")
            manifest.append(entry)
            ok += 1
            continue

        if not robots.allows(url):
            print(f"[{label}] robots.txt disallows {url} (skip)")
            entry.update(status="blocked-by-robots")
            manifest.append(entry)
            continue

        print(f"[{label}] fetching {url}")
        try:
            status, headers, body = fetch(opener, url, retries=args.retries,
                                          timeout=args.timeout)
        except Exception as exc:  # noqa: BLE001
            print(f"[{label}] ERROR: {exc}")
            entry.update(status="error", error=str(exc))
            manifest.append(entry)
            time.sleep(args.delay)
            continue

        if status != 200:
            hint = " (login required?)" if status in (401, 403) else ""
            print(f"[{label}] HTTP {status}{hint} -> not saved")
            entry.update(status=f"http-{status}")
        elif not looks_like_pdf(headers, body):
            print(f"[{label}] response was not a PDF (got "
                  f"{headers.get('Content-Type', 'unknown type')}); not saved")
            entry.update(status="not-a-pdf",
                         content_type=headers.get("Content-Type"))
        else:
            with open(out_path, "wb") as fh:
                fh.write(body)
            size = len(body)
            print(f"[{label}] saved {size:,} bytes -> {out_path}")
            entry.update(status="downloaded", bytes=size)
            ok += 1

        manifest.append(entry)
        time.sleep(args.delay)

    manifest_path = os.path.join(args.out, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump({"generated": dt.datetime.now().isoformat(),
                   "results": manifest}, fh, indent=2)
    print(f"\nDone: {ok}/{len(targets)} issue(s) obtained. "
          f"Manifest: {manifest_path}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
