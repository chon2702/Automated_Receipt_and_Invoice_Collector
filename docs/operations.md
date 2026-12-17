# Setup and operations

## Deployment boundary

Use Python 3.12 or newer on one Windows workstation. Keep the program, local state and OAuth client registration on that workstation; use an approved shared folder only for original documents, sidecars and portable run records. A local-only folder works for testing but does not meet accounting access requirements.

One workstation writes; accounting users may read. The writer lock protects the local state directory, not multiple PCs or distributed cloud sync. Configure folder permissions and backup externally. Confirm remote sync separately if using a Drive/OneDrive sync folder. This collector is not a legal archiving or retention-policy system.

The environment in the project directory has been installed. `requirements-lock.txt` records versions used for this implementation's local tests, including test dependencies. Recheck current supported dependencies before future upgrades. Use `python -m pip` from `.venv` rather than a global pip command.

## Configuration

Copy `config/example.json` to `private/config.json`. Its paths are relative to the file: for example `storage_root: "documents"` and `state_dir: "state"` inside `private` are separate siblings. No state or shared-storage paths may overlap. Production configuration, credentials and invoice samples must stay out of version control.

Each account needs stable IDs, an explicit owner, vendor, product and collection method. Card-folder labels from the inventory are labels, not verified owner identities. Separate Google Workspace, Google Ads, Cloud/Gemini and Microsoft/LinkedIn billing products according to actual billing accounts. Keep annual subscriptions annual. Begin with manual accounts, then enable Gmail accounts once their product name and search aliases have been checked against a dry run.

All root fields are required except timezone (`Europe/Berlin`), `max_bytes` (maximum 26214400) and `account_defaults`. `account_defaults` can supply `owner_id`, `collection` and `mailbox_id` for every account. Values written in an account win, and the default mailbox applies only to accounts whose resolved collection is `gmail`. Accounts are validated after the defaults are filled in. For the compact per-manager template, see [Gmail test for the VA and VL managers](manager-gmail-setup.md). Entity IDs are lowercase slugs, maximum 64 characters. Unknown fields are rejected. Refer to the specification for exact fields; the application gives a field path for invalid configuration.

A synthetic Gmail configuration fragment (add these entries to the existing arrays):

```json
{
  "mailboxes": [{
    "id": "billing-mail",
    "address": "billing@example.test",
    "oauth_client_file": "oauth-client.json",
    "secret_ref": "goco-billing-mail"
  }],
  "accounts": [{
    "id": "example-subscription",
    "vendor_id": "example-vendor",
    "product": "Example subscription",
    "owner_id": "person1",
    "collection": "gmail",
    "mailbox_id": "billing-mail",
    "search_aliases": ["Example Vendor"]
  }]
}
```

This is a fragment, not a complete config. Gmail accounts find invoice PDFs by `product` and `search_aliases`; see [Gmail PDF search by vendor name](gmail-pdf-search.md) for matching, review cases and the migration of old sender rules. Configure all vendors of a mailbox so vendor ambiguity can be detected, even when selecting just one account. Names route PDFs; they do not prove authenticity. Rules remain only for portal link notifications and need `"purpose": "link_notice"`.

## Company Gmail authorization

1. Company administrator registers an internal installed/desktop OAuth client in an approved Google Cloud project, enables Gmail API and configures allowed users/consent according to company policy. External/testing registrations can have different token lifetimes; confirm before scheduling anything.
2. Keep the downloaded desktop client JSON outside shared document storage and outside version control; reference its path in the mailbox config. Do not paste tokens or client secrets into chat.
3. Validate configuration, then run `goco --config private/config.json auth login --mailbox billing-mail` using the local `.venv` executable. The command opens normal browser consent and verifies the actual Gmail profile against the configured address.
4. Refresh credentials stay in Windows Credential Manager (on a Mac: the login Keychain) under service `goco-autoinvoices` and the configured `secret_ref`. There is no file-token fallback. Each mailbox uses a distinct reference. Do not reuse references for different users.

