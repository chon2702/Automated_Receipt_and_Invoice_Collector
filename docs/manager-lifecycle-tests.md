# Simulated manager installation and restarts

Run from the project root on Windows:

    .\.venv\Scripts\python.exe -m pytest -q tests/test_manager_lifecycle.py

The test enters through the real CLI start command with line-based console input.
It uses a temporary installation directory, a temporary user profile and a
file-backed simulated operating-system credential store. It replaces only
Google browser consent, Gmail transport and the credential backend.
The actual OAuth client loading, scope checks, credential serialization and reuse,
profile management, collection, isolated PDF worker, metadata/index writes,
monthly output, run protocols and duplicate detection execute normally.

The full catalog has one synthetic text-PDF invoice for each of its 38 service
entries and two company fallback entries. Names are deliberately numeric to
exercise PDF text classification. The test checks the source message, company,
exact service identity, document type, fallback state and monthly PDF output.

The lifecycle covers:
1. First start with no OAuth file: save the entered address, show a specific error,
   persist no token, save no document.
2. Place the client JSON next to the package template and restart: copy the client
   to the profile, simulate read-only Google consent, persist credentials in the
   simulated vault, and collect every expected fixture once.
3. Restart: show the saved address, reuse the authorization without new consent,
   report all 40 PDFs as duplicates, and keep the document count unchanged.
4. Start from a replacement package directory: reuse the same user profile.
5. Add another mailbox through the real interactive menu: provision all 40
   accounts for it, authorize it independently, and handle an empty mailbox as
   a successful scan with no matches.

Queries return paginated results and overlapping hits. The local Gmail evaluator
checks the requested date window and relevant search terms against headers,
filenames and simulated PDF indexing. An out-of-month message must not be stored.
This evaluator is an approximation of the query behavior exercised here, not an
implementation of Google's full search grammar.

This test does not establish how a real vendor delivers documents or how Gmail
indexes every real PDF. A provider whose real email links to an authenticated
portal still needs that integration and live acceptance. Creating a synthetic
PDF attachment for Figma or Meta verifies the generic attachment path, not their
documented portal/link flows. The test does not open a real browser, contact
Google, read real credentials or simulate macOS Gatekeeper and Keychain behavior.

The simulation exposed a company/service resolution defect: companies with one
configured service could be marked ambiguous when product and company names
were identical. The classifier now selects that sole configured service when
the issuer is recognized. Companies with competing service identities retain
their normal ambiguity/fallback handling.
