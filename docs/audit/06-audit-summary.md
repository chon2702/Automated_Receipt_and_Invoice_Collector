# Accepted audit and revised development recommendation

Revision: 15 December 2026. The owner accepted and closed A1 and A2. The authorized sender-independent product corrections are implemented; actual receipt coverage testing is next. Packaged-runtime verification remains deferred to release validation. Financial metadata/field-verification extensions (A3) remain deferred. Current implementation evidence is in [the progress ledger](../implementation-progress.md) and [the active roadmap](05-implementation-plan.md); earlier review findings below describe historical checkpoints.

## Sender-independent product implementation — 15 December 2026

The owner accepted and closed A2 and authorized the four practical corrections. Per-PDF service recognition now runs independently of sender-rule matches; unrelated readable PDFs are not saved from email-only provider names; generic PDFs are discoverable via a period-bounded broad mailbox query; unknown-service receipts produce review results. Existing validation/storage/dedup remain unchanged. Product validation: **740 passed / 1 unchanged skip**, focused group **67 passed**; all 3,264 protected hashes/path sets preserved. A3 remains deferred. Actual-sample coverage is the next milestone; synthetic Claude/GitHub/Microsoft/mixed/forward/duplicate checks are documented in the existing ledger and do not establish real provider coverage. Packaged-runtime verification remains deferred to release validation.

## Product-priority update — 15 December 2026

A3 financial extraction/field verification extensions are deferred. Active order: sender-independent receipt saving → real receipt coverage → direct read-only Drive → cross-source duplicates → one-click annual/ZIP → bank service comparison → integration/release. The existing roadmap contains the bounded immediate product scope; previous A3 proposals are historical, not prerequisites.

Focused A2-R independent re-review: **179 passed in 57.05 seconds**, no blocking R1–R4 defect identified. Recommend owner acceptance within the development-runtime scope; packaging remains unverified. Product code changes await the owner's explicit acceptance/approval gate.

Current sender-independent classifier/storage already recognizes synthetic Claude/GitHub/Microsoft and mixed attachments with exact destination bytes and duplicate reuse. Practical gaps remain in sender-rule bypass, email-name-only false positives, broad discovery and unresolved-candidate visibility. These were reproduced using synthetic disposable inputs; they do not prove real provider coverage. No new production code, private sample access, A3 work or release rebuild is part of this checkpoint.

## A2-R corrective status — 15 December 2026

R1–R4 are corrected under explicit authorization; **pending independent re-review and owner acceptance**, not independently accepted. Full suite **724 passed / 1 unchanged skip**; focused corrective/resource/timeout/validation **179 passed**. Attribution uncertainty is retained, atomic Windows job membership closes the create/assign gap, typed IPC validation fails closed, and extraction-time warnings trigger structural review without changing financial flags. The existing roadmap and ledger contain root causes, exact files, red/green commands, runtime scope and preservation evidence. No A3 or release packaging was performed. Historical NO-GO findings below remain evidence of the pre-correction state.

## Independent A2 acceptance review — 15 December 2026

**NO-GO for A2 acceptance.** Independent verification confirms the captured dirty-source ZIP/hashes, 26 modified/five created/no deleted A2 public files, and **617 passed / 1 unchanged skip in 259.23 seconds**. Focused A2 resource/validation/text tests: **72 passed in 36.82 seconds**. Passing tests do not cover the confirmed defects below. No production code, existing tests, private records, configuration, credentials or release was modified by this review.

| ID | Severity / exact location | Confirmed consequence and required correction |
|---|---|---|
| R1 | High — `controller/runner.py:220`–224; `mail/pdf_classification.py:40` | A failed ambiguous PDF selects the first candidate account, leaving another account's coverage true. Actual two-account reproduction makes the other overdue obligation falsely **missing** with complete coverage. Preserve uncertainty and invalidate all affected candidate scopes, never assign ownership by order |
| R2 | Medium — `documents/pdf_process.py:17`–24; `pdf_guard.py:20`–27 | Setup exception before finally leaves a suspended child; interrupted native setup leaks a job handle; parent death before assignment leaves an orphan. Add exception-safe ownership and a demonstrably safe pre-assignment parent-death design, retaining memory protection before execution |
| R3 | Medium — `documents/pdf_text.py:169`, 184–192 | A valid-shaped IPC object with `reason: []` raises uncaught TypeError instead of a failed/inconclusive assessment. Make validation type-safe and total for malformed responses |
| R4 | Medium — `documents/pdf_text.py:116`, 148; `persistence/storage.py:158` | A real extraction-time parser warning updates diagnostics after warning status is finalized; pre-verified input is saved without structural review. Finalize review state after extraction and propagate warnings consistently |

