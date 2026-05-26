# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repository is

This is the **Intuit QuickBooks Desktop SDK 13.0 (QBSDK13.0) sample collection** — a
catalog of standalone example applications that demonstrate how to integrate with
QuickBooks Desktop. It is a sample/reference repository, **not a single buildable
product**. There is no top-level build system, package manifest, test suite, or CI.
Each sample is an independent project rooted under `qbdt/`.

`README.md` is the index: a table mapping each language to the qbXML and QBFC samples
available for it. `readme.html` is the original SDK-shipped version of that index.

## Critical environment constraint

Every sample targets **Windows + an installed copy of QuickBooks Desktop**, and integrates
through **COM** (the QuickBooks Request Processor / QBFC type libraries). They cannot be
built, run, or tested in this Linux container or any non-Windows environment. There are no
unit tests to run. When asked to "build", "run", or "test", explain this constraint rather
than attempting it — your work here is reading, editing, and explaining sample source.

## Repository layout

```
qbdt/<language>/<api>/<SampleName>/   unpacked, editable sample source
qbdt/<language>/<api>/<SampleName>.zip packaged distribution of that same sample
xmlfiles/                              standalone qbXML request files (run via SDKTest)
xmlfiles/legacy/                       older raw qbXML request examples
```

- `<language>` is one of `c-sharp`, `cpp`, `java`, `vb` (classic VB6), `vb.NET`.
- `<api>` is `qbxml` / `qbXML` or `qbfc` / `QBFC` (casing varies by folder — match the
  existing folder when adding files).
- **Most samples appear twice**: an unpacked source directory AND a sibling `.zip` with the
  same name. The directory is the source of truth for edits; the `.zip` is the redistributable
  copy. If you change a sample's source, the `.zip` is now stale — flag this rather than
  silently trying to repackage it. Some samples ship only as `.zip` (not yet unpacked).

## The two integration APIs (this is the core architecture)

Almost every sample is one variation of the same QuickBooks request/response cycle. Pick the
right mental model based on which `<api>` folder the sample lives in:

### qbXML — build and parse raw XML strings
The app constructs a QBXML request document, hands the string to QuickBooks via the COM
`RequestProcessor2` (`Interop.QBXMLRP2` / `RequestProcessor2Class`), and parses the returned
XML string itself. The canonical end-to-end example is
`qbdt/c-sharp/qbXML/MCInvoiceAdd/Form1.cs`. The session lifecycle there is the pattern to
follow everywhere:

```
rp = new RequestProcessor2Class();
rp.OpenConnection(appID, appName);
ticket = rp.BeginSession(companyFile, mode);     // mode = QBFileMode.qbFileOpenDoNotCare
maxVersion = last entry of rp.get_QBXMLVersionsForSession(ticket);
response = rp.ProcessRequest(ticket, requestXml);
rp.EndSession(ticket); rp.CloseConnection();
```

The request envelope every qbXML sample emits:

```xml
<?xml version="1.0"?>
<?qbxml version="13.0"?>
<QBXML>
  <QBXMLMsgsRq onError="stopOnError">
    <SomethingQueryRq requestID="1"> ... </SomethingQueryRq>
  </QBXMLMsgsRq>
</QBXML>
```

Conventions that recur across the qbXML samples and are worth preserving:
- Requests are `<XxxQueryRq>` / `<XxxAddRq>` / `<XxxModRq>`; responses are the matching
  `<XxxQueryRs>` etc., carrying `statusCode` / `statusSeverity` / `statusMessage` attributes
  (statusCode `"0"` = success).
- `<IncludeRetElement>` limits which fields come back; a query with
  `metaData="MetaDataOnly"` returns a `retCount` attribute used to size result arrays before
  the real query.
- Responses are walked with an `XPathNavigator` `switch` on `LocalName` (see the many
  `parseXxxQueryRs` methods in `MCInvoiceAdd/Form1.cs`), and requests are assembled with
  `XmlDocument`/`XmlElement` via a shared `buildRqEnvelope` helper.

### QBFC — QuickBooks Foundation Classes object model
Instead of strings, the app talks to a typed COM object model (`Interop.QBFC13`): a session
manager creates request-message-set objects, you set typed properties, and read typed
response objects back. Same underlying connect → begin-session → do-requests → end-session
lifecycle, no manual XML. Representative sample:
`qbdt/c-sharp/QBFC/QBInvoiceAdd/InvoiceAdd.cs`. The version number is baked into the interop
name (`QBFC13`), so a QBFC sample is pinned to an SDK version.

### QBWebConnector (a third, web-service variant)
`qbdt/java/qbxml/QBWebConnectorSvc/` is a SOAP service implementing the QBWebConnector (QWC)
1.0 spec — `authenticate`, `sendRequestXML`, `receiveResponseXML`, `closeConnection`, etc.
This is how QuickBooks Desktop integrates with a remote/hosted app (QuickBooks pulls work
from your web service) rather than a local COM app. The `*Soap*.java`/`*Locator*.java` files
are Apache Axis WSDL2Java-generated stubs; the hand-written logic lives in
`QBWebConnectorSvcSoapImpl.java`. Deploy under Tomcat + Axis (see `sampleInfo.xml`).

## Standalone qbXML files (`xmlfiles/`)

These are not applications — each is a single qbXML request document meant to be fed to a
generic runner (the SDKTest / XML-import tooling). Every file starts with a comment header
block (`Summary`, `Description`, `Language`, `Structure: QBXML`, `QuickBooks`, `Deployment`)
followed by the `<?qbxml version?>` PI and the `<QBXML>` envelope. When adding a new one,
copy that header format (see `xmlfiles/AccountQueryRq.xml`).

## Building / running a sample (Windows only, for reference)

There is no repo-wide build. Open the per-sample project in its native toolchain:

| Language        | Project files                     | Toolchain |
| --------------- | --------------------------------- | --------- |
| C# / VB.NET     | `.sln` + `.csproj` / `.vbproj`    | Visual Studio / MSBuild |
| classic VB (VB6)| `.vbp` (+ `.frm` `.frx` `.bas` `.cls`) | Visual Basic 6 IDE |
| C++             | `.dsw`/`.dsp` or `.sln`/`.vcproj` | Visual C++ |
| Java            | `.java` + `compit`/`compit.bat`   | javac + Apache Axis, deployed to Tomcat |

Many sample folders also contain a prebuilt `.exe` and a `sampleInfo.xml` metadata file
(`Name`, `Description`, `Language`, `Structure`, `Deployment`, `QuickBooks`, `Project`,
`BuildCommands`, `DistributeList`). `DistributeList` enumerates the files that belong in the
sample's redistributable `.zip`.

## Conventions for editing here

- These are vintage SDK samples (copyrights 2001–2013, classic VB6, .NET Framework WinForms,
  Visual Studio 2003-era projects). Match the surrounding style and SDK version (`QBFC13`,
  qbxml `version="13.0"`) rather than modernizing — the value of a sample is that it mirrors
  what the SDK documentation describes.
- Don't refactor shared patterns across samples; each is meant to stand alone and be copied
  out by a developer.
- App identity strings (`appID`, `appName`) and a target company file are sample-specific;
  preserve them when editing.
- The `.exe` binaries and generated stub files are artifacts — edit the source, not the
  generated/compiled output.
