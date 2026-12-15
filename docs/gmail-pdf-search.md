# Gmail PDF search by vendor name

Gmail accounts find invoice PDFs by the account's `product` name and optional `search_aliases`. Per vendor, the account, the mailbox and the search names are enough. Invoice numbers, exact file names and delivery days are not configuration fields.

```json
{
  "id": "anthropic-claude",
  "vendor_id": "anthropic",
  "product": "Claude",
  "owner_id": "person1",
  "collection": "gmail",
  "mailbox_id": "billing-mail",
  "search_aliases": ["Anthropic"]
}
```

A search name needs at least two letters or digits. It must not contain double quotes or backslashes, and is at most 64 characters long. Names match whole words, ignoring case and punctuation between words: `Make.com` matches `billing@make.com`, but `Claude` does not match `Claudette`.

Avoid common words as aliases. `Make` would match "make sure", for example; use `Make.com` instead. A product name that is a common word, such as `Motion`, is still searched. Watch its first runs for review cases.

## How a run decides

1. **Gmail preselection.** Two bundled search families per mailbox cover the requested month, both with the selected accounts' product names and search aliases: messages with a PDF attachment, and messages with an invoice word (Invoice, Receipt, Rechnung, Quittung, Gutschrift and the other feature words below) for invoice mails that carry only a link. Long name lists are split into several queries. All result pages are read, and each message is handled once, even if several queries or both families return it.
2. **Local re-check per PDF.** The vendor is taken from the attachment's file name first, then the sender and subject, and only then the message text. A lower source is used only when the higher ones name no vendor. A receipt sent through Stripe is therefore assigned when the vendor appears in the subject, the file name or the message text. All name-search accounts of the mailbox take part in this check, so an ambiguous PDF is detected even when only one account is selected.
3. **Invoice feature per PDF.** The file name decides the document type:
   - `invoice`: Invoice, Rechnung
   - `receipt`: Receipt, Zahlungsbeleg, Zahlungsbestätigung, Quittung
   - `credit_note`: Credit note, Credit memo, Gutschrift

   A vendor name alone is not enough to store a PDF.
4. **Confirmed file name patterns.** Some original attachments name neither an invoice word nor the configured product, for example `97300_PRM GmbH_ZUZPQVRC-0010.pdf`. Their stable name shapes are declared once in `goco/models/integrations/mail/filename_patterns.py`, with vendor and document type; the configuration does not change. The whole file name must match, case is ignored, the `97300_` prefix is optional and invoice numbers or IDs match by shape only. The `_Zahlungsbeleg` patterns are checked before the general invoice patterns.

   | Shape (examples) | Vendor | Type |
   |---|---|---|
   | `[97300_]Anthropic_<8 chars>-<number>[_Zahlungsbeleg].pdf` | anthropic | invoice / receipt |
   | `[97300_]ElevenLabs_<8 chars>-<number>[_Zahlungsbeleg].pdf` | elevenlabs | invoice / receipt |
   | `[97300_]LinkedIn_P<number>[_Zahlungsbeleg].pdf` | linkedin | invoice / receipt |
   | `[97300_]OpenAI_<8 chars>-<number>[_Zahlungsbeleg].pdf` | openai | invoice / receipt |
   | `[97300_]PRM GmbH_<8 chars>-<number>[_Zahlungsbeleg].pdf` | prm | invoice / receipt |
   | `[97300_]Webflow-in_<ID>[_Zahlungsbeleg].pdf` | webflow | invoice / receipt |

   A pattern assigns only accounts of the mailbox whose `vendor_id` is the pattern's vendor or whose product or alias names it (`LinkedIn Premium` for LinkedIn). Several such accounts, another configured vendor in the same file name, or a credit-note mail (Gutschrift, credit note) for an invoice or receipt name give `ambiguous_vendor` or `document_type_unclear` for review. Without a matching account the pattern has no effect. The pattern names (also `PRM GmbH` and `PRM`) are added to the PDF preselection query. Whether Gmail's `filename:` search splits names at underscores is not confirmed; check the first dry run for a known month.

