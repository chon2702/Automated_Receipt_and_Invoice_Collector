# Requirements gap analysis

Date: 14 December 2026. Baseline: [system review](01-current-system-review.md). Evidence labels: **C** source inspected; **T** existing suite passed (520/1 skipped); **D** isolated audit diagnostic; **H** retained historical real originals/provenance; **L** fresh live retrieval; **M** MCP/session read-only probe. No receipt requirement has fresh **L** success in this audit.

“Implemented and verified” is always scoped to the named behavior/test evidence; it does not assert universal provider completeness. “SRC” was clarified as source service, so R01 is evaluated as existing service-origin discovery, not a fictional SRC adapter.

| ID | Requirement / classification | Supporting evidence | Gap and reuse | Dependencies / priority |
|---|---|---|---|---|
| R01 | Source-service receipt discovery — **PARTIALLY_IMPLEMENTED** | C/T: `Runner.collect`, name queries, catalog; H: six distinct Claude PDFs | Existing Gmail and optional billing APIs reusable; arbitrary portal/Drive sources not covered, full catalog not live-accepted | Real mechanism samples, authorization; P1 |
| R02 | Other senders — **IMPLEMENTED_AND_VERIFIED** for configured Gmail PDF names | C/T: `search_queries`, `decide_attachments`; three forwarding-sender regression cases and filename tests | No mandatory original-vendor sender on named-PDF path. Exact-sender link notices are separate. Fresh real forwarding acceptance pending | Source/account identity, Gmail access; P1 validation only, no replacement matcher |
| R03 | Direct receipt attachments — **IMPLEMENTED_AND_VERIFIED** for existing PDF path | C/T: Gmail/MIME nested extraction, size checks; H: 8 records / 6 real PDF contents, valid hashes | Reuse unchanged. XML/EML manual behavior differs; generic semantic PDF validity not guaranteed by header | Real transfer blocked by login; P1 validation |
| R04 | Supported download links — **PARTIALLY_IMPLEMENTED** | C/T: `LinkFetcher`, `decide_links`, local HTTPS and simulated error tests | Public direct PDFs supported; authenticated HTML portals unsupported; real vendor URL not verified | Real link examples, legitimate authentication; P1 |
| R05 | Reuse existing MCP — **BLOCKED** | C: no application MCP integration; M: Drive/Gmail not installed, node ping works | First identify callable tools and deployment boundary; keep direct existing collectors | Connector connection + runtime contract; P0 gate |
| R06 | Read Google Drive — **NOT_IMPLEMENTED** | C: no Drive collector/config; M: no listing/download tool exposed | Reuse import/store after capability probe. No separate Drive API approved or justified yet | R05, owner folder selection; P1 |
| R07 | Identify existing receipts — **PARTIALLY_IMPLEMENTED** | C/T/D: same-account/type/hash and source checks, sidecar/index rebuild | Existing managed archive yes; arbitrary local files, other roots/accounts, revisions need mapping/import | Canonical account scope; P0/P1 |
| R08 | Save only genuinely new receipts — **PARTIALLY_IMPLEMENTED** | C/T/D: ingest duplicate returns same UUID; changed invoice ID preserves conflict | Exact-byte duplicates only within scope; semantic duplicates cannot be certified with missing fields | R07, metadata; P1 |
| R09 | Prevent cross-source duplicates — **PARTIALLY_IMPLEMENTED** | D: simulated second source merges identical bytes in same account/type; H: 2 cross-root duplicated contents remain | No Drive flow or cross-account/global business identity. Never discard unknown variants | Owner identity/dedup policy, R06; P0/P1 |
| R10 | Repeated synchronization — **PARTIALLY_IMPLEMENTED** | T: reruns/lifecycle/month copies/recovery; D: repeated source idempotent | Existing managed Gmail/manual/API paths reusable; Drive revision/cursor and annual resume absent | R06/R09, batch identity; P1/P2 |
| R11 | One-click year retrieval/download — **NOT_IMPLEMENTED** | C/D: CLI requires `--month`, `--year` rejected; twelve-month selector still chooses one | Reuse monthly runner and copies; add annual controller, coherent date/source policy and original-byte export | Date basis, Drive capability, R09/R10; P2 |
| R12 | Report failed/unsupported downloads — **PARTIALLY_IMPLEMENTED** | C/T: per-account/attachment outcomes, diagnostics, review records, interrupt/partial failure tests | Strong existing source failure flow; no all-source annual ledger or Drive/bank-stage status | R06/R11, source mapping; P1/P2 |
| R13 | Bank overview import — **NOT_IMPLEMENTED** | C: no parser/model/UI; owner supplied no bank file; scoped folders contain no bank overview | Reuse validation/original preservation, not receipt classifier's bank-skipping logic | **BLOCKER:** actual bank format/content and scope; P0 evidence, P3 build |
| R14 | Normalize service/provider names — **PARTIALLY_IMPLEMENTED** | C/T: vendor catalog, aliases, phrase matching, issuer/company fallback | Merchant/bank descriptors and account-specific aliases not present; names alone cannot establish payment identity | Real bank rows and canonical account mapping; P3 |
| R15 | Match receipts and bank entries — **NOT_IMPLEMENTED** | C: no transaction model/matcher; H: current financial fields null | Reuse Decimal validation and receipt metadata, then deterministic evidence matching with allocation constraints | R13/R14 + receipt fields; P3 |
| R16 | Identify missing receipts — **PARTIALLY_IMPLEMENTED** | C/T: `expectations.evaluate/covered` supports explicit obligations | Subscription expectations are not bank reconciliation; unknown coverage cannot prove a missing bank receipt | R13/R15, bank coverage; P3 |
| R17 | Identify extra receipts — **NOT_IMPLEMENTED** | C: no bank comparison | Annual manifest/list reusable; absence must mean no match in supplied overview, not invalid expense | R11/R13/R15; P3 |
| R18 | Ambiguity/discrepancies — **PARTIALLY_IMPLEMENTED** | C/T: vendor/account/type ambiguity, content conflicts, review IDs | Amount/currency/date/bank identity comparison and one-to-one allocation absent | Real metadata, R15; P3 |
| R19 | Explainable reconciliation results — **NOT_IMPLEMENTED** | C: terminal/JSON report outcomes exist, no reconciliation view | Extend same CLI, diagnostics and portable reports with evidence/reason/rule fields | R15–R18; P3 |
| R20 | Preserve existing working functionality — **IMPLEMENTED_AND_VERIFIED** for audit baseline | T: 520 passed, 1 OS skip; D: isolated storage diagnostics; before/after hashes | Audit changes documentation only; future implementation must rerun baseline, native release and live acceptance | Regression gate for every step; P0 |