The scope is `gmail.readonly`; it reads the authorized mailbox, not just selected messages. No domain-wide delegation. The program never marks messages read, moves/deletes messages or sends mail. An expired/revoked login produces `auth_required`. Repeat explicit login when consent or permissions need repair. To revoke access, use the Google account's connected-app controls and remove the matching Windows credential entry; the tool does not revoke grants automatically.

Transport uses google-auth and installed-app OAuth with requests against documented Gmail endpoints. Requests use `(10, 30)` connect/read seconds, three attempts maximum for transient reads, bounded waits, and no automatic credential refresh during dry run. No signed email links are followed.

Official references checked for this implementation on 5 November 2026:

- [Gmail Python quickstart and setup](https://developers.google.com/workspace/gmail/api/quickstart/python)
- [OAuth scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)
- [Message listing and pagination](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list)
- [Message retrieval and metadata mode](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/get)
- [Attachment retrieval](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages.attachments/get)
- [google-auth requests transport](https://google-auth.readthedocs.io/en/latest/reference/google.auth.transport.requests.html)

## Collect and import

Commands below assume `goco` means `.\.venv\Scripts\goco.exe`. `--config` can appear before or after the subcommand.

```powershell
goco --config private/config.json collect --all --month 2026-10 --dry-run --format json
goco --config private/config.json collect --owner person1 --month 2026-10
goco --config private/config.json collect --account example-subscription --month 2026-10
goco --config private/config.json import C:\Invoices\invoice.pdf --account example-subscription --type invoice --period-start 2026-10-01 --period-end 2026-10-31 --issue-date 2026-11-03 --invoice-id INV-123 --amount 49.00 --currency EUR
```

Exactly one collect selector is required (`--all`, `--service`, `--owner`, `--account`). Selected month is message receipt time in the configured timezone. November-issued invoices for October service may arrive in November; scan both months when applicable. Reruns rescan and deduplicate.

For link-notice rules, dry run retrieves message metadata only and shows potential message-level matches. For name-searched accounts it also reads message structure and text and reports the per-PDF decision; attachment contents are never downloaded. Document links in mails without PDF are recognized but never called. It does not create data/state, refresh tokens or save run reports. If the access token is expired, log in outside dry run first.

PDF/XML originals are preserved unchanged. File content has basic type/security checks, not full invoice authenticity or accounting validation. Maximum file size is 25 MiB and can be lowered by configuration. `.eml` can be manually preserved only with `--type unknown`; the message does not become an invoice or automatically extract its attachments. Import an actual attachment separately when needed.

## Month or year in one action (Gmail and Google Drive)

`goco collect-period 2026-11` collects one month, `goco collect-period 2026` the whole year up to the
current month. The interactive start offers the last twelve months and the current and previous year.
Gmail (all mailboxes, month by month through the existing Runner) and every configured Google Drive
folder (`DriveCollector`) run concurrently in one process under the existing writer lock. Both use the
same classifier and `DocumentStore`; the store serializes its duplicate check and the write of a new
original, so a receipt both sources find at the same moment is stored once with two sources. A failing
source (sign-in, network, folder access) is reported in the summary and the other source finishes.

Period selection uses source times only: Gmail receipt time, Drive upload or change time
(`createdTime`/`modifiedTime`). Neither becomes an invoice date. Drive files outside the period are
counted, not downloaded; Drive files without a usable time are still checked and counted as
"Zeitraum unbekannt". Drive receipts are copied into `<archive>/<YYYY-MM>/` by their Drive month, like
Gmail receipts by receipt month. The summary lists each source (new originals, already archived,
review, not a receipt, errors) and a total of distinct new originals. No browser opens for
`collect-period`; the interactive start signs in where needed. `drive collect` and `collect` remain.

### Card statement check (`bank-check`)

`goco bank-check 2026-10 <PDF> [<PDF> …]` (or a year) reads BW-Bank/LBBW CorporateWorld Mastercard
statements locally with the existing PDF text extraction; nothing is stored, uploaded or downloaded.
Each statement must reconcile exactly (Decimal): old balance + credits + expenses = new balance, the
expense rows plus foreign transaction fees equal "Ausgaben", the credit rows equal "Gutschriften".
Otherwise, or for unreadable, encrypted, text-free or other formats, no comparison is shown. Repeated
statements (same bytes, or same card, period and rows) count once; overlapping periods of one card
with different rows are refused. Expenses are selected by booking date and assigned to a provider
via the catalog search names (one provider, none = unknown, several = ambiguous; never a single
service). Receipts are counted per provider from the monthly collection folders (source-based
period), so the period must have been collected first. Fees are not service payments. Counts are
review hints only; no payment is matched to an invoice. Girokonto statements are not supported.

### Automatic card comparison in `collect-period`

Drive files whose name starts with `Kreditkartenabrechnung` are statement candidates, never receipts:
they get no service folder, no receipt count and no ZIP entry. Each is validated with the statement
parser; valid ones are kept as `<archive>/kartenabrechnungen/Karte-<last4>_<start>_<end>_<hash>.pdf`
and remembered in the Drive state by file version and parser version, so unchanged statements are not
downloaded again (a newer parser re-reads the kept copy). Invalid ones are listed with their reason.
After Gmail and Drive finish, statements whose own period (from the content, not the file name or
upload date) touches the selected month or year are compared like `bank-check`. Every card seen in a
valid statement gets its uncovered days reported. Missing coverage, unreadable statements or a failed
comparison are shown separately and never change the collection result or exit code. Newer statements
print the card number, older ones only the card account number; both end in the same four digits.

### Missing card statements

After the comparison, each card that is expected in the period must be covered on every day. A
card is expected from its first kept statement until 184 days after its latest one, so cards that
stopped long ago, or did not exist yet, are never asked for. Missing days are shown per card
("Kreditkartenabrechnung fehlt", last four digits and the Drive folder name if known) with three
ways forward: put the PDF in the Drive folder (found by the next collection, or at once with
`goco reconcile-period <period> --drive`), give a local file with
`goco reconcile-period <period> --statement <PDF>`, or skip. `reconcile-period` never collects
receipts; it validates local statements with the same parser and keeps them next to the Drive ones
(`kartenabrechnungen/`, named by card and period). A statement already kept from either source is a
duplicate; another statement for days already covered is refused. While coverage is missing,
receipts without a detected payment are listed as "Zahlung nicht prüfbar", never as unpaid. The
interactive start asks after the result; unattended runs only print the warning and keep their exit
code.

### Summary counting and ZIP export

Each file or message counts once: a mailbox-level Gmail failure is one error, listed with the number of
affected services and its error class (and OS error number); exception messages are not stored, since
they can contain URLs, paths or search terms. Checked non-receipt PDFs are counted for Gmail and Drive.
Unchanged Drive files are not downloaded again and count under their earlier result (archived, review,
not a receipt); the Drive line shows downloads and reused results separately.

`goco export-period 2026-11` (or `2026`) writes `<archive>/exports/Belege-<period>.zip` from the
monthly collection folders without any download; `collect-period … --zip` collects first. The ZIP holds
the exact archived originals under `<vendor>/<service>/`, each original once (by document and by
content hash, also across months), plus `LIESMICH.txt` stating that the period is the e-mail receipt or
Drive upload/change month, not an invoice date. Unrelated PDFs are never in the archive and so never in
the ZIP; Drive files without a time are in no month folder and therefore not in any ZIP. The
interactive start offers "ZIP-Datei erstellen" after a collection.

## Sender-independent receipt collection

Select the mailbox/services and collection month as before. Original providers, forwarded mail, colleagues and private senders use the same per-PDF recognition. Each attachment's filename and readable issuer/service content decide its service; sender rules cannot override that identity or assign every PDF in a mixed email to one provider. A provider name in the email alone is insufficient to save an unrelated document. Known receipt filenames can support no-text PDFs; no OCR is added.

Every usable selected mailbox is searched for PDF attachments within the selected received-time window, without requiring a sender or a vendor name to appear in Gmail's index. Existing optimized searches, pagination and overlapping-hit dedup remain. This can inspect more PDF attachments than the earlier name-only search. Dry run still does not download PDF bytes or write collection state.

Recognized originals go to the existing vendor/service folders and monthly copies. Existing same-account/type/hash duplicates reuse the stored document and retain source provenance. A saved item labelled metadata_unverified is already in its service folder; financial facts are not required for saving. Unknown or ambiguous service identities stay visible in review; `service_unrecognized` means “Beleg erkannt, Dienst nicht eindeutig zugeordnet”. No original is saved into a guessed service, and uncertain scan coverage remains explicit. A3 financial extraction/field verification is deferred.

## Structural PDF admission (A2)

New PDF originals are inspected locally with the existing isolated pypdf worker before publication. This applies to manual import, Gmail attachments (including forwards and configured-rule paths), direct PDF links and vendor downloads. Structurally accessible text, scanned and blank PDFs remain eligible when the existing identity/type evidence suffices. Detected recoveries produce visible structural review; original bytes are never repaired or normalized. Structural accessibility is not PDF conformance, receipt authenticity, financial correctness or field-level verification. No OCR is performed.

New header-only, zero-page or structurally unreadable PDFs are blocked. Encrypted PDFs, including empty-user-password encryption, are unsupported/not assessed, not declared corrupt. Invalid/unsupported candidates require review; timeout, unexpected parser exception, resource failure and worker failure are failed acquisitions. Other candidates continue where safe. Blocked candidates have no stored document ID and do not increase saved counts. Affected Gmail coverage is incomplete; zero-target or ambiguous multi-account failures retain one source-level review/failure with candidate account references, never ownership chosen by list order; every affected selected account becomes incomplete while unrelated accounts remain independent. Vendor APIs do not create Gmail coverage.

A successful acquisition with structural warnings is distinct from financial metadata review. Collection JSON includes bounded `details.pdf_validation` without extracted text; account summaries add `structural_review` only when nonzero, preserving the old shape otherwise. A stored item can need both structural and metadata review. Review source files are private diagnostics, not another document store. No rejected PDF bytes are quarantined: manual inputs and remote sources remain untouched, and transient downloaded bytes are discarded. **An expired source link may prevent later recovery.**

Limits: 25 MiB input (or the configured smaller limit), 10-second whole-worker deadline, 1,000 structural pages, 30 extraction pages, 200,000 text characters, 2 MiB response, 16 distinct safe diagnostic codes with event count/truncation, and 16 cached assessments per collection operation. Text limits are independent of page-tree accessibility. Exceeded structural/resource budgets are inconclusive, not corruption. Response-size exhaustion fails safely rather than accepting a partial protocol message. Windows creates the worker suspended/hidden with atomic STARTUPINFOEX Job Object membership (512 MiB process memory, kill-on-close), then resumes the owned initial thread and releases input. Only the three explicitly listed stdio handles are inherited, never the job handle. Unsupported atomic startup fails closed. Guard setup failure blocks assessment. The Job Object is resource/lifecycle protection, not a full security sandbox. Other platforms retain the bounded pipe/deadline behavior; the Windows memory guarantee is not claimed for them.

The text compatibility wrapper retains `PdfTextError`/legacy reason codes for text-only callers; ingestion uses typed structural outcomes. Existing CLI exit semantics remain: collect returns 1 for failed/auth-required/interrupted runs and 0 for review-only runs; manual import keeps the existing safe validation-error exit. A2 does not convert structural review into field verification or alter accounting dates/obligation evaluation.

Ordinary archive reads, status, verification, index rebuild and export retain their existing original/hash/metadata checks and do not run the structural parser. Existing records default conceptually to not assessed; no sidecar/schema migration or automatic backfill occurs. An exact managed account/type/hash duplicate can be reused after integrity checks without certifying the old PDF. Assessment cache entries bind SHA, size, parser version and policy, contain no original bytes, are bounded, and are cleared when the operation ends; transient failures are not cached.

A2-R corrections await independent re-review and explicit owner acceptance. Resource and lifecycle behavior is verified in the Windows development runtime, including nested jobs, memory denial, cancellation, timeout, invalid/oversized IPC and guarded-parent death. Existing release artifacts were neither modified nor rebuilt. Standalone packaged-runtime acceptance remains deferred to a separately authorized release validation; do not infer it from development tests.

## Review and obligations

Collection outcomes: `saved`, `duplicate`, `review_required`, `manual_required`, `skipped`, `auth_required`, `failed`. Text output starts with one line per selected account (saved, duplicates, review cases, skipped) and separates `ok, no matches` from a failed retrieval. A Gmail attachment normally requires metadata review because the app does not guess invoice dates, service periods or amounts. `status --format json` and text status list document IDs and relative paths.

```powershell
goco --config private/config.json document verify --id DOCUMENT-UUID --type invoice --period-start 2026-10-01 --period-end 2026-10-31 --reviewed-by Accounting
```

Add `--issue-date`, `--invoice-id`, paired `--amount`/`--currency`, or `--expectation ID` if known. Verification updates the sidecar with before/after metadata and reviewer label, retaining original bytes. Account ownership cannot be reassigned. Business-key or type-change duplicate conflicts return review-required; inspect records rather than deleting originals. An initial conflict version remains excluded from automatic satisfaction until resolved by a later supported workflow; release 1 does not silently choose a corrected invoice version.

For link-only, ambiguous or invalid messages, collection prints a safe `review_id`. Open `review/<review_id>.json` in the private storage root to find the mailbox/message/attachment IDs and locate the source in Gmail. For document links the record has `link_id` and a redacted `link` instead of an attachment ID; the full link, which may contain an access token, is only in the Gmail message. These identifiers are kept out of routine collection logs and exported run summaries. Restrict review records to the same authorized staff as original documents.

Configure explicit obligations rather than monthly guesses:

```json
{
  "id": "example-october-invoice",
  "account_id": "example-subscription",
  "required_type": "invoice",
  "period_start": "2026-10-01",
  "period_end": "2026-10-31",
  "due_date": "2026-11-05",
  "grace_days": 3,
  "minimum_count": 1,
  "discovery_start": "2026-11-01",
  "discovery_end": "2026-12-01"
}
```

The received-date discovery interval is optional, end-exclusive, and must reflect a delivery window confirmed by the operator. It is an explicit assumption about completeness. Missing can be declared only after the grace date and successful complete scan coverage of that window, with no unresolved candidate. Only elapsed received days can be certified; a scan during November does not certify all of November. Later overlapping scan failures or disabled-rule runs invalidate that portion until rescanned successfully. Without a verified discovery window, an unsatisfied overdue obligation remains unknown. Known annual terms become annual obligations; archive date ranges alone do not establish ongoing activity.

`status --month` selects obligations by overlapping service period. `satisfied` requires verified account/type/period metadata and sufficient distinct documents. `pending`, `unknown` and `missing` remain separate. A bank statement does not satisfy an invoice obligation. No obligation means completeness is unknown. Exact service-period matching is intentionally conservative; manually verify dates consistent with the actual obligation.

## Reports and recovery

```powershell
goco --config private/config.json status --month 2026-10 --format json
goco --config private/config.json report --month 2026-10 --output private/reports/october-2026.json
goco --config private/config.json index rebuild
```

Monthly document presentation uses the document's recorded `issue_date`, together with the existing document-level `verified` flag. A present valid issue date and `verified: true` are both required; conflicts and unknown document types stay in review. For invoices this is the invoice issue date. For a receipt, credit note or statement it is that document's own explicitly recorded issue date, never an inferred bank payment date. This is the existing metadata verification contract, not independent field-level validation. Verifying a service period without an issue date does not establish monthly document membership.

Source discovery time, email received time, import/retrieval time and collection-folder month never substitute for issue date. An invoice issued in December but forwarded in March is presented in the December issue-month report once its recorded date is verified. The collection may still create a March output copy. Service obligations remain selected by overlapping service period and evaluated against the **full archive**: a November-issued invoice can satisfy an October service obligation without being listed as an October-issued document.

The German text status shows “Belege nach Ausstellungsdatum” for the selected month and a separate “Zur Prüfung” list for the entire archive's unresolved period relevance. Missing/unverified dates, model-representable invalid/ambiguous dates, conflicts and unknown types are not silently hidden or counted as confirmed month members. Persisted malformed metadata or corrupt originals still fail the existing integrity checks; reporting does not repair or rewrite sidecars to make them fit.

JSON remains **report schema version 1**, using additive fields instead of the earlier proposed schema-2 change:

- `documents` and `document_counts` retain their documented **full-archive inventory/metadatum-status** semantics and entry shapes. They are not selected-month membership. Existing obligation, account and run fields remain unchanged.
- `period_documents` is the authoritative document list for selected issue-month presentation.
- `review_documents` contains the archive-wide unresolved queue, with each document's type/path/metadata and `review_reason` (`missing_issue_date`, `invalid_issue_date`, `unverified_issue_date`, `document_conflict` or `unknown_document_type`).
- `document_selection` declares the `issue_date` basis, `legacy_document_flag_with_issue_date` verification basis, inclusive `start_date` / exclusive `end_date_exclusive`, each list's scope and archive-wide run scope. Its counts satisfy `in_period + review_required + out_of_period = archive_total`.

Use the new scoped fields when consuming monthly reports; do not treat the legacy inventory as a month list. Legacy schema-1 reports without these additive fields remain ordinary archive inventories; the text renderer labels them as old reports without month assignment. No historical report/receipt migration is needed. Compatibility is checked against repository consumers and old report shapes; independently maintained consumers that reject additional JSON keys must adopt the additive fields explicitly.

Output must be a new path outside authoritative documents/runs/local-state paths. Reports omit source message IDs and secrets; private sidecars retain provenance. A status read writes nothing; export creates only the requested new report. No original, metadata/history, index, configuration, credential or run record is changed by reporting.

Originals live under `documents/vendor/account/issue-month-or-unknown/uuid/original.ext`, beside `metadata.json`. Metadata verification does not move originals when an issue date becomes known. Runs live under `runs/uuid.json`. Keep all of them in backup, including `review/uuid.json` private review-source records. SQLite is a local cache; `index rebuild` verifies original hashes/sizes and sidecars, builds a temporary index and replaces the old cache only after success. Corruption stops rebuild and leaves the existing cache untouched. Status reads authoritative sidecars, so a published original survives an index-write error.

Staging directories beginning `.stage-` are incomplete and excluded. Investigate them after an interrupted write; do not count or rename them into final records manually. The app leaves them for recovery investigation rather than deleting potentially useful bytes. Restore damaged originals/sidecars from backup and rerun rebuild. Never delete a production index or records as a first troubleshooting step.

A same-account/type/hash duplicate reuses its document UUID and retains unique sources. Equal bytes across accounts remain distinct ownership records. Changed bytes for an existing account/type/invoice ID are preserved as an additional version and flagged for review. This conservative design can require manual conflict resolution; it does not overwrite an original.

Exit `0`: command completed, including review/manual/pending/missing outcomes. Exit `1`: operational failure, missing auth, interruption or partial operational failure. Exit `2`: invalid input/configuration. Routine errors contain safe codes, not raw provider responses. Handle failures per account; successful documents remain saved.
