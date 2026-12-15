# Central vendor catalog

The source of truth is src/goco/models/vendors/catalog.py.

- SERVICES records account identity, search aliases, delivery evidence, live-test
  status, optional API capability and a note describing outstanding work.
- COMPANY_NAMES supplies issuer aliases for PDF company recognition.
- FILENAME_SHAPES supplies the confirmed full-filename patterns used by Gmail
  recognition. Receipt suffix precedence remains in the generic matcher.
- UNCONFIGURED_SERVICES records service identities still missing.
- TEMPLATE_SETTINGS supplies the first-start manager template settings.

To change a provider, edit the catalog and run:

    .\.venv\Scripts\python.exe packaging/generate_catalog.py

This regenerates config/manager.example.json and only the marked coverage
section in README.md. Other README sections are preserved. Validate without
writing with:

    .\.venv\Scripts\python.exe packaging/generate_catalog.py --check

Tests check that generated files match the catalog, account IDs are unique,
statuses are known and the existing recognition behavior still works.
The release command refuses stale outputs. The manager scope is exactly the
38 distinct service rows in Zustellwege und Quellen (2026-11-05), plus Google
and Microsoft company fallback accounts. Repeated PRM and t3n evidence counts
once. Sales Navigator and Teams are group headings rather than separate
service rows in this source.

Thirteen previously added providers from the broader file inventory were
retired from the manager template. On a persistent-profile upgrade, prior
auto-generated accounts for these providers are removed from collection.
Original documents, mailbox identities, credentials and explicit custom account
IDs are preserved. The retired list exists only to migrate previous profiles.
It does not provision additional providers.

The catalog is Python data shipped with the application on both platforms.
The manager does not edit it. Personal mailbox addresses, OAuth clients and
tokens remain in their separate user profiles. Existing profile customizations
are preserved. The profile upgrade logic adds newly shipped services to each
mailbox, but it does not overwrite existing user-defined search aliases.

Delivery evidence and live acceptance are separate fields. An entry with pending
validation can be searched and locally tested, but does not claim successful
vendor retrieval. API presence does not establish credentials or eligibility.

Engineering roadmap: steps 1 (versioned releases), 2 (central catalog),
3 (actionable skipped-PDF details) and 4 (per-mailbox login failure isolation)
and 5 (PDF extraction time limits) are implemented. Native Mac acceptance and live company-mailbox acceptance remain pending.