No separate monetary reconciliation feature is inferred from invoice metadata dataclasses, annual expectations, company fallbacks or CSV mentions in research documents. Those are reusable pieces, not bank matching.

## Reproduced limitations ordered by impact

| Finding | Evidence | Consequence / next action |
|---|---|---|
| Missing real bank input | Owner clarification; scoped inventory | Cannot choose CSV/XLSX/PDF/API, transaction ID, amount semantics or reconciliation tolerances. Gate parser design on an actual redacted representative overview. |
| Drive connector/runtime not established | Permission probes report both connectors uninstalled; no app MCP client | Cannot promise folder pagination, binary download or autonomous Windows sync. Probe first; defer Drive API decision. |
| Financial fields missing | All 8 real records have `verified=false` and null ID/date/period/amount/currency | Automatic bank reconciliation/year-by-issue completeness cannot be trusted; field evidence/verification comes before matching. |
| Global identity differs from storage key | `DocumentStore.ingest`; cross-root duplicated pairs; isolated source experiment | Same PDF under a different mailbox account remains separate. Choose canonical business identity before joining, never silently merge owners. |
| Current reports are not date-filtered document lists | `_report` passes all documents; 2025 doc appears in 2026-12 isolated status | Reusing existing report as annual output without explicit document selection would mix years. |
| Minimal PDF validation | `%PDF-...` unparseable diagnostic accepted | Header alone cannot prove expected receipt. Add structural/content evidence while retaining reviewable originals. |
| Mixed date semantics | Gmail received time; API billing/issue filters; monthly copies label selected run month | Annual coordinator must record per-source discovery windows and separate document accounting dates. Later forwards cannot be found by a previous-year received scan alone. |
| Whole-archive reads at ingest/export | `DocumentStore.documents` verifies all originals; repeated ingest scans entire archive | Reusing twelve month loops is correctable incrementally, but benchmark before proposing index-only acceleration. Avoid performance refactor without scale evidence. |

## Owner decisions still needed

1. Annual membership: issue year, service year or paid year? Recommended provisional default is verified issue year for the receipt export, with bank-paid-year as a separate reconciliation view. This is a proposal, not approved policy.
2. Receipt identity/ownership: which mailbox accounts refer to the same legal billing account? Should identical bytes share storage globally or only be reported as related across account scopes? Preserve invoice/payment-receipt distinctions.
3. Drive: which folder IDs, subfolders/shared drives/shortcuts and file types are in scope? Host-assisted connector sync or autonomous Windows operation? Read-only source access is mandatory.
4. Bank: supply an actual overview, its intended account/year coverage and a redaction-safe test sample. Confirm treatment of refunds, reversals, split payments, partial payments, consolidated invoices and FX conversion.
5. Annual output: folder/ZIP content, protected source references and permitted accounting recipients. A JSON index is not by itself a downloadable collection of originals.

These are implementation gates, not reasons to halt the completed audit. The recommended sequence and explicit acceptance criteria are in [05-implementation-plan.md](05-implementation-plan.md).
