# Textual implementation acceptance — 16 December 2026

The existing prototype is now connected to the accepted MVC backend. The CLI entry point and commands remain available. No PySide6, OCR, AI service, database migration, release publication, tag or push was introduced.

## Run and operate

From the repository:

```powershell
.\.venv\Scripts\python.exe -m goco.view.tui --config "$env:LOCALAPPDATA\goco_invoice_collector\config.json" --period 2026-10
```

The installed entry point is `goco-tui`. Omitting `--period` selects the previous completed Berlin calendar month. Enter `YYYY-MM` or `YYYY` and select **Anzeigen** to change the view. **Abrufen** runs the existing concurrent Gmail/Drive period collector, then collects the previous and following month to cover the displayed candidate search window. This may therefore collect more than the displayed payment period. **Abgleichen** reuses the existing statement reconciliation without collecting receipts. **ZIP export** reuses the existing original-document ZIP exporter for the selected period, excluding the surrounding search months.

Select a payment to open its details. The main table contains a short readable merchant name; details retain the original bank description and distinguish booking date, payment date, original foreign currency and the separate foreign transaction fee. Candidate selection, PDF opening, manual confirmation, correction, explicit removal and local invoice import are functional. Local import requires an explicit configured account and uses the existing validated import and atomic month-export functions. No merchant alias enables a new service.

The statement warning opens only on request, from the warning action or the review table. The scrollable dialog supports a real keyboard/mouse file selector, pasted paths, local PDF validation and statement-only Drive recovery. It does not claim terminal drag-and-drop support. Settings support adding a mailbox, Gmail/Drive login through the existing read-only OAuth flow, selecting a mailbox, saving its Drive link and checking folder access. Original storage remains configured by the existing profile. The UI never claims an account is authenticated merely because it exists in configuration.

## Assignment rules and persistence

Automatic confirmation requires the configured provider, a conservatively recognized labelled total or actual-payment line, explicit matching currency, one eligible non-conflicting invoice/receipt original, and no competing payment or manual claim. A foreign transaction uses its original currency/amount; its bank fee is not invoice evidence. Arbitrary PDF numbers, ambiguous dollar symbols, subtotals and tax lines do not confirm a match. Multiple invoice/receipt documents remain review cases unless byte-identical; this implementation does not infer a business-document group.

The existing bank parser, duplicate/overlap handling and provider recognition remain authoritative. The presentation controller adds document assignment to those parsed transactions; it does not replace the accepted provider-level bank report. Competing transactions from the surrounding search window participate in assignment checks.

Local `payment-assignments.json` in `state_dir` contains versioned transaction-key to document-UUID/hash references. Keys hash original card/row fields plus an occurrence ordinal, keeping identical separate rows distinct and remaining stable on repeated reads. Existing atomic JSON writes and the writer lock are reused. Null document references preserve explicit removals across reloads. Missing/changed references and conflicting claims remain review cases. Manual references can resolve against authoritative originals even when monthly presentation copies are removed. A corrupt review file is reported, not overwritten.

`Rechnung fehlt` requires completed collection of the entire search window. The small local coverage file also checks complete backend Gmail coverage for every configured Gmail account, configured-source success and unresolved discoveries. Changed configuration, later archive run files, interrupted attempts, failed retries, disabled rules and unelapsed discovery windows conservatively invalidate that proof. Historical collection results are not silently promoted into this new UI proof. Reliable found assignments do not require complete statement coverage. Missing card statements are a separate warning.

## Actual-data acceptance

The owner accepted the functional implementation after isolated actual-data checks. Detailed financial findings, dataset counts, provider breakdowns, screenshots and acceptance artifacts remain under ignored `tmp/textual-implementation/`; they are not source or release assets. No live mailbox collection or production archive mutation was performed in that phase.

## Verification

The inherited baseline was independently reproduced: **824 passed, 1 skipped**, 330.97 seconds. The first expanded full regression passed **858 tests with 1 unchanged skip**, 308.80 seconds. The expanded full regression passed **861 tests with 1 unchanged skip**, 291.06 seconds. After the last reference-resolution and interface refinements, the complete focused/packaging selection passed **168 tests**, 20.08 seconds (including all **37 new focused tests**). Commands and raw logs are retained in `tmp/textual-implementation/final-regression.txt` and `final-focused.txt`. No pre-existing test was deleted or weakened. The before/after SHA-256 inventory verified **8,522 protected production/profile/archive/release files**, with **0 changed, 0 missing and 0 added** (`protected-before.json` / `protected-after.json`). The skip is the existing POSIX-only terminal test on Windows.

