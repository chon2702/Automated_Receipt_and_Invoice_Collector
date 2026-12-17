# Receipt coverage analysis

Date: 14 December 2026. Scope: repository-private archive and the existing Windows manager archive, with original records, monthly copies and retained run provenance inspected read-only. No whole-disk, remote mailbox search or Drive crawl was performed. The owner confirmed that no new examples are available; “SRC” means source service rather than a named integration.

## Inventory and counting rules

- **14 PDF artifacts** found in the two configured receipt roots: 8 authoritative originals with sidecars and 6 monthly presentation copies.
- **8 authoritative receipt records**, across two archives/profiles, represent **6 distinct SHA-256 contents**. Two contents occur in both archives under different account IDs. Monthly copies are not extra receipts.
- All six unique contents are Anthropic/Claude documents: three invoices and three payment receipts. Do not equate an invoice and its payment receipt with two unrelated bank payments.
- 17 retained run reports (13 repository-private, 4 Windows-profile) provide historical evidence, including duplicate outcomes. Their scan success does not establish that every vendor receipt exists.
- Two small PDFs under `tmp/acceptance with spaces ...` are obvious synthetic acceptance artifacts (37-byte originals/copies) and excluded from real-receipt totals. ZIP runtimes, pytest fixtures and generated binaries are also excluded.
- No bank-named overview, CSV, spreadsheet, XML or EML candidate was found in the bounded production roots. This does not claim that none exists elsewhere or in Drive.

Audit evidence: `tmp/audit-2026-12-14/local-inventory.json`, `retrieval-checks.json`, `baseline-results.json`. These local ignored diagnostics contain document references and hashes, not recipient names, monetary values, raw emails or OAuth secrets. No sensitive financial contents are reproduced here.

## Real candidate inventory

Rows identify distinct contents by short hash. Full hashes and internal record mapping are retained only in the local diagnostic inventory. Source sender identity cannot be reliably reconstructed from the stored document sidecar alone; message IDs indicate Gmail provenance, not that the vendor itself sent the email.

| Candidate | Provider / source | Type / bytes / PDF pages | Original records | Mechanism / auth | Existing support / relevant MCP | Actual result now | Metadata / necessary change |
|---|---|---|---|---|---|---|---|
| R001 `0f7e1fc6f692` | Claude / retained Gmail source | Invoice / 34,176 / 1 | 1 | Gmail attachment; delegated OAuth required | Direct Gmail/MIME/store path; Gmail MCP unavailable | **AUTHENTICATION_REQUIRED** for fresh retrieval; local PDF integrity/content verified | All accounting fields null/unverified; reuse verification, add evidence-based field extraction later |
| R002 `1a96f3de0737` | Claude / retained Gmail source | Invoice / 33,714 / 1 | 2 | Same | Same | **AUTHENTICATION_REQUIRED**; local PDF verified; same bytes in both archives | Cross-profile/account identity needed before global deduplication |
| R003 `418e903d6554` | Claude / retained Gmail source | Receipt / 34,071 / 1 | 2 | Same | Same | **AUTHENTICATION_REQUIRED**; local PDF verified; same bytes in both archives | Preserve receipt vs invoice; do not reconcile the pair twice |
| R004 `822115055543` | Claude / retained Gmail source | Receipt / 34,907 / 1 | 1 | Same | Same | **AUTHENTICATION_REQUIRED**; local PDF verified | Accounting fields still null/unverified |
| R005 `9af7ca54c63a` | Claude / retained Gmail source | Invoice / 30,478 / 1 | 1 | Same | Same | **AUTHENTICATION_REQUIRED**; local PDF verified | Accounting fields still null/unverified |
| R006 `fcf71f2f10b1` | Claude / retained Gmail source | Receipt / 30,976 / 1 | 1 | Same | Same | **AUTHENTICATION_REQUIRED**; local PDF verified | Accounting fields still null/unverified |

Local verification ran the actual `read_documents` hash/size/sidecar/content validation and pypdf parsing. Each PDF is parsable, one page, has Anthropic text and invoice/receipt text; it is not an HTML login response. Amount-shaped text is present, but no amount, currency, invoice ID, issue date or service-period value is persisted in these eight records. No layout/legal/tax correctness determination or exact bank linkage is implied.

Historical support: original bytes plus Gmail `SourceRef` and retained duplicate-run outcomes corroborate earlier successful Claude collection. This is stronger than a catalog claim but is not a new successful live download under the current credentials.

## Present-day retrieval check

