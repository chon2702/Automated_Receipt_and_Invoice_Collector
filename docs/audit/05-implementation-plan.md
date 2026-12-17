# Revised implementation roadmap: workstreams A–E

Revision: 15 December 2026. A1 and A2 are accepted and closed by the owner; packaged-runtime verification remains deferred to release validation. The sender-independent product corrections are implemented. The active priorities below supersede foundation-first sequencing. A3 financial extraction/field-verification extensions remain deferred; actual receipt coverage testing is next. Historical audit and technical specifications remain evidence, not new implementation gates.

Evidence: [system review](01-current-system-review.md), [MCP capabilities](02-mcp-capability-audit.md), [real receipt coverage](03-receipt-coverage-analysis.md), [R01–R20 gaps](04-requirements-gap-analysis.md), [updated summary](06-audit-summary.md).

## Active product priorities — sender-independent collection (15 December 2026)

This owner instruction supersedes the earlier foundation-first ordering and the A3-first proposals below. **A3 financial extraction, field-level verification and related architecture extensions are deferred until demonstrated necessary.** Keep their previous specifications as historical proposals, not active prerequisites for saving recognized receipts.

1. **Sender-independent receipt recognition and saving.** Complete the existing Gmail discovery, filename/PDF/email classifier and Runner paths; no parallel classifier. Sender identity is optional supporting evidence, never mandatory. Save only unambiguously supported receipt/service/destination matches, retain exact originals and existing folder/dedup behavior, and surface unresolved receipt candidates without guessing.
2. **Real receipt coverage verification.** Authorized original/forwarded/unrelated-sender Claude, GitHub and Microsoft samples, mixed attachments, duplicate, unrelated and ambiguous cases. Synthetic examples prove mechanics only; catalog entries do not prove real coverage.
3. **Google Drive collection.** Future direct read-only API integration using existing authentication where appropriate; no MCP. Folder/access authorization gates only this task.
4. **Cross-source duplicate prevention.** Reuse current exact account/type/hash identity and provenance; do not merge unconfirmed account identities. Validate email/Drive source parity once Drive exists.
5. **One-click annual collection and ZIP export.** Reuse current collection/archive/export components; financial metadata extensions are not a blanket prerequisite. Keep unknown dates and incomplete source coverage visible; separately approve annual membership/discovery rules.
6. **Bank service comparison.** Start with the actual authorized bank format/sample and practical service comparison requirements. Add financial facts only when this feature demonstrably needs them; no speculative field architecture.
7. **Final integration and release.** End-to-end practical acceptance and standalone Windows packaging under separate release authorization, preserving existing artifacts.

### Immediate checkpoint and approval boundary

The requested focused independent A2-R re-review examined the R1 attribution branch, atomic creation/ownership, total typed-response validation and post-extraction warning finalization, and reran their related suites: **179 passed in 57.05 seconds**, no blocking R1–R4 defect found in this bounded re-review. Recommendation: **GO for owner A2 acceptance within the verified development-runtime scope**. This does not claim standalone packaged-runtime verification or audit unrelated architecture. Prior complete A2-R suite remains 724 passed / 1 unchanged skip; it was not rerun as a project audit. A1 remains accepted/closed.

The owner has now **accepted and closed A2** and authorized the four sender-independent product corrections. They are implemented; current evidence is in the ledger and the product delivery section below. Packaged-runtime verification remains deferred. No A3 work is authorized or needed.

### What already works, verified with the current code

Sender-independent name/filename queries have no `from:` filter and use the selected mailbox's received-time window; message IDs are deduplicated across query families. Filename shapes and service/catalog aliases, issuer/service PDF text, and email context already feed one classifier. Forwarded attachments are normal MIME attachments. Existing store checks structure/integrity and places originals under `documents/<vendor>/<service>/unknown/<UUID>/original.pdf` when no issue date is declared; monthly output copies retain original bytes. Existing exact account/type/hash dedup reuses a UUID and retains provenance without merging accounts.

Disposable actual-parser experiments under `tmp/sender-independent-priority/` confirm synthetic Claude original-provider, colleague-forwarded and private-sender receipts; GitHub and Microsoft 365 receipts from unrelated senders; and three distinct services in one email reach their proper service destinations with exact bytes. Mixed-email rerun yields **three duplicates, three archive records**, no extra originals. An unrelated hiking PDF is not saved; a Claude/GitHub ambiguous receipt is not saved and produces review outcomes. These are synthetic inputs through the real Runner/classifier/store, with FakeGmail returning supplied hits; they are **not live Gmail discovery or real provider coverage evidence**. Exact disposable paths/queries/outcomes are recorded in product-results.json.

### Confirmed practical gaps (subsequently corrected by the authorized product implementation)

| Gap | Evidence / smallest implementation direction after approval |
|---|---|
| Provider rule can bypass per-PDF service assignment | A provider email matching the legacy sender rule with a Claude receipt and a GitHub receipt saves both as Claude/invoice. `Runner` dispatches matched rules directly to rule extraction instead of the existing per-PDF classifier. Run attachment recognition for supported PDFs regardless of which sender rule matched; retain notices/other supported rule behavior without duplicate processing, and let document evidence decide each attachment |
| Email mention alone can misfile unrelated bytes | Email subject “FYI about Claude” plus `Invoice.pdf` containing a hiking itinerary is saved in Claude. Filename type plus email vendor survives even when readable PDF content has no receipt/issuer evidence. Tighten this existing classifier fallback for readable contradictory/unrelated content; do not discard supported no-text PDFs with independent known filename/service evidence or broaden to arbitrary name mentions |
| Content-only discovery is not guaranteed | With ordinary configured services, all PDF query families still require service/pattern names in Gmail-indexed content; broad period-bounded PDF search is added only when a company fallback is selected. Generic filename/subject receipts recognized locally can be missed if Gmail did not index their PDF text. Add/reuse one sender/name-independent PDF discovery query per selected mailbox/window, retaining local receipt/identity checks and deduplicated message processing. Test query-aware retrieval rather than FakeGmail always returning every message |
| Recognizable receipt with unknown service disappears | Actual synthetic “Unknown Vendor / Receipt / Subscription” PDF with a generic filename produces no saved document **and no outcome**. Reuse existing source-level review/candidate references for receipt evidence without a reliable configured destination; do not save or guess, and avoid treating unrelated brochures as unresolved receipts |

Potential related control to characterize before editing: a disabled sender rule currently disables that account's name-search usability. Preserve explicit disabled-collection semantics, but do not let an absent/nonmatching sender disable a configured enabled service. Keep selected mailbox/period/account boundaries and unselected account ambiguity intact. Do not silently convert “company only” into a specific service.

Expected implementation surface is confined to existing mail search/pdf_classification and Runner orchestration plus focused tests/docs; service catalog aliases change only with evidence. Store/SQLite/original sidecars, PDF infrastructure, financial flags, A1 reports, auth and duplicate semantics remain unchanged. No new framework, schema, amount/tax extraction, OCR, Drive, bank or release change.

Acceptance after approval: query-aware selected-mailbox/window tests; original/forward/unrelated senders; Claude/GitHub/Microsoft and mixed-service provider-rule mails; strong filename/no-text behavior; unrelated readable content/email-name negative case; explicit unknown/ambiguous receipt review; destination/original-byte assertions; rerun UUID/count/provenance checks; existing sender-notice/rule, A2 validation/cache and A1 tests; full existing suite after actual product changes; recursive protected hash/path comparison. Live sample acceptance waits only for specifically authorized samples/Gmail access, not A3.

## Planning rules and verified foundation

Preserve the working Python MVC application, SQLite cache, immutable originals with JSON sidecars, German CLI, OS credential handling and Windows deployment. Extend the existing components; no replacement database, GUI, web platform or AI matcher is justified. The accepted audit baseline is 520 tests passed and one POSIX-terminal test skipped on Windows. That result is historical evidence from the audit, not a new test execution during this documentation revision.

An external dependency gates only its consumers. Missing bank data does not block report selection, storage invariants, annual local export or synthetic financial-model tests. Missing Gmail authorization does not block local reporting or existing mocked Gmail regressions. Missing Drive access blocks a real folder probe and live Drive acceptance, not independent A, C or D-domain work. Every task described as ready still requires implementation approval; ready does not mean work has started.

The final production application must be designed to run **without an active Codex session**. Until that proposed deployment policy is confirmed, it is the planning constraint: a host-only Codex connector/handoff is useful for investigation but is not an acceptable production dependency. The application architecture is Python MVC. Future Drive integration will use a direct read-only API and the existing authentication architecture where appropriate. No MCP investigation, client, server or bridge is a prerequisite; historical MCP findings remain historical evidence.

## Decision register

Statuses: **RECOMMENDED / PENDING** means included in the proposed design, not silently approved. **EXISTING / PRESERVE** is a supported baseline behavior to retain; any change would require a separate decision. **OPEN / EVIDENCE** needs actual data or access. A1 has been authorized under the later bounded constraints; its compatibility investigation selected additive schema 1. Decisions for other workstreams remain pending and are not implied by that authorization.

| ID | Proposed policy / evaluation | Recommendation and status | Confirmation or evidence needed; blocks only |
|---|---|---|---|
| P01 | Preserve Python MVC | EXISTING / PRESERVE; directly supported by code and test baseline; no replacement architecture | Include preservation in task approval; no external gate |
| P02 | Preserve SQLite and original-plus-sidecar archive | EXISTING / PRESERVE; sidecars authoritative, index rebuildable, originals immutable | No new storage platform; source/schema extensions require compatibility tests |
| P03 | Preserve German CLI and Windows deployment | EXISTING / PRESERVE; add actions alongside working monthly flow | Native Windows acceptance for a release; no GUI requirement inferred |
| P04 | Verified invoice issue dates determine annual membership | RECOMMENDED / PENDING; separates accounting membership from discovery/service/payment windows | Confirm issue-year policy. Receipt/credit-note supplemental membership needs P07/P19. Blocks final membership behavior in C, not local pure-selector design |
| P05 | Payment dates determine bank-reconciliation periods | RECOMMENDED / PENDING; do not reconcile by email date or invoice issue date | Actual bank sample must establish which field means payment date; booking/value date precedence is OPEN. Blocks real D import/matching acceptance, not D-domain tests |
| P06 | Unknown/unverified dates stay visible | Implemented for authorized A1 reporting; no substitution with received/modified/filename date | Explicit archive-wide review queue; no annual membership or financial-matching policy implied |
| P07 | Preserve invoices versus payment receipts | EXISTING distinction / RECOMMENDED preservation; do not treat two documents as two payments | Owner confirms linking/payment-evidence policy; blocks automatic allocation of document pairs, not storing/exporting both |
| P08 | No silent merges across unconfirmed account identities | EXISTING account/type/hash scope / RECOMMENDED preservation | Approve canonical billing-account mapping before cross-account relations/merges; local exact scoped dedup can proceed |
| P09 | Drive read-only | RECOMMENDED / PENDING; no edit/delete/move/permission changes | Confirm folders, traversal and least-privilege scope; real B Drive acceptance only |
| P10 | Annual folder and ZIP exports | RECOMMENDED / PENDING; both contain identical selected originals and a manifest | Confirm destination/privacy, supplementary evidence and overwrite policy; no external sample needed for implementation with synthetic data |
| P11 | Deterministic explainable financial matching | RECOMMENDED / PENDING; candidate evidence, allocation constraints, explicit uncertainty | Owner-approved payment/FX/date rules need bank/receipt evidence; pure invariant tests can start |
| P12 | No AI matching without demonstrated need | RECOMMENDED / PENDING; current gaps do not establish need | Revisit only with measured deterministic failure cases and separate approval; blocks no current foundation work |
| P13 | Production independent of active Codex | RECOMMENDED / PENDING, enforced as planning constraint | Confirm deployment policy; prove credentials, callable interface and startup with Codex closed. Host-only connector is investigation-only |
| P14 | Reproducible development baseline despite dirty tree | RECOMMENDED; preserve exact approved snapshot, not HEAD alone | Owner approves any commit separately if desired; no commit/stash/reset now. E0 snapshot preparation has no external blocker |
| P15 | Meaning of “verified issue date” | OPEN legacy limitation: one document-level flag is not field-level verification | A1 uses an explicitly labelled conservative legacy proxy, not a new financial verification claim; field-level evidence and migration rules in A3 |
| P16 | Late-forward discovery/backfill policy | OPEN / EVIDENCE; discovery windows may extend beyond accounting year | Confirm eligible mailboxes, bounded lookback/forward scan or archive rescan, and coverage wording; blocks completeness claims, not received-date-independent local selection |
| P17 | Duplicate variants and payment allocation | RECOMMENDED retain variants/conflicts, no name/amount-only auto-merge | Confirm account identities, corrected invoices, invoice/receipt pairs, split/consolidated payments and refunds on actual examples; A2 invariants independent |
| P18 | Monthly report JSON contract change | A1 compatibility review selected additive schema-1 fields; schema 2 was not authorized or introduced | Existing `documents` / `document_counts` remain archive inventory; monthly membership is explicitly `period_documents`, with a separate review queue and scope/count metadata. No stored schema migration |
| P19 | Payment evidence / credits in annual export | OPEN / EVIDENCE; primary invoice membership follows P04, credit notes and dated receipts retain their own types and issue dates | Confirm supplementary evidence linked to an invoice whose year differs; export separately labelled, never fabricate an invoice issue date from payment evidence |

