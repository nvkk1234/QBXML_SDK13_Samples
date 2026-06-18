# CLAUDE.md

Guidance for AI assistants (and developers) working in this repository.

## What this repository is

This is the **QuickBooks Desktop SDK 13.0 sample code collection** (`QBXML_SDK13_Samples`).
It is a *reference library of standalone example applications*, not a single buildable
product. Each subdirectory under `qbdt/` is an independent sample that demonstrates how to
integrate a third-party application with **QuickBooks Desktop** using the Intuit QuickBooks SDK.

The samples are published as part of the SDK installer (default install location:
`C:\Program Files (x86)\Intuit\IDN\QBSDK13.0\samples\qbdt`). This repo mirrors that
`samples` tree plus a top-level `README.md` index and a `readme.html` landing page.

Copyright is held by Intuit Inc. (2001–2013). Use is subject to the Intuit Developer
Terms of Service referenced in `README.md` and in each file's header.

## Critical platform constraint

These samples are **Windows-only and require a running QuickBooks Desktop installation**.
They depend on Windows COM components that ship with QuickBooks/the SDK:

- `qbXMLRP2` / `qbXMLRP` COM library (the `RequestProcessor2` object) — for the qbXML approach
- `QBFC*` COM library (the `QBSessionManager` object) — for the QBFC approach

This repository is typically checked out and edited on Linux (as in this environment), but
**nothing here can be built or run on Linux/macOS.** Do not attempt to compile, execute, or
"test" samples in this environment. Treat the work here as source editing, documentation,
and review only. There is **no repo-wide build system, test suite, linter, or CI** — each
sample is built individually with its native Windows toolchain.

## Two integration models (know the difference)

Almost every concept appears twice — once per integration style. When editing or explaining a
sample, first determine which model it uses (the parent folder is `qbxml`/`qbXML` or
`qbfc`/`QBFC`).

1. **qbXML** — You build a request as a raw qbXML/XML string, send it through the
   `qbXMLRP2.RequestProcessor2` COM object, and parse the qbXML response string yourself
   (e.g. with `System.Xml`). Lower-level, language-agnostic.

   Typical lifecycle:
   ```
   rp = new RequestProcessor2();
   rp.OpenConnection("", "App Name");
   ticket = rp.BeginSession("", QBFileMode.qbFileOpenDoNotCare);
   response = rp.ProcessRequest(ticket, requestXml);
   rp.EndSession(ticket);
   rp.CloseConnection();
   ```

2. **QBFC** (QuickBooks Foundation Classes) — A typed COM object model over qbXML. You
   construct request objects via `QBSessionManager`, call `DoRequests`, and read typed
   response objects. No manual XML.

   Typical lifecycle:
   ```
   sessManager = new QBSessionManagerClass();
   msgSetRq = sessManager.CreateMsgSetRequest("US", 2, 0);
   ... build request objects ...
   sessManager.OpenConnection("App", "App Name");
   sessManager.BeginSession("", ENOpenMode.omDontCare);
   msgSetRs = sessManager.DoRequests(msgSetRq);
   sessManager.EndSession();
   sessManager.CloseConnection();
   ```

The session pattern (**OpenConnection → BeginSession → request → EndSession → CloseConnection**)
is the single most important convention across the whole codebase. Preserve it.

## Repository layout

```
README.md          Index of all samples (language × qbXML/QBFC matrix). Update when adding/removing samples.
readme.html        Static HTML version of the sample index (legacy Intuit landing page).
images/  views/     Banner/branding assets referenced by the readmes.
xmlfiles/           Standalone qbXML request samples (just the XML, no host app).
  legacy/           Older qbXML request examples (Add/Mod/Del, error recovery, reports, UI display).
qbdt/               All host-application samples, organized as qbdt/<language>/<model>/<SampleName>/
```

`qbdt/` organization (`<language>/<integration-model>/<SampleName>/`):

- `qbdt/c-sharp/qbXML/`   and `qbdt/c-sharp/QBFC/`   — C# (.NET Framework; some ASP.NET web services)
- `qbdt/cpp/qbxml/`       and `qbdt/cpp/qbfc/`        — C++ (Visual C++, `.dsp`/`.dsw` and `.vcproj`)
- `qbdt/java/qbxml/`                                  — Java (Web Connector service via Tomcat/Axis; SDKTest)
- `qbdt/vb/qbxml/`        and `qbdt/vb/qbfc/`          — Visual Basic 6 (`.vbp`, `.frm`, `.bas`, `.cls`)
- `qbdt/vb.NET/QBFC/`                                 — VB.NET (`.vbproj`)

Note the inconsistent casing (`qbXML` vs `qbxml`, `QBFC` vs `qbfc`) across language folders —
this is historical; **match the casing already present in the path you are editing**, do not
"normalize" it.

## Per-sample conventions

Each sample folder generally contains:

- **Source files** in the native language.
- A **project/solution file** for the native toolchain — build with that, never a global script:
  - C#/VB.NET: `.sln` + `.csproj`/`.vbproj` (Visual Studio)
  - VB6: `.vbp` (Visual Basic 6 IDE)
  - C++: `.dsw`/`.dsp` (VC6) or `.vcproj`/`.sln`
  - Java: `compit` / `compit.bat` scripts (javac against Axis)
- A **`readme.txt` / `ReadMe.txt`** describing what the sample does and how to build/run it.
  Read this first to understand a sample's purpose.
- Often a **`sampleInfo.xml`** metadata file (`<Name>`, `<Description>`, `<Language>`,
  `<Structure>` = qbXML|QBFC, `<Deployment>`, `<QuickBooks>` = qbdt, `<DistributeList>`).
- Prebuilt **`.exe`** binaries and per-sample **`.zip`** archives (the packaged distributable).
  These are committed artifacts; do not regenerate or delete them unless explicitly asked.

The `xmlfiles/` request samples carry a standard comment header block (Summary / Description /
Language / Structure / QuickBooks / Deployment) followed by `<?qbxml version="X.0"?>` and a
`<QBXML><QBXMLMsgsRq onError="stopOnError">...</QBXMLMsgsRq></QBXML>` envelope. Keep that header
format if you add new XML samples.

## Working in this repo

- **Editing a sample:** Stay within that sample's folder and language conventions. Keep the
  Intuit copyright header at the top of source files intact. Don't introduce cross-sample
  shared code — samples are intentionally self-contained.
- **Adding/removing a sample:** Update the matrix table in `README.md` (and `readme.html` if the
  task calls for it) so the index stays accurate.
- **Committed binaries:** `.exe`, `.dll`, `.zip`, `.mdb`, `.MDF` and similar are tracked on
  purpose. Leave them unless the task is specifically about them.
- **No tests/CI:** There is nothing to run for verification. Validate changes by reading and by
  consistency with sibling samples, not by execution.

## Git / workflow

- Active development branch for current work: `claude/claude-md-docs-2umiaz`. Develop, commit,
  and push there; do not push to `master` without explicit permission.
- Commit with clear, descriptive messages. Only open a pull request when explicitly asked.
- When pushing, use `git push -u origin <branch-name>`; retry transient network failures with
  exponential backoff.
</content>
</invoke>
