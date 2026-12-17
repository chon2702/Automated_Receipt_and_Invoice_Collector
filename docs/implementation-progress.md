# Implementation ledger â€” plan: docs/superpowers/plans/2026-11-05-goco-mvp.md

## Functional Textual implementation — 16 December 2026, owner acceptance pending

Owner-approved continuation of the uncommitted prototype; no PySide6. The inherited branch/HEAD and two untracked prototype files were inspected and preserved in ignored `tmp/textual-implementation/`. Baseline independently reproduced: **824 passed, 1 unchanged skip**. The accepted CLI/backend and production archives remain intact.

The Textual adapter uses the existing concurrent period collector, validated local import, statement recovery, authentication/settings commands and ZIP export. Added conservative labelled-total/currency matching and small atomic local JSON manual-assignment persistence, stable distinct transaction identities, correction/removal, reference/conflict checks and conservative complete-window collection proof. The main table, explicit period/actions, readable merchants, actual file selector and scrollable dialogs were refined and tested at 120×40 and 80×24. FACEBK/PRM aliases do not enable services.

Actual-data acceptance and screenshots remain private under ignored `tmp/textual-implementation/`. The owner accepted the functional implementation. All 8,522 protected production/profile/archive/release files had identical before/after hashes and file sets.

Expanded full suite: **861 passed, 1 unchanged skip in 291.06 seconds**. Final focused/packaging selection after the last refinements: **168 passed in 20.08 seconds**, including 37 new cases; all pre-existing tests retained. Compile checks and `git diff --check` pass. Textual 8.2.8/Rich 15.0.0 and dependencies are pinned and licenses retained. Existing embedded Windows CPython 3.12.16 passed import, headless navigation/file selection and release-builder dependency validation with the new wheels. Network download succeeded; no compilation needed for UI wheels. Zig is absent, and no launcher compilation or pinned-runtime refresh was attempted. Existing runtime bundles must be refreshed before a future package build. No live OAuth/collection UI acceptance or clean-machine Windows acceptance is claimed.

Full findings, operation instructions, private screenshot/evidence locations and limitations: [Textual acceptance](textual-acceptance.md). Stop for owner acceptance; no commit, push, tag, distribution replacement or release publication performed.


## Windows standalone release candidate 0.2.0 — 16 December 2026

