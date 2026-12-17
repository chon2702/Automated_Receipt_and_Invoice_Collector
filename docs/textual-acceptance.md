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

## VA/VL user identification and personal card scope — 16 December 2026

Two people use the application. The optional `card_users.json` next to `config.json` (template `config/card_users.example.json`, email placeholders unchanged) maps VA and VL to their Gmail address, their Drive statement folder and card: VA → "Kreditkarte LBBW VA", card …8292; VL → "Kreditkarte LBBW VL -5384", card …5384 (verified from the Drive folder and statement contents; each folder holds only its own card). The person is identified from the profile's Gmail address, which every Gmail connection verifies against Google; addresses are compared case- and space-insensitively. Placeholders, unknown or ambiguous addresses, an invalid file or a folder with two cards identify nobody.

The Textual application requires the mapping: without a valid file no payments are shown, only a short notice; invoices, collection and export stay available. Statement discovery downloads only the person's Drive folder, rejects statements of another card, and coverage, warnings, payment rows and statistics are scoped to the person's card. Invoice assignment is computed over both cards' kept statements before the other person's rows are hidden, so an invoice assigned (automatically or manually) to one person's payment is reported as already assigned to the other, without showing their transactions. Profile-based CLI commands (`collect-period`, `reconcile-period`, `drive collect`) use the same mapping when the file exists and refuse a combined reconciliation while it does not identify a person; without the file the CLI behaves as before. `bank-check` with explicit PDFs remains an unscoped diagnostic.

Acceptance (owner-accepted), on isolated copies of the real profile and archive with simulated addresses injected only through the test harness (no OAuth impersonation): October 2026 VA 12 payments (4 found / 7 to review / 1 unassigned), VL 33 payments (7 / 12 / 14), together the previous 45; no open coverage warning for either (VA's 31.10. is the Step 1 billing boundary). Each reconciliation read only the own card's statements. Read-only Drive rediscovery VA → VL → VA: VA 12 own statements (3 new owner uploads, the October file identical to the local copy and not stored twice), 16 VL statements untouched; VL 16 own, 0 downloads; VA again 0 downloads. Switching restored identical results; assignments and statements unchanged; no invoice was assigned to both people in October or September (September VA moved from 3 to 2 found because one invoice also matched a VL payment). Without the mapping the app showed 0 payments and the notice. Full suite **899 passed, 1 skipped** (22 tests in `tests/test_card_users.py`). Production archive, profile and release candidate `0.2.0+9159abf1e8c4` unchanged; no production `card_users.json` was created. Not verified: a real sign-in with the VL Gmail account.

## Admin access, internal configuration, merged payment view and header logo — 16 December 2026

Owner-accepted corrections. `card_users.json` may contain a multi-card entry (`statement_folder` and `card_last4` as lists, paired by position); its pairs must agree with the single-card entries. Admin sees both cards and is the only person with a card selector (all cards, VA, VL); VA and VL stay restricted to their card, unknown or shared addresses gain nothing, and global invoice assignment conflicts still apply across cards. `build_release.py --internal` ships the owner's real `card_users.json` (folder from the git-ignored `private/internal-config.txt`, or `--internal-config`) as `Konfiguration/card_users.json` under its own build ID; a missing file, a placeholder or a missing card ending stops the build. The first start installs it into the profile; an existing local file is never overwritten. Übersicht was merged into Zahlungen (start view, one „Belege abrufen“; coverage details under „ⓘ Details“). The header shows the logo reduced directly from the SVG grid to 15 × 14 pixels with a petrol row above and below (9 rows), the title centered beside it and the user on the right; below 72 columns the header stays one line without the logo.

Acceptance on the isolated profile copy with real statements and injected addresses (no OAuth impersonation, no downloads), October 2026: VA 12 payments only on …8292 (4 found / 7 to review / 1 unassigned), VL 33 only on …5384 (7 / 12 / 14), Admin 45 = VA + VL with identical statuses and invoices, no invoice assigned twice, card filters reproduce the per-person numbers; an unknown address sees 0 payments. Fresh installation initialized the packaged file; an update kept the local file. Statements, assignments and archive of the copy unchanged. Known trade-off: at 80 × 24 the larger header leaves about four table rows.

## Personal monthly view — 16 December 2026

Owner-accepted. One person per view: VA and VL see their own card, Drive folder, receipts, reconciliation and ZIP; Admin chooses VA or VL under Einstellungen („Angemeldet als Admin · Ansicht VA“), no card filter in Zahlungen. Payment table: Datum (TT.MM.JJ), Händler, Betrag, Belege (Gmail / Drive / Import / – / Abruf offen), Status; above it the compact statement status or the missing-statement notice with „Abrechnung importieren“. Rechnungen lists the selected month's receipts and neighbouring-month ones only when they concern a shown payment. Screenshots at 120 × 40 and 80 × 24 for VA, VL, Admin and a missing statement were reviewed by the owner.

## Monthly service-level view — 17 December 2026

Owner-accepted. Statuses Gefunden / Fehlt / Abruf offen / Nicht zugeordnet / Zu prüfen; the „Belege“ column shows the number and source of the month's receipts of the service (e.g. „4 Drive“); the payment detail lists all of them with „Beleg öffnen“, exact assignment is optional. Rechnungen shows the month's receipts with their month and „Genau zugeordnet“. ⓘ Details explains the month rule.

## Simplified settings and statement workflow — 17 December 2026

Owner-accepted. Settings: Darstellung (Hell/Dunkel), Gmail-Konto with „Gmail anmelden“, Google-Drive-Ordner with „Link speichern“/„Drive anmelden“, Person (Admin only). Header: Gmail address and period. No missing-statement warning before „Belege abrufen“.

## Receipt interaction and annual inventory — 17 December 2026

Accepted by the owner. Double-click opens receipt PDFs; single click selects only. Startup and navigation do not collect or reconcile. „Ganzes Jahr“ is a receipt inventory without card reconciliation. Real Windows mouse interaction is still unverified (desktop locked); simulated Textual mouse events are not a substitute.

## Month switch and existing receipts — 17 December 2026

Accepted by the owner. No stale rows during a period change (loading line instead). Stored receipts are found regardless of collection coverage and stay visible after a failed collection.

## Archive-based receipt availability — 17 December 2026

Accepted by the owner. Webflow VA August 2026 (both invoices) is „Gefunden“ at start without collection; month folder copies are no longer needed for reconciliation or ZIP export.

## Period selection and collection status — 17 December 2026

Accepted by the owner. The period bar is labelled „Zeitraum“; „Belege abrufen“ carries the note „Gmail und Google Drive nach neuen Belegen durchsuchen.“ (three short lines below 110 columns). „Bereit“ is replaced by state-based messages: stored data shown, never collected, collecting, updated (only when Gmail and Drive completed for every month), incomplete. Messages reset on period and person changes; no extra rows, the table keeps its height.