Full root causes, controlled reproduction evidence, user impact and corrections are in `tmp/a2-independent-review/review-report.md`. No Critical or additional Low production finding is asserted. Windows ordinary/suspended/guarded execution passes, but the early ownership gaps prevent broad lifecycle acceptance. Packaged-runtime behavior remains unverified; no rebuild was performed. No finding was fixed under this review authorization.

Actual diffs of all twelve changed existing test files were reviewed. Positive-fixture byte/hash assertions retain their original intent, explicit timeout/cancellation adaptations follow approved policy, invalid fixtures remain invalid, and no existing tests were removed. The 65 new cases are meaningful but miss multi-target failures, early lifecycle ownership, wrong-type IPC reasons and late warnings. An independently seeded header-only legacy archive passed parser-free read/status/A1/rebuild/export/source/duplicate checks without modifying original or sidecar.

Performance is predominantly worker startup/inspection for these small examples: the identical 37 old report/storage cases run with **0 versus 54 workers** pre-A2/A2 (2.85 versus 34.83 seconds). Five new PDFs used five workers, five managed duplicates used zero, five same-byte different-account records in one operation used one, and classification/storage reused one per new PDF. Synthetic medians ranged around 0.53–0.94 seconds for fresh small documents and 0.010 seconds for duplicates. These are bounded development measurements, not production-throughput claims; the independent full-suite time differs from the original 375.46-second run.

All 52 pre-A2 captured protected hashes match. The lock/OAuth files omitted from that manifest predate A2 by timestamps, but no pre-task byte hashes exist; timestamps do not prove historical content preservation. Unpacked/versioned dist trees were also outside that narrow manifest. This review records 3,264 owned protected files recursively for review-time preservation; it does not invent earlier hashes. Future task inventories must include whole owned release/runtime/private/profile/archive trees and hidden/empty files, without dumping credential contents.

The existing roadmap now contains a bounded **A3.1 issue-date evidence/manual-review** specification, field priorities, mixed legacy reporting policy choices, later deterministic extraction slices, test/acceptance criteria and owner decisions A3-O1–O5. No private sample was opened for extraction and Claude-only historical coverage is not generalized. Next production action is separately authorized A2 corrections and re-review; A3 implementation remains unapproved.

## Accepted evidence remains unchanged

Repository: `C:/Users/my_goconut/autoinvoices`, branch `release/0.2.0`, HEAD `150b741f75e805d950be134d2da26a386a007ecc`, plus pre-existing uncommitted changes. The accepted audit ran **520 tests successfully, with one Windows-inapplicable POSIX terminal test skipped**, and checked dependency consistency, configuration/catalog consistency and existing release integrity. These are audit baseline results, not tests rerun during this documentation revision.

The application already has a Python MVC structure, German CLI, persistent Windows/mailbox profiles, sender-independent Gmail PDF discovery, generic direct PDF links, optional billing API adapters, immutable original-plus-sidecar storage, scoped duplicate detection, rebuildable SQLite, monthly output and review diagnostics. Preserve these working components.

Eight retained original records correspond to **six distinct real Claude PDFs**, all locally hash/parse/content-checked, plus six monthly copies. Historical Gmail provenance and duplicate runs corroborate past retrieval; the audit's fresh retrieval checks were blocked by `login_required`. Other configured service identities are not verified real-world coverage. All eight real records lacked structured ID/date/amount/currency/service-period facts and remained unverified. No new examples, bank overview or target Drive folder was supplied; “SRC” means source service rather than a separate provider integration.

No application MCP integration was found. At audit time Google Drive/Gmail connectors were not installed in the Codex session; a node runtime ping worked, no connected document sessions existed, and Drive listing/binary/pagination/revision capabilities were unverified. This revision makes no new connection or live-retrieval claim.

## Important findings refined for implementation

1. **Monthly report defect:** `controller/commands.py::_report` evaluates month-selected service obligations but passes all archive documents to report serialization. A 2025 issue-dated document can appear in December 2026 presentation. Fix the presentation partition, while still evaluating obligations against the **full archive**.
2. **Discovery is not accounting membership:** Gmail received dates choose messages to inspect; invoice issue dates, service periods and bank payment dates answer different questions. A 2025 invoice forwarded in March 2026 must be discoverable then without becoming a 2026 invoice. The proposed annual membership is verified issue year; reconciliation uses approved payment-date semantics.
3. **Verification is currently coarse:** The pypdf worker/classifier determines vendor/type, not structured verified financial fields. Existing manual verification can set `verified=True` using a service period with no issue date. A1 must not treat that flag alone as a verified issue date; its explicit legacy proxy requires a present date and keeps its limitation visible. Field-level evidence is a separate A3 task.
4. **Invoices and payment evidence are distinct:** Preserve both originals and types. Linking an invoice/receipt pair to one payment requires evidence; do not count them as two charges. Cross-year reconciliation may need prior-year invoice evidence for current-year bank payments.
5. **Account identity and duplicates:** Existing deduplication is account + type + hash, not a global financial-equivalence engine. Unknown cross-account identities and variant PDFs remain separate/reviewable; equal names or amounts cannot justify a merge.
6. **Standalone runtime:** A host-only Codex connector/handoff cannot be the final production dependency. The application uses Python MVC. Future Drive integration is a direct read-only API integration using the existing authentication architecture where appropriate. No MCP investigation, client, server or bridge is a prerequisite; retain earlier MCP audit findings only as historical evidence. Do not export Codex credentials.
7. **Dirty baseline reproducibility:** HEAD alone omits accepted uncommitted functionality/tests. Preserve an allowlisted exact source/test/template snapshot and required runtime/dependency hashes before approved changes. Release source identity/provenance does not reconstruct every uncommitted source byte or cover every test. No reset, stash, clean or implicit commit is proposed.