- Packaging approach unchanged: portable ZIP from `packaging/build_release.py` with the pinned CPython 3.12 runtime and the existing launcher (no refresh needed; dependencies, runtime lock and `launcher.c` unchanged). No installer framework added.
- Added `goco.cmd` to the Windows ZIP so the CLI commands (Drive folder, reconcile-period, bank-check, export-period, collect-period) run with the bundled Python on the user's profile; before the first start it prints a German hint instead of an English config error. `ANLEITUNG.txt` rewritten in German (installation, Google setup, Drive, month/year, card comparison, missing statements, ZIP, data locations, update/uninstall, limits). No production code changed.
- Verified with the packaged executable in a clean environment (no PATH Python, synthetic profile and documents in paths with spaces and umlauts): version, first start, menu, Drive link and persistence; all application tests run by the packaged interpreter against the packaged code (only the catalog-generator test, which needs the repo's build script, does not apply); CLI scenario for card comparison, missing statement, duplicate and invalid statements, offline ZIP export; upgrade from release 0.2.0+a65ded542971 keeps profile, OAuth file, archive and kept statements (config only gains the Miro service); deleting the program folders leaves all user data in place.
- Not verified: a different, clean Windows machine; SmartScreen behaviour of the unsigned launcher; a live Google sign-in from the packaged build.

## October 2026 end-to-end acceptance — 16 December 2026, passed

- `reconcile-period 2026-10 --statement <local PDF>`: the second card's October statement validated (balances checked) and kept locally; no Gmail or receipt collection (runs and archive unchanged, 705 documents); a repeated import reported "bereits vorhanden" and kept no second copy.
- `collect-period 2026-10 --zip` (33 s, exit 0): Gmail completed (no October receipts); Drive completed with 0 downloads (46 archived, 5 review, 22 statements unchanged); no new originals.
- Reconciliation over three statements of two cards (two from Drive, one local): 11 paid providers with receipts, 0 paid without receipt, 2 "Zahlung nicht prüfbar", 18 unknown, 0 ambiguous. Still marked incomplete: the second card is not covered on 31.10.2026 (its next statement is not available yet).
- ZIP: 47 originals in 13 provider folders, byte-identical with the archive, no duplicates, no card statements.

## Missing card statement recovery — 16 December 2026, accepted

- After the comparison, coverage is checked per expected card. `bank.expected_cards`: a card is expected from its first kept statement until 184 days (`ACTIVE_DAYS`) after its latest one. **This is an assumption, not proof that a card was cancelled or is still in use**: a card used less often, or a statement filed late, can fall outside it; a cancelled card is still asked for up to 184 days.
- Missing days are reported as an actionable warning ("Kreditkartenabrechnung fehlt", last four digits, Drive folder name when known) with three options: Drive folder, local PDF, skip. While coverage is missing, receipts without a detected payment are listed as "Zahlung nicht prüfbar", never as unpaid.
- `goco reconcile-period <period> [--statement PDF] [--drive]` (`ReconcilePeriod`): no receipt collection; local PDFs are validated by the parser and kept next to Drive statements (`kartenabrechnungen/Karte-<last4>_<start>_<end>_<hash>.pdf`); duplicates across sources (same bytes or same rows) are skipped, a different statement for covered days is refused; `--drive` scans only `Kreditkartenabrechnung*` files. The interactive start asks after a collection; unattended runs only warn and keep their exit code.
- Kept statements no longer get deleted when Drive does not know them (local ones stay); only a copy replaced by a newer Drive version or parser is removed.
- Tests: `tests/test_missing_statements.py` (9). Full suite 824 passed, 1 unchanged skip.

## Automatic statement discovery in collect-period — 15 December 2026, accepted

- `DriveCollector._statement`: `Kreditkartenabrechnung*` files are only candidates; the statement parser decides. Valid ones are kept under `kartenabrechnungen/`, cached by Drive version and parser version (a newer parser re-reads the kept copy, no download); they never enter receipts, month folders or ZIPs.
- `PeriodCollector._bank` runs `bank.reconcile` after Gmail and Drive; statuses completed / no_coverage / unavailable / failed; never changes the collection result or exit code. Gaps are reported per known card; any gap marks the comparison `complete: false` and the report header "UNVOLLSTÄNDIG" with an explicit warning that it is no complete reconciliation.
- Statement format corrections from the real Drive statements (parser version 2): card id from "Kreditkartenkonto" in the older layout; settlement-style rows keep their sign (a charged return is an expense); a refunded foreign fee is a credit.
- Tests: 7 in `tests/test_collect_period_bank.py`, 2 more in `tests/test_bank_check.py`. Full suite: 814 passed, 1 unchanged skip at acceptance; 815 passed, 1 unchanged skip after adding the incompleteness marker test. One earlier full run reported 1 failure that did not reproduce in three later full runs; the affected test was not captured (output was cut to the summary line), so its cause is unknown and not resolved.
- Live (masked): Drive folder has 22 statements, all 22 valid, 21 unique documents, 2 cards (Oct 2025 – Nov 2026). October collection with automatic comparison succeeded: 0 new originals, archive stays 705, 46 Drive receipts assigned to October. Repeated run: 0 downloads of receipts and statements, 0 duplicate originals.
- Known coverage gaps: card …82xx has no statement after 29 May 2026 and none for 29 Nov – 30 Dec 2025; its October 2026 statement is not in the Drive folder, so the October comparison covers only card …53xx and is marked incomplete.
- Annual collection with automatic comparison is verified by tests only, not by a live annual run.
- Pending final acceptance: after the October statement of card …82xx is uploaded, run `collect-period 2026-10 --zip` and verify discovery, no re-downloads, both cards, and no statements in the ZIP.

## Card statement check (BW-Bank Mastercard) — 15 December 2026, accepted

- `src/goco/models/bank/__init__.py`: parser for the inspected CorporateWorld Mastercard text layout (one row per booking, optional currency/foreign amount/rate, fee row attached to the preceding booking, statement-payment row, repeated page headers), Decimal balance validation, duplicate/overlap handling, coverage gaps, provider matching through catalog search names, provider-level comparison.
- `DocumentStore.period_files` (shared with the ZIP export) and `period_receipts`; `BankCheck` command; CLI `bank-check` with German report and date-semantics note.
- Tests: `tests/test_bank_check.py` (7, synthetic statements only). Full suite: 806 passed, 1 unchanged skip.
- Real October statement (local, masked): balances reconciled, 12 expenses + 1 credit, 11 expenses assigned to 8 providers, 1 unknown, 0 ambiguous, repeated input counted once, one uncovered day reported.

## Summary corrections and period ZIP export — 15 December 2026

- Summary: a mailbox-level Gmail failure is still recorded per service (scope visible) but counted once per mailbox and month, with `affected_services` and the error class; failure details hold `error_type`, `cause_type`, `errno`/`winerror`, never exception text. Drive/other unexpected errors report `collection_failed` plus class.
- Gmail now lists checked PDFs without invoice wording (and card statements) as `skipped/no_invoice_feature`, like Drive. Unchanged Drive files count under their earlier result (`previous_reason`) instead of a separate column; no download, no second review file.
- `DocumentStore.export_period_zip` builds `exports/Belege-<period>.zip` from the existing month folders: exact original bytes read from the archive and hash-checked, `<vendor>/<service>/` layout, one entry per document and per content hash, `LIESMICH.txt` on source-based periods. CLI `export-period`, `collect-period --zip`, interactive "ZIP-Datei erstellen".
- Tests: 4 summary cases in `tests/test_collect_period.py`, 5 in `tests/test_period_zip.py` (month, year, isolation, identical bytes under two accounts, no download, German CLI). One interactive menu test updated.
- Final verification: **799 passed, 1 unchanged skip** (full suite, 6:04).
- Live: `goco export-period 2026-11` on the real archive wrote `exports/Belege-2026-11.zip` with **35 original receipts** (anthropic 8, elevenlabs 7, linkedin 4, microsoft 4, atlassian 3, prm 2, aws, calendly, github, google, meta, netcup, webflow 1 each), without any Gmail or Drive request; archived originals unchanged. Accepted by the owner.

## One-click month or year collection — 15 December 2026

- `controller/collect_period.py::PeriodCollector` runs the existing Gmail `Runner` (each month of the period) and `DriveCollector` (period window) in two threads; `GuidedCollect` (interactive start, now also "Ganzes Jahr") and the new CLI `collect-period JJJJ-MM|JJJJ` use it. No second pipeline, no new dependency or schema.
- `DocumentStore` holds an `RLock` around ingest, monthly export and the PDF cache, so concurrent discovery of the same bytes creates one original (test fails without the lock).
- Drive period filter by `createdTime`/`modifiedTime`; outside files are counted and not downloaded, files without a time are processed and reported as period unknown. No source time is written as an invoice date.
- Combined German summary per source plus distinct new originals; one source failing (exception, sign-in, network) leaves the other running and makes the exit code 1.
- Tests: `tests/test_collect_period.py` (13: month, year, real concurrency via barrier, simultaneous duplicate, parallel ingest, repeat run, either source failing, missing Drive sign-in, CLI). Interactive tests updated for the new menu entries. Suite: 790 passed, 1 unchanged skip.
- Live acceptance, `goco collect-period 2026-11` (company mailbox + Drive folder, archive 705 documents before):
  - Run 1 (23 s): Gmail 20:56:10–20:56:17 and Drive 20:56:11–20:56:30 overlapped. Gmail failed for all 41 accounts with `collection_failed` (an OS/network error inside the Runner); Drive still finished: 960 PDFs listed, 923 outside November, 37 in November, 0 downloaded (30 already archived, 7 unchanged non-receipts). Exit code 1, failure shown in the summary.
  - Run 2 (26 s): Gmail 20:57:43–20:57:47 and Drive 20:57:45–20:58:06 overlapped, both completed, exit 0. Gmail: the mailbox has 20 November messages, 1 with a PDF, which is not a receipt; the Runner records no outcome for it. Drive as in run 1.
  - Archive still 705 documents: no new and no duplicate originals. The 30 Drive receipts are in their service folders and copied to `<archive>/2026-11/` (13 vendors). The run-1 Gmail error did not recur in a traced re-run or run 2; its exact cause is not recorded.

## Milestone closed: Gmail and Google Drive collection — 15 December 2026

Accepted by the owner: live 2026 Gmail collection, review categories, Miro, Google Drive folder source and duplicate detection. Final suite: **777 passed, 1 unchanged skip**.

Live Drive evidence (folder "03_Rechnungen Eingang", 960 PDFs, run records under the archive `runs/`):

| Run | Downloaded | New originals | Already archived | Review (not saved) | Not a receipt | Failed |
|---|---|---|---|---|---|---|
| 1 (12:35 UTC) | 960 | 663 | 17 | 201 | 77 | 2 (validation timeout) |
| 2 (12:57 UTC, repeat) | 4 | 1 | 680 (unchanged, not downloaded) | 3 | 276 unchanged skipped | 0 |
| 3 (20:14 UTC, after GitHub fix) | 279 | 14 | 681 | 188 | 77 | 0 |

- Total new Drive originals: 663 + 1 + 14 = **678** (an earlier chat summary said 677). The archive holds 705 documents = 27 Gmail + 678 Drive, with no byte-identical PDF stored twice.
- The 14 of run 3 are the 13 GitHub receipts first held as `document_type_unclear` plus the GitHub receipt that timed out in run 1. Cause: the customer billing address `rechnung@…` was read as the document type "Rechnung"; e-mail addresses are now ignored for type evidence, and `CLASSIFIER_VERSION` makes Drive re-check non-final results.
- The 17 "already archived" of run 1 are identical PDFs stored twice inside the Drive folder (both sources Drive), not Gmail documents. No Drive PDF was byte-identical to one of the 27 Gmail originals, so cross-source reuse is covered by tests only.
- Run 2 re-downloaded 4 files: the 2 run-1 validation timeouts (Atlassian saved, GitHub held until the fix) and 2 PDFs with `invalid_message_or_attachment`, which are re-checked on every run because that review is not final.
- Remaining review after run 3: 144 receipts of services retired from the catalog (OpenAI, Amazon, DHL, Uber, reev, CyberLago, Grover, Grundstoff, Shirtstore), 40 scans without text (OCR out of scope), 2 ambiguous (incl. Sprinto), 2 unreadable; 77 non-receipts.
- The profile mailbox was switched by the owner from the private Gmail account to the company account, which also opens the Drive folder. The 27 earlier originals stay under the previous account folders; duplicate detection is per account, so they are not matched against new-account documents.

## Google Drive folder source — 15 December 2026

- One Google Drive folder link per mailbox (`mailboxes[].drive_folder_url`, optional), set or changed with `goco drive set-folder`. Any owner and any folder structure; subfolders are read, the rest of Drive is never searched. Only GET requests.
- Separate read-only consent (`drive.readonly`, vault entry `<secret_ref>-drive`); the identity must equal the mailbox address or the optional `drive_account` set with `drive set-folder --account`. Gmail consent unchanged. `drive check` verifies folder access without downloads.
- `drive collect` reuses `resolve_pdf` (filename and PDF text only), `DocumentStore.ingest` and its duplicate detection. Source method `google_drive`, origin `<folder>:<file>:<md5>`. Unchanged files are not downloaded again (archive source or `<state_dir>/drive/<mailbox>.json`, invalidated for non-receipts when the catalog changes). German CLI messages; see `docs/google-drive.md`.
- Tests: `tests/test_drive.py` (24, fake Drive, no network). Full suite: 774 passed, 1 skipped. Live result: see the milestone section above.

## Review categories and Miro — 15 December 2026

After the accepted live 2026 collection (21 new originals, 27 archived, zero download failures, zero new originals on the repeat pass), two small corrections were made with the existing classifier:

- PDFs with invoice words but no configured issuer are split by `receipt_evidence`: a document-type heading or total/VAT line (at most three non-numeric words) in the first 40 lines, or a document-type filename. With evidence: unowned `service_unrecognized` review (receipt of an unconfigured service). Without: `unrelated_pdf`, listed as skipped, never a review. No amount is parsed.
- Encrypted PDFs keep their `pdf_encrypted_unsupported` review. A PDF without extractable text and without filename/email evidence now yields an unowned `pdf_text_unavailable` review instead of being dropped (4 such PDFs in the 2026 mailbox).
- Miro (`miro`, issuer RealtimeBoard BV dba Miro) added to the vendor catalog; existing profiles receive it through the normal profile update.
- Offline replay of the 27 archived originals and the 55 former review PDFs through the Runner: 27/27 keep their service, both Miro PDFs go to `documents/miro/miro-<suffix>/`, 20 unconfigured receipts, 31 unrelated, 2 encrypted; second pass 0 new originals. Full suite: 750 passed, 1 skipped.

## Sender-independent receipt saving — implementation, 15 December 2026

The owner accepted and closed A2; packaged-runtime verification remains deferred to release validation. A3 extraction/field-verification extensions remain deferred. The four product corrections are implemented using the existing classifier, Gmail runner, catalog, original store and folder layout. No new framework, financial fields, schemas, dependency, authentication, Drive/bank work or PDF infrastructure.

### Practical behavior and scope

- PDF attachments always enter per-file recognition before sender-rule dispatch. A matching Anthropic rule cannot assign a GitHub attachment to Claude; mixed attachments retain their own PDF/filename service and type evidence. Non-PDF/link-notice behavior and explicit disabled-account rules remain in place.
- Email context still helps discovery/dry-run hints and failure attribution, but no longer establishes attachment ownership without independent filename/PDF evidence. A readable itinerary called Invoice.pdf is not saved merely because the sender/body/subject mentions Claude. Filename-specific ambiguity remains reviewable; receipt versus invoice labels remain distinct. Recognizable no-text filenames still work; a generic no-text Invoice.pdf with no independent service evidence is unresolved, not guessed.
- Every selected usable Gmail mailbox gets a period-bounded `has:attachment filename:pdf` query without sender/service-name restrictions, alongside existing optimized queries. Existing pagination, elapsed received-window guard and message dedup are reused. The query-aware test exposes generic receipts only through that broad query, paginates results, and verifies out-of-period hits are not saved. Dry run does not download PDFs or write state. Broader discovery intentionally inspects more selected-period PDFs; it does not depend on Gmail indexing their text.
- A detected receipt/invoice with no reliable configured service yields one unowned `service_unrecognized` review, private source reference and German diagnostic. Selected scan scopes stay conservatively incomplete; no guessed destination or saved count. Unrelated documents remain unsaved; ambiguous known issuers retain existing review behavior. Unselected email-context accounts cannot hide a PDF actually belonging to a selected service.

### Working examples (synthetic, not real provider coverage)

Actual local parser/Runner/store checks use synthetic PDFs only, with no private samples or credential access. `tmp/sender-independent-implementation/example-results.json` records exact destinations, original byte comparisons, outcomes and query strings. The real-receipt milestone is still pending.

| Example | Actual result / existing destination below archive root |
|---|---|
| Claude receipt from provider, colleague forward, private sender | Saved exact bytes under `documents/anthropic/anthropic-claude/unknown/<UUID>/original.pdf` |
| GitHub receipt from unrelated sender, including Anthropic email | Saved exact bytes under `documents/github/github/unknown/<UUID>/original.pdf` |
| Microsoft 365 receipt from unrelated sender | Saved exact bytes under `documents/microsoft/microsoft-365/unknown/<UUID>/original.pdf` |
| Three services attached to one matching Anthropic email | Three correctly assigned service originals; each is a receipt, not sender-rule invoice |
| Re-run of mixed mail | Three duplicates, same three document UUIDs; no extra originals |
| Forwarded same-byte GitHub copy in a different email | Same document UUID, two retained source references |
| Unrelated hiking PDF / email mentioning Claude | Not saved; contextual match reported skipped where applicable |
| Unknown Vendor / Receipt | No saved original or guessed service; visible source-level unresolved review |
| Claude + GitHub ambiguous issuer | No saved original; existing ambiguous-service review |

Monthly collection copies still appear at `<archive>/2026-10/<vendor>/<service>/...pdf`; original authoritative layout and exact account/type/hash duplicate semantics are unchanged. `unknown` is the existing absence-of-issue-date folder, not a new metadata model. Saved Gmail documents can still say metadata_unverified: they are already saved; financial metadata review does not block this product functionality. No amounts/taxes/dates are extracted.

### Changes and regression evidence

Production files: `controller/runner.py` (broad discovery and independent PDF dispatch/unresolved outcome), `integrations/mail/pdf_classification.py` (filename-versus-email fallback, per-PDF service evidence, custom configured service names in existing issuer matching), and `view/diagnostics.py` (German unresolved reason). Existing storage, structural worker, cache, database, metadata schemas, A1 reports and obligation evaluator remain unchanged. Direct-link contextual matching is retained explicitly; this task changes attachment recognition.

New focused suite `tests/test_sender_independent.py` covers arbitrary senders, matching sender-rule mixed attachments, negative email-only evidence, query-aware broad discovery/pagination/period boundaries, unknown/ambiguous service, scanned/no-text filename evidence, selected accounts, forwards/dedup/provenance, originals/destinations and dry-run non-mutation. Initial red: **6 failed, 2 passed in 23.92 seconds**; initial green: **8 passed in 45.88 seconds**. Final suite expanded to 16 product cases. Baseline was the accepted 724/1 source state.

Positive classifier fixtures now contain actual receipt issuer/type text instead of blank PDFs whose vendor was supplied only by the email: existing `tests/pdf_fixtures.py` adds a deterministic receipt-text helper, used in `test_mime.py`, `test_boundaries.py` and `test_gmail_pdf_search.py`. Blank/invalid/no-text negative fixtures remain. Existing query assertions in `test_end_to_end.py`, `test_gmail_pdf_search.py` and `test_gmail_links.py` now allow/require the added sender/name-independent query while retaining mailbox/window/no-duplicate processing behavior. The customer-is-not-issuer test now requires explicit unassigned receipt review rather than silently returning None. Existing tests are retained, not deleted; changes reflect the explicitly requested product behavior. A receipt filename can disambiguate a payment receipt that mentions its invoice, preserving that existing regression.

```powershell
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_sender_independent.py -q --basetemp=tmp/sender-independent-implementation/red
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_sender_independent.py -q --basetemp=tmp/sender-independent-implementation/green
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_sender_independent.py tests/test_gmail_pdf_search.py tests/test_pdf_classification.py tests/test_end_to_end.py -q --basetemp=tmp/sender-independent-implementation/focused-complete
.venv/Scripts/python.exe -X utf8 -m pytest -q --basetemp=tmp/sender-independent-implementation/full-complete
```

Final focused product group: **67 passed in 56.03 seconds**. Final complete suite: **740 passed, 1 unchanged POSIX-only Windows skip, 0 failures in 248.88 seconds (4:08)**. All 16 new product cases pass. `git diff --check` passes. Intermediate fixture/query-contract failures and incomplete checkpoint runs are retained in diagnostics; only full-complete is the authoritative full result.

### Preservation and next milestone

Before edits: exact dirty-source snapshot and hashes for 129 public files and 3,264 protected application-owned files under ignored `tmp/sender-independent-implementation/`, with credentials/private originals hashed in place and excluded from the public source ZIP. No reset/stash/clean/commit or release packaging. Final comparison confirms all **3,264 protected hashes and path sets unchanged**; 14 existing public files modified (three production, seven test/helper, four documentation), one new focused test file, no deletions. The exact inventory and contract/test-preservation checks are recorded there. Historical implementation/review evidence remains intact.

Next milestone: authorized actual Claude/GitHub/Microsoft receipt samples and selected-mailbox retrieval checks, including original/forwarded/unrelated sender, mixed attachments, unrelated/ambiguous documents and repeat collection. Synthetic results establish the code path only; they do not prove universal coverage, real Gmail indexing/search behavior, issuer variants or production runtime. An inaccessible source or unsupported scanned filename remains visible rather than prompting a metadata architecture redesign. A3 stays deferred.



## Product priority change and focused A2-R re-review — 15 December 2026

A3 extraction/field evidence/architecture extensions are deferred. The roadmap now prioritizes (1) sender-independent recognition/saving, (2) real coverage, (3) direct read-only Drive, (4) cross-source dedup, (5) one-click annual/ZIP, (6) bank service comparison, (7) integration/release. Existing A3 design is historical and is not a gate to practical receipt saving.

Focused independent R1–R4 re-review: inspected corrected source and reran `tests/test_pdf_corrective.py tests/test_pdf_resources.py tests/test_pdf_timeout.py tests/test_pdf_validation.py`: **179 passed in 57.05 seconds**, no blocking R1–R4 findings identified. GO recommendation for owner acceptance in the development-runtime scope; packaged-runtime acceptance remains deferred, no release rebuild. Earlier full 724/1 result is retained as historical evidence, not claimed as a new full run.

Read-only product investigation uses the existing classifier, search, catalog, MIME/rules, Runner and store. Real-parser synthetic experiments recognize original/forward/private-sender Claude receipts, unrelated-sender GitHub/Microsoft 365 receipts and mixed services, save exact bytes to their configured folders, and rerun as three duplicates with three records. Unrelated hiking PDF is not saved; ambiguous issuer receipt is reviewed. These are synthetic mechanic checks with supplied FakeGmail hits, not real provider or live Gmail discovery acceptance. No private sample or credential access was performed.

Confirmed product gaps: sender-rule matched mixed attachments bypass the per-PDF classifier and misfile GitHub as Claude; email mention plus generic Invoice.pdf can save unrelated PDF bytes; broad name-independent PDF discovery is restricted to company-only fallback selection; a receipt with no reliable configured identity can disappear without outcome. The existing roadmap defines small corrections and query-aware/source/destination regressions without new architecture. Diagnostics and exact saved paths: `tmp/sender-independent-priority/product-results.json`, `extra-results.json`, logs and product_checks.py.

Per the owner's explicit gate, no production or existing test code is changed before owner A2 acceptance and approval to proceed. No A3/Drive/bank/schema/dependency/PDF infrastructure or release work. Existing product regression group (Gmail search/filename/PDF classification/mailbox isolation/month output): **115 passed in 80.10 seconds**. Current changes are exactly three existing planning/summary/ledger documents; production/tests unchanged, all 3,264 protected hashes and path sets unchanged. Evidence: `tmp/sender-independent-priority/preservation-check.json`. Stop for A2 acceptance/implementation approval after completing the investigation.



## A2-R corrective implementation — 15 December 2026

R1–R4 are corrected within the explicit A2-R authorization. **Implemented, pending independent re-review and explicit owner acceptance; A2 is not marked independently accepted.** A1 remains closed. No A3, field verification/extraction, dependencies, schemas, credentials, source integrations, release packaging or performance redesign were added.

### Corrections and evidence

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



## Independent A2 review and A3 design — 15 December 2026

Review only: **NO-GO** for independent A2 acceptance. No production code/existing test changes or A3 implementation. Verified all 122 pre-A2 ZIP entries, the reported 26 modified/five new/no deleted public files, every reported post-A2 public hash, and all 52 original protected hashes. Full re-run: **617 passed, 1 unchanged POSIX-only skip in 259.23 seconds**; focused A2 resource/text/validation: **72 passed in 36.82 seconds**. No release rebuilt; development evidence is not packaged-runtime acceptance. Independent startup-marker checks show no execution before assignment/resume or after guard failure; ten repeated launches each wrote 3 MiB stderr without deadlock and parent handles stayed 168/168. Forged candidate-metadata assessments did not bypass the actual gate; defensive cache mutation and interruption cleanup checks pass.

Confirmed R1 High: `controller/runner.py:220` assigns a failed ambiguous PDF to the first account and leaves other candidate coverage true; the actual Google/Microsoft reproduction yields a false overdue Microsoft **missing** obligation with complete coverage. R2 Medium: `pdf_process.py:17`–24 and `pdf_guard.py:20`–27 have early resource ownership gaps: setup allocation leaks a suspended worker, interrupted native assignment leaks a job handle, and abrupt pre-assignment parent death leaves a suspended child. Diagnostic probes clean up their own resources. R3 Medium: `pdf_text.py:169` allows a wrong-type reason to raise TypeError outside the controlled IPC failure contract. R4 Medium: `pdf_text.py:116` finalizes warning state before extraction, so a real later font warning can be saved without structural review. No fixes were made; exact evidence, consequences, recommendations and missing regression cases are in ignored `tmp/a2-independent-review/review-report.md`.

Actual diffs of ten positive-fixture files and two contract-adapted files confirm no removed tests or weakened meaningful assertions; original AST evidence was not the sole basis. Existing parser/source/resource tests are useful but omit R1–R4 boundaries. Independent legacy fixture construction without ingestion passes nine read/status/A1/rebuild/export/source/duplicate/hash/flag checks with parsing forbidden. Cache binding/capacity/copies/transient retry and Layer 1/dedup ordering are sound for ordinary callers; arbitrary replacement of trusted Python code is not treated as an external candidate bypass.

Bounded performance evidence: identical 37 pre-existing report/storage tests pass against the captured source in 2.85 seconds (0 workers), versus A2 in 34.83 seconds (54 workers). New valid PDFs/classification+storage use one worker per new PDF; managed duplicates use none; five identical-byte records in distinct accounts within an operation use one. One-page synthetic blank/text PDFs and archives of at most ten records were used. Fresh-document median 0.53–0.94 seconds versus duplicate 0.010 seconds; host-load differences and small archive sizes preclude production inference. Additional tests/fixture generation contribute to suite time, but the matched subset establishes worker overhead in old cases. No optimization was performed.

Review-time protected inventory expands to 3,264 files across owned private/profile/archive/dist trees. The two ignored root-dist files and nested release/runtime trees lacked pre-A2 hashes in the narrow original manifest; their prior preservation cannot be proved retroactively. Root-file creation/write timestamps predate A2 and no evidence of actual modification was found. All original 52 hashes match; current review hashes provide a broader future baseline without exposing credential contents.

Existing roadmap updated with a bounded A3 specification: issue_date evidence and explicit manual review first, coherent mixed legacy/report consumption and invalidation, no extraction in A3.1; invoice references, monetary/service/billing facts and sample-backed deterministic candidates are later slices. Owner choices A3-O1–O5 remain unapproved. Service-period verification must not become field proof; bank payment dates and invoice issue dates remain distinct. No private sample was inspected for extraction. A2 correction acceptance precedes recommended production A3; design is independent of credentials and bank samples. Final review preservation: exactly three existing documentation files changed; production and existing tests are unchanged, with all 3,264 review-protected hashes and file sets preserved and no public files added/deleted. Stop pending explicit owner authorization.


## A2 structural PDF validation — 14 December 2026

Authorization: A2 only, with A2-D01–D06 approved. A1 remains accepted/closed. No A3, OCR, financial extraction/verification, new classifier, Drive, OAuth, annual export, bank matching, identity merge, schema migration, dependency or release work was performed. The active MCP prerequisite was corrected in the roadmap/summary: Python MVC is retained; future Drive is direct read-only API integration using existing authentication where appropriate. Historical audit 01–04 is unchanged.

### Baseline and resource gate

Branch `release/0.2.0`, HEAD `150b741f75e805d950be134d2da26a386a007ecc`, plus the accepted dirty tree. `tmp/a2-implementation/before.json`, `source-baseline.zip` and `tracked.diff` capture 122 public project files, 52 protected files, exact dependency versions and existing changes. All 122 ZIP-entry hashes match the manifest; private receipt/configuration bytes are excluded from the source ZIP. Python 3.12 development environment, installed pypdf 6.21.4; no dependencies changed. Re-established baseline: **552 passed, 1 unchanged POSIX-only skip in 153.24 seconds**.

Phase A prototype evidence in `resource-feasibility.json`: assignment before input release, actual 600 MiB allocation denied under the 512 MiB limit, kill-on-close, explicit nested jobs in an already job-managed host, timeout/reaping, cancellation, bounded oversized-pipe read and guarded-parent death. Initial kill-on-close test incorrectly assumed termination must have a nonzero exit code; Windows can terminate this job with code zero, so the corrected test asserts prompt termination and absence of the completion marker. No resource requirement was weakened.

Review identified a virtual-environment launcher race after the initial prototype: a running launcher could create its Python child before job assignment. Final transport uses documented `CREATE_SUSPENDED`, assigns the job before execution, locates/resumes the initial thread using Toolhelp/OpenThread/ResumeThread, then releases input. Failed assignment/resume is closed and reaped. The focused real-process suite was rerun against this implementation. See [Microsoft creation flags](https://learn.microsoft.com/en-us/windows/win32/procthread/process-creation-flags) and [ResumeThread](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-resumethread). This proves the Windows **development-runtime** scope; no packaged production-runtime claim is made. Existing artifacts were not rebuilt or changed.

### Implementation and actual matrix

`pdf_text.py`/`pdf_worker.py` now return a versioned hash/size/parser/policy-bound assessment with independent structural/text outcomes, accessible page count/traversal completion, encryption, safe diagnostic codes/count/truncation, applied policy limits and processing outcome. The existing text interface remains a compatibility wrapper. `pdf_guard.py` and `pdf_process.py` are the two new private standard-library resource/transport helpers. Parent reads at most 2 MiB plus one overflow sentinel, enforces the lifecycle deadline, and cleans up on timeout, invalid IPC, failure or cancellation. The worker traverses the page tree with explicit page/node budgets rather than relying on an extraction-page slice; 30-page/200k-character text work remains independent. MemoryError is inconclusive/failed even during text extraction, never successful admission.

`DocumentStore.ingest` preserves primitive Layer 1 checks and exact managed duplicate semantics, then gates new PDF publication. Existing archive reads/hash checks, verification, export and index rebuild do not invoke structural inspection. No persisted document/schema field, backfill, automatic financial verification or repair. Classification and admission share the store's bounded 16-result operation cache; keys include hash/length/parser/policy, callers receive independent copies, no PDF bytes are cached, transient failures retry, and operation exit clears the cache.

| Actual synthetic case | Observed structural/text result | New admission / evidence |
|---|---|---|
| Text PDF | accessible / present | Eligible; exact original preserved |
| Blank and image-only | accessible / none | Eligible with existing classification evidence; no OCR |
| Zero pages | empty / none | Blocked, `pdf_no_pages`, review/incomplete |
| Header-only, half-truncated, missing EOF | invalid / not attempted | Blocked, structural review/incomplete |
| Broken xref pointer | accessible_with_warnings / present | Admitted with structural review; original bytes unchanged |
| Offset damage recovered without parser warning | accessible / present | Eligible under bounded accessibility policy; no conformance claim |
| Password protected and empty-user-password encrypted | not_assessed / not attempted | Unsupported/review/incomplete, never called corrupt |
| HTML/empty/oversized | Primitive rejection or invalid assessment | No publication; no worker for oversized input |
| 1,001 pages | inconclusive, traversal incomplete | Failed/incomplete resource limit |
| 31 blank pages | accessible, text limited | Structural success independent of 30-page extraction cap |
| Unexpected parser error / memory denial | inconclusive / failed processing | Failed/incomplete; no document ID |
| Timeout, crash, bad or oversized IPC, binding mismatch | inconclusive | Failed/incomplete, child reaped |
| Historical header-only original | Not reassessed on normal reads | Read/rebuild/export/duplicate preserved without parser |

Actual inspection evidence for the 13 original synthetic probes is in `actual-matrix.json`; representative parser/worker, image, resource, source and archive assertions are automated in the new tests. No real-provider acceptance is inferred from synthetic testing.

Runner coverage: manual import, Gmail filename/content and arbitrary forwards, direct link, configured-rule storage path and vendor candidate ingestion all reach the central gate. Automated parity covers manual/Gmail/link/AWS/Azure/Google Ads, using actual synthetic PDFs and real storage/parser; API transport/credentials are replaced with controlled candidate providers. Existing AWS/Azure/Google Ads adapter regressions remain active. Invalid/unsupported → review; timeout/unexpected/resource/worker failure → failed; unrelated candidates continue. Unattributed errors have empty account ID plus explicit candidate account references and conservatively incomplete selected Gmail coverage, not guessed ownership. APIs keep their existing no-Gmail-coverage contract.

Stored structural review is counted separately from financial/identity metadata review; an item can require both. The new `structural_review` account field is emitted only when nonzero, preserving the previous zero-review JSON shape and text. Existing financial conflict/service-unassigned review meanings are preserved. No blocked original increments saved counts. The existing CLI contract is unchanged: collection failed/auth/interrupted=1, review-only=0, manual validation uses the existing safe-error exit. Text-only callers retain legacy PdfTextError codes. Full-archive obligation evaluation and A1 date semantics are unchanged.

Rejected bytes are not quarantined. Manual files/remote sources stay unchanged; only bounded source/diagnostic records persist. Expiring URLs can prevent subsequent recovery. Windows Job Objects are resource/lifecycle controls, not a complete security sandbox; non-Windows memory protection and the final packaged-runtime behavior are not claimed. Initial approved budgets are engineering limits, not representative-production optimizations.

### Red/green commands and fixture preservation

All commands use `.venv/Scripts/python.exe -X utf8` in the repository and separate disposable basetemps:

```powershell
.venv/Scripts/python.exe -X utf8 -m pytest -q --basetemp=tmp/a2-implementation/baseline-tests
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_pdf_validation.py -q --basetemp=tmp/a2-implementation/red-tests
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_pdf_validation.py -q --basetemp=tmp/a2-implementation/green-initial
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_pdf_resources.py tests/test_pdf_timeout.py tests/test_pdf_validation.py -q --basetemp=tmp/a2-implementation/phase-gate-final
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_pdf_validation.py::test_cli_preserves_exit_contract_and_run_failure_visibility tests/test_gmail_pdf_search.py::test_cli_shows_per_vendor_results_and_separates_no_matches_from_failure tests/test_pdf_validation.py::test_structural_review_counts_are_separate_from_metadata_review -q --basetemp=tmp/a2-implementation/counts-cli
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_pdf_validation.py::test_memory_failure_is_not_an_accessible_pdf -q --basetemp=tmp/a2-implementation/memory-classification
.venv/Scripts/python.exe -X utf8 -m pytest -q --basetemp=tmp/a2-implementation/full-final
```

Red: **6 failed in 2.83 seconds**, all requested pre-admission gaps reproduced against unchanged production admission. Initial green: **6 passed in 3.80 seconds**. Structural matrix checkpoint: **32 passed in 45.96 seconds**. Resource checkpoint: **9 passed in 4.67 seconds**. Suspended-launch focused run: **68 passed in 96.43 seconds**. Final counts/CLI compatibility: **4 passed in 10.59 seconds**; memory classification: **2 passed in 0.34 seconds**. Intermediate fixture/config/test-adaptation failures are retained in diagnostics; they are not final acceptance evidence. An earlier full run was deliberately interrupted after final count compatibility changes; `full-final` is the authoritative complete run.

Final complete suite: **617 passed, 1 unchanged POSIX-only skip, 0 failures in 375.46 seconds (6:15)**; 65 new cases above the 552/1 baseline. Collection: 618 tests. Whitespace validation: `git diff --check` passed. No existing tests removed; no unexplained failures or skips remain.

Positive marker fixtures were replaced by deterministic real blank-page PDFs in exactly these ten existing files: `test_storage.py` (original/hash/duplicate/conflict), `test_boundaries.py` (distinct bytes and received-window cases), `test_mime.py` (shared attachment fixture), `test_aws_invoices.py`, `test_azure_invoices.py`, `test_google_ads_invoices.py` (vendor candidate/original bytes), `test_end_to_end.py` (manual import), `test_gmail_pdf_search.py` (attachment/inline fixtures), `test_gmail_links.py` (linked originals), and `test_reports.py` (distinct report/characterization originals). Deliberately malformed/oversized fixtures remain malformed; historical legacy-archive compatibility is separately seeded and tested.

Two additional existing files needed contract adaptations: `test_pdf_timeout.py` injects the typed inspector rather than the old text callback, expects the explicitly approved failed/incomplete timeout, retains next-invoice preservation, and tests cancellation against a real process; `test_month_output.py` accepts added parser-limit keywords and adds assertions proving the fake reader was actually invoked. No existing test was removed. AST assertion comparison after unwrapping only the valid-PDF fixture helper proves all other existing assertions unchanged; evidence `test-preservation.json`. New files: `tests/pdf_fixtures.py`, `tests/test_pdf_validation.py`, `tests/test_pdf_resources.py`; no test-only bypass is added to production admission.

### Preservation, review and stop

Final scoped file/hash/set evidence is in `tmp/a2-implementation/preservation-check.json`, including an exact list of created/modified/deleted public files and protected roots. All 52 captured protected file hashes are unchanged; no captured protected file was deleted. Public change set: 26 modified files, five created, none deleted. The broader final dist inventory also found pre-existing `.release-build.lock` and `oauth-client.json`, both created/written before the task. They were outside the inherited 52-file manifest, so their pre-task byte hashes cannot be compared; no command modified them and they remain untouched. This manifest-coverage limitation is explicit in the final evidence. Production reporting-model, primitive validation, archive schemas/index/rebuild and credentials/configuration/dependency/release files remain unchanged. The accepted pre-existing dirty changes are retained without reset/stash/clean/commit.

Independent review should compare against the captured dirty-source ZIP, not HEAD: focus on suspended launch/job inheritance and process cleanup, bounded typed IPC/binding, page traversal vs text/resource outcomes, central gate/dedup ordering, cache lifecycle, unattributed failures/coverage/counts, exact-byte and legacy archive behavior, and original test-assertion preservation. Packaged-runtime acceptance belongs to a separately authorized release validation. Stop after A2; no A3 begins automatically.


## A1 accepted/closed and A2 design prepared — 14 December 2026

The owner accepted the independent engineering review and authorized only the remaining A1 characterization plus A2 design. Added `test_period_only_verification_preserves_existing_date_and_discloses_legacy_proxy` to `tests/test_reports.py`: actual import with an unverified December issue date, October service-period-only verification, retained issue date/original bytes, December membership under the unchanged legacy document flag, October exclusion, and explicit limitation in status JSON, exported JSON and German text. No production code change or field-level verification was needed. The Low review coverage gap is closed; A1 is accepted and closed.

Focused regression: **45 passed in 6.69 seconds**. Complete regression: **552 passed, 1 skipped in 117.19 seconds**. The unchanged skip is the POSIX pty/termios terminal-arrow test on Windows. Commands: `.venv/Scripts/python.exe -X utf8 -m pytest tests/test_reports.py tests/test_expectations.py tests/test_cli.py tests/test_end_to_end.py tests/test_review_regressions.py -q --basetemp=tmp/a1-closure-a2-design/focused` and `.venv/Scripts/python.exe -X utf8 -m pytest -q --basetemp=tmp/a1-closure-a2-design/full-suite`. Historical A1 551/1 and audit 520/1 results below remain historical, not overwritten.

The existing roadmap now contains the bounded A2 specification, actual ingestion paths/parser counts, independent byte/structure/receipt layers, admission matrix, legacy read compatibility, typed isolated-worker reuse, bounded cache/resource proposal, outcome/coverage handling, test/red-evidence plan, affected files, acceptance criteria and explicit A2-D01–D06 owner decisions. Synthetic parser probes under ignored `tmp/a1-closure-a2-design/` confirm primitive header validation admits structurally unreadable PDFs, the current worker conflates empty text/encryption/failure, recoverable damage can lack warnings, and header-only historical records currently remain readable/exportable. These are diagnostic experiments, not production implementation or real-provider acceptance.

Current-task baseline captured 122 project files and 52 protected files in `tmp/a1-closure-a2-design/before.json`; final comparison in `preservation-check.json` confirms all 52 protected hashes and protected file sets unchanged, no public files added/deleted, and exactly four changed files: this ledger, the existing roadmap/summary and the authorized report test. Removing only the new characterization reproduces the pre-task test-file hash, confirming every existing test is preserved. All production source hashes are unchanged. No production implementation, new dependency, schema migration, receipt/configuration/credential/release change, Git cleanup/commit or packaging is authorized. A2 policy choices and Windows resource feasibility remain explicit gates; external account/bank access is not a gate to this independent work. Stop pending explicit A2 implementation approval.


## A1 monthly report date filtering — 14 December 2026

A1 only was explicitly authorized after acceptance of `docs/audit/05-implementation-plan.md`. Other workstreams, new integrations, extraction, storage changes and release packaging remain outside this task.

Baseline: branch `release/0.2.0`, HEAD `150b741f75e805d950be134d2da26a386a007ecc`, with the existing dirty tree retained. Before edits, 121 existing project files and 52 protected profile/archive/current-release files were hashed. An allowlisted source baseline ZIP, manifest, tracked diff, dependency versions and pinned runtime hashes were captured under ignored `tmp/a1-implementation/`; private settings/receipt bytes were excluded from that source ZIP. ZIP entry hashes were verified. No Git reset/stash/clean/commit was used. Older ledger statements below about no Git repository describe earlier history, not this baseline.

Implementation: `models/reporting/reports.py::select_month_documents` partitions monthly presentation using valid per-document `issue_date`, the existing exact `verified=True` flag, known document type and no conflict. Unknown/unverified/model-invalid dates, conflicts and unknown types remain in an archive-wide review group. The German CLI renders selected-month records and a separate review queue. Invoices use invoice issue dates; receipts/credit notes/statements can use their own explicitly recorded issue dates, never inferred bank payment dates. Service-only verification cannot invent an issue date. No fallback to source discovery, email reception, import/retrieval, service-period or collection-folder dates.

Compatibility: the proposed report schema 2 was not introduced. Inspection found operations documentation and existing consumers explicitly using schema-1 `documents` as a full archive inventory. That field, its entry shapes, `document_counts` archive semantics, obligations/accounts/runs and export acknowledgement are retained. Additive `period_documents`, `review_documents` and `document_selection` carry unambiguous membership, review reasons, scope, date window, legacy verification limitation and scoped counts. Old schema-1 report shapes remain renderable as a clearly labelled inventory. No receipt/sidecar/config/run/index migration. Independently maintained strict consumers of JSON are not globally discoverable and must accept/add the new fields when using monthly membership.

Architecture: only reporting-model and CLI-rendering production modules changed. `controller/commands.py::_report` and all obligation/coverage evaluators remain unchanged and still use the full archive: a November-issued invoice can satisfy an October service obligation while staying outside October issue-date presentation. No new dependency, MCP, OAuth, source adapter or financial matcher was added.

Test evidence so far: the new CLI regression failed against the captured old code (other-year UUID displayed in December 2026 output), then passed after the correction: red 1 failed / green 1 passed. Focused command: `.venv/Scripts/python.exe -X utf8 -m pytest tests/test_reports.py tests/test_cli.py tests/test_end_to_end.py tests/test_expectations.py tests/test_review_regressions.py -q --basetemp=tmp/a1-implementation/focused`; result **44 passed in 12.11 seconds**. The justified new `tests/test_reports.py` uses synthetic isolated archives; existing tests were not weakened or edited. Full-suite result: **551 passed, 1 skipped, 0 failed in 180.17 seconds** from `.venv/Scripts/python.exe -X utf8 -m pytest -q --basetemp=tmp/a1-implementation/full`. The only skip remains the POSIX pty/termios terminal-arrow test on Windows; the accepted audit baseline was 520 passed / 1 skipped. Thus 31 added report cases pass with no new failures/skips. All original existing tests were retained unchanged.

Final preservation: all 52 pre-recorded protected profile/archive/current-release files have identical hashes, with no deleted or newly created file in those protected roots. Of 121 pre-existing project files, only six scoped files changed: `src/goco/models/reporting/reports.py`, `src/goco/view/cli.py`, `docs/operations.md`, this progress ledger, `docs/audit/05-implementation-plan.md`, and `docs/audit/06-audit-summary.md`. The only new public file is `tests/test_reports.py`. The controller, obligation/coverage evaluators, stored documents/sidecars/index/configuration, integrations, dependency definitions, pre-existing tests and release artifacts remain unchanged. Baseline snapshot/hash evidence and final comparison are under `tmp/a1-implementation/`. No release packaging, credential access, new source integration, A2 or subsequent implementation was performed.

Known limits: the existing verification flag is document-level, not independently field-verified issue-date evidence. A1 exposes `legacy_document_flag_with_issue_date`, preserves declared data and does not upgrade old records. Persisted malformed metadata/hash corruption still fails existing integrity checks rather than being silently repaired or partly accepted. Legacy inventory fields intentionally remain archive-wide; consumers must use the explicitly scoped new membership field. No release artifact is built or updated by A1.

## Earlier implementation history

User authorized implementation on 5 November 2026. Execute natively; Gmail and manual first, AWS next.

Ruling: No Git repository exists. Work in the supplied workspace and retain this ledger instead of Git-specific helper scripts/commits. No branch or worktree exists to isolate; cost is no Git checkpoint until a repository is initialized.

Pre-flight: Tasks 1â€“6 share models/config; Tasks 2â€“6 share storage/outcomes; Tasks 3/6 share coverage/run reports; Tasks 4â€“6 share Gmail message types. Use the specification as authority for received-month selection and explicit verified service-period coverage.

Ruling: Use official google-auth/installed OAuth packages with requests for documented Gmail REST reads, rather than google-api-python-client transport. One HTTP transport enforces separate connect/read timeouts and disables implicit refresh in dry runs. Cost: maintain a small REST adapter instead of discovery-generated calls.

Live pilot needs company OAuth registration, account mapping, private samples and shared storage access; offline implementation proceeds without these.

Task 1: complete â€” configuration/CLI suite 10 passed, following 10 observed missing-package failures.
Implementation continued in the local autoinvoices project folder.

Tasks 2â€“3: core storage/obligation behavior green (22 tests). Windows SQLite connections explicitly closed after commit; recovery tests caught rename-blocking handles. CLI wiring and broader edge tests continue with Task 6.

Tasks 4â€“6: implemented Gmail, rules, CLI and reports. Suite: 47 passed after failing tests for each added boundary. Live pilot explicitly pending company inputs.
Ruling: Keep unresolved metadata conservative: any unreviewed same-account candidate can block missing status. Cost: extra manual review instead of a false missing claim.
Git integration remains unavailable; files and ledger retained in place.

Final independent review: four consequential findings, all reproduced before correction and verified with five regression cases. Coverage now stops at elapsed time; SQLite faults produce failed portable run coverage; disabled rules invalidate earlier coverage; review items have safe IDs backed by private source records.

Final suite: 52 passed. Installed CLI smoke: configuration, import, duplicate, status, byte preservation, rebuild and report passed using synthetic files in a path with spaces. Dependency check: no broken requirements. No real credentials or company invoices used.

Declined-to-judge resolutions: live OAuth/refresh and vault operation, vendor matching and mailbox completeness, shared access/sync and backup remain explicit pilot requirements. The operations guide is now written and links these requirements. Cost of proceeding without those checks: collector readiness for real company records remains unproven; do not claim live release readiness.

No deferred minor code-review findings. Company pilot A8 remains pending; all local implementation tasks have working code and regression coverage. Task file names were consolidated into behavior-based suites; no Git commit steps were executed because no repository exists.
