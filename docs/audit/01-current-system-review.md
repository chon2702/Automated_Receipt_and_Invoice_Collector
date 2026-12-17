# Current system review

Audit date: 14 December 2026, Europe/Berlin. Scope: investigation and planning only. Repository: `C:/Users/my_goconut/autoinvoices`. Read this with [MCP capabilities](02-mcp-capability-audit.md), [receipt coverage](03-receipt-coverage-analysis.md), [requirements](04-requirements-gap-analysis.md), [implementation plan](05-implementation-plan.md), and [summary](06-audit-summary.md).

## Scope and evidence rules

The owner clarified that no new example files are available and that “SRC” means the source service, not a particular named provider. No SRC integration or separate SRC connector is therefore inferred. No bank overview or target Drive folder has been supplied. Existing archives and their provenance were inspected read-only; existing data is not a representative sample of all vendors.

Evidence distinguishes source inspection, synthetic/in-process tests, historical persisted retrieval evidence, successful present-day retrieval, and blocked validation. A passing mocked provider test is not a successful live provider download. Audit diagnostics used `tmp/audit-2026-12-14/`, separate from production storage. No production code, existing tests, credentials, account configuration, receipts, releases or Google Drive content were changed by this audit. No OAuth login, refresh, outbound email or payment was initiated.

## Repository baseline

| Item | Observed value |
|---|---|
| Branch | `release/0.2.0` |
| HEAD | `150b741f75e805d950be134d2da26a386a007ecc` |
| Project/version | `goco-autoinvoices` / `0.2.0` |
| Environment | Windows 11 build 26200, Python 3.12.10 |
| Working tree | Dirty before audit: 29 tracked modified files and 11 untracked status entries, including directories; 115 existing tracked/untracked files hashed before audit |
| AGENTS | No `AGENTS.md` found in repository or inspected ancestor locations |
| Entry point | `pyproject.toml`: `goco = goco.view.cli:entrypoint`; `src/goco/__main__.py` |
| Existing release | `dist/release.json`: build `0.2.0+a65ded542971`; development checkout reports `Build development` |
| Recent history | `150b741` reproducible releases; `56e1346` guided Gmail/PDF/profile work; `2e31df1` email retrieval; `329ff72` MVC migration; `97bdc6a` AWS/MVC; `403c5ff` initial project |

Uncommitted work includes the vendor catalog, PDF worker/timeouts, skipped-file diagnostics, expanded mailboxes, filename recognition, twelve-month selector and return to menu. These are part of the audited baseline, not changes made by this audit. Exact pre-audit state and hashes are retained locally as `tmp/audit-2026-12-14/before-status.txt` and `before-hashes.json`. They are not a clean reproducible Git revision. Older `docs/implementation-progress.md` statements about no Git repository and 52 tests describe an earlier state and are superseded by this observed baseline.

## Actual architecture

```mermaid
flowchart LR
  UI[German terminal / explicit CLI] --> Commands[Controller commands + dispatch]
  Commands --> Runner[Monthly Runner]
  Runner --> Gmail[Gmail REST + OAuth]
  Runner --> APIs[AWS / Azure / Google Ads]
  Gmail --> Match[Filename / email / PDF classification]
  Match --> Download[Attachment / checked HTTPS link]
  Download --> Candidate[DocumentCandidate + SourceRef]
  APIs --> Candidate
  Manual[Manual import] --> Candidate
  Candidate --> Store[DocumentStore]
  Store --> Originals[Immutable originals + JSON sidecars]
  Store --> Index[Rebuildable SQLite]
  Store --> Copies[Monthly original-byte copies]
  Originals --> Report[Status / expectations / JSON report]
```

This is a local, synchronous Python MVC application, not a web application or an MCP-hosted receipt service. There is no application MCP client/server, Drive collector, bank parser or annual coordinator in the audited code. `load_collectors()` supports installed trusted `goco.collectors` entry points, but the main runner has explicit Gmail/AWS/Azure/Google Ads paths; this is not an implemented generic remote-source protocol.

### Component inventory and lifecycle