## Revised roadmap: five workstreams

| Workstream | Scope and first useful deliveries | External dependency boundary |
|---|---|---|
| **A** | Validation, metadata, identity, deduplication and dates; **A1 monthly report fix first**, then structural/hash invariants and field-evidence work | A1/A2 need no source/bank access. Actual account equivalence or provider auto-extraction acceptance waits only for its relevant owner/sample evidence |
| **B** | Coverage evidence, fresh Gmail verification, standalone-compatible read-only Drive integration | Real Gmail probes need authorization; Drive probes need a chosen folder/access/runtime contract. Mocked regressions and coverage discipline remain independent |
| **C** | Annual collection and folder **and ZIP** export | Local annual export needs approved membership/output policy and A1, not credentials. Simulated batching can precede live-source acceptance; unavailable sources stay explicit |
| **D** | Bank import and deterministic, explainable reconciliation | Synthetic decision/allocation invariants can begin independently. Actual parser, payment-field interpretation and data-grounded matches require the real overview and verified receipt facts |
| **E** | Baseline preservation, end-to-end integration, regression tests and release | Offline integration proceeds as local slices land. Final real Windows acceptance waits for only the live sources/bank scope being claimed; run with Codex closed |

The roadmap now contains a dependency graph, prioritized item-level backlog (E0, A1–A4, B1–B5, C1–C3, D1–D3, E1–E3), explicit ready/local-gate/external-blocked distinctions, a decision register and the detailed A1 implementation specification. The old global “obtain all access/samples first” sequencing is superseded. The audit evidence in documents 01–04 remains the accepted historical foundation; the revised roadmap governs development order and production-runtime recommendations.

## Proposed policies and remaining owner decisions

The decision register evaluates every proposed policy without representing it as already approved:

- Preserve Python MVC, SQLite/original-sidecar storage, German CLI and Windows deployment; these align with the verified working baseline.
- Recommend verified invoice issue dates for annual primary membership, payment dates for reconciliation, explicit unknown-date review, invoice/payment-receipt distinctions, no silent cross-account merge, read-only Drive, both folder/ZIP exports and deterministic matching without speculative AI.
- Treat independence from an active Codex session as the planning constraint for the proposed production deployment. Host-assisted access remains useful only for investigation unless an independently callable production contract is proven.

Owner confirmations still needed, scoped to the task that consumes them:

1. **A1 reporting authorization received:** issue-date partitioning and visible review implemented under the legacy metadata limitation. Compatibility investigation selected additive report schema 1, not the previously proposed schema 2. No persisted schema migration; field-level verification remains a separate future decision.
2. **For C:** confirm annual primary invoice membership, supplemental receipt/credit-note handling, export destinations/privacy and discovery/backfill policy for late forwards. Unknown dates remain unresolved, not silently assigned or discarded.
3. **For B:** confirm standalone deployment requirement and read-only Drive folder/traversal scope; provide credentials only for the specific authorized source probes. Specify the direct read-only API against actual folder/access requirements; no MCP evaluation is required.
4. **For A4/D:** confirm canonical billing-account equivalences, duplicate-variant/document-pair relations, actual bank overview/coverage, the payment-date field, refunds/splits/FX/date rules and manual-review responsibilities.

None of decisions 2–4 needs to hold up A1 or independent synthetic foundation tests.

## Historical first-task recommendation: A1 (now accepted and closed)

**Fix monthly report document partitioning and keep uncertain dates visible.** This is small, read-only and independently testable. It does not retrieve receipts, extract metadata, change identities or modify stored originals.

Expected scope after explicit approval: a pure partition helper/report serialization in `models/reporting/reports.py`, presentation-only integration in `controller/commands.py::_report`, clear German status rendering in `view/cli.py`, focused report/CLI regressions and reporting documentation. No storage/index/config/credential/collector/runtime dependency changes.