No proposal is marked as a completed financial or access decision simply because it appears here. Later evidence can refine P05/P15/P16/P17/P19 without delaying unrelated tasks.

## Date, metadata and identity model

| Fact | Current evidence / intended use | Never substitute |
|---|---|---|
| Discovery/received date | Gmail internal received time; selects messages to inspect | Invoice issue date, payment date or proof of service period |
| Issue date | Existing `InvoiceMetadata.issue_date`; proposed primary annual membership, month document presentation | Mail timestamp, file modification date or a parsed filename when unverified |
| Service period | Existing paired period fields; expectation satisfaction | Issue-month membership; evaluate obligations against full archive |
| Payment date | Future bank row with evidenced semantics; reconciliation period | Issue date, mailbox date or an arbitrarily chosen booking/value date |
| Retrieval/export timestamp | Provenance / operation evidence | Accounting period |

Example: an invoice issued 30 December 2025, paid 5 January 2026 and forwarded 3 March 2026 belongs to proposed invoice-year 2025; its payment belongs to reconciliation-year 2026; Gmail finds the forward in March 2026. Export membership and receipt/payment candidates must not be restricted to the same calendar year. A January payment may need a prior-year invoice from the archive.

The current classifier extracts vendor/service/type using `pdf_text.py`, `pdf_worker.py` and `mail/pdf_classification.py`. It does **not** populate verified amounts, currencies, invoice IDs or dates. `DocumentFields.metadata()` can set `verified=True` from a known document type plus service period, without any issue date. `DocumentStore.verify()` also marks metadata verified after requiring a service period. Therefore `verified=True` alone is not proof of issue-date or payment verification. A1 must at least require a present valid issue date and label the legacy proxy; A3 will design field-level evidence and review migration. Do not silently rewrite old sidecars or auto-upgrade historical verification.

Preserve separate invoice, receipt, credit-note, statement and unknown types. An invoice and its payment receipt can evidence one financial event; neither document may be silently deleted or counted as two distinct bank charges. Exact duplicates remain scoped to confirmed account + type + content hash. Global matches and alternate PDFs become explicit reviewable relations until identities are confirmed.

## Five workstreams and local gates

| Stream | Objective, current gap and reusable components | Planned delivery / independently testable boundary |
|---|---|---|
| **A — Validation, metadata, identity, deduplication, dates** | Fix report filtering; preserve unknown dates and full-archive expectation evaluation; improve PDF/field evidence incrementally. Reuse metadata validation/history, pypdf worker, sidecars, scoped hashes and index | A1 monthly reporting first; A2 independent validation/dedup regressions; A3 field evidence; A4 reviewed account relations. No Gmail/Drive/bank credential required for A1/A2 or A3 design/fixtures |
| **B — Real coverage, Gmail, Drive** | Preserve working sender-independent Gmail/MIME/link paths. Distinguish 38 configured services + 2 fallbacks from six retained real Claude PDFs. No proven Drive runtime | B1 evidence-ledger discipline; B2 fresh Gmail acceptance; B3 independent-runtime Drive decision; B4 adapter; B5 live repeat-sync acceptance. Each live probe waits only for its own access/sample |
| **C — Annual collection/export** | No annual command/coordinator; month copies and JSON reports reusable. Annual membership and discovery are separate | C1 local issue-date annual folder/ZIP export can ship without live B; C2 mocked existing-source batching/progress/resume; C3 attach each verified live source. Missing Drive shown explicitly, not a global stall |
| **D — Bank import/reconciliation** | No real overview/parser/matcher. Decimal checks, metadata history, catalog aliases and reports reusable | D1 synthetic transaction/decision model and allocation invariants independent; D2 actual format importer gated by bank sample; D3 live-data matching gated by verified financial facts. Payment-period semantics do not change invoice membership |
| **E — Integration/testing/release** | Existing dirty tree, source-aware releases, German CLI, Windows startup and 520-test audit baseline | E0 reproducible baseline; E1 offline integrated fixtures as A/C/D slices land; E2 target-native credential/source acceptance; E3 final release only after declared scope acceptance |

```mermaid
flowchart LR
  E0[E0 capture dirty baseline] -. change provenance .-> A1[A1 monthly report fix]
  A1 --> C1[C1 local annual folder and ZIP]
  A2[A2 validation and dedup invariants] --> A3[A3 field evidence]
  A3 --> A4[A4 confirmed identity relations]
  C1 --> C2[C2 batch progress and resume]
  B1[B1 coverage ledger] --> B2[B2 live Gmail acceptance]
  B3[B3 standalone Drive contract] --> B4[B4 Drive adapter]
  A2 --> B4
  A4 -. confirmed cross-account relations only .-> B4
  B4 --> B5[B5 live Drive repeat-sync]
  C2 --> C3[C3 integrate verified sources]
  B2 --> C3
  B5 --> C3
  D1[D1 synthetic matching invariants] --> D3[D3 real reconciliation]
  D2[D2 evidenced bank import] --> D3
  A3 --> D3
  C2 --> E1[E1 offline integration]
  D1 --> E1
  C3 --> E2[E2 real end-to-end Windows]
  D3 --> E2
  E1 --> E2
  E2 --> E3[E3 release]
```

The graph is a dependency graph, not a demand for parallel agents. Credential, folder and sample gates below attach only to B2/B3/B5/D2/D3/E2. E0 is a non-destructive engineering prerequisite for trustworthy changes, not a request to clean or commit the owner's tree. C2 may use current metadata contracts before A3; real financial accuracy remains separately gated. D1 must not hardcode a bank format or financial tolerance.

## Prioritized backlog

Priority reflects risk/value, not a global serial queue. **READY** means independently implementable after task approval, **READY DESIGN** means evidence-free domain design/tests only, and **LOCAL GATE** means another bounded task/policy; external blockers are stated explicitly. Each row's acceptance plus the common regression/review requirements is its definition of done.

| ID / priority | Bounded tasks and current state | Reuse / expected files; new files only if needed | Dependency / readiness | Acceptance and validation |
|---|---|---|---|---|
| **E0 / P0** Baseline identity | Capture approved source/test/template snapshot including untracked files, dependency/tool versions, runtime hashes and exact diffs; HEAD alone is insufficient | Existing `release_common.py::identity`, provenance and manifests; review-only allowlisted development manifest, no production refactor | READY; protects changes, no external access | Another isolated directory reproduces the source snapshot/tests; no private data/credentials in snapshot; dirty tree untouched; build provenance never falsely says clean |
| **A1 / P0** Monthly report selection | Partition dated in-period, dated out-of-period and unresolved documents; keep obligations evaluated over all documents | `controller/commands.py::_report`, `reporting/reports.py`, `view/cli.py`; focused `tests/test_reports.py` justified by missing report-specific coverage | ACCEPTED AND CLOSED; 552 passed / 1 unchanged skip after closure regression; evidence below | Regression reproduces 2025 doc in 2026-12 before fix; wrong-period docs excluded, uncertainty visible, full-archive obligation test green; pure + CLI/export tests |
| **A2 / P1** Structural PDF validation (Layer 2) | Distinguish preservable bytes, parsable PDF and receipt evidence; review malformed/encrypted/scanned cases; strengthen exact hash/source/conflict tests | `documents/validation.py`, existing worker, `storage.py`, `test_storage.py`, `test_recovery.py`, `test_pdf_timeout.py`; no new database/AI | CORRECTED A2-R; 724 passed / 1 unchanged skip; pending independent re-review and explicit owner acceptance | Header-only payload not certified; original safety/recovery unchanged; repeated sources no duplicates; cross-account/type separation; equal amounts never merge |
| **A3 / DEFERRED** Field evidence and review | Define field-level issue/date/amount/currency provenance; sample-supported extraction without upgrading legacy flags; maintain manual verification | `documents/types.py`, `pdf_worker.py`, `pdf_classification.py`, `DocumentStore.verify`, metadata/history tests; small metadata helper only if justified | DEFERRED by product-priority change; not a prerequisite for sender-independent saving; separate authorization only if demonstrated necessary | Null stays null; date verification independent of service period; explicit review transitions; old sidecars/rebuild work; masked actual sample fact comparison before provider auto-trust |
| **B1 / P1** Coverage evidence ledger | Keep configured, synthetic-tested, historical-local, fresh-retrieved, auth-blocked and unsupported states distinct; preserve candidate-level reason/source evidence | Catalog validation fields, existing audit coverage, diagnostics; update existing catalog tests/docs, not a new collector per vendor | READY; no fabricated live acceptance | Provider cannot become live-verified from configuration/mocked PDFs; totals use explicit candidate/transfer denominators |
| **B2 / P1** Gmail real coverage | Re-read known attachment copies and compare hashes; validate arbitrary forwarder and direct link if real sample provided; avoid unnecessary matcher rewrites | Existing Gmail/MIME/search/links, isolated audit destination, filename/link/mailbox-isolation tests | BLOCKED only for actual mailbox auth and relevant real samples; mocked regressions READY | Correct mailbox/attachment/original bytes, login pages excluded, rerun/scoped dedup; no production writes during probe |
| **C1 / P1** Local annual export | Select approved issue-year members from archive; emit both annual folder and ZIP with same originals/manifest and unresolved list; no retrieval required | A1 pure selector concept, `read_documents`, atomic monthly-copy approach, `reporting/reports.py`; annual export module/tests only as needed | LOCAL GATE A1 + P04/P06/P07/P10/P19 export policy; independent of B live access and D | Synthetic existing originals exported once by UUID/scope, hashes checked, wrong year excluded, unknowns visible, repeat/failure safe; native folder/ZIP inspection |
| **D1 / P1** Matching domain invariants | Synthetic transaction identity/evidence/result model; deterministic candidates and allocation constraints; no bank parser/default tolerances | Decimal/date validators, metadata/history/report conventions; narrow reconciliation model/tests justified | READY DESIGN; no real bank/credentials needed. Provisional fields expressly not bank-proven | Same amount/name not sufficient; one original cannot auto-satisfy unrelated payments; invoice/receipt pair retained; unknown/FX/refund/split cases unresolved |
| **B3 / P1** Standalone Drive compatibility | Document direct read-only API/runtime/authentication requirements; then folder/list/download/pagination/revision probe | Existing import/store + direct read-only Drive API and existing authentication architecture where appropriate; no Codex tokens exported | Runtime comparison READY; live probe BLOCKED by Drive access/folder/service contract | Can start with Codex closed; least-privilege authorization owned by app/service; raw bytes/stable IDs/pagination proven; unsupported host-only tool path rejected |
| **A4 / P2** Canonical identity relations | Record confirmed equivalence/related business documents without changing account ownership or deleting content | Existing account IDs, hash/business-key checks, sidecar history; additive reviewed relation only | LOCAL GATE A3 and owner mappings P08/P17; synthetic invariant work independent | Same PDF across uncertain accounts stays separate; confirmed relation retains both provenance and original types; conflicting variants visible |
| **C2 / P2** Annual coordinator | Reuse monthly requests for current source adapters; source-specific discovery windows, progress, partial successes, cancel/resume; include archive existing receipts | `Runner`, `CollectRequest`, `RunSummary`, commands/guided, month copies; small annual controller and ledger/tests | LOCAL GATE C1 + discovery policy P16; simulated sources READY; not dependent on live Drive or bank | Repeated/resumed synthetic year idempotent; elapsed windows and source semantics explicit; late-forward test; missing source says unavailable, never “complete” |
| **D2 / P2** Actual bank importer | Inspect actual overview and row semantics first; preserve original/hash/locator and repeated import identity; implement observed format only | Existing validators/import conventions; `models/bank` importer/types + actual-format tests only when justified | BLOCKED by representative overview, coverage/account interpretation and P05 field choice | Owner-reviewed row counts/sign/date/currency/reference semantics, exact repeat import, per-row failures; no assumed CSV/XLSX/PDF/API |
| **B4 / P2** Drive ingestion | Implement approved independently callable read-only interface; stage originals, stable source/revision, per-item failures, idempotent paginated rescan/cursor only if real API exists | Existing candidates/store/index; bounded Drive adapter and tests, selected after B3 | LOCAL GATE B3 contract + existing scoped identity/dedup safety (A2); A4 gates only optional cross-account relations, not conservative ingestion; mocked tests possible once contract known | Identical email/Drive bytes in same confirmed scope reuse UUID; uncertain identity stays separate/reviewable; changed revision preserved; permissions/errors/shortcuts explicit; no remote mutation |
| **B5 / P2** Real repeat-sync coverage | Authorized folder with existing/new/duplicate/revised/denied cases, second scan and interruption | B4 adapter, original hashes, existing review/run mechanisms | BLOCKED by Drive folder/access; B4 synthetic implementation can be reviewed earlier | Read-only all-page scan, exact bytes, second-run counts, no global ownership guesses; independent-of-Codex startup confirmed |
| **D3 / P2** Evidence-based financial matching | Apply real merchant aliases, verified fields and approved date/currency/amount/reference rules; preserve payment/invoice-year independence | D1 domain model + D2 rows + A3/A4 facts, reporting/diagnostics; no AI matcher | LOCAL GATE D1/D2/A3 and owner rules; real acceptance BLOCKED by bank/receipt evidence only | Matched/missing/extra/ambiguous/discrepant all explained; cross-year candidate lookup, payment allocation and review history reproducible |
| **E1 / P2** Offline workflow integration | Add German year/export and staged reconciliation actions without breaking months or main-menu return; synthetic end-to-end profile/update/resume | Existing CLI/guided/diagnostics and lifecycle patterns | LOCAL GATE relevant A/C/D slices; not dependent on external credentials | Network calls fail test if attempted; progress/errors/source-unavailable states honest; no overwrite/mutation regressions; full suite green |
| **C3 / P3** Integrate verified live sources | Attach each accepted source to annual coordinator one at a time; don't defer Gmail/local annual value until Drive finished | C2 plus existing collectors and B acceptance evidence | Per-source gate B2 or B5; unavailable source explicit; bank independent | Known year sample and late-forward policy checked; existing archived receipts remain exportable if source unavailable |
| **E2 / P3** Real end-to-end Windows | Validate agreed supported scope with real approved sources/bank sample, Codex closed, isolated profile/output | Existing native launcher/profile/credentials and all slice tests | BLOCKED only for incomplete live-source/sample gates; does not block offline slices | Expected unique originals and financial outcomes, original hash equality, source immutability, repeat/resume, no unrelated double assignment |
| **E3 / P3** Reviewed release | Use existing reproducible release process; only approved dependency/runtime changes refresh locks; target-native test | `packaging/build_release.py`, pinned runtime bundles, manifests/provenance, Windows launcher | E0 reproducible source snapshot + declared scope acceptance E1/E2 + release approval | Hash/manifest/repeatability verified; release input state captured; no credentials included; prior archives/profile preserved; no macOS-native claim from ZIP integrity |

