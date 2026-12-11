# goco — automated invoice collection

Invoice collector with a German interactive CLI, Windows and Apple-silicon macOS packages, and developer commands for Gmail, manual imports and optional billing APIs. Windows package startup and local regression tests have been checked. Native macOS execution and company-mailbox acceptance are pending.

## Manager packages

- Windows: `dist/goco_invoice_collector.zip`.
- Apple-silicon macOS: `dist/goco_invoice_collector_macos_arm64.zip`.

Extract the package and double-click its starter. On first start, enter the Gmail or Google Workspace address. Provide a desktop OAuth client and authorize each mailbox in Google's browser flow. Subsequent starts reuse the saved profile and let the user choose one of the last three completed months. Additional mailboxes can be added or removed through the interactive menu. Each active mailbox receives the configured catalog.

Settings live in the user's operating-system profile and survive replacement of the extracted package. Tokens use Windows Credential Manager or macOS Keychain. Monthly output is written to `Documents/goco_invoice_collector/Belege/YYYY-MM/`, with company and service subfolders. The folder follows the selected collection month. See [manager setup](docs/manager-gmail-setup.md).

## Service coverage

Status reviewed on 2026-12-11 against `config/manager.example.json`, the implemented collectors and the supplied vendor inventory. The manager catalog contains **51 service/search entries and two company fallback entries**.

All configured Gmail accounts can use the shared attachment search, PDF text extraction and direct-PDF-link downloader. A configured search entry establishes the search names. A real collection still depends on the documents arriving in the authorized mailbox and on a supported download path. The current live vendor confirmation is Anthropic/Claude. The other vendors require acceptance against their actual messages.

### Services from the supplied list

| Service | Manager configuration | Evidence and remaining work |
|---|---|---|
| Adobe | Gmail search configured | Invoice delivery in the connected mailbox remains unclear. Authenticated portal retrieval is open. |
| Amazon Web Services (AWS) | Gmail search configured | Invoice PDF attachments documented. A separate AWS API collector is implemented and requires its own setup and acceptance. |
| Atlassian | Gmail search configured | Invoice PDF attachments documented, including forwarded messages. Validate against the actual delivery format. |
| Craft Docs | Gmail search configured | Saved invoices documented; email delivery remains unclear. |
| ElevenLabs | Gmail search and filename patterns configured | Invoice and payment receipt PDF attachments documented. Vendor live acceptance pending. |
| Figma | Gmail search configured | Billing email contains a receipt link. Generic direct PDF links are supported; the actual Figma destination and any login requirement remain unconfirmed. |
| GitHub | Gmail search configured | Invoice PDF attachments documented. Vendor live acceptance pending. |
| GoDaddy | Gmail search configured | Saved invoices documented; email delivery remains unclear. |
| Google Workspace | Gmail search and PDF text classification configured | Delivery remains unclear. Numeric filenames need PDF or email evidence. Company-only results can go to Google's unassigned folder. |
| Google Cloud / Gemini | Gmail search and PDF text classification configured | Saved prepayment invoices documented; matching billing email remains unconfirmed. Company fallback is available. |
| Google Ads | Gmail search configured | Documented email points to the billing portal. A separate API collector exists for monthly-invoicing accounts; credentials, eligibility and live acceptance are pending. |
| HubSpot | Gmail search configured | Invoice PDF attachments documented. Vendor live acceptance pending. |
| LinkedIn Ads | Gmail search and filename patterns configured | Invoice PDF attachments documented. Earlier local messages included skipped PDFs; vendor-specific complete coverage remains unconfirmed. |
| LinkedIn Sales Navigator | No separate service account | Add a dedicated service identity or a LinkedIn company fallback and verify its billing messages. The existing LinkedIn alias can find messages but cannot establish Sales Navigator coverage. |
| Make / Celonis | Gmail search configured | Invoice and payment receipt PDF attachments documented. Vendor live acceptance pending. |
| Meta / Facebook Ads | Gmail search configured | Documented payment emails link to transactions. Authenticated invoice retrieval remains open. |
| Microsoft 365 | Gmail search and PDF text classification configured | Invoice PDF attachments documented. Microsoft company fallback is available. Vendor live acceptance pending. |
| Microsoft Teams | No separate service account | Verify its billing arrangement. Teams line items can belong to a Microsoft 365 invoice; dedicated Teams classification is open. |
| Microsoft Azure | Gmail search and PDF text classification configured | Email delivery remains unclear. A separate Azure API collector is implemented and requires its own setup and live acceptance. |
| Microsoft Advertising / Ads | Gmail search and PDF text classification configured | Saved invoices documented; reliable email/portal retrieval still needs confirmation. Microsoft company fallback is available. |
| netcup | Gmail search configured | Invoice PDF attachments documented. Vendor live acceptance pending. |
| ParkRaum-Management PRM | Gmail search and filename patterns configured | Invoice PDF attachments documented. PRM naming variants are recognized. Vendor live acceptance pending. |
| PLAUD | Gmail search configured | Invoice PDF attachments documented. Vendor live acceptance pending. |
| Webflow | Gmail search and filename patterns configured | PDF attachments documented in some messages. Other sampled messages have no attachment, so delivery coverage varies. |

Google and Microsoft company-only entries retain invoice PDFs under `nicht-zugeordnet` when the company is recognized and the service is unclear. The manager configuration uses Gmail for these services. Optional API collectors are configured separately using their respective guides.

### Additional configured entries

Claude, Calendly, Joan / Visionect, Leadinfo, Motion, rapidmail, SonarCloud, t3n, Voiceflow, SurveyMonkey, Canva, JetBrains, Freepik, Hostinger, NUBIGON / FastSpring, Sprinto, OpenAI, AdSimple, CyberLago, Stripe fees, Amazon retail, DHL / Deutsche Post, Grundstoff, Galaxus, Uber, WIRmachenDRUCK, Grover, reev.com, Shirtstore.

Anthropic/Claude is confirmed with real Gmail invoice and receipt PDFs, including duplicate detection. The additional entries otherwise have configured search identities and shared collection logic; delivery and live coverage must be verified per vendor.

### Remaining collection work

- Authenticated portals and HTML receipt pages, including the unresolved Figma, Canva and Meta paths.
- Separate service identities and acceptance for LinkedIn Sales Navigator and Microsoft Teams.
- OCR for scanned PDFs without extractable text.
- Live company-mailbox and optional billing-API acceptance.
- Native Apple-silicon launch, Gmail consent and Keychain acceptance.
- Scheduled collection and direct Drive/SharePoint delivery.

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