For each retained profile/mailbox, the audit called `make_client(mailbox, dry_run=True)` before attempting any attachment re-read. This allows existing valid authorization only and prevents credential refresh/write. Both profiles returned `login_required`. Consequently all eight source-record checks (six unique receipt contents) are classified **AUTHENTICATION_REQUIRED**. No live Gmail attachment, external vendor URL or Drive binary was downloaded during this audit. No OAuth browser was opened and no authentication restrictions were bypassed.

The audit did not use the CLI `collect` against production roots: that would persist receipts, reviews and run records. If valid access becomes available, repeat in an isolated download directory, find the stored attachment using retained message/attachment identity, validate the PDF, then compare SHA-256 to the retained original before declaring a verified live retrieval.

## Counts and rates with explicit denominators

| Metric | Value / denominator |
|---|---|
| Discovered distinct real receipt candidates | 6 contents, deduplicated across 14 scoped PDF artifacts |
| Locally integrity/content-tested unique candidates | 6 / 6 = 100% local validation coverage |
| Passed local PDF checks | 6 / 6 = 100%; not an online retrieval success rate |
| Authorization/preflight-checked unique candidates | 6 / 6; 8 source-record checks across 2 profiles |
| Fresh retrievals reaching a document transfer | 0 |
| Successfully downloaded fresh real receipts | 0 |
| Failed document transfers | 0; authorization blocked before a transfer |
| Authentication-blocked unique candidates | 6 / 6; 8 / 8 source-record checks |
| Proven unsupported actual receipt candidates | 0; authorization blockage is not unsupported format |
| Untested discovered unique candidates | 0 for local checks/preflight; all 6 remain unverified for a fresh successful network transfer |
| Verified live retrieval success rate | **Not calculable: 0 completed transfer attempts**. Do not label local 100% or blocked preflight 0% as a vendor retrieval rate. |

The 38 configured services and two company fallback entries are not 40 discovered real receipt candidates. The synthetic lifecycle fixture for all 40 is deliberately excluded from real coverage statistics.

## Source/mechanism coverage and failure reasons

| Mechanism | Existing implementation evidence | Real result in this audit | Classification / next validation |
|---|---|---|---|
| Gmail direct PDF attachments | `GmailClient`, MIME extraction, filename patterns, PDF classifier; full tests green | Six retained real Claude PDFs verified locally; fresh reads require login | **PARTIALLY_SUPPORTED** at mechanism level; **AUTHENTICATION_REQUIRED** for current candidate retrieval |
| Other/forwarding sender | Sender-independent PDF query family and per-file classification; `test_forwarded_filename_collected_even_when_account_has_sender_rule` covers three unrelated senders | No raw newly supplied forwarded message or fresh connection | **PARTIALLY_SUPPORTED**; offline verified, real forwarding acceptance still open |
| Recognized direct HTTPS PDF link | `LinkFetcher`; `test_gmail_links.py` including local HTTPS/redirect/login/expired/blocked-address cases | No actual vendor link supplied or callable | **NOT_TESTED** for real link candidates; generic behavior verified synthetically |
| Authenticated customer portal | No generic portal session automation; HTML/401/403 becomes `link_login_required` | No provider session/sample | **UNSUPPORTED** as a generic automated mechanism; **AUTHENTICATION_REQUIRED** for a concrete login-gated case once observed |
| AWS billing API | `vendors/aws.py`, pagination/download/conflict tests, optional boto3 present | No company billing profile used | **NOT_TESTED** live; reuse existing adapter before considering browser work |
| Azure billing API | `vendors/azure.py`, offline tests | Optional Azure dependency and credentials absent | **NOT_TESTED** live; setup required; no new dependencies installed in audit |
| Google Ads API | `vendors/google_ads.py`, offline tests and ineligible-account/manual outcomes | No access/developer tokens or confirmed eligible invoice sample | **NOT_TESTED** live; documented code host allowlist still needs actual invoice acceptance |
| Google Drive PDF/folder | No app collector; no installed Drive connector | No folder/remote candidates discovered | **NOT_TESTED**; tool/access decision blocked, not proof that Drive API is necessary |
| XML / saved EML | Manual validation/storage exists; Gmail named discovery targets PDFs | No real candidates found | **NOT_TESTED** real; EML remains unknown source record, XML automatic field parsing absent |
| Image-only/scanned PDF | Original storage possible; no OCR; issuer/type may remain unresolved | No real scanned candidate identified | **MANUAL_REVIEW_REQUIRED** when encountered; no speculative OCR implementation |