## Tasks not blocked by external access

A1 is accepted and closed. A2-D01–D06 and bounded A2 implementation are now explicitly authorized; no later workstream is authorized by that decision. A3's representation/manual-review contract and local retained-example investigation, B1 coverage evidence discipline, D1 synthetic matching invariants and B3's runtime requirement comparison also need no Gmail/Drive/bank access. These are separate small tasks; do not combine them into one broad foundation rewrite.

C1 needs only confirmed reporting/export policies plus A1, not credentials. C2 can coordinate simulated existing adapters once its discovery contract is approved; a missing live provider is an explicit status. E1 offline regression/integration is similarly independent. No requirement to obtain a bank file or install a connector precedes A1.

## External blockers and their exact reach

| Missing input | Blocked tasks / acceptance | Explicitly not blocked |
|---|---|---|
| Usable Gmail authorization | B2 fresh Gmail transfer/hash verification; that source's C3/E2 live acceptance | A work, local C1 exports, mocked C2, B1, D1, E0/E1 |
| Real forwarded/link/portal examples for a provider | Only that provider/mechanism's B2 acceptance or future adapter requirements | Generic already-tested Gmail support, other providers, local annual features |
| Selected Drive folders + read-only access + verified independent callable runtime | B3 live probe, B4 real contract choice, B5 and Drive portion of C3/E2 | All A, C1, simulated C2, D-domain work, current Gmail collection |
| Actual bank overview and field semantics | D2 actual parser, data-grounded D3 rules, bank portion of E2 | A1/A2, B, C, D1 synthetic invariants, E0/E1 |
| Confirmed canonical billing-account equivalences | A4 actual cross-account relation approval; cross-source unification claiming equivalence | Existing exact scoped dedup and conservative separate records; report selection/export |
| Field-verified receipt financial facts | Automatic D3 real matches and final accounting completeness claims | Reporting uncertainty, byte-preserving export, retaining originals, D1 tests |

Access restoration may update credentials only in a separately authorized implementation/pilot task. This documentation revision does not open OAuth, modify vaults or connect services.

## A1 — Implemented bounded reporting correction

Owner authorization: A1 only, with an explicit compatibility investigation and no automatic schema-version change. The earlier proposed schema-2 contract in this section is superseded by the additive schema-1 contract below. No A2/B/C/D/E production functionality was added.

### Defect, implementation surface and architectural boundary

`controller/commands.py::_report` already evaluates service-period obligations against all stored documents and serializes the full archive. `docs/operations.md` explicitly documented that full-inventory JSON contract. The defect was presenting that inventory as a monthly document list without a separate accounting-date membership view.

Production changes are limited to `src/goco/models/reporting/reports.py` and `src/goco/view/cli.py`. `select_month_documents` is a pure model/reporting helper: it partitions loaded records without I/O or mutation. `build_report` adds the selected-month and review projections. The existing CLI renders those results; it contains no date-selection business rules. **Controller/evaluator code is unchanged**, so service obligations still use the full archive. No collection, integration, extraction, storage/index/config/credential change or dependency was needed.

### Actual date contract and supported subset

A conflict is reviewable regardless of its date. A missing issue date is `missing_issue_date`; a malformed or ambiguous model-representable date is `invalid_issue_date`; a valid but unverified date is `unverified_issue_date`. A document of type unknown stays `unknown_document_type`. Otherwise a present valid ISO `issue_date`, existing `verified is True` flag and no conflict allow issue-month presentation using inclusive first day / exclusive next month bounds.

The metadata contract has a generic per-document `issue_date`: invoices use their invoice issue date; receipts, credit notes and statements retain their own explicitly recorded issue dates and original types. There is no separate bank payment-date field, so A1 does not infer a payment date or payment-period membership. Receipt/invoice pairs and separate account records remain distinct.

The legacy flag is document-level, not a field-level attestation; a service-period-only verification may have no issue date. The new report explicitly labels `legacy_document_flag_with_issue_date`. A1 does not invent a verified date, extract missing fields, rewrite old metadata or claim to resolve field-level verification (A3). Received/discovery/retrieval/import dates, filenames, service periods and monthly output folders are never fallback issue dates.

Review is archive-wide with unknown period relevance, not confirmed membership in the selected month. Unverified dates in another year remain reviewable. Persisted corrupt dates still fail the existing archive integrity validation before selection; that safe error behavior is preserved rather than bypassed to display partial data.

### Compatibility decision: additive report schema 1

Repository consumer inspection found `build_report` consumed by `_report`, `Status`, `ExportReport`, JSON/text rendering and associated tests. No strict external report validator/importer was found in the repository. Operations documentation established full-archive inventory semantics, so changing `documents` to a month list would break an existing documented contract unnecessarily.

Retained unchanged: `schema_version: 1`, `month`, `obligations`, obligation `counts`, `documents` and its entry projection, `document_counts` archive-level meanings, `accounts`, `runs`, and the export command's acknowledgement. Historical report/sidecar/run/config files need no migration or rewriting.

Added:

| Field | Explicit contract |
|---|---|
| `period_documents` | Selected issue-month documents only, sorted by issue date then UUID |
| `review_documents` | Archive-wide unresolved queue, sorted by UUID, with original projection plus `review_reason` |
| `document_selection.date_basis` | `issue_date` |
| `document_selection.verification_basis` | `legacy_document_flag_with_issue_date`; limitation exposed rather than field-level verification claimed |
| `document_selection.start_date`, `end_date_exclusive` | Calendar-date report bounds, no timezone shifting of issue dates |
| `document_selection.documents_scope` | `archive_inventory` for legacy `documents` |
| `document_selection.period_documents_scope` | `selected_issue_month` |
| `document_selection.review_documents_scope` | `archive_unknown_period_relevance` |
| `document_selection.run_scope` | `archive_history` |
| `document_selection.counts` | `in_period`, `review_required`, `out_of_period`, `archive_total`; first three sum to archive total |

Text displays selected-month records and the clearly scoped review queue, not the legacy full inventory as month members. Older schema-1 reports without the additive fields render as an explicitly labelled archive inventory without month assignment. JSON old fields retain their content and types; consumers of monthly membership should use `period_documents`. Compatibility is demonstrated for repository consumers and old JSON shapes; any independently maintained consumer rejecting additional keys needs its own review. No unavoidable breaking change was found, so no schema-2 escalation was necessary.

### Acceptance and regression coverage

| ID | Accepted requirement / regression |
|---|---|
| A1-AC01 | Current-month invoice included; previous/following-month and other-year invoices absent from selected-month output |
| A1-AC02 | Inclusive first/last dates, December–January transition and leap/non-leap February verified |
| A1-AC03 | Missing/unverified/model-invalid dates remain explicitly reviewable without becoming confirmed membership |
| A1-AC04 | Existing verification workflow with service period but no issue date leaves document in review; no date fabricated |
| A1-AC05 | Late-forward provenance/current collection-folder month does not move an earlier issue-month document |
| A1-AC06 | Full-archive service-period evaluation preserved: November invoice satisfies October obligation; unresolved archive evidence still prevents false missing |
| A1-AC07 | Status JSON, text and exported report agree on scoped membership, uncertainty and counts; old schema-1 inventory/entry semantics preserved |
| A1-AC08 | Receipt/credit/statement types, separate accounts and conflicts are retained, with no payment inference or merging |
| A1-AC09 | Status creates no state or network/credential access; repeated reports deterministic; export writes only a new target file |
| A1-AC10 | Existing invalid-month, corrupt-sidecar and protected/existing-output errors remain safe errors without source mutation |

Focused tests are in the justified new `tests/test_reports.py`; existing tests were not weakened or edited. They cover the real CLI/controller/export route, pure selector invalid-date cases, actual verification-without-issue-date workflow, full-archive obligation effects, legacy JSON rendering and original/state/config/run byte preservation on disposable archives. No real bank/Drive/Gmail access was needed.

The focused red test `test_status_text_does_not_present_other_year_invoice` failed against the pre-change production code: a January 2025 UUID appeared in December 2026 text output. The same test passed after correction. The existing immutable-original/storage validation was not altered to make fixtures pass.

```powershell
.venv\Scripts\python.exe -m pytest tests/test_reports.py::test_status_text_does_not_present_other_year_invoice -q --basetemp=tmp/a1-implementation/red-tests
.venv\Scripts\python.exe -m pytest tests/test_reports.py::test_status_text_does_not_present_other_year_invoice -q --basetemp=tmp/a1-implementation/green-tests
.venv\Scripts\python.exe -X utf8 -m pytest tests/test_reports.py tests/test_cli.py tests/test_end_to_end.py tests/test_expectations.py tests/test_review_regressions.py -q --basetemp=tmp/a1-implementation/focused
.venv\Scripts\python.exe -X utf8 -m pytest -q --basetemp=tmp/a1-implementation/full
```

Observed red: 1 failed; green: 1 passed; focused: 44 passed in 12.11 seconds. Full suite: **551 passed, 1 skipped, 0 failed in 180.17 seconds**, preserving the original POSIX-only Windows skip. Final hashes confirm all 52 protected files unchanged and 115 of 121 existing project files unchanged; only the six scoped source/document files differ, with one new report-test file. Detailed evidence is recorded in `docs/implementation-progress.md`. These commands use separate basetemps; none points at production archives. Manual synthetic CLI/export checks are included in regression execution. Production release packaging is expressly out of scope.

### Baseline preservation, limits and stop condition

Before editing, A1 captured branch/commit/dirty status, 121 existing project files and 52 protected profile/archive/current-release files. An allowlisted source baseline ZIP (121 files including untracked public source/tests/docs), per-file hashes, dependency versions, runtime bundle hashes and existing tracked diff are retained under ignored `tmp/a1-implementation/`; private configuration and receipt bytes are excluded from the source ZIP. ZIP entry hashes were verified. No commit, reset, stash or cleanup was performed.

