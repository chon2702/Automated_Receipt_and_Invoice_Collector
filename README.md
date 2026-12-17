# goco — automated invoice collection

Invoice collector with a German interactive CLI, Windows and Apple-silicon macOS packages, and developer commands for Gmail, manual imports and optional billing APIs. Windows package startup and local regression tests have been checked. Native macOS execution and company-mailbox acceptance are pending.

## Manager packages

- Windows: `dist/goco_invoice_collector.zip`.
- Apple-silicon macOS: `dist/goco_invoice_collector_macos_arm64.zip`.

Extract the package and double-click its starter. On first start, enter the Gmail or Google Workspace address. Provide a desktop OAuth client and authorize each mailbox in Google's browser flow. Subsequent starts reuse the saved profile and let the user choose one of the last twelve completed months. Additional mailboxes can be added or removed through the interactive menu. Each active mailbox receives the configured catalog.

Settings live in the user's operating-system profile and survive replacement of the extracted package. Tokens use Windows Credential Manager or macOS Keychain. Monthly output is written to `Documents/goco_invoice_collector/Belege/YYYY-MM/`, with company and service subfolders. The folder follows the selected collection month. See [manager setup](docs/manager-gmail-setup.md).

## Service coverage

<!-- vendor-catalog:start -->

This section is generated from src/goco/models/vendors/catalog.py.

The catalog contains **39 service/search entries and 2 company fallback entries**.

Configured means the shared Gmail search is prepared. Successful collection depends on the
documents arriving in an authorized mailbox and an available PDF attachment or supported link.
Anthropic/Claude has live acceptance evidence. Other services still need vendor live acceptance.