| Situation | Result |
|---|---|
| One vendor and one document type | Stored with that type. An invoice and a receipt in one message become two documents. |
| Several vendors | `review_required` / `ambiguous_vendor` for each vendor concerned |
| Type words only in subject or text, or several types in the file name | `review_required` / `document_type_unclear` |
| No invoice feature anywhere, such as a support e-mail with a PDF | `skipped` / `no_invoice_feature`; not stored |

Stored PDFs use the existing Gmail attachment download, file checks, storage and duplicate detection. A new PDF is reported as `review_required` / `metadata_unverified` until its dates and amounts are verified. The same bytes for the same account and type are reported as `duplicate`. Review cases get a `review_id`; the review record names the message and attachment.

## Document links in mails without PDF

Some vendors send invoice mails without a PDF attachment and link to the document instead. A message is checked for document links only when none of its PDFs is an invoice candidate; a mail with an invoice PDF is handled by the attachment path alone.

1. **Links.** Links are taken from HTML anchors (link text, `aria-label`, image `alt`) and from URLs in the plain-text part. For a short anchor such as "here", the words in front of it count too ("You can find your receipt *here*").
2. **Document link or not.** A link is a document link when its text names a download, for example `receipt here`, `Download invoice`, `Download receipt`, `View invoice`, `Rechnung herunterladen`, `Beleg herunterladen`, or an invoice word with an action word (download, view, here, herunterladen, ansehen, PDF), or when the link path ends in `.pdf`. Link texts about settings, account, billing settings, Abrechnungseinstellungen, Konto, manage/verwalten, preferences, unsubscribe, help or support are never document links, even when they mention invoices.
3. **Vendor and type.** The vendor comes from sender and subject, then from the message text, with the same names and the same ambiguity rules as for PDFs. The type comes from the link text, then from a `.pdf` file name sent by the server, then from subject and text.
4. **Download.** The shared downloader (`goco/models/integrations/download.py`) accepts only HTTPS on the default port without user name or password, follows at most 5 redirects and checks each target again, uses 10 s connect and 30 s read timeouts plus a 120 s limit per link and the configured `max_bytes`. It resolves every host first and refuses loopback, private, link-local, shared, reserved and multicast addresses; the connection checks the actual peer address again. It sends no cookies or credentials, ignores proxy environment variables, and the bytes must pass the existing PDF check.
5. **Storage.** A PDF is stored through the existing storage with its file checks and duplicate detection, normally as `review_required` / `metadata_unverified`. A link that was stored before is not called again on later runs; the run reports `duplicate`, even if the link has expired meanwhile.

| Situation | Result |
|---|---|
| One document link, one vendor | PDF downloaded and stored with its type |
| Invoice link and receipt link in one mail | Two documents |
| Several links that could be the same document | `review_required` / `ambiguous_document_link`; nothing is called |
| Several vendors | `review_required` / `ambiguous_vendor` |
| PDF downloaded, type unclear | Stored as `unknown`, `review_required` / `document_type_unclear` (kept because links expire) |
| Login page, 401 or 403 | `review_required` / `link_login_required` |
| 404, 410 or a page saying the link expired | `review_required` / `link_expired` |
| Other HTML page | `review_required` / `link_html_page` |
| Not a PDF, too large, too many redirects | `link_not_pdf`, `link_too_large`, `link_too_many_redirects` |
| Not HTTPS, redirect to plain HTTP | `link_url_rejected`, `link_redirect_rejected` |
| Local or private network target | `link_blocked_address`; no connection to it |
| Timeout, server error, host not found | `link_timeout`, `link_unavailable`, `link_unreachable`, `link_download_failed` |
| Invoice words, but no PDF and no document link (for example only a billing-settings link) | `skipped` / `no_document_link` |