Known limits: no field-level verification migration; malformed persisted metadata still aborts the report; legacy `documents` remains archive-wide by design; independently maintained strict JSON consumers are not globally discoverable. These are documented boundaries, not reasons to extend A1 into extraction, financial matching or a storage rewrite.

A1 completion means AC01–AC10, focused/full regressions and preservation checks pass. No automatic A2 or other workstream starts after this task. Review the bounded implementation before authorizing any next task.

## A1 closure — accepted, 14 December 2026

The independent engineering review is accepted: no confirmed Critical, High or Medium defect; the remaining Low characterization gap is now closed. `test_period_only_verification_preserves_existing_date_and_discloses_legacy_proxy` imports an unverified December issue date, verifies only an October service period, and confirms the date and original bytes remain unchanged. December membership then follows the existing document-level proxy; October remains excluded. JSON status, JSON export and German text disclose the legacy limitation. This is characterization, not independent verification of the date. No production code was changed.

Closure verification: **45 focused tests passed in 6.69 seconds; 552 passed, 1 unchanged POSIX-only skip in 117.19 seconds** for the complete suite. Commands use `.venv/Scripts/python.exe -X utf8 -m pytest`, the same five focused modules listed above, and isolated `--basetemp=tmp/a1-closure-a2-design/focused` / `full-suite`. The earlier 551/1 and 31 added cases remain historical A1 implementation results; this closure adds one case. A1 is **accepted and closed**. A2 below is design only and requires explicit implementation approval.

## A2 — Bounded structural PDF validation (approved design and implementation)

### Scope, dependencies and independent layers

A2-D01–D06 were approved by the subsequent A2 implementation authorization. The specification below records the accepted design; implementation evidence and actual limits are recorded in the A2 completion section and ledger.

The earlier A2 backlog item combined validation and deduplication invariants. This authorized design narrows its production scope to **Layer 2 structural PDF inspection at new ingestion**. Deduplication tests protect existing behavior; they do not authorize a new identity or merging algorithm. A1 is closed. No Gmail credential, Drive access, bank sample or real receipt is needed for A2's synthetic implementation and acceptance. A2-D01–D06 are approved; the Windows resource guard is verified in the development runtime. Packaged-runtime acceptance remains deferred, without rebuilding a release in A2.

| Layer | Responsibility | A2 boundary |
|---|---|---|
| 1 — Original-byte integrity | Immutable originals, size/header guards, SHA-256, path/storage consistency and legacy readability | Preserve existing checks and original-plus-sidecar/SQLite contract; never equate a matching hash with structural validity |
| 2 — Structure | Parser and page-tree accessibility, encryption, recoveries/warnings, bounded work and controlled failures | New ingestion gate; machine-readable assessment independent of text extraction |
| 3 — Receipt evidence | Vendor/type/account identity, authenticity, financial fields, field verification and accounting suitability | Existing classification may consume text; no new extraction, OCR, financial verification or verification-flag changes |

A structurally accessible PDF can be an unrelated document. An inaccessible or timed-out PDF is not thereby proved corrupt. A scan can be structurally accessible without text. Assessment is bounded parser accessibility, not PDF/A conformance, rendering fidelity, absence of malicious content or receipt authenticity.

### Confirmed implementation and call paths

Inspection used the accepted dirty baseline, not HEAD alone. Installed parser: **pypdf 6.21.4**. Existing `documents/validation.py::validate_content` checks supported type, nonempty size (25 MiB maximum) and `%PDF-` for PDFs, not a page tree. It is also called on archive reads and verification: strengthening this shared primitive would break compatibility.

| Entry/read path | Actual route and present parsing |
|---|---|
| Manual import | Controller import command / writer lock → `importer.import_file` capped read and metadata checks → candidate → `DocumentStore.ingest`; **zero PDF parses** |
| Gmail named/discovered attachment | Runner `collect_named` → `pdf_decisions` / attachment download → `resolve_pdf` → isolated text worker → candidate → store; **one parse per inspected candidate**, including candidates eventually found duplicate. Attachment bytes are cached, assessments are not |
| Direct PDF link | Runner `collect_links` → `document_for_source` existing-source shortcut → fetcher HTTPS/size/header checks → `classify_candidate` / `resolve_pdf` worker → store. Existing source can skip download/parse; a new downloaded/classified PDF normally parses once |
| Configured-rule attachment path | Rules → extractor / attachment bytes → candidate → store; **no structural parser**. Preserve this callable path even where current catalog rules use link notices |
| Vendor collectors | AWS/Azure/Google Ads download/header checks → candidate → runner API loop → store; **no structural parser** |
| Store ingestion | Type/size/header and metadata → SHA → archive read → same-account/type/hash duplicate branch → conflict handling → staged original/sidecar publication → index; **no structural parser** |
| Existing archive | `read_documents` verifies confined paths, bytes/hash, metadata and primitive content validation. Status, A1 reports, `verify`, index rebuild, duplicate lookup and monthly export depend on it; **no PDF parser** |

Current `pdf_text.py` invokes `pdf_worker.py` in an isolated `-I` subprocess, hides its Windows window, uses a 10-second communicate timeout and kills/reaps on timeout. Worker output is a JSON **string**, not an assessment. `PdfReader(strict=False)` is forgiving; encrypted documents return empty text, as do several caught parse errors. Empty text therefore conflates scans, blank pages, encryption and malformed bytes. Classifier fallbacks can retain filename-derived decisions. This is not a structural admission check.

The existing 30-page / 200,000-character extraction limits do not bound all parser work: `reader.pages[:30]` invokes page count and may flatten the entire tree. The 2,000,000-byte content limit is checked after stream decompression. `CREATE_NO_WINDOW` is not a memory guard or security sandbox; current subprocess isolation has no hard memory limit. Current logging suppression loses warnings. Parent output validation occurs after `communicate`, not during bounded reading.

Synthetic probes under ignored `tmp/a1-closure-a2-design/` confirm: text/blank/image-only PDFs parse; zero-page PDFs pass existing import checks; header-only, half-truncated and missing-EOF PDFs pass those checks but fail actual parsing. A broken xref pointer is recovered with warnings and text; another offset-damaged example is recovered without a warning. Password-protected and empty-user-password encrypted PDFs both yield empty text in the current worker. A header-only legacy original survives current ingest/read/index rebuild/monthly export. Results: `pdf-probe-results.json`. These are disposable diagnostics, not A2 acceptance tests or real-provider coverage evidence.

### Proposed assessment and admission contract

Introduce one internal typed assessment bound to input SHA-256, byte length, parser name/version and policy ID. IPC version is independent of persisted schema versions. Include structural status/reason, accessible page count and traversal completion, encryption detection, bounded diagnostic codes/count/truncation, separate text status and bounded text, limits applied and elapsed processing outcome. Do not include inferred financial facts. Suggested structural states: `accessible`, `accessible_with_warnings`, `empty`, `invalid`, `not_assessed`, `inconclusive`. Text states: `present`, `none`, `limited`, `failed`, `not_attempted`.