| Service | Delivery evidence | Live check | Optional API | Remaining work / evidence |
|---|---|---|---|---|
| Claude | PDF attachment documented | Passed | — | Invoice and receipt collected from a real Gmail mailbox; repeat collection confirmed duplicates. |
| Amazon Web Services (AWS) | PDF attachment documented | Pending | aws | Invoice PDF attachments documented. A separate AWS API collector is implemented and requires its own setup and acceptance. |
| Atlassian | PDF attachment documented | Pending | — | Invoice PDF attachments documented, including forwarded messages. Validate against the actual delivery format. |
| Calendly | PDF attachment documented | Pending | — | PDF attachments documented; vendor live acceptance pending. |
| ElevenLabs | PDF attachment documented | Pending | — | Invoice and payment receipt PDF attachments documented. Vendor live acceptance pending. |
| GitHub | PDF attachment documented | Pending | — | Invoice PDF attachments documented. Vendor live acceptance pending. |
| HubSpot | PDF attachment documented | Pending | — | Invoice PDF attachments documented. Vendor live acceptance pending. |
| Joan / Visionect | PDF attachment documented | Pending | — | PDF attachments documented; vendor live acceptance pending. |
| Leadinfo | PDF attachment documented | Pending | — | PDF attachments documented; vendor live acceptance pending. |
| LinkedIn Ads | PDF attachment documented | Pending | — | Invoice PDF attachments documented. Earlier local messages included skipped PDFs; vendor-specific complete coverage remains unconfirmed. |
| Make / Celonis | PDF attachment documented | Pending | — | Invoice and payment receipt PDF attachments documented. Vendor live acceptance pending. |
| Microsoft 365 | PDF attachment documented | Pending | — | Invoice PDF attachments documented. Microsoft company fallback is available. Vendor live acceptance pending. |
| Miro | PDF attachment documented | Pending | — | Invoice and receipt PDF attachments (issuer RealtimeBoard BV dba Miro) recognized from real examples. Vendor live acceptance pending. |
| Motion | PDF attachment documented | Pending | — | PDF attachments documented; vendor live acceptance pending. |
| netcup | PDF attachment documented | Pending | — | Invoice PDF attachments documented. Vendor live acceptance pending. |
| ParkRaum-Management PRM | PDF attachment documented | Pending | — | Invoice PDF attachments documented. PRM naming variants are recognized. Vendor live acceptance pending. |
| PLAUD | PDF attachment documented | Pending | — | Invoice PDF attachments documented. Vendor live acceptance pending. |
| rapidmail | PDF attachment documented | Pending | — | PDF attachments documented; vendor live acceptance pending. |
| SonarCloud | PDF attachment documented | Pending | — | PDF attachments documented; vendor live acceptance pending. |
| t3n | PDF attachment documented | Pending | — | PDF attachments documented; vendor live acceptance pending. |
| Voiceflow | PDF attachment documented | Pending | — | PDF attachments documented; vendor live acceptance pending. |
| Webflow | PDF attachment documented | Pending | — | PDF attachments documented in some messages. Other sampled messages have no attachment, so delivery coverage varies. |
| Google Workspace | Delivery unconfirmed | Pending | — | Delivery remains unclear. Numeric filenames need PDF or email evidence. Company-only results can go to Google's unassigned folder. |
| Google Cloud / Gemini | Delivery unconfirmed | Pending | — | Saved prepayment invoices documented; matching billing email remains unconfirmed. Company fallback is available. |
| Google Ads | Email link documented | Pending | google_ads | Documented email points to the billing portal. A separate API collector exists for monthly-invoicing accounts; credentials, eligibility and live acceptance are pending. |
| Microsoft Azure | Delivery unconfirmed | Pending | azure | Email delivery remains unclear. A separate Azure API collector is implemented and requires its own setup and live acceptance. |
| Microsoft Advertising / Ads | Delivery unconfirmed | Pending | — | Saved invoices documented; reliable email/portal retrieval still needs confirmation. Microsoft company fallback is available. |
| Google | Company fallback | Pending | — | Known company with uncertain service is collected under nicht-zugeordnet and flagged for review. |
| Microsoft | Company fallback | Pending | — | Known company with uncertain service is collected under nicht-zugeordnet and flagged for review. |
| Figma | Email link documented | Pending | — | Billing email contains a receipt link. Generic direct PDF links are supported; the actual Figma destination and any login requirement remain unconfirmed. |
| SurveyMonkey | Email link documented | Pending | — | Receipt link documented; actual destination and any login requirement need verification. |
| Canva | Email link documented | Pending | — | Receipt link documented; actual destination and any login requirement need verification. |
| Meta / Facebook Ads | Email link documented | Pending | — | Documented payment emails link to transactions. Authenticated invoice retrieval remains open. |
| Adobe | Delivery unconfirmed | Pending | — | Invoice delivery in the connected mailbox remains unclear. Authenticated portal retrieval is open. |
| JetBrains | Delivery unconfirmed | Pending | — | Search identity configured; delivery method and vendor live acceptance pending. |
| Craft Docs | Delivery unconfirmed | Pending | — | Saved invoices documented; email delivery remains unclear. |
| Freepik | Delivery unconfirmed | Pending | — | Search identity configured; delivery method and vendor live acceptance pending. |
| GoDaddy | Delivery unconfirmed | Pending | — | Saved invoices documented; email delivery remains unclear. |
| Hostinger | Delivery unconfirmed | Pending | — | Search identity configured; delivery method and vendor live acceptance pending. |
| NUBIGON / FastSpring | Delivery unconfirmed | Pending | — | Search identity configured; delivery method and vendor live acceptance pending. |
| Sprinto | Delivery unconfirmed | Pending | — | Search identity configured; delivery method and vendor live acceptance pending. |

Scope follows the service rows in Zustellwege und Quellen (2026-11-05).
Repeated PRM and t3n evidence counts once per service. Group headings do not add services.

All 38 listed service identities are configured; live delivery coverage remains subject to acceptance.

Google and Microsoft company fallbacks retain uncertain services under
nicht-zugeordnet. Optional API collectors require separate credentials and live acceptance.
Authenticated portals, OCR, native Mac acceptance, scheduling and direct shared-drive
delivery remain open.

<!-- vendor-catalog:end -->

Provider identities and coverage are maintained in the
[central vendor catalog](docs/vendor-catalog.md). Regenerate the template and
the table above with `python packaging/generate_catalog.py`.

## Release builds and versions

The shared release command is:

```powershell
.\.venv\Scripts\python.exe packaging/build_release.py
```

It creates Windows and Mac ZIPs from the same source identity, verifies each
against its manifest, and checks byte-for-byte repeatability before publishing.
The manager screen and `goco --version` show the version and build ID.
Runtime inputs are fixed by hash. See [release build and verification](docs/release-build.md).

## Start

The functional Textual interface can be started with `.\.venv\Scripts\python.exe -m goco.view.tui --config <profile-config.json> --period 2026-10`.
It uses the same backend as the CLI. See [Textual operation and acceptance](docs/textual-acceptance.md) for matching rules, persistence, runtime findings and remaining acceptance checks.