**Provenance and tokens.** Document links often contain private access tokens. The full URL is never stored or printed. A stored document's source and a review record contain `method: gmail_link`, the mailbox and Gmail message ID, `link_id` (a SHA-256 based hash of the full URL) and `link`, a redacted form with host and plain path words only, for example `https://billing.example.test/r/*/pdf?*`. The original link stays in the Gmail message. CLI text and JSON output show reason codes only; downloader errors never contain the URL.

### Figma: not confirmed yet

So far it is only known that Figma invoice mails have no PDF attachment, name invoice ID, period, seats and total, and contain a "receipt here" link plus a separate link to the billing settings. No real link example is available. The tool therefore assumes no Figma domain and no URL structure: a Figma account is configured like any other Gmail account (`"product": "Figma"`), the "receipt here" link is chosen by its text and the billing-settings link is ignored. Whether the link leads directly to a PDF, to a login page or to an HTML receipt is unknown. Until a real example has been checked, treat the Figma integration as unconfirmed: run a dry run first (it reports `dry_run_potential_link_receipt` without calling the link), then check the first real run's result and review cases.

## Output

Text output shows one line per selected account, followed by the individual outcomes:

```text
Collection: {"duplicate": 2}
anthropic-claude | ok | saved=0 (metadata review 0) duplicate=2 review=0 skipped=0
calendly | ok, no matches | saved=0 (metadata review 0) duplicate=0 review=0 skipped=0
aws | FAILED (gmail_access_denied) | saved=0 (metadata review 0) duplicate=0 review=0 skipped=0
```

- `ok, no matches` means the search succeeded and found nothing for that account.
- `FAILED` or `LOGIN REQUIRED` means the retrieval itself failed, and the command exits with code 1.
- `--format json` includes the same data under `accounts`.

## Dry run

A dry run reads message structure and text to make the same per-PDF decisions. Instead of storing, it reports `dry_run_potential_invoice` (or another type). It never downloads or decodes attachment contents, writes nothing and does not refresh the Gmail token. Document links are recognized and reported as `dry_run_potential_link_receipt` (or another type, `..._unclear` without one), but link targets are never called.

## Portal link notifications

Link notifications, such as Google Ads "billing documents are available", carry no PDF. They keep an explicit rule with `"purpose": "link_notice"` and the existing sender, recipient and subject fields. A matching message becomes `manual_required` / `no_supported_attachment` with a review record, as before. Accounts with such a rule do not take part in the name search, and `search_aliases` are rejected on them.

## Migrating old attachment rules

Earlier configurations collected PDFs through sender rules. Configuration loading now stops with an error for every rule without `purpose`, so the behavior never changes silently:

```text
rules[0]: rules no longer collect PDF attachments; delete this rule and let the account search by product and search_aliases, or set "purpose": "link_notice" if it only flags portal link e-mails
```

For each such rule:

1. **PDF attachment rule:** delete it. Check the account's `product` and add `search_aliases` if the vendor appears under another name, for example in the sender name or domain.
2. **Link notification rule:** add `"purpose": "link_notice"`.
3. Run `config validate`, then a dry run for a known month. Compare the reported documents with the earlier results before the first real run.

Documents stored earlier stay as they are. A rerun reports them as duplicates when the new search assigns them to the same account and document type.


## PDF company and service recognition

Real collection reads text from PDF attachments and downloaded link documents using
the same pypdf implementation on Windows and macOS. It does not run OCR. The scan
reads at most 30 pages and 200,000 text characters; unreadable, encrypted and
image-only files retain the existing filename/email decisions.

The issuer is sought near the start of the PDF, before labelled customer details.
Service names are checked separately. Company-only accounts use
`company_only: true` and optional `company_names` aliases, sharing the
`vendor_id` of the service accounts. Exactly one such fallback should exist per
company and mailbox. A known company with no single recognized service is stored
under `documents/<vendor_id>/nicht-zugeordnet/<month-or-unknown>/`.
Its metadata records `service_unassigned: true`, and the collection result
requires review. No invoice dates or amounts are marked verified automatically.
Existing stored documents stay readable.

