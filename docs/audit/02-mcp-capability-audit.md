# MCP capability audit

Date: 14 December 2026. Scope and Git baseline: [current system](01-current-system-review.md). This audit distinguishes application integration, host configuration, session exposure, documentation/marketplace claims and successful read-only calls.

## Finding

The receipt application's supposed existing MCP integration could not be substantiated. Searching `src`, `config`, `packaging`, `pyproject.toml`, README and project documentation found no MCP client/server implementation, declared MCP dependency, server configuration or application tool invocation. Existing Gmail and billing APIs are direct Python integrations. “SRC” was clarified by the owner as “source service”, not an MCP server or specific provider.

The Codex host has MCP-related configuration and session tools, but those are distinct from the installed Windows application's dependencies and credentials. Do not design Drive synchronization as though Codex tools were automatically callable by `goco invoice.exe`.

## Configured servers and accessible surfaces

Only server names, transport and non-sensitive configuration keys were inspected from `C:/Users/my_goconut/.codex/config.toml`. Environment values, commands with possible secrets and bearer tokens were not printed or documented.

| Surface | Configured | Exposed/accessible in this session | Read-only verification | Application usage |
|---|---|---|---|---|
| `node_repl` | Enabled, stdio; command/args/env/env_vars/startup timeout keys | `mcp__node_repl__js` present | Successful JS ping returned `read_only_audit_ping`, execution context available | None found |
| `chatcut_desktop` | Enabled, stdio; command/env keys | No corresponding Chatcut tools in current `ALL_TOOLS` inventory | Not verified; config does not prove a running connection | None found |
| Host Codex desktop tools | Session-exposed; not additional servers proven in config | Project/thread/attachment/automation tooling present | Not relevant to receipt retrieval; not invoked to change host state | None found |
| Host ChatGPT Space tools | Session-exposed | Page/Space search/read/attachments and native artifact surfaces | Not used to claim arbitrary Google Drive access | None found |
| Document control | Session-exposed | List sessions and surface command/schema tools | `list_document_sessions({})` returned `executors: []` | None found |
| Google Drive connector | Marketplace available; **not installed** | No Drive search/list/download tools exposed | Plugin lookup and permission check confirmed `status=not_installed` | None found |
| Gmail connector | Marketplace available; **not installed** | No Gmail search/message/attachment tools exposed | Plugin lookup and permission check confirmed `status=not_installed` | None found |
| Browser/computer tools | Session-exposed | Native/browser inspection and interaction possible | No authorized portal session, target folder or provider portal supplied; no receipt retrieval attempted | Not part of packaged application |

This is the bounded host/session inventory, not a claim that no other MCP configurations exist anywhere on the computer. Repository MCP filenames were also searched in `src`, `config`, `packaging` and `private`; none were found. No MCP resources/templates listing was used as a substitute for app discovery.

A snapshot of all deferred/purpose-built session tool names and their one-line descriptions is retained as `tmp/audit-2026-12-14/session-tool-inventory.json`. Native browser/computer surfaces are separately described above. None of these host-exposed tools is thereby a packaged application dependency.

## Relevant exposed operations and actual calls

Exact read-only capability calls made:

| Call | Observed result / interpretation |
|---|---|
| `plugin_management.search_plugins({query: "Google Drive Gmail", limit: 5})` | Google Drive and Gmail available but both `installed=false`; marketplace `ENABLED` means availability, not connected credentials |
| `plugin_management.get_app_permissions({app_id:"google-drive"})` | `not_installed`; no granted connection scopes established |
| `plugin_management.get_app_permissions({app_id:"gmail"})` | `not_installed`; no granted connection scopes established |
| `node_repl.js` with a context-only ping | Successful; proves that execution tool, not Google authorization or file-download capability |
| `codex_document_control.list_document_sessions({})` | No connected document sessions |

Google Drive and Gmail were suggested through the supported connection workflow. A suggestion did not install, connect or grant scopes. No settings/permissions were changed, and audit work continued independently. A later connection must be rechecked before treating this snapshot as current.