The detailed specification in the roadmap defines:

- Confirmed-for-presentation in-period versus out-of-period documents using an existing verified flag **plus a present valid issue date**, explicitly labelled as a legacy proxy rather than field-level financial proof.
- A separate archive-wide review group for missing/unverified dates and conflicts; preserve UUID, type, path and reason. Counts do not call review records confirmed month members.
- Unchanged service-period expectation evaluation over all archive documents, including a November-issued invoice that satisfies an October obligation.
- An additive schema-1 contract shared by status and exported JSON: legacy archive inventory retained, with scoped `period_documents`, `review_documents` and `document_selection`; persisted schemas unchanged.
- Ten acceptance criteria and twelve regression-test scenarios covering wrong-month leakage, calendar boundaries, service-only verification, late forwards, conflicts, types/accounts, obligation conservatism, count/consumer parity, errors and read-only operation.

A1 needs only its bounded policy/contract approval and a preserved development baseline. Actual bank samples, Drive access and Gmail credentials are **not prerequisites**. Approving A1 would not authorize annual retrieval, a Drive API, schema migration or a production release.

## Historical roadmap-only revision changes and validation

Only two existing documents were revised:

- [Dependency-aware roadmap, backlog, decision register and A1 specification](05-implementation-plan.md)
- [This summary](06-audit-summary.md)

The original [system review](01-current-system-review.md), [MCP audit](02-mcp-capability-audit.md), [receipt coverage](03-receipt-coverage-analysis.md) and [requirements gap analysis](04-requirements-gap-analysis.md) are retained unchanged. A before/after comparison of **173** existing project/profile/archive/current-release files found **only these two documents changed**, with **171 unchanged and no added files**. Documentation links, five workstreams, decision IDs, acceptance criteria and key regression-specification entries were checked. No production tests were changed or newly run for this documentation-only revision; no release was rebuilt.

**Next action:** obtain separate authorization for the confirmed A2 corrections, then independently re-review; the 15 December review is NO-GO despite the passing suite. A1 remains closed. No A3, other workstream or release packaging starts automatically.

## A1 completion evidence

A1 only is complete. Root cause: schema-1 archive inventory was being rendered as if it were the selected month's accounting document list. The correction adds model-owned issue-date partitioning and German CLI scoped presentation without changing the existing full-archive service-obligation evaluator or legacy archive inventory contract. Unknown/unverified dates and document conflicts remain explicitly reviewable. The legacy document-level verification limitation is exposed, not upgraded into field-level financial proof.

Compatibility was investigated before implementation: operations documentation defines `documents` as full archive inventory. A breaking reinterpretation/schema 2 was unnecessary, so additive schema-1 `period_documents`, `review_documents` and `document_selection` were implemented. Historical JSON/metadata remains readable; external consumers requiring monthly membership should use the explicitly scoped list. Existing inventory counts and acknowledgement stay unchanged.

The new regression demonstrably failed before the production change and passed afterward. Focused tests: 44 passed. Full tests: **551 passed, 1 skipped, 0 failed** (180.17 seconds), against audit baseline 520/1. Existing tests were not weakened or edited. The one skip is the same POSIX-terminal-only case on Windows. Synthetic CLI/export and read-only state/receipt comparisons passed. No live source or release-packaging work was performed.

Only six existing files changed (`models/reporting/reports.py`, `view/cli.py`, operations documentation, implementation progress, roadmap and this summary); the only added public file is `tests/test_reports.py`. All 52 protected files and all unrelated baseline project files are unchanged. The completed A1 evidence and exact commands are in [the progress ledger](../implementation-progress.md). **Stop here: no A2 or other workstream is authorized automatically.**

## Current A2 result and boundaries

The new-ingestion gate uses the existing pypdf worker with typed structural/text outcomes, bounded IPC and operation cache. Windows launch is suspended until the 512 MiB Job Object guard is established. Malformed/zero-page/encrypted candidates are blocked with review; timeout/resource/worker failures are failed/incomplete; admitted recovery remains acquired with visible structural review and exact original bytes. Unattributed errors remain visible without guessed account identity. Existing collection exit semantics, full-archive obligations and A1 dates are preserved.

Legacy reads/export/rebuild do not trigger retrospective parsing, migration or verification upgrades. No new dependency, Drive, OAuth, financial extraction/matching or production release was added. Direct read-only Drive API remains future MVC work; MCP is not a prerequisite. The full suite passes **617/1**, with 65 new cases and no removed existing tests. All 52 captured protected hashes match; two pre-existing ignored dist files outside that manifest have no pre-task hashes, as explicitly recorded in the ledger. Resource/runtime, rejection-retention and synthetic-provider-coverage limits are documented in the roadmap, operations guide and ledger.