The manager template includes Google Workspace, Google Cloud/Gemini, Google Ads,
Microsoft Azure and Microsoft Ads as Gmail accounts, plus Google and Microsoft
company-only accounts. API collectors remain available separately. Selecting a
company-only account also scans all PDF attachment messages in the requested month,
so numeric filenames are examined even if Gmail has not indexed their text.
This increases downloaded PDF volume. Dry runs inspect email evidence only and
cannot predict the later PDF-content classification.

Known services retain their normal account folder. Conflicting companies or
document types require review. Company names in customer details alone do not
establish an issuer. Automated issuer recognition remains heuristic and should
be checked on representative real documents.


## Monthly output and PDF repair diagnostics

Every real collect run publishes the documents it saved or found as duplicates
under storage_root/YYYY-MM/vendor/service. The month is the requested collection
month. These are byte-identical output copies without metadata sidecars, so they
do not create additional invoice records. Existing archive paths remain valid.
Files are published atomically; an output failure is reported as
monthly_output_failed and a repeated run retries the copy.

PDF text extraction accepts recoverable format irregularities. Diagnostics from
pypdf child loggers are scoped away from the interactive console. Truly unreadable
PDFs retain the existing filename/email recognition and review behavior.


## Skipped document details

Text collection output and the interactive Windows/Mac interface show a separate
list of skipped PDFs and billing emails. Each available entry includes original
attachment filename, configured mailbox address, subject, sender, the reason
and a Gmail message reference. A message without a recognizable attachment or
document link is explicitly described as such.

The machine-readable outcome has an optional details object with filename,
mailbox_id, mailbox_address, message_id, attachment_id, subject and sender.
The same details are retained in the existing runs/<run-id>.json protocol.
Older runs without details remain readable and display a missing-details note.
Dry runs provide the details in their output and continue to write no records.
Skipped items do not create review tasks or store PDF copies.

The Gmail reference selects the configured account and message. Opening it still
requires access to that account in the browser. Control characters in displayed
filenames, headers and identifiers are neutralized; identifiers in URLs are
encoded. Original PDF bytes and collection decisions are unaffected.

These diagnostics improve traceability. Mailbox login isolation is described
below. PDF extraction uses the time limit described below.


## Mailbox login isolation

The interactive preflight attempts authentication independently for every configured
Gmail mailbox. A failed consent, missing OAuth client, mismatched identity or vault
error is passed to the runner as a mailbox-scoped error. That mailbox is not retried
again in the same run. Each selected account belonging to it gets auth_required
with the actual reason, and unsuccessful coverage. Other mailboxes continue.

The summary and persisted run include successful collection and mailbox failures
together. Exit status is nonzero if any mailbox failed. Explicit KeyboardInterrupt
still cancels the run. The ordinary collect CLI already handles mailbox errors
inside the runner and now also preserves the specific authentication reason.


## PDF extraction time limit

Each PDF text extraction runs in a separate Python worker on Windows and macOS.
The parent sends the PDF over a pipe and allows ten seconds for worker startup,
parsing and text extraction. At the deadline it kills and reaps the worker.
A parser crash or invalid worker response is reported separately. No temporary
PDF file is written. Windows workers do not open extra console windows.

The existing 25 MiB input, page, decompressed-stream and extracted-text limits
remain. This is a wall-clock limit, not a strict operating-system memory quota.
A PDF can still consume significant memory inside its isolated worker before
the deadline. Worker startup is included in the ten seconds.

For a timed-out PDF that can be associated with an account, collection records
pdf_text_timeout as a review case with the filename and Gmail reference. It
does not automatically accept that PDF based only on its earlier filename match.
Other attachments and mailboxes continue. A timeout does not establish successful
coverage for the affected account. A document without vendor evidence cannot be
assigned to an arbitrary account. The original email remains the retry source.
Linked PDFs follow the same timeout decision and can be retrieved manually
using the original billing email. A later rerun retries the extraction.

Dry runs continue to skip PDF downloads and text extraction. KeyboardInterrupt
kills any active PDF worker and propagates cancellation to the collection flow.
Native Apple-silicon process launch and termination still require a Mac test.