Exposed host tools relevant to discovery include `chatgpt_space.find_pages`, `list_spaces`, `list_pages`, `read_page`, `search_page_file_references` and `read_page_reference`. Their namespace descriptions concern accessible ChatGPT Pages/Spaces and references, not recursive arbitrary Drive folder listing, binary receipt export or a Drive changes cursor. They are not evidence that R2 is fulfilled. Listing tools also does not establish an authorization grant.

## Capability matrix

| Needed capability | Application today | Session MCP today | Status/evidence |
|---|---|---|---|
| Gmail email search | `mail/gmail.py::list_messages`, query strings, page token | No installed Gmail connector/tools | Implemented and synthetic-tested directly; current live audit blocked by `login_required` |
| Gmail message/attachment bytes | `get_message`, `get_attachment`, nested MIME handling | No attachment tool currently exposed | Six distinct historical local PDFs with Gmail provenance; zero new live downloads in audit |
| External direct PDF links | `LinkFetcher.fetch` with HTTPS/network/content checks | General browser/web surfaces are not a proven connector binary-transfer contract | Synthetic and local HTTPS tests pass; no actual vendor signed link supplied/tested |
| Authenticated customer portal | No generic portal adapter/browser session | No identified authorized portal context | Unverified and unsupported generically; do not bypass authentication |
| List Drive folders/files | No implementation | Drive connector not installed | **Not verified**; exact future tool/schema must be inspected after connection |
| Read/download original Drive binaries | No implementation | No Drive tool available | **Not verified**; search/snippets alone are insufficient |
| Stable Drive file/revision IDs, MIME, size, hash | `SourceRef` has generic origin ID, no Drive fields/collector | No schema/results accessible | **Not verified**; do not invent connector field names or digest semantics |
| Folder pagination / shared-drive access / shortcuts | No implementation | No schema/results accessible | **Not verified**; must test selected folder and every page after connection |
| Incremental Drive changes/cursor | No implementation | Not exposed/verified | Do not assume; paginated rescan is a possible fallback only after listing/download works |
| Bank overview in connected spreadsheet | No bank import | Document control returned zero sessions | No bank content or actual format verified |
| Receipt collection orchestration from an MCP client | No implementation | Codex agent could potentially orchestrate only exposed authorized tools | Runtime boundary must be designed explicitly; current Windows CLI cannot invoke host tools |

## Authorization boundaries

Application Gmail OAuth is delegated `gmail.readonly`, checked against a specific mailbox, stored in the OS vault under the application's service. It does not grant Google Drive scope. AWS profiles, Azure CLI credentials and Ads tokens are independent of Gmail and independent of Codex connectors. No tokens were extracted to bridge them.

Read-only Gmail re-retrieval checks used `make_client(mailbox, dry_run=True)` to prohibit refresh and credential writes. All eight record checks were blocked at `login_required`; no attachment request reached a live download. This does not establish that the account is permanently disconnected: it may have missing or expired usable credentials under the audited reference. No browser login was initiated in this planning-only task.

## Reuse recommendation and decision gate

1. **Connect and probe before choosing a Drive implementation.** Inspect exact exposed tool schemas and granted scopes, then perform bounded read-only listing of an owner-selected folder, all pagination, a known PDF download and byte/MIME/hash confirmation. Verify stable IDs, revision behavior, shared-drive/shortcut limitations and permission-denied handling. Record results per file.
2. **If MCP supplies the required binary/filesystem contract**, reuse it through an explicit host-assisted import handoff to existing `DocumentStore` logic. Keep original bytes and source identity; keep authorization and connector execution in the host, not guessed inside the EXE.
3. **If autonomous Windows synchronization is required**, first establish whether an approved MCP server/client is actually callable by that runtime. An installed Codex connector is not proof of such an interface. Compare a bounded local synced-folder import only if the owner accepts its metadata/completeness limits.
4. **A separate Drive API adapter is deferred.** Consider it only after documented connector insufficiency/runtime incompatibility plus an explicit deployment decision. Do not replace current Gmail/API integrations merely to make all sources use MCP.

The blocker is access and deployment evidence, not an established need for another API dependency. No redundant integration was introduced.