Run these commands from the project folder in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m goco --help
.\.venv\Scripts\python.exe -m goco --config config/example.json config validate
.\.venv\Scripts\python.exe -m goco --config config/example.json list-services
.\.venv\Scripts\python.exe -m pytest -q
```

The example configuration is synthetic and uses manual collection. It does not connect a mailbox or import real documents. Copy it into `private/config.json` and adjust relative storage paths before configuring company accounts. Paths are resolved relative to the configuration file.

For a fresh environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
```

## What works

- Strict JSON configuration with owners, billing accounts, mailbox references, vendor search names and explicit invoice obligations.
- Original-file import, SHA-256 duplicate detection, preserved corrected versions and metadata review history.
- Read-only Gmail OAuth with Windows Credential Manager or macOS Keychain storage, pagination, nested MIME attachments and account ambiguity handling.
- Gmail invoice PDFs found by vendor product name and aliases, decided per PDF (invoice, receipt, credit note) with review for ambiguous cases.
- Text/JSON status, portable reports, interrupted-run records and SQLite index rebuild from original files/sidecars.
- Document links in invoice mails without PDF (for example "receipt here", "Download invoice", "Rechnung herunterladen") through a shared HTTPS downloader with redirect, size, timeout and private-network checks; see [docs/gmail-pdf-search.md](docs/gmail-pdf-search.md). The Figma integration is unconfirmed until a real link example is checked.
- Persistent first-start mailbox setup, multiple authorized mailboxes, and catalog additions during package updates.
- PDF company/service recognition and company-level fallback for uncertain Google/Microsoft services. Unreadable PDFs keep the filename/email review behavior.
- Atomic monthly output copies, including already-stored duplicates, while original files and metadata remain authoritative.
- Dry-run Gmail discovery without attachment downloads, writes or token refresh. Document links are recognized but not called.

An attachment can be saved but still require metadata review. Receipt, invoice, statement and email source are distinct records. Receiving an email in October does not establish an October invoice service period.

## Architecture

- [`src/goco/view/`](src/goco/view/) parses CLI arguments and renders text, JSON, and diagnostics.
- [`src/goco/controller/`](src/goco/controller/) dispatches command objects, supplies their dependencies, and coordinates collection in `runner.py`.
- [`src/goco/models/accounts/`](src/goco/models/accounts/) loads account and provider configuration.
- [`src/goco/models/documents/`](src/goco/models/documents/) defines documents, validates their contents, and handles imports.
- [`src/goco/models/reporting/`](src/goco/models/reporting/) evaluates billing expectations and builds reports.
- [`src/goco/models/`](src/goco/models/) also holds shared collection and billing period types.
- [`src/goco/models/persistence/`](src/goco/models/persistence/) handles original files, sidecars, the SQLite index, and writer locking.
- [`src/goco/models/integrations/`](src/goco/models/integrations/) contains Gmail, AWS, Azure, Google Ads, and collector routing.

The installed `goco` command calls the CLI view directly. `python -m goco` calls the same view from `__main__.py`.

## Guides

- [Simulated first setup, OAuth and all-catalog collection](docs/manager-lifecycle-tests.md)

- [Setup and operations](docs/operations.md)
- [Gmail PDF search by vendor name](docs/gmail-pdf-search.md)
- [Gmail test for the VA and VL managers](docs/manager-gmail-setup.md)
- [Portable Windows package for the manager test](docs/windows-package.md)
- [Portable macOS package (Apple silicon) for the manager test](docs/macos-package.md)
- [AWS invoice collection](docs/aws-collection.md)
- [Azure invoice collection](docs/azure-collection.md)
- [Google Ads invoice collection](docs/google-ads-collection.md)
- [Company pilot checklist](docs/pilot-checklist.md)
- [Implementation specification](docs/superpowers/specs/2026-11-05-goco-mvp-design.md)
- [Implementation plan](docs/superpowers/plans/2026-11-05-goco-mvp.md)
- [Implementation progress and rulings](docs/implementation-progress.md)
- [Vendor research](docs/vendor-feasibility.md)
- [Original project brief](docs/project-brief.txt)

Further collection work is tracked in the service coverage section above. See the operational guides for OAuth setup, review handling and optional API credentials.

### Monatsauswahl und weitergeleitete Belege

Der interaktive Starter bietet die letzten zwölf abgeschlossenen Monate einzeln an. Nach dem Abruf ist Hauptmenü vorausgewählt; Enter führt zur Monatsauswahl zurück. Erkennbare PDF-Dateinamen werden unabhängig vom Absender gesucht, auch bei Konten mit zusätzlichen Absenderregeln.