Focused coverage includes labelled totals versus arbitrary occurrences, currencies and fees, multiple candidates, duplicate payment identities, assignment conflicts, atomic persistence/restart/correction/removal, missing or changed document references, conservative collection proof, aliases, local/file URL paths, unique originals, real collector/import/export/recovery adapters with synthetic transports, file selection, navigation and 80×24/120×40 layouts. A prototype handler overriding Textual's widget-removal method was corrected. UI operations run in workers and marshal widget updates to the UI thread; root-screen updates remain valid while a detail dialog is open.

## Windows runtime feasibility

Textual **8.2.8**, Rich **15.0.0**, and their transitive dependencies are pinned in `requirements-lock.txt`; platform wheel selection includes them. Their wheel license files are also retained under `docs/licenses/textual/` and remain present in installed distribution metadata. Upstream references: [Textual distribution](https://pypi.org/project/textual/8.2.8/) and [Textual worker guidance](https://textual.textualize.io/guide/workers/).

An isolated extraction of the existing pinned Windows runtime ran CPython **3.12.16**, imported Textual/Rich, executed headless 80×24 navigation and file selection, and passed the existing release builder's runtime dependency validation after adding the pinned wheels. Network wheel retrieval succeeded, and these UI dependencies required no compilation. This is a bounded compatibility check, not clean-machine or native interactive Windows acceptance.

Zig is absent from the development virtual environment. Recompiling the launcher with the platform builder would require Zig; the launcher source is unchanged and the existing binary can be reused. No compiler was installed and no pinned runtime bundle, runtime lock, distribution archive or release was replaced. The shared release builder now includes an additional `GOCO Belege.cmd` starter for an already configured profile, while retaining `goco.cmd` and the existing first-start launcher.

Before a future distributable is built, the existing runtime bundles must be refreshed with the new wheels and their provenance through the established packaging workflow; otherwise the release builder correctly rejects the stale bundles. Both platform dependency lists were updated, but macOS native execution was not tested. No final package was built or published.

## Remaining limitations and acceptance boundary

The total recognizer deliberately supports a small, explicit set of labels and numeric/currency forms. Other layouts, ambiguous currencies, grouped business documents, repeated equal subscriptions and unreadable/scanned PDFs need manual review. Candidate months follow existing collection-folder membership, not inferred invoice issue or service dates. Bank card-activity assumptions remain those of the accepted backend. Status and assignment checks are snapshots of available statements and documents; new evidence can change a result.

Collection/authentication network behavior is covered through the existing backend plus synthetic adapter tests; fresh live OAuth and collection from an interactive Textual session still require owner acceptance. First setup continues through the established launcher/CLI. Windows Explorer PDF opening uses the existing system association; headless testing does not validate the user's chosen PDF viewer. Smaller dialogs scroll, so their lower controls may require Tab or scrolling at 80×24. Below that size the interface may require horizontal scrolling.

Stop for owner acceptance before PySide6 or release publication.

## Release candidate and billing-cycle boundary — 16 December 2026

Release candidate **0.2.0+9159abf1e8c4** (built from clean commit `d2ab727`, Windows ZIP SHA-256 `eacb4628fa33f45fb5947c4bacd39231a439c5cb7243afc85007fcfda8b09c56`, 44,070,004 bytes) was accepted technically by the owner and version 0.2.0 was frozen. Verification: full suite 868 passed with 1 known skip; app tests with the packaged runtime in a clean environment with umlaut paths 734 passed (two tests read repo-only build scripts); live October collection through the package on isolated copies of the real profile and archive (0 downloads, 0 new originals, 25 unchanged statements); Textual acceptance of assign, restart, correct, remove, period switch and ZIP export; real EXE first-start wizard and existing-profile start. Production archive, profile and earlier releases were unchanged by these checks. Not verified: a separate clean Windows PC, a fresh Google sign-in inside Textual, the user's PDF viewer.

First finding of the owner's personal usability acceptance: October 2026 showed a missing-statement warning for 31.10.2026 although card …8292's October statement covers 01.10.–30.10. and the 31st belongs to the next billing cycle. A gap is now a *billing boundary* when exactly one day is open, it is the month's last day and the card's latest statement ends the day before. Such a gap stays in the overview's coverage data, is not counted as covered (`complete` stays false), and is listed in the overview as "gehört zur nächsten Abrechnung (noch nicht geprüft)"; it produces no notice, recovery button or review case. Whole missing statements, gaps of two or more days and gaps inside a month still warn, and statement recovery is unchanged. CLI output is unchanged.

Acceptance (owner-accepted): on the October profile copy no warning appears for 31.10.; payments remain 45 (11 found, 19 to review, 15 unassigned); manual assignments unchanged; ZIP contents byte-identical (48 entries). Full suite **877 passed, 1 skipped** (9 new tests in `tests/test_billing_boundary.py`). No new release candidate was built for this change.