Use the existing forgiving parser to inspect root/page-tree accessibility once and optionally extract bounded text from that same reader. A known format exception supports `invalid` under this policy; unexpected exceptions, resource failures and protocol errors support only `inconclusive`. A malformed but recoverable page tree is accessible with diagnostics; **do not repair or rewrite bytes**. Absence of warnings is not conformance proof. Capture Python warnings and pypdf logging separately, normalize into safe codes, and bound both count and payload. See [pypdf warning/strictness guidance](https://github.com/py-pdf/pypdf/blob/main/docs/user/suppress-warnings.md); installed-version behavior is established by local probes, not assumed from latest documentation.

Matrix notation: **Admit** means structurally eligible, subject to unchanged identity/type/metadata checks. **A** preserves identical admitted bytes in the existing store; **R** leaves the manual input / remote source unchanged, retains only bounded diagnostic/source metadata, and discards transient downloaded bytes. **L** means no new parser on existing archive reads: all currently readable records remain readable under Layer 1. **Complete** refers only to successful source acquisition, never financial completeness; **Incomplete** prevents claiming successful acquisition for the affected scan/account. All rows retain L; previously corrupt hashes/metadata still fail existing integrity checks.

| Incoming case | Structural result | Text | New import | Bytes | Review / safe diagnostic | Acquisition | Archive |
|---|---|---|---|---|---|---|---|
| Valid text PDF | accessible | present/limited | Admit | A | Existing Layer 3 review only; `pdf_accessible` | Complete if source scan succeeds | L |
| Valid image-only PDF | accessible | none | Admit if existing classification evidence suffices | A, otherwise R | No OCR; missing identity/type stays reviewable; `pdf_no_text` is not corruption | Complete only if admitted/resolved | L |
| Valid blank/no-extractable-text PDF | accessible | none | Same as image-only | A or R | Never invent receipt evidence | Same as image-only | L |
| Zero-page PDF | empty, parseable but unusable for this receipt policy | none | Block | R | `pdf_no_pages`, manual review | Incomplete | L |
| Truncated PDF | invalid if parser confirms unreadable structure; otherwise recovered outcome | none/partial not classification evidence on failure | Block unless recovered accessible | R or A for recovered case | `pdf_invalid_structure` or recovery diagnostic | Incomplete unless admitted recovery | L |
| Header-only PDF | invalid | not attempted/none | Block | R | `pdf_invalid_structure` | Incomplete | L |
| Invalid xref, recoverable | accessible_with_warnings when detected | present/none | Admit with review | A | `pdf_recovered_structure`; warning capture | Complete acquisition, review visible | L |
| Invalid xref, unrecoverable | invalid | not usable | Block | R | `pdf_invalid_structure` | Incomplete | L |
| Other recoverable malformed PDF | accessible_with_warnings if recovery signalled; otherwise accessible under bounded parser policy | present/none | Admit, review detected problems | A | Cannot promise detection of all malformation | Complete acquisition | L |
| Unrecoverable malformed PDF | invalid on known format failure | not usable | Block | R | `pdf_invalid_structure` | Incomplete | L |
| Encrypted, even empty user password | not_assessed under proposed no-decryption policy | not attempted | Block | R | `pdf_encrypted_unsupported`, not corrupt | Incomplete | L |
| Password-protected PDF | not_assessed | not attempted | Block | R | Same; no password collection/brute force | Incomplete | L |
| HTML disguised as PDF | invalid content/header | not attempted | Block at Layer 1 | R | Existing safe header error | Incomplete | L |
| Empty file | Layer 1 size failure; structure not assessed | not attempted | Block | R | Existing size reason | Incomplete | L |
| Oversized file | Layer 1 limit; structure not assessed | not attempted | Block before worker | R | Existing size reason | Incomplete | L |
| Known parser format exception | invalid under policy | not usable | Block | R | Stable format reason, no raw document text | Incomplete | L |
| Unexpected parser exception | inconclusive | not usable | Block, retry/review | R | `pdf_validation_error`, operational failure | Incomplete | L |
| Parser timeout | inconclusive | not usable | Block, retry | R | `pdf_validation_timeout`, kill/reap | Incomplete | L |
| Worker crash, bad/oversized IPC or guard failure | inconclusive | not usable | Block, retry | R | `pdf_worker_failed` / protocol/resource reason | Incomplete | L |
| Page/resource budget exceeded | inconclusive, not invalid | limited/not usable for blocked admission | Block | R | `pdf_validation_limit`; report applied limit | Incomplete | L |
| Accessible structure, text extraction fails | accessible or accessible_with_warnings; preserve structural outcome | failed | Admit only with independent existing classification evidence | A or R | Explicit text failure; no receipt/financial inference | Complete only if admitted/resolved | L |
| Legacy archived PDF fails new policy | not_assessed during normal reads; optional assessment may report failure | no new extraction | Existing record retained; not a new import | Original unchanged | Optional advisory assessment only | No retrospective alteration of run history | L |

The R retention policy is approved for this bounded implementation: expired links may prevent later recovery. Do not create a quarantine or second authoritative binary store. If rejected-byte retention is required, approve a separate bounded quota/expiry/access policy before implementation. Existing source/review records must not leak passwords, raw extracted text or unrestricted parser log messages.

### Placement, reuse and persistence

Keep `validate_content` as the existing Layer 1 primitive. Add the separate structural inspector in the existing PDF worker boundary, invoked centrally by `DocumentStore.ingest` **before publishing new bytes**. Check Layer 1 and existing archive integrity before the managed duplicate shortcut. An exact same-account/type/hash stored duplicate can reuse the existing record without parsing; this makes no new structural claim about that legacy record. Cross-account/type scope, conflict handling and provenance semantics remain unchanged.

Gmail/link classification should receive an optional inspection callback and consume its text, rather than launching a separate parse. The store supplies a small operation-scoped assessment cache keyed by SHA/length/policy/parser version. The admission gate checks that binding; arbitrary candidates cannot bypass it. Proposed maximum: 16 bounded results, no cached PDF bytes, no disk/global cache, clear after the operation. Do not permanently cache transient worker failures. A new unique PDF normally has **one parse**, manual/vendor new documents rise from zero to one, and known managed duplicates require zero new parses when no classification parse was needed. Same-byte candidates in an operation can reuse assessment without merging identities. Hash/read costs already incurred by archive lookup remain; A2 does not rewrite archive indexing for performance.

Extend the worker to return a versioned bounded JSON object. Preserve the existing `extract_pdf_text() -> str` interface through a compatibility wrapper while migrating ingestion/classification consumers to typed outcomes. Alternative 1, adding a second parser call at storage, is smaller wiring but duplicates CPU/subprocess overhead and can disagree with classification. Alternative 2, in-process validation, loses the existing timeout/crash boundary. A new library or external service has no demonstrated necessity and is rejected for A2.

No persisted document assessment is necessary for the gate. Keep sidecar/document/index schemas unchanged; old documents derive **not assessed**, never verified/invalid by default. Put bounded structural diagnostics in existing run `CollectionOutcome.details` and private review JSON, whose details already support mappings. Do not persist text, add validity to financial metadata, migrate/backfill old records, or automatically change `verified`. Optional retrospective assessment is a distinct, explicitly invoked read-only operation and is **not part of this bounded implementation**.

### Failure, review and completeness behavior

Reuse existing outcomes: invalid/empty/unsupported new candidates → `review_required` without a stored document ID; unexpected exception/timeout/worker failure → `failed` with safe diagnostic/source reference and continued processing of other candidates. Proposed timeout mapping is an intentional change from text-classifier review behavior and needs owner confirmation. An admitted recoverable PDF can have `review_required` with a document ID and a structural reason; do not call it financially verified or label all stored review items “metadata review”.

Runner review records already retain source metadata without PDF bytes. Extend their existing safe details, not a parallel error system. `RunSummary.account_results` currently counts stored review items as metadata review, while unstored reviews count separately; adjust only the relevant reason-sensitive aggregation/rendering so structural warnings are not presented as financial verification failures. Saved/duplicate counts must represent stored/reused originals, blocked items must not increment saved counts, and totals must be internally consistent.

For Gmail scans, blocked/inconclusive candidates make affected account coverage incomplete, with reasons and review references. Current `resolve_pdf` failures can yield no account targets and be silently skipped: retain a source-level failure even without a guessed vendor, and conservatively mark the selected scan's candidate accounts incomplete when attribution cannot be established. Do not invent account identity. Successful admission with warnings may count as acquired while review remains visible. Existing obligation evaluation can satisfy an obligation from an existing verified record before considering scan coverage; do not alter that A1/full-archive semantic or claim that all obligations become unknown. API outcomes must accurately fail/review but must not fabricate Gmail-style coverage, which is not currently recorded for APIs. Manual import reports a safe failure/review without creating a collection run solely for symmetry.

### Resources and Windows process contract

Retain the 25 MiB input cap and 10-second outer deadline; apply it to the whole inspection/IPC lifecycle. Separate text limits (30 pages / 200,000 characters) from structural traversal. Proposed structural budget is 1,000 pages; exceeding it is inconclusive, not corrupt. Bound parser recovery/xref work using the installed constructor's supported limits, with explicit policy values verified in tests. Merely checking page count after flattening is not a resource guard.

Capture at most 16 distinct safe diagnostic codes plus total/truncated flags. Proposed wire cap: 2 MiB, accounting for JSON escaped text; enforce while reading, not only after unbounded `communicate`. Kill/reap on deadline, oversized/bad output, cancellation and parent failure; never expose raw stdout/stderr. Test exactly one result, protocol version, hash binding and no orphan processes.

Recommended Windows memory protection is a Job Object using standard-library `ctypes`, with process-memory and kill-on-close limits, assigned **before parsing**. Candidate cap: 512 MiB, subject to owner approval and representative synthetic checks. [Microsoft documents process-memory limits](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_limit_information) and [Job Object nesting constraints](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects). This is a proposed design, not an implemented/tested guarantee. Prove assignment/lifecycle under the actual standalone Windows runtime and nested host jobs. Failure to establish the required guard returns inconclusive; do not silently claim bounded memory. Non-Windows behavior must be explicit and preserve supported tests; no new platform-release claim. The proof may establish a smaller viable bound or require returning to the owner, not silently dropping the constraint. A hard memory cap matters because decompression/page-tree allocations can occur before Python-level limits.

### Expected files and compatibility

| Expected surface | Bounded purpose |
|---|---|
| `models/documents/pdf_text.py`, `pdf_worker.py` | Typed one-reader inspection, warning/text separation, bounded protocol/process/resource handling, compatible text wrapper |
| `models/documents/storage.py`; validation helper only if needed | New-ingestion gate and bounded operation cache; preserve shared legacy validator and existing writes/dedup |
| `models/integrations/mail/pdf_classification.py`, `controller/runner.py` | Reuse assessment, source failures/reviews, conservative coverage across supported entry paths |
| `models/collection.py`, existing CLI/interactive diagnostics | Narrow outcome aggregation and safe structural reason rendering; no new date-selection logic |
| `models/documents/importer.py` if needed | Surface typed manual admission failure safely; no import metadata policy change |
| Existing PDF/storage/recovery/mail/vendor/report tests; justified structural fixture/test module | Actual parser/worker/source parity and preservation regressions |

No dependency, database/schema/config/credential changes, API SDK replacement, source security relaxation, PDF repair/normalization, OCR, financial extraction, field-level verification, cross-account merge, Drive, annual collection, bank matching or packaging. Keep MVC: inspection/storage/classification rules in models, source orchestration in controller, safe German descriptions in views. No structural policy in the view. Old JSON report shapes and A1 membership/date claims stay unchanged. Old archive reads/export/index rebuild must never require this new parser.

### Test plan and red evidence requirements

Use real synthetic PDFs built with the installed pypdf writer and explicit content/image streams; mutations produce xref/truncation cases. Test the actual worker for text, image-only, blank, zero pages, recovery, encryption and malformed examples. Pin expected outcomes to the installed parser/policy rather than exact upstream warning prose. Use fault injection only for controlled timeout, memory/guard, process crash and protocol corruption, not to mock away structural validation.

| Test group | Required assertions / baseline expectation |
|---|---|
| Admission matrix | All rows above, structural/text separation, safe reason, admission/no publication, exact bytes and no verification upgrade. **Red now:** header-only/zero-page/encrypted new imports are currently accepted |
| Resource/worker | Outer timeout, killed/reaped child, crash, malformed/oversized response, cancellation, hash mismatch, page budget and memory guard failure; Windows hidden process and nested-job behavior. **Red now:** no typed results/hard memory guard/bounded output protocol |
| Source parity | Same fixtures through manual, Gmail filename/content and configured-rule paths, direct link, and mocked vendor download into real storage; actual parser, no live credentials. Blocked candidates never silently disappear. **Red now:** manual/vendor structural failures bypass parsing; no-target source failures can disappear |
| Parsing count/reuse | Instrument worker launches around real parsing: one new byte sequence per operation, zero for known managed duplicate when classification does not require it; invalid cache cannot bypass gate; transient failures retry. **Red now:** Gmail duplicate classification can reparse |
| Bytes/dedup/identity | Exact original SHA before/after, no repaired output, stable UUID same scope/hash, normal provenance append only, cross-account/type records separate, conflicts unchanged |
| Run/CLI diagnostics | Saved/review/failed/duplicate counts and IDs correct; structural vs metadata review distinct; blocked/unknown-target Gmail coverage incomplete; API does not claim unsupported coverage; no raw document/log leakage. **Red now:** no structural outcomes to support these assertions |
| Legacy compatibility | Seed historical original/sidecar fixtures independently of the new admission gate, including readable header-only legacy records. Status/A1 JSON/text, verification, export and rebuild stay readable and byte-identical where appropriate; no backfill or new parser calls. These cases should already pass and remain green |
| A1/full regressions | Existing calendar boundaries, late forwards, legacy verification proxy disclosure, obligations/full-archive semantics, JSON compatibility, counts and no mutation; entire suite plus protected-hash/set comparison |

Many existing positive ingestion tests use header-only placeholder bytes. During a separately approved A2 implementation, replace only their positive-input fixtures with structurally real PDFs while preserving behavioral assertions; keep deliberately malformed and historical-archive fixtures. Do not weaken tests to exempt sources or bypass the gate. No such fixture migration is performed in this design task.

Before implementation, demonstrate at least header-only manual admission and source-parity failing acceptance tests against the captured current baseline; also demonstrate typed outcome/resource/count gaps with appropriate tests. Preserve red/green evidence in ignored task diagnostics. Existing probe results illustrate defects but do not substitute for those acceptance tests.

### Acceptance, sequence and owner decision register

A2 acceptance requires: (1) every supported new-ingestion route uses the same structural gate; (2) matrix and source parity pass using actual parser examples; (3) bounded typed IPC, deadlines and approved Windows resource behavior are demonstrated; (4) known duplicate shortcuts cannot bypass Layer 1 or imply legacy certification; (5) blocked candidates cannot count as saved/complete; (6) structural success cannot upgrade financial verification; (7) original bytes and legacy archive/read/export/rebuild remain unchanged; (8) A1 and full regressions pass with preservation evidence; (9) no excluded production work/dependency/release change.

Recommended implementation sequence after approval: capture exact dirty baseline → red admission/compatibility tests → worker assessment/resource proof → central gate/cache → source reuse/outcome integration → matrix/Windows/full regressions → preservation report and stop. If Windows guard feasibility contradicts the contract, stop at that finding before widening scope. No external service access blocks this sequence. Approval is not inferred from A1 acceptance.

| Decision | Recommendation | Status / evidence needed |
|---|---|---|
| A2-D01 Recovery and no-text admission | Admit accessible recoverable PDFs with visible structural review; allow no-text PDFs with existing independent classification evidence | APPROVED; synthetic behavior is known, accounting suitability is separate |
| A2-D02 Encryption | Block new encrypted PDFs as unsupported/not assessed, even if an empty password might work | APPROVED; password/decryption workflow excluded |
| A2-D03 Rejected/uncertain bytes | No binary quarantine; retain bounded diagnostic/source reference only, leave original input/remote untouched | APPROVED, especially for expiring direct links; retention requirement would require a separately bounded design |
| A2-D04 Resource policy | 10 seconds, 25 MiB, 30 text pages/200k characters; proposed 1,000 structural pages, 512 MiB Windows Job Object, 2 MiB wire cap | APPROVED initial limits; development Windows guard verified; packaged-runtime acceptance deferred |
| A2-D05 Operational outcome | Timeout/crash/unexpected worker errors are failed/incomplete, invalid/unsupported are review/incomplete; admitted recovery remains acquired with review | APPROVED failed/incomplete mapping; existing collection exit contract preserved (failed=1, review-only=0) |
| A2-D06 Legacy compatibility/persistence | No backfill/schema migration or automatic assessment; derive not-assessed for old records, preserve existing report semantics | APPROVED compatibility boundary; no financial owner fact invented |

A2-D01–D06 are **approved**. Resource feasibility was tested first; current implementation evidence is below. No bank samples, Drive access or Gmail login should delay independent structural work. The next production task is this A2 gate, not financial verification or another workstream. **Stop after A2; A3 and later tasks require explicit owner approval.**

## A2 implementation acceptance evidence — 14 December 2026

A2-D01–D06 are approved and the bounded implementation is complete. A1 is unchanged. The central new-PDF storage gate, typed worker, operation cache, structural review/failure integration and Windows resource lifecycle are implemented; legacy archive integrity/read/export/rebuild remain parser-free. New `pdf_guard.py` and `pdf_process.py` are private standard-library helpers, not new dependencies. The virtual-environment launcher is created suspended so job assignment precedes both execution and child creation; only then is it resumed and given input. Guard failure is inconclusive/failed, not an exemption.

Red acceptance: **6 failed** against the unchanged admission baseline, covering manual header-only/zero-page/encryption, a vendor candidate, missing typed outcomes and unattributed failure visibility. Initial green: **6 passed**. Suspended-launch structural/source/resource focused checkpoint: **68 passed**; final counts/CLI compatibility: **4 passed**; explicit memory-error classification: **2 passed**. Final full suite: **617 passed, 1 unchanged Windows-inapplicable POSIX skip in 375.46 seconds**, versus re-established **552/1 in 153.24 seconds**. All 65 added cases pass. New-ingestion parsing adds subprocess cost; one ordinary Gmail classification/admission shares one parse, direct managed duplicate reuse avoids parsing, and the cache stays bounded to 16 results without promising unlimited reuse after eviction.

Actual matrix results, source-parity scope, exact commands, resource probes, changed-file inventory and every existing test-fixture adjustment are recorded in [the A2 ledger](../implementation-progress.md). Evidence is retained under ignored `tmp/a2-implementation/`; no redundant audit set was created. Ten existing positive-fixture files now use real synthetic PDFs without changing their behavioral assertions. Two other test files adapt timeout/process/parser-call instrumentation; no existing test is removed or weakened. Historic malformed/archive fixtures remain explicit.

Preservation: all **52 captured protected hashes** match, no protected captured file was deleted, and the public change set is 26 modified/five created/no deleted files. Reporting-model/primitive validation, stored schemas, configurations, credentials, dependency definitions and current releases are unchanged. Two ignored dist files omitted from the inherited manifest predate the task by filesystem timestamps; no pre-task hashes exist for those two, and this evidence limitation is recorded without deleting or altering them.

Development Windows verification includes nested jobs, 512 MiB memory enforcement, kill-on-close, guarded-parent death, timeout/cancellation/reaping, hidden/suspended launch, oversized/invalid IPC, page limits and hash/policy mismatch. **Standalone packaged-runtime acceptance is deferred**: no release was rebuilt or modified. Accessibility is not authenticity/conformance; rejected bytes are not retained, so expired links may prevent recovery; limits are initial engineering choices. Existing collection exit codes remain failed=1/review-only=0; manual validation and text-wrapper contracts remain compatible. No real-source coverage or financial verification claim follows from synthetic tests.

Recommended next action: independent A2 review against the captured dirty-source baseline, especially Windows guard/transport, typed contract/binding/cache, source failure/count/coverage integration and legacy compatibility. Stop after A2; A3 and release work require separate explicit authorization.

## Development baseline and reproducibility

The accepted baseline is branch `release/0.2.0`, HEAD `150b741f75e805d950be134d2da26a386a007ecc`, plus pre-existing tracked and untracked changes. A worktree created from HEAD alone would omit accepted functionality and tests. Do not use reset/stash/clean/commit as an implicit preparation step, and do not overwrite existing uncommitted changes with a clean checkout.

For approved development, E0 records the exact allowlisted source/test/template/doc bytes and hashes, tracked diff plus necessary untracked files, Python/dependency versions and pinned runtime hashes. Exclude credentials, private settings and financial documents. Verify a separate sanitized snapshot against those hashes before using it as a development baseline. If using a Git worktree, explicitly transfer the approved dirty-source snapshot; creating one from HEAD is not enough. Any commit needs a deliberate owner workflow; a reproducible snapshot does not require cleaning the original tree.

Keep **development-baseline reproducibility** separate from **release reproducibility**: `packaging/release_common.py` hashes selected production/packaging inputs and builder Python/zlib versions, not every test or audit document. `provenance.json` records dirty input differences but does not contain all original source bytes. Its presence does not make the baseline reconstructible from HEAD alone. Existing runtime bundles are external/ignored build inputs whose hashes/backups must also be retained. Preserve published build IDs; never replace a versioned release with different bytes under the same ID.

For this documentation revision, 173 existing project/profile/archive/current-release files were hashed before editing. The only permitted changes are this roadmap and `06-audit-summary.md`; receipts, configurations, releases and source/tests remain outside scope. A before/after check will verify that constraint. The previous audit's 520/1 result is retained; docs-only checks do not establish new runtime behavior.

## Incremental and final validation

Every approved slice must preserve monthly collection, invoice/receipt types, original hashes/history, same-account dedup, coverage/expectation conservatism, safe output paths and German main-menu return. Use mocked failures and isolated original-byte fixtures before any live access. A source outage must not remove already archived receipts from local annual export or block unrelated sources. Unsupported portals and unknown facts remain explicit outcomes.

Final E2 acceptance: select invoice year once; inspect configured sources and discovery windows; collect all currently supported authorized sources, including recognizable forwards; read Drive without modifications through the independently callable runtime; detect existing/renamed/same-byte receipts while retaining unconfirmed cross-account/variant cases; report failures and resume; export unique originals to folder and ZIP with matching manifests and unresolved evidence; import the actual bank overview by approved payment dates; search receipt evidence across issue years; present matched/missing/extra/ambiguous/discrepant outcomes and allocation reasons; repeat without new duplicates or unrelated double assignments; rebuild cache and compare hashes/history; run the Windows app with Codex closed. Full real acceptance requires the specific outstanding external evidence; it does not retroactively block completed independent slices.

Stop after the authorized A2 implementation and verification. The implemented compatibility decision is additive schema 1, not the earlier proposed schema 2. Further workstream tasks, field-level metadata migration and release packaging need separate authorization.


## Independent A2 review and bounded A3 specification — 15 December 2026

A2 independent recommendation: **NO-GO**. Verification reproduced **617 passed / 1 unchanged skip** in 259.23 seconds, but found one High and three Medium defects: ambiguous structural failures can certify another candidate account's Gmail coverage; early lifecycle failures leak suspended processes/job handles; malformed typed IPC can escape as TypeError; parser warnings emitted during text extraction can miss structural review. No production code or existing test was changed by the review. Exact lines, controlled reproductions, resource/test/performance/preservation evidence and corrections are in `tmp/a2-independent-review/review-report.md` and the audit summary. A2 correction/acceptance is the production prerequisite; independent A3 design need not wait for external access.

### A3 scope and current architecture

The existing A3 backlog is field evidence/review plus sample-supported extraction, not a financial classifier rewrite. Split it into independently approved slices. Recommended first production slice, **A3.1: explicit issue-date evidence and manual review**, follows corrected/accepted A2. It requires synthetic fixtures, no provider credentials, bank sample or private receipt. It must not be bundled with automatic extraction or all financial fields.

Current `InvoiceMetadata` has optional issue_date, paired period_start/end, invoice_id, paired amount/currency, one provenance string and document-level verified boolean. `StoredDocument.metadata` is a dictionary in schema-1 sidecars; originals, history and account/type/hash identity remain authoritative. `metadata_valid` checks ISO dates, period ordering, Decimal syntax/finite value, uppercase three-letter currency and nonempty invoice ID, but does not establish financial truth or per-field provenance; verification/provenance types are not exhaustively validated. Strict new evidence validation must not silently turn this pre-existing limitation into an archive migration.

Manual import declares metadata; service-period verification can set document.verified=True while retaining an earlier issue date. `DocumentStore.verify` copies metadata, records before/after history, atomically writes the sidecar and updates the rebuildable SQLite cache. A1 intentionally uses an explicitly disclosed document flag plus present date; it is not field verification. Obligation evaluation uses verified document/type/service-period and the full archive. AWS/Azure adapters can set the coarse flag from known document type; Google Ads uses a presence-based fact bundle. Neither these adapter flags nor the PDF classifier independently prove each field. Invoice IDs are exact same-account/type business conflict keys; account/type/hash dedup is separate.

Reuse ISO/Decimal validators, immutable original hashes, sidecar/history/atomic persistence, WriterLock, rebuildable index, German CLI/controller patterns, A1 partitioning and bounded pypdf text. Structural accessibility is Layer 2 only; no A2 assessment becomes financial evidence.

### Field priorities and domain boundaries

| Priority | Field | Existing representation / proposed treatment |
|---|---|---|
| First slice | Invoice issue date | Existing issue_date; explicit per-field evidence for annual membership, independent of discovery/service/payment dates |
| Next | Invoice number | Preserve invoice_id storage/conflict key; retain exact string/leading zeros; extracted candidates do not silently set conflict keys |
| Next | Total amount and currency | Preserve exact Decimal string plus explicit currency; distinguish invoice total/gross from amount paid/balance due. No float, symbol-only currency guessing or assumed two-decimal scale |
| Next | Service-period start/end | Existing paired values; future group evidence must verify both endpoints and ordering; do not infer from issue date |
| Next | Provider/service/billing account | Existing vendor_id/account_id/product/external_account_label and adapter references are identity context. Evidence must not merge accounts or treat an issuer/customer name as confirmed billing ownership |
| Later | Payment date | Separate explicit payment-evidence fact, never issue_date. Bank reconciliation uses the separately approved bank payment-date semantics in D; no date inferred from forwarding or paid status |
| Only with samples | Net/tax/gross breakdown | Optional individually evidenced components; distinguish credits/refunds/discounts and rounding; no compulsory arithmetic reconstruction or tax-policy inference |

Unknown stays unknown. Invoice and payment receipt remain distinct documents; same names/amounts do not establish financial equivalence. Prioritize issue_date now; gross/currency/reference and payment facts are future bank prerequisites, not reasons to widen A3.1.

### Proposed field-evidence contract (owner approval required)

Use an **optional additive namespace** under metadata, tentatively `field_evidence = {schema_version: 1, fields: {...}}`. It is independent of StoredDocument.schema_version=1. Existing sidecars lacking it remain readable byte-for-byte, with no backfill and no invented assertions. Do not emit empty new keys on every legacy/new record merely by adding dataclass defaults; use explicit serialization for authored evidence. Confirm repository and any known external metadata/report consumers before finalizing the wire shape.

Each supported field assertion binds field name, canonical value, original SHA-256, source kind, evidence locator, state, and—only for explicit human verification—reviewer and timestamp. Bounded locators can identify a PDF page/label or provider response field; do not persist unrestricted PDF text or credentials. Original hash binding identifies the source document, not proof that the value is correct. Keep the existing scalar metadata value as the selected projection; do not create two competing authoritative values. A verified assertion whose value/hash no longer matches is stale and cannot confer verified membership.

| State / origin | Meaning and permitted use |
|---|---|
| unknown | No value/evidence; no membership inference |
| extracted candidate | Deterministic parser hypothesis with rule/version/locator; never auto-verified |
| declared | Explicitly supplied value without field attestation; reviewable, not verified by import alone |
| manually verified | Explicit review of this exact field/value/document hash by named reviewer; independent of service-period verification |
| conflicting | Multiple incompatible candidates/declarations; retain alternatives or history and require explicit choice, never last-value-wins |
| legacy document flag | Separate interpretation of old records, not a per-field verified state. A legacy manual/provider provenance string cannot prove which field was reviewed |

Candidates and provenance need to be represented per field once extraction is introduced. A3.1 implements only the issue-date lifecycle required for explicit review/revocation, with typed state validation; it does not build an unrestricted candidate database. Confirm candidate cardinality/retention limits before A3.2. Explicit selection/replacement/revocation records before/after evidence and values in existing history. Changes to a value invalidate only its previous field assertion; verifying another field cannot upgrade it.

### Deferred historical proposal: A3.1 issue-date review and consistent reporting

Propose one explicit German CLI review action, tentatively `document verify-issue-date --id ... --value YYYY-MM-DD --reviewed-by ...`, plus an explicit revoke/clear action with a reason. These are proposed interfaces, not commands currently available. Reuse controller validation, writer lock, source integrity, atomic sidecar write, history and index update. Leave document-level verified and service-period fields unchanged. No PDF text extraction is needed for this slice: the user explicitly reviews the value against the preserved source.

Evidence and its consumer must ship coherently: do not persist revocation while leaving reporting to ignore it. Proposed mixed-archive contract:

- No issue-date evidence namespace: preserve A1's current legacy proxy and its limitation exactly; do not label it field verified.
- Authored issue-date evidence: confirmed issue-month membership requires exact matching, manually verified issue-date evidence, a known document type and no document conflict. It does **not** require unrelated service-period/document-level verification.
- Revoked, declared, conflicting or stale issue-date evidence remains in review even if the old document flag is true. Clearing a value does not fabricate a replacement date.
- Service-period-only legacy verification preserves a matching issue-date assertion unchanged; changing issue_date through any existing command must invalidate/redeclare that field assertion, never keep stale verification.
- Preserve legacy documents/document_counts inventory, full-archive service obligations, sidecar schema 1 and existing source/date distinctions. Expose field-versus-legacy basis per selected/review record and an honest mixed-report basis; do not claim every member is field verified. Old-only report shapes/basis remain compatible where possible. Any unavoidable strict-consumer break requires explicit contract approval before implementation.

The legacy-grandfathering choice is an owner decision, not an accepted accounting policy. A stricter alternative moves all legacy dates to review; that changes historical membership and must not happen silently. Final annual financial completeness may require field verification even while monthly legacy presentation remains available; C's policy is separate. A3.1 does not implement annual export.

### Deterministic extraction in later slices

A3.2 can propose invoice-number/issue-date candidates from the existing bounded text interface. Recognized labels and provider-specific rules produce candidates with rule/version/page/label locators; structural warning, missing text or partial 30-page extraction stays explicit. A3.1 does not need to change the worker protocol. Before page-aware extraction, evaluate an additive bounded page/offset locator interface rather than pretending the present joined string identifies a page reliably. No second unbounded parsing path, OCR, LLM or network document processing.

Generic rules must retain ambiguity: `03/04/2026` without verified locale, two invoice/date labels, multiple totals, `1.234` versus `1,234`, dollar symbols, refunds and invoice-versus-payment dates cannot be resolved by convenience defaults. Normalize only under an evidenced locale/label rule; validate with ISO dates/Decimal, preserve original currency identity and candidate provenance, and require review for disagreement. Date/amount presence is not verification. Provider-specific extraction needs approved examples and negative/counterexamples; metadata supplied by an API is a declaration with field provenance unless an explicit trust policy is approved.

### Compatibility, surfaces and alternatives

Expected A3.1 surfaces: `documents/types.py` only for justified evidence value types; a small focused evidence helper if needed; optional evidence validation in `documents/validation.py`; issue-date review and changed-value invalidation in `persistence/storage.py`; command/controller/CLI review wiring; `reporting/reports.py` and view basis/review rendering; existing operations/ledger and focused synthetic tests. SQLite schema/index/rebuild format, originals, source adapters, authentication, A2 process/cache and other fields remain unchanged. No migration or historical rewrite is part of this proposal.

Alternatives: a separate evidence database creates synchronization/authority problems; reject for the first slice. Reinterpreting document.verified is smaller but cannot solve the known service-period-only date problem; reject. Adding every field/extractor at once prevents bounded review; defer. An optional namespace with selected scalar projection/history reuses the architecture, at the cost of explicit binding/invalidation and mixed-report semantics. Unknown legacy fields must remain readable; reject malformed newly authored evidence without repairing old documents.

### Tests and acceptance for A3.1

Use synthetic independently seeded schema-1 archives; no private documents or credentials. Demonstrate red behavior first: service-period-only verification must not become field verification; explicit field review must work without service-period verification; replacing/revoking a date must remove its field-verified status; a stale value/hash binding cannot confirm a month.

Acceptance requires: typed states and strict validation for the new namespace; unchanged old-sidecar readability/rebuild/export; exact-original preservation; explicit reviewer/time/value/hash and history; no document flag or unrelated-field upgrade; same-date service-only updates preserve field evidence; different-date updates invalidate it; December/January/leap bounds and late forwards remain correct; unknown/conflicting/revoked dates stay visible; JSON/CLI/mixed basis/counts agree; full-archive obligations and dedup/conflicts remain unchanged; read-only status does not mutate sidecars; atomic publication/index-failure behavior remains honest; A1/A2 and the full suite pass; all protected hashes/sets and pre-existing changes are preserved. No new dependencies or release packaging.

Generic extraction tests can prove only the implemented synthetic formats. The audit's six unique Claude PDFs establish neither universal provider coverage nor independent field verification. No private sample was opened for extraction in this review; sample inspection requires separate authorization. Claude-specific claims need approved Claude samples and verified expected facts; other providers need their own representative invoice/receipt/credit variants. Lack of those samples blocks only corresponding extraction acceptance, not A3.1 manual evidence.

### Owner decisions, dependencies and implementation sequence

| Decision | Required before dependent implementation |
|---|---|
| A3-O1 Scope | Approve A3.1 issue-date-only manual evidence plus its reporting consumer; no automatic extraction |
| A3-O2 Representation | Confirm additive namespace/selected projection, value/hash binding, reviewer/locator/privacy/retention rules and revocation semantics |
| A3-O3 Legacy reporting | Confirm mixed legacy proxy versus strict all-legacy-review policy, per-record basis and strict JSON consumer compatibility; do not silently change financial claims |
| A3-O4 Verification authority | Decide who may attest fields and whether future API facts are declarations or trusted field assertions; no implicit upgrade from provider flags |
| A3-O5 Future extraction | Authorize specific private samples/expected facts and candidate bounds per provider/field; no universal coverage inference |

Sequence: authorize and correct A2 findings → independently accept A2 → approve A3-O1–O4 → capture expanded baseline → red A3.1 contract tests → optional evidence model/validation → explicit manual action/invalidation → coherent mixed reporting → focused/full regression and preservation → independent review and stop. A3-O5 gates only later extraction slices. A3.2 candidates, A3.3 monetary/service/billing-reference evidence and A3.4 sample-backed provider rules are separate proposals. Payment/bank/annual implementations remain in their workstreams. **No A3 code, migration or private-sample extraction is authorized by this specification.**


## A2-R corrective delivery — 15 December 2026



| Finding | Root cause and correction | Regression evidence |
|---|---|---|
| R1 | Structural failure retained ambiguous account candidates but selected the first. `controller/runner.py:206` now records one unowned source outcome with candidate references, preserves the actual failure reason, and invalidates every affected selected scope. Unrelated accounts remain independent; the obligation evaluator is unchanged | Invalid/timeout/worker-failed cases, selected subsets, reversed ordering, unrelated accounts, zero/single/multiple candidates, exact source counts and negative missing assertions; existing verified archive evidence still satisfies obligations |
| R2 | Process bookkeeping and native handles lacked ownership across early initialization and create-then-assign parent death. `documents/pdf_guard.py` now owns a configured job before native creation and uses STARTUPINFOEX/JOB_LIST to attach membership atomically inside CreateProcessW. HANDLE_LIST restricts inherited handles to stdin/stdout/devnull; the job is non-inheritable. Suspended/hidden creation retains the initial thread handle directly and resumes only after protected creation. `pdf_process.py` allocates queue bookkeeping before creation and owns the adapter before start | Allocation/native false returns/cancellation during setup, native-return interrupt, resume/thread startup failure, no execution before protection, parent death at native return/before resume/after descendant execution, memory denial, explicit nested jobs, bounded IPC/stderr, repeated handle stability, timeout/reaping |
| R3 | Enum/set operations ran before type checks. `documents/pdf_text.py::_valid_result` now validates every field and nested limit type before use, exact binding, enum/status/diagnostic invariants, root/envelope/encoding/size, and rejects malformed responses as controlled inconclusive/worker_failed. Resource initialization MemoryError becomes inconclusive/validation_limit; interrupts propagate | Real-response mutation: list/object/null reasons; wrong enum/numeric/bool/nested types; missing fields; inconsistent statuses/diagnostics; encoding/root/oversize; hash/length/parser/policy mismatches; interrupt propagation |
| R4 | Warning classification finalized before extraction. `pdf_text.py` now finalizes warning-sensitive structural status after relevant parser work, retaining independent text outcomes. Existing storage/count/view consumers receive accessible_with_warnings/recovered reason | Actual unsupported-font synthetic PDF produces successful text plus late warning; verified metadata stays verified, unverified stays unverified, exact bytes retained, structural/metadata counts and CLI/German diagnostic assertions; existing initial-warning/no-warning/text-failure tests pass |

### Windows design and runtime limits

The candidate atomic design was proved first using standard-library ctypes. Python 3.12's subprocess startup attribute support exposes HANDLE_LIST but not JOB_LIST; a narrow native adapter avoids process-global monkeypatches and new dependencies. [Microsoft documents JOB_LIST at creation](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute). The old separate assignment cannot close abrupt-parent-death gaps; a finally block cannot run after parent termination. An unguarded resume, timeout-only replacement, worker pool and persistent cache were rejected as outside policy/scope.

Verified development host: Windows version 10.0 build 26200, Python 3.12.10 x64. QueryInformationJobObject confirms 536870912-byte process-memory limit and flags 8448 (memory plus kill-on-close). Atomic job membership is present before execution; explicit outer-job compatibility passes. The real guarded worker reports MemoryError for a 600 MiB allocation. Parent-death regressions confirm launcher/descendant termination, including the former pre-assignment boundary. All approved input/deadline/page/text/IPC/diagnostic/cache budgets are retained. Unsupported JOB_LIST/native initialization fails closed; no fallback to unsafe assignment. Packaged-runtime acceptance remains deferred, with releases unchanged; Job Objects are not a complete security sandbox.

Fault testing exposed an asynchronous job-termination race: closing the job then immediately calling TerminateProcess could return ACCESS_DENIED while termination was already pending. Cleanup now waits for job termination rather than issuing a competing kill. Retained BufferedReader/Writer objects also retained Python locks even after fd closure; cleanup releases those references. Tests observe actual native owners and unchanged handle counts rather than assuming Popen remains the Windows transport. Native job return values have owning wrappers; compatibility guard assignment also closes on cancellation. All thread/pipe/native owners are released after failure; cancellation remains visible to the caller.

### Red/green and full regressions

Current dirty baseline: 127 public files, **3,264 recursively inventoried protected files**, no resolved symlink/junction entries. Public source ZIP entries all match before.json hashes. Private bytes are hashed in place and excluded from the public source snapshot. Evidence: ignored `tmp/a2-corrective-implementation/` including before.json, source-baseline.zip, tracked.diff, atomic-feasibility.json, runtime-verification.json and logs.

Before production changes, `tests/test_pdf_corrective.py` produced **16 failed, 1 passed in 21.11 seconds** against the captured baseline, reproducing all four findings. Initial corrected green: **17 passed in 3.97 seconds**. Expanded fault suite checkpoint: **96 passed in 21.61 seconds**. Final focused corrective/resource/timeout/validation group: **179 passed in 95.97 seconds**. Final complete suite: **724 passed, 1 unchanged POSIX-only skip, 0 failures in 386.23 seconds**. This adds 107 cases over 617/1; no existing test is removed or policy assertion weakened. Interim transport-instrumentation/fault failures are retained in diagnostics; earlier incomplete full runs are not acceptance evidence.

```powershell
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_pdf_corrective.py -q --basetemp=tmp/a2-corrective-implementation/red
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_pdf_corrective.py -q --basetemp=tmp/a2-corrective-implementation/green-initial
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_pdf_corrective.py tests/test_pdf_resources.py tests/test_pdf_timeout.py tests/test_pdf_validation.py -q --basetemp=tmp/a2-corrective-implementation/focused-complete
.venv/Scripts/python.exe -X utf8 -m pytest -q --basetemp=tmp/a2-corrective-implementation/full-complete
```

Existing test adaptations are confined to `tests/test_pdf_resources.py` and `tests/test_pdf_timeout.py`: observe actual guarded process owners/native flags instead of the replaced Popen transport, retain kill/reap/cancellation/memory/hidden-launch assertions, and check job membership before resume. New tests are `tests/test_pdf_corrective.py` and private observer `tests/pdf_process_spy.py`. Actual parser/source/legacy/A1/cache regressions remain active. No test-only production exemption is added.

Bounded processing check: classification plus admission one worker / 0.723 seconds; five managed duplicates zero workers / 0.078 seconds; same bytes in five distinct account records within one operation one worker / 0.768 seconds. Cache clears on operation exit and originals remain exact. These synthetic host-load measurements confirm no duplicate parsing; they do not establish production throughput or packaged-runtime performance.

### Preservation, compatibility and stop

Final comparison confirms **all 3,264 protected hashes and path sets unchanged**, no protected additions/deletions and unchanged resolved-link inventory. The public change set is **10 modified files, two new test files, no deletions**; all 127 baseline ZIP entries match their hashes. Both adapted existing test modules retain all seven tests each. Final hashes/path sets and the exact inventory are in `preservation-check.json` under the task diagnostics. Production changes are restricted to runner.py, pdf_guard.py, pdf_process.py and pdf_text.py. Store/original schemas, cache identity/dedup, A1 reporting and obligation evaluator remain unchanged. Review-only collection exits remain 0 and operational failures 1; text wrapper compatibility remains. Exact original bytes and financial flags are unaffected by warning classification. No protected files, release artifacts or unrelated dirty-source changes were intentionally modified.

Independent re-review should concentrate on atomic native creation/handle inheritance and all cancellation/parent-death boundaries, total IPC validation invariants, source attribution/coverage/obligations, and late-warning counts/presentation. The native adapter is deliberately small but requires target packaged-runtime verification in a separately authorized release task. **Stop after A2-R. Wait for independent re-review and explicit owner acceptance; do not begin A3.**


## Sender-independent product delivery — 15 December 2026

The four corrections are implemented in the existing Runner, PDF classifier and German diagnostics. See [the implementation ledger](../implementation-progress.md) for exact practical examples, saved folders, red/green/full tests and preservation. Attachment service identity is independent of sender rules; email-only names cannot save unrelated bytes; period-bounded broad PDF discovery is always available; unrecognized receipt identities are reviewable. Storage/dedup/A2 validation are unchanged. A2 is accepted and closed by the owner; A3 remains deferred. **Next milestone is actual receipt coverage testing, not further metadata architecture work.**

Product validation result: **740 passed / 1 unchanged skip in 248.88 seconds**; focused product group **67 passed**. All 3,264 protected hashes/path sets are unchanged. Exact synthetic destinations/duplicate evidence and preservation inventory are under `tmp/sender-independent-implementation/`. Actual receipt samples/live retrieval remain the next acceptance milestone.

## Gmail and Google Drive collection — closed 15 December 2026

Accepted by the owner: live 2026 Gmail collection (27 originals, zero download failures, zero new originals on repeat), review categories, Miro, Google Drive folder source (678 new originals from 960 PDFs, repeat run downloads only non-final files) and duplicate detection. Evidence and limits are in [the implementation ledger](../implementation-progress.md). Final suite: 777 passed / 1 unchanged skip. **Next milestone: one-click annual receipt collection.** A3, OCR and bank reconciliation remain deferred.

## One-click month or year collection — implemented 15 December 2026

`goco collect-period JJJJ-MM|JJJJ` and the interactive "Ganzes Jahr" entries run Gmail and every configured Google Drive folder concurrently through the existing Runner, DriveCollector and DocumentStore (serialized duplicate check). Source times select the period and never become invoice dates; Drive files without a time are checked and reported. Suite: 790 passed / 1 unchanged skip. Live acceptance: see [the implementation ledger](../implementation-progress.md). ZIP export and bank reconciliation remain deferred.

## Collection summary corrections and period ZIP export — closed 15 December 2026

Outcome counting normalized (one failure per mailbox and month with affected services, Gmail non-receipts listed, unchanged Drive files counted by their earlier result, failure diagnostics without exception text) and `export-period` / `collect-period --zip` added on top of the existing month folders. Final suite 799 passed / 1 unchanged skip; live November ZIP with 35 originals and no downloads. Next: bank reconciliation (done below).

## Card statement check (BW-Bank/LBBW CorporateWorld Mastercard) — closed 15 December 2026

`goco bank-check <JJJJ-MM|JJJJ> <PDF>…` parses the inspected Mastercard layout locally, validates balances exactly and compares provider-level payments (booking date) with receipts of the collection period (month folders). Counts are review hints, never invoice matches. 806 passed / 1 unchanged skip. Not supported: Girokonto statements (no sample), OCR, amount matching.

## Automatic card statement discovery and comparison in collect-period — closed 15 December 2026

`collect-period` finds `Kreditkartenabrechnung*` PDFs in the Drive folder, validates them with the statement parser, keeps them apart from receipts and compares provider-level payments after both sources; incomplete coverage is marked as such. Open acceptance step: October 2026 statement of the second card is missing in Drive (closed below).

## Missing card statement recovery — closed 16 December 2026

Per-card coverage with an explicit request for missing statements (Drive, local PDF via `reconcile-period --statement`, or skip); receipts are never called unpaid while coverage is missing. The 184-day active-card window is an assumption, not proof of card status. **Next: Windows standalone packaging.**

## Personal monthly collection and reconciliation — closed 16 December 2026

Collection, matching, receipt listing and ZIP export follow one person (VA, VL, or the person Admin chooses in Einstellungen; Admin's Gmail stays the connection). Drive receipts belong to a person through their top-level folder, which is the person's card folder (`Kreditkarte LBBW VA/JJJJ/MM_JJ`, `Kreditkarte LBBW VL -5384/JJJJ_MM`); the Drive scan records every listed file's folder and downloads only the person's folder. Gmail receipts of the profile's mailbox, manual imports and provider APIs serve any person; Drive files outside every person's folder and Gmail receipts of mailboxes no longer in the profile have no owner, are never matched and are listed for Admin only (Prüffälle, „Person unklar“). The payment view shows a per-payment receipt source column (Gmail, Drive, Import; „–“ searched without match; „Abruf offen“ when a source was not completely searched), a compact statement status and, for a missing statement, „Kreditkartenabrechnung für … fehlt“ with „Abrechnung importieren“ (existing recovery, reconciliation without new collection). Search coverage is kept per person and per source.

Acceptance on an isolated copy of the profile and archive with a real October 2026 collection (read-only Gmail and Drive, writes to the copy only; VA/VL sign-in injected): VA 12 payments on …8292 (5 found via Drive), VL 33 on …5384 (7 found), Admin's VA/VL views identical to VA/VL, unknown address 0 payments, repeat collection identical with no new originals, no invoice assigned in both views, separate ZIPs (VA 32, VL 13, no overlap), missing statement shown and restored by import with an identical result, assignments and originals unchanged. Full suite 937 passed, 1 skipped.

Limitations: Admin's Gmail held no receipts for September–November 2026, so Gmail-only and Gmail-plus-Drive evidence are covered by tests only. The 27 Gmail receipts of the earlier mailbox and 4 Drive PDFs outside the card folders stay without a person. Existing Drive receipts are attributed after the person's next collection, which records the folder of every Drive file.

## Monthly service-level receipt availability — closed 17 December 2026

Reconciliation, the receipt list, collection and the ZIP export use only the selected month; neighbouring-month candidates are gone. A receipt's month is its Drive month folder (`…/2026/10_26`, `…/2026_10`), else one explicit month in its file name (`Okt_2026`, `2026-10-11`), else the month of the e-mail or import; the Drive upload time never counts. Drive folder paths come from the last Drive scan (now kept in full) and, for older states, from the latest collection run that listed the file. A payment of a recognized service is „Gefunden“ when at least one eligible receipt of that service, person and month exists, however many and whatever the amounts; „Fehlt“ only after a complete search, „Abruf offen“ otherwise, „Zu prüfen“ only for an unclear service, month or person or a receipt claimed by the other card. Exact amount matches and manual assignments stay as optional details; a manual assignment to a receipt of another month is kept but is no evidence for the month and does not enter its ZIP.

Acceptance on an isolated copy of the profile and archive with a real October 2026 collection run twice (identical results, no new originals, 707 originals with unchanged hashes, assignments unchanged): VA 12 payments — 11 Gefunden, 1 Nicht zugeordnet (car park, no configured service), 0 Fehlt, 0 Zu prüfen (before: 5 found, 6 to review); VL 33 payments — 19 Gefunden, 14 Nicht zugeordnet, 0 Fehlt, 0 Zu prüfen (before: 7 found, 12 to review). Receipts per service: VA Adobe 1, AWS 1, Atlassian 4, Figma 1, GitHub 1, Google 2, Microsoft 2, Webflow 1; VL Anthropic 6, ElevenLabs 6, Google 1, LinkedIn 7, Meta 2, Microsoft 1, PRM 1. Reported cases: Adobe 5 candidates (June–October) → 1 (October); GitHub September/October/November → October only; Atlassian 16 candidates (July–November) → 4 October receipts, all 3 payments found; Microsoft VA 5 → 2. Personal ZIPs hold exactly the listed receipts (VA 13, VL 24, no overlap). Full suite 943 passed, 1 skipped.

Limitations: before the first collection with this version, folder paths come from earlier runs and files moved since are counted after the next „Belege abrufen“ (VL LinkedIn showed 4 instead of 7 before it). Gmail-only and Gmail-plus-Drive evidence are covered by tests only (no Gmail receipts in October). The owner's manual Google assignment points to a receipt of another month; it is kept and shown but not counted.

## Statement workflow and settings lifecycle — closed 17 December 2026

Missing card statements are reported only after „Belege abrufen“ searched them for the period: the collection records per month whether the Drive statement search ran (`searched`), failed (Drive scan or a statement download failed) or had no Drive folder; start and month selection stay neutral („Abrechnung wird beim Abruf gesucht“). After a search without result the notice and „Abrechnung importieren“ appear, also when the person has no statement for the period at all; a failed Drive search is named as such. An import confirms the card ending and period, reconciles without collecting, and ⓘ Details names the kept statement file. Changing the profile (e.g. the Drive link) invalidates the recorded search like the other coverage claims.

Root cause of „Vorgang fehlgeschlagen (DuplicateIds)“: the settings view was rebuilt after each action with `remove_children()` followed by `mount()`; the removal is asynchronous, so the new widgets met the old IDs and the rebuild stopped half way (empty view). Settings are now composed once and only refilled. The normal view holds Hell/Dunkel, the Gmail account, the Drive link (save, Drive sign-in) and, for Admin only, the person; access check, connection check, extra mailboxes and storage choice left the normal view (storage stays in first-time setup). The header shows only the authenticated Gmail address and the period; Admin sees „Person VA/VL“ above the payment table.

Acceptance on an isolated profile copy with real collections: local statement reused (0 downloads), statement only in Drive downloaded once, November searched without statement (notice), broken Drive link reported as failed search, import of the October statement restored 12 payments / 11 found, VA only …8292, VL only …5384, unknown address without person choice and payments, repeated settings navigation and actions without DuplicateIds; 707 originals and assignments unchanged. Full suite 954 passed, 1 skipped.

## Receipt interaction and annual inventory — 17 December 2026

Accepted by the owner on 17 December 2026.

- A single click on a receipt row only selects it; a double-click (or Enter) opens the original PDF in the default viewer. This applies to Rechnungen, the receipt list in payment details, review cases with a receipt and the whole-year list. A double-click in the payment table opens the payment details. A double-click never assigns, changes or deletes.
- Startup and switching month, year, person or view only read stored results. Only „Belege abrufen“ collects and reconciles; a manual statement import refreshes the reconciliation. The existing code already behaved this way; it is now covered by a test.
- „Ganzes Jahr“ collects Gmail and personal Drive receipts only. Credit card statements are neither read nor downloaded, the monthly statement-search state stays untouched, and the payment view lists receipts by service and month with counts and sources. No card reconciliation, statement warnings, import prompts or missing marks.
- The year inventory reads no PDF amounts, which reduced its load time in the package from about 2 minutes to a few seconds.

Verification: full suite 964 passed, 1 skipped. Packaged test build on an isolated profile copy: startup and navigation left all profile and archive files unchanged; October collection 0 downloads with the statement found; year collection 0 statements and no reconciliation; personal year ZIPs VA 161, VL 48, 0 failures; real Windows Terminal rendering at 120×40 and 80×24.

Open: real Windows mouse interaction (single click, double-click) was not verified because the desktop was locked; the double-click was only exercised with simulated Textual events. At 80×24 the payment table shows four rows and the settings need scrolling.

## Month switch and existing receipts — 17 December 2026

Accepted by the owner on 17 December 2026.

- LinkedIn VA August 2026 (−82.64 €, card …8292) showed „Abruf offen“ because its Drive file (VA/2026/08_26, uploaded 16 December) had never been collected for VA; after one August collection on a profile copy it was „Gefunden“. The status precedence (stored eligible receipt → Gefunden, before Abruf offen and Fehlt) was already correct; a regression test now covers it, including a failed later collection.
- Month switch: the first load of a month takes several seconds; during that time the table still showed the previous month's rows under the new month's header. The previous rows, counts and notices are now cleared immediately and a loading line names the new period. Stored results were identical on every visit and after a restart (profile copy, network blocked).

## Archive-based receipt availability — 17 December 2026

Accepted by the owner on 17 December 2026.

- Root cause 1: reconciliation and personal ZIPs only saw receipts with a copy in a monthly collection folder; receipts stored by other runs (for example the early full Drive scan) were archived with correct person and month but invisible, and later runs skipped them as unchanged. Both now read the complete archive inventory (`DocumentStore.inventory()`); the month still comes from the Drive month folder, else the file name, else the e-mail month.
- Root cause 2: a settled review classification blocked coverage of the whole period on the first run but not on repeat runs. Settled classifications no longer block; open cases block only their own month.
- Offline audit of all 27 statement months for VA and VL on a copy of the production profile: 278 payments with an eligible archived receipt moved from „Abruf offen“ to „Gefunden“, no status got worse; 53 remain open (17 Drive files not yet collected, 33 without any file in the Drive month folder, 3 processed but no usable receipt).
- Gmail: no e-mail date is stored; every Gmail receipt has exactly one month folder copy (filed under the e-mail month at collection). A Gmail receipt without copy and without a month in its name stays „Monat unklar“; no dates are invented.