| Stage | Actual components / inputs → outputs | Assumptions, errors and reuse |
|---|---|---|
| Startup/configuration | `view/cli.py::_parser`, `controller/__init__.py::dispatch`, `models/accounts/config.py::load_config` | Strict versioned JSON; IDs/references/paths validated before command execution. Reuse validation and dispatch. |
| Guided setup | `controller/guided.py::start_info`, `models/accounts/profiles.py::prepare_profile`, `add_mailbox`, `remove_mailbox` | OS profile persists across package updates; catalog replicated per mailbox. Mailbox-derived account IDs are not necessarily canonical billing-account identities. Real profile startup can write/migrate configuration, so audit did not launch it against the real profile. |
| Discovery | `controller/runner.py::Runner.collect`; `mail/search.py::search_queries`, `link_search_queries`, `pattern_search_names`; `mail/gmail.py::list_messages` | A received month is converted to configured-zone epoch boundaries. Results paginated and locally time-filtered; duplicate message hits merged within a mailbox/run. Gmail excludes Spam/Trash (`includeSpamTrash=false`). No Drive/year discovery. |
| Identification | `mail/search.py::decide_attachments`, `VendorMatcher`, `filename_patterns.py::match_filename`; `mail/pdf_classification.py::resolve_pdf`, `pdf_decisions`; `vendors/catalog.py` | Per-PDF filename → headers → body evidence; known filename shapes and issuer/product text classify vendor/type. Sender-independent name searches coexist with exact-sender link-notice rules. Ambiguity stays reviewable; unknown service may use company fallback. Catalog configuration is not verified delivery support. |
| Retrieval | `mail/mime.py::attachment_content`, `GmailClient.get_attachment`, `integrations/download.py::LinkFetcher`; vendor API modules | Nested MIME, inline/separate attachment bodies; bounded base64 and byte limits. Direct HTTPS PDFs and limited redirects supported; no authenticated portal session/browser collector. PDF link failures have stable reason codes. |
| Validation | `documents/validation.py::validate_content`, `metadata_valid`; `documents/pdf_text.py::extract_pdf_text` and isolated `pdf_worker.py` | PDF storage validation checks header/size, not full PDF structure. Worker extracts text with a ten-second timeout, page/text limits and suppressed library diagnostics. XML DTD/entities disabled. EML is a source message with type unknown, not an extracted invoice. No OCR. |
| Storage | `persistence/storage.py::DocumentStore.ingest`, `read_documents`, `atomic_json`; `Index.upsert`, `WriterLock` | Original SHA-256, UUID, source references, sidecar/history. Same account/type/hash deduplicates; changed invoice-ID content retained as conflict. Staging + rename, atomic sidecar replacement; index failure leaves recoverable records. |
| Presentation | `view/interactive.py::run`, `_run`, `_collect_month`, `describe`; `view/diagnostics.py` | German arrow-key/number terminal UI, twelve closed months, mailbox management, received-month destination, progress, per-account failures, skipped email/PDF diagnostics, open folder and main-menu return. No source-specific Drive/bank screens or year selection. |
| Export/report | `DocumentStore.export_month`, `controller/commands.py::_report`, `Status`, `ExportReport`; `reporting/reports.py`, `expectations.py` | Monthly copies preserve bytes and reuse UUID filenames; JSON reports include references/metadata/outcomes. Month filters expectations, not the report document list. No unique annual archive or financial reconciliation report. |

Module paths in this table are relative to `src/goco/`. Main runner entry is `controller/runner.py:40`; storage ingest `persistence/storage.py:89`; monthly copies `:127`; report assembly `controller/commands.py:156`.

## Authentication and source-specific constraints

- Gmail: `mail/auth.py::ensure_credentials` permits only the expected Google token endpoint and exact `gmail.readonly` scope; explicit OS credential backend (Windows Credential Manager/macOS Keychain). `make_client(..., dry_run=True)` refuses refresh. The REST client verifies mailbox identity and uses bounded retries and `(10,30)` network timeouts. Gmail name-search dry runs fetch full message payload metadata/body text to identify attachment names but do not decode/download attachment contents or mutate storage. They are not strictly message-header-only.
- Generic HTTPS links: `LinkFetcher` enforces HTTPS, public-address checks before and at connection, redirect/size/deadline limits, no environment proxy/.netrc authentication and no pre-existing browser portal session. HTML login/expired pages are classified rather than stored as successful PDFs. A successful response with a PDF prefix still needs semantic receipt validation.
- AWS: existing `vendors/aws.py` Invoicing collector with named SDK profile and invoice/supplement downloads; boto3 is available in this checkout. Azure: existing `vendors/azure.py` uses Azure CLI credentials and billing-profile endpoints; optional `azure` dependency is absent here. Google Ads: existing REST collector needs access/developer tokens, eligible monthly-invoicing accounts and an approved PDF host. None of these live billing APIs was exercised during this audit.
- No project MCP dependency or MCP tool invocation was found. See the separate MCP audit; Codex connectivity is not portable runtime authorization for the Windows package.

## Storage, duplicate behavior and recovery

Configured roots observed read-only:

| Profile | Authoritative storage | Existing originals / run records |
|---|---|---|
| Repository private example | `private/documents/` | 2 / 13 |
| Windows manager profile | `C:/Users/my_goconut/Documents/goco_invoice_collector/Belege/` | 6 / 4 |

The Windows profile configuration lives under `%LOCALAPPDATA%/goco_invoice_collector/config.json`; receipt contents and private configuration values are not copied into these documents. Original paths are `documents/<vendor>/<account-or-nicht-zugeordnet>/<issue-month-or-unknown>/<uuid>/original.pdf`, adjacent to `metadata.json`. Monthly human-readable copies are under `<storage>/YYYY-MM/<vendor>/<service>/...-<uuid>.pdf`. They are presentation copies, not new authoritative receipt records.

SQLite stores JSON documents/runs and is a cache, not the only source of business data. `Index.rebuild` reads/hashes existing originals and sidecars without downloading; malformed hashes or records refuse a replacement index. Arbitrary PDF folders without sidecars are not automatically indexed. Reuse manual import for them before proposing a migration.