Retained historical run reasons include `already_present`, `metadata_unverified`, `no_invoice_feature`, `no_document_link`, and `manual_account`. These are operational evidence, not proof that all skipped attachments were missing invoices. The audit did not have raw PDFs/emails for every historical skip and cannot reclassify them reliably.

## Provider catalog coverage matrix

The following inventory is generated for this audit from `models/vendors/catalog.py::SERVICES`; it is a snapshot, not an update to the production catalog. “Attachment/link documented” below means the existing catalog records that delivery route; those vendor documentation claims were not independently revalidated against live delivery in this audit. A configured identity or generic pathway does not count as actual retrieval. Only Claude has local historical real artifacts.

| Service | Catalog delivery route | Existing retrieval path to reuse | Actual real receipt result | Required next evidence |
|---|---|---|---|---|
| Claude | attachment | Gmail PDF + shared link handling | AUTHENTICATION_REQUIRED (historical local originals verified) | Fresh authorized attachment/hash comparison |
| Amazon Web Services (AWS) | attachment | Gmail PDF + shared link handling; optional aws adapter | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Atlassian | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Calendly | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| ElevenLabs | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| GitHub | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| HubSpot | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Joan / Visionect | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Leadinfo | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| LinkedIn Ads | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Make / Celonis | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Microsoft 365 | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Motion | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| netcup | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| ParkRaum-Management PRM | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| PLAUD | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| rapidmail | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| SonarCloud | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| t3n | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Voiceflow | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Webflow | attachment | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Google Workspace | unconfirmed | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Google Cloud / Gemini | unconfirmed | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Google Ads | link | Gmail PDF + shared link handling; optional google_ads adapter | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Microsoft Azure | unconfirmed | Gmail PDF + shared link handling; optional azure adapter | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Microsoft Advertising / Ads | unconfirmed | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Google | Company fallback; delivery unconfirmed | Issuer/company classification; unresolved service retained for review | NOT_TESTED (no real candidate supplied/found) | Real issuer text and service-disambiguation evidence |
| Microsoft | Company fallback; delivery unconfirmed | Issuer/company classification; unresolved service retained for review | NOT_TESTED (no real candidate supplied/found) | Real issuer text and service-disambiguation evidence |
| Figma | link | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| SurveyMonkey | link | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Canva | link | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Meta / Facebook Ads | link | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Adobe | unconfirmed | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| JetBrains | unconfirmed | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Craft Docs | unconfirmed | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Freepik | unconfirmed | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| GoDaddy | unconfirmed | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Hostinger | unconfirmed | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| NUBIGON / FastSpring | unconfirmed | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |
| Sprinto | unconfirmed | Gmail PDF + shared link handling | NOT_TESTED (no real candidate supplied/found) | Representative actual delivery + authorized read-only retrieval |

## Required changes and remaining manual verification

1. Owner-authorized read-only Gmail access in a disposable audit destination; re-download and hash-compare retained Claude originals. Record direct versus forwarding sender from the actual message, without exposing email addresses in shared documentation.
2. Obtain at least one real sample for each **distinct mechanism**, rather than inventing one collector per service: forwarded recognizable PDF, generic numeric PDF, direct document URL, login-gated portal, scanned PDF, Drive original and any structured XML encountered.
3. Connect and probe Drive with an owner-selected folder. Record stable identity, binary bytes, permissions, pagination, revision/shortcut/shared-drive behavior. Do not create a Drive API implementation first.
4. Confirm canonical billing account/cardholder mapping before joining duplicates from different mailbox profiles. Preserve source evidence and original invoice/receipt distinctions.
5. Add structured financial metadata only after representative field evidence. All current real records require manual verification; similar names and amount-like PDF text are insufficient for a bank match.
6. Supply the actual bank overview and inspect its fields before choosing parser format, transaction identity, refund policy or matching tolerances.

Candidate status vocabulary: `VERIFIED_SUPPORTED` requires an actual successful retrieval and document check; `PARTIALLY_SUPPORTED` denotes a working subset; `AUTHENTICATION_REQUIRED` is an access precondition; `UNSUPPORTED` requires a demonstrated missing mechanism; `RETRIEVAL_FAILED` requires an attempted transfer/validation failure; `NOT_TESTED` means no adequate execution evidence; `MANUAL_REVIEW_REQUIRED` means uncertainty is retained for user verification. These statuses must remain separate in future provider acceptance records.