Isolated diagnostic results (`tmp/audit-2026-12-14/isolated-diagnostics.json`):

| Scenario | Observed behavior |
|---|---|
| Same bytes, same filename / renamed filename | Same-account/type duplicate, existing UUID reused |
| Same bytes, simulated Gmail → second source | Existing UUID, additional unique provenance; no real Drive connector was exercised |
| Repeated simulated source | No extra document or duplicate provenance |
| Same bytes, different account or type | Separate records by design |
| Same account/type/invoice ID, changed PDF bytes | Separate original retained; `business_key_conflict` |
| Different invoice IDs, identical amount | Separate records; amounts do not cause deduplication |
| Different bytes, invoice ID absent | Separate unverified records; no semantic duplicate detection |
| Interrupted publish/index | Existing `test_recovery.py` verifies staging exclusion and rebuild recovery |
| Repeated monthly copy / copy failure | `test_month_output.py` verifies idempotence and safe retry |

Cross-source exact-byte deduplication is reusable only after a stable account and document-type mapping. Mailbox-generated IDs, separate archive roots, invoice-versus-receipt pairs and alternate renderings prevent a claim of global deduplication. Never remove originals simply because hashes or amounts match across different owners.

## Baseline commands and actual results

All repository commands below ran from `C:/Users/my_goconut/autoinvoices`.

| Command/check | Result |
|---|---|
| `git branch --show-current`, `git rev-parse HEAD`, `git status --short`, `git log -6 --oneline` | Baseline above, existing dirty tree retained |
| `.venv/Scripts/python.exe -m pytest -q --basetemp=tmp/audit-2026-12-14/pytest` | **520 passed, 1 skipped, 0 failed, 149.50 seconds** |
| Skip | `test_mac_terminal_arrow_keys_are_decoded`: POSIX pty/termios not available on Windows |
| `.venv/Scripts/python.exe -m pip check` | No broken requirements |
| `.venv/Scripts/python.exe -m goco --version` | `goco invoice 0.2.0 (Build development)` |
| `.venv/Scripts/python.exe -m goco --config config/example.json config validate` | Configuration valid |
| Same config + `list-services` | One synthetic manual account; no network |
| Same config + `collect --year 2025 --all` | Exit 2; month required; confirms no annual command |
| `.venv/Scripts/python.exe packaging/generate_catalog.py --check` | Exit 0; generated catalog/template consistent |
| `.venv/Scripts/python.exe packaging/build_release.py --verify dist` | Exit 0; existing Windows/Mac release `0.2.0+a65ded542971` verified without rebuilding |
| Read-only archive `read_documents`, pypdf parsing | Eight records valid; six distinct PDFs; all parsable and provider/document text present |
| Existing credentials + `make_client(..., dry_run=True)` | Both inspected profiles returned `login_required`; no refresh/login/network receipt download completed |
| Isolated storage and report diagnostics | Ten assertions/cases recorded; no production writes |

Tests use the audited checkout, not the earlier separate workspace. No unrelated failure was fixed and no test was edited. One auxiliary diagnostic printing function signatures failed on the shell's cp1252 encoding for an arrow character; it did not affect the suite or receipts. Subsequent documentation/diagnostic output uses UTF-8/ASCII-safe values. The native launcher already invokes Python with UTF-8.

Important existing test suites: `test_gmail_filename_patterns.py`, `test_gmail_pdf_search.py`, `test_gmail_links.py`, `test_pdf_classification.py`, `test_pdf_timeout.py`, `test_mailbox_isolation.py`, `test_storage.py`, `test_recovery.py`, `test_month_output.py`, `test_manager_lifecycle.py`, `test_release_build.py`, `test_aws_invoices.py`, `test_azure_invoices.py`, `test_google_ads_invoices.py`. Forty synthetic catalog PDFs in lifecycle tests do not establish forty live vendor integrations.

## Findings to carry into planning

1. **Reuse storage and original-byte exports.** New database/platform work is not justified; extend sidecars/index only for concrete source, batch and reconciliation facts.
2. **Resolve document/account identity before global deduplication.** Existing scope is deliberately account/type-local; eight records already include two cross-profile duplicate pairs.
3. **Choose annual date semantics before orchestration.** Gmail discovers received months; AWS/Azure use billing periods; Ads selects issue month. A year is not simply twelve identical filters across sources. `export_month` labels collection month, not verified accounting month.
4. **Do not reuse the existing report as an annual document filter unchanged.** An isolated 2025-issued document appeared in a December 2026 status report because `_report` includes all documents.
5. **Financial metadata is the reconciliation blocker.** All eight retained real records have null invoice ID/date/amount/currency/service period and `verified=false`. PDF classification extracts vendor/type, not those structured fields.
6. **Strengthen receipt validation at an evidence-based boundary.** `%PDF-...` alone currently passes `validate_content` even if pypdf cannot parse it. Preserve legitimate scan/encrypted originals as review cases; do not silently certify header-only bytes.
7. **Scope limits are explicit.** Drive access/sync, authenticated generic portals, annual batch/export and bank ingestion/matching are absent. Bank format, Drive folders and year/payer policy remain blocked decisions, not implementation assumptions.
