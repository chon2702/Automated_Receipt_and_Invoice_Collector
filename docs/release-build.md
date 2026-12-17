# Versioned Windows and Mac releases

A release has three separate steps. Only the first runs on every release.

| Step | What happens | Where it runs | How often |
|---|---|---|---|
| 1. Rebuild the application package | `packaging/build_release.py` assembles both ZIPs from the current source, the pinned runtime bundles, the first-start configuration and the guides | any Windows or Linux computer with the project's `.venv` | every release |
| 2. Reuse or refresh the pinned runtimes | CPython, the dependency wheels and the compiled Windows launcher come from `build/runtime-bundles/`, checked against `packaging/runtime-bundles.lock.json` | refresh only with the platform builders and network access | only when dependencies, a `runtime-lock.json` or `launcher.c` change |
| 3. Native run on the target system | unpack the ZIP and start it on Windows or on an Apple silicon Mac | the real operating system | after every release that is shipped |

Step 1 proves that the ZIPs are complete and reproducible. It does not prove that the Mac
package starts on a Mac; that is step 3.

## 1. Build a release

From the project root:

    .\.venv\Scripts\python.exe packaging/build_release.py

The command first checks that the manager template and README coverage section
match the central vendor catalog. Regenerate stale outputs with
`python packaging/generate_catalog.py`.

The command

- computes the build identity (see below), records the Git provenance and warns when release inputs differ
  from the current commit (see [Provenance](#provenance)),
- refuses to run while another release build uses the same output folder,
- removes staging leftovers of an interrupted earlier build, and only names this builder creates:
  `dist/.goco-release-stage-*`, `dist/releases/.goco-release-pending-*` and `.<file>.pending` for the files it
  writes into `dist/`. Other files in the output folder, even with similar names, stay. Only paths inside the
  output folder are touched; a leftover symlink or Windows junction is removed without following it, and
  published releases are never touched,
- builds each ZIP twice and compares the SHA-256 hashes,
- verifies every ZIP against its manifest, then `release.json` and `SHA256SUMS.txt` against the ZIPs,
- publishes `dist/releases/<build-id>/` in one rename, and only then replaces the familiar files in `dist/`:
  `release.json` is removed first, then `provenance.json`, the two ZIPs and `SHA256SUMS.txt` are replaced, and
  `release.json` comes back last.

If anything fails before publication, nothing is published and the earlier releases and the files in `dist/`
stay as they were. If the copy into `dist/` is interrupted, `dist/` has no `release.json`; `--verify dist`
then reports it as incomplete, and the versioned folder in `dist/releases/` stays complete. A rerun repairs
`dist/`.

A published build ID is never overwritten. A rerun must produce exactly the same ZIPs, `release.json` and
`SHA256SUMS.txt`; the folder must not contain anything else except its `provenance.json`. Otherwise the build
stops and leaves the published folder alone.

### Build identity

The build ID is `<version>+<12 hex digits>`, for example `0.2.0+35e781452935`. The digits are a hash of

- all source inputs, with line endings normalized: `pyproject.toml`, `requirements-lock.txt`,
  `config/manager.example.json`, every `.py`, `.json`, `.txt`, `.c` and `.command` file under `src/goco` and
  `packaging` (this includes `runtime-bundles.lock.json`, both `runtime-lock.json` files, `launcher.c`,
  the starter and the guides),
- the builder's Python and zlib versions, which influence the compressed bytes.

Git state and timestamps are not part of it. The same inputs built with the same Python and zlib versions
give the same build ID and the same ZIP bytes; any changed input gives a new build ID. The double build above
shows that the bytes do not vary within one build run. Another computer with the same Python and zlib version
strings but a differently patched zlib could produce other bytes under the same build ID; then the rule that a
published build ID is never overwritten stops the second build instead of replacing the first.

### Provenance

`dist/releases/<build-id>/provenance.json` (also copied to `dist/provenance.json`) records the Git commit, whether
the work tree had uncommitted changes, which release inputs differ from that commit (changed, deleted,
renamed with both old and new name, untracked, or Git-ignored, also inside an ignored folder), the source hash
and the build time. The build prints a warning when release
inputs differ from the commit: such a release cannot be rebuilt from the commit alone.

Provenance varies with the Git state and the time, so it is kept out of the build ID, the ZIPs, `release.json`
and `SHA256SUMS.txt`. It is written once, with the first publication of a build ID; a rerun of the same build
ID keeps it, even if the rerun comes from a clean commit. It is information, not a verified part of the
release.

The ID is shown in the interactive start screen and by `goco --version`, which needs no configuration.
In a release it comes from `goco/_build_info.json`, in a checkout it reads `development`.

### Archive rules

- Fixed ZIP timestamps (2000-01-01), sorted entries, deflate level 9, Unix modes for every entry.
- Only modes 644 and 755. Mac executables, dylibs and the starter keep 755.
  ZIP reading rejects special permission bits, device entries and explicit Unix
  entries without supported permissions instead of silently normalizing them.
- Mac symlinks (for example `runtime/bin/python3 -> python3.12`) stay symlinks. They must be relative,
  stay inside the package folder and point to a file or folder in the ZIP, also through a chain of
  symlinks. A symlink chain that returns to itself, a folder symlink that points to a folder containing
  it, and a folder symlink to a folder that contains another folder symlink are refused, so unpacking can
  never create a loop.
- No absolute paths, `..`, backslashes, `: < > " | ? *` or control characters, no reserved Windows names
  (`CON`, `PRN`, `AUX`, `NUL`, `CONIN$`, `CONOUT$`, `COM0`–`COM9`, `LPT0`–`LPT9`, also with an extension),
  no names ending in a dot or a space, and no files or folders whose paths differ only by case or Unicode
  normalization (for example `lib` next to `Lib/`, or a composed and a decomposed `ä`).
- Application source and the starter are stored with LF line endings.

### Contents

Each ZIP contains `Rechnungsabruf/BUILD-MANIFEST.json` with hash, size, mode and symlink flag of every
file, the source-input hashes, the runtime bundle hash and the builder versions.
`dist/releases/<build-id>/` holds both ZIPs, `release.json`, `SHA256SUMS.txt` and the informational
`provenance.json`.

### Verification

Check one ZIP, or a whole release folder (ZIPs, manifests, `release.json` and `SHA256SUMS.txt` together):

    .\.venv\Scripts\python.exe packaging/build_release.py --verify dist/goco_invoice_collector.zip
    .\.venv\Scripts\python.exe packaging/build_release.py --verify dist/releases/<build-id>

A release folder must have `release.json` with `schema_version` 1, a build ID of the form
`<version>+<12 hex digits>`, a boolean `reproducibility_checked` (`--verify` notes when it is false, as for early releases), and exactly the two ZIPs, each with its own target
(`windows`, `macos-arm64`). A folder in `releases/` must be named after the build ID it holds, so a copied or
renamed release folder is refused. A version in `pyproject.toml` that gives no such build ID stops the build
before anything is written. `SHA256SUMS.txt` must hold a valid SHA-256 hash and a plain file
name on every line. In each ZIP, `BUILD-MANIFEST.json` must have the expected schema, a known target and a
hash, size, mode and symlink flag for every file; every path must be a safe name inside `Rechnungsabruf/`.
The verification also checks that the displayed build information (`goco/_build_info.json`) belongs to the
manifest. Damaged or incomplete JSON, a damaged ZIP and missing fields are reported as
`Release build stopped: …` without a Python traceback.

A manifest proves integrity against accidental changes, not origin; signing the ZIPs would be a separate step.

## 2. Pinned runtimes

The runtimes are not rebuilt for a release. `packaging/runtime-bundles.lock.json` records for each target

- the hash and file name of the normalized runtime bundle in `build/runtime-bundles/` (the file name
  contains the hash, so an older bundle is never overwritten),
- the hash of the `packaging/<platform>/runtime-lock.json` the runtime was built from,
- for Windows, the hash of `launcher.c` and of the compiled `goco invoice.exe`.

Every release build checks:

- that the lock is complete: both targets, SHA-256 hashes, sizes, and bundle names of the form
  `<target>-runtime-<first 16 hex digits of the hash>.zip`,
- the bundle hash,
- that `runtime-lock.json` and `launcher.c` still have the recorded hashes. A changed file stops the build
  until the runtime is refreshed; a test (`test_pinned_runtime_lock_matches_current_launcher_and_runtime_inputs`)
  fails as well,
- that every text and command literal of `launcher.c` is present in the pinned launcher binary,
- that each installed distribution has exactly one metadata record; duplicate
  names, including case or punctuation variants, are rejected,
- that every installed distribution has exactly the version in `requirements-lock.txt`, that the
  `pyproject.toml` dependencies are met and that every dependency of the installed packages is present for
  the target platform's environment markers,
- that the Python executable is a Windows PE file, or, for the Mac, an executable Mach-O file with plain arm64
  code: a complete 64-bit arm64 header, or a universal file with such a slice inside the file. x86_64-only,
  arm64e-only and truncated files are refused.

### Restore a missing cache

The cache folder is ignored by Git. It can be restored from any earlier release ZIPs, for example those in
`dist/`. This never changes the lock; the restored bundles must match the recorded hashes:

    .\.venv\Scripts\python.exe packaging/build_release.py --bootstrap-runtimes [--inputs dist]

### Back up the pinned runtimes

`build/` and `dist/` are ignored by Git, so the pinned bundles exist only on the build computer. Copy them and
the lock to a backup folder, preferably on another disk or a shared drive:

    .\.venv\Scripts\python.exe packaging/build_release.py --backup-runtimes <folder>

The command checks the hash and size of every bundle in the cache against the lock before copying, writes the
copy to disk (fsync) and checks it before giving it its final name, never replaces an existing backup file, and refuses if one differs. The lock is stored as
`runtime-bundles.lock-<hash>.json`, so backups of several lock versions can share a folder. The backup folder
can be used directly as the cache (`--cache <folder>`), or its bundles can be copied back to
`build/runtime-bundles/`.

### Refresh after a dependency, runtime-lock or launcher change

1. Change `requirements-lock.txt`, a `runtime-lock.json` or `launcher.c`.
2. Build the platform inputs (network access to conda-forge and PyPI; `pip install zstandard setuptools packaging ziglang`):

       python packaging\windows\build_zip.py
       python packaging\macos\build_zip.py

   Both write to `build/platform-inputs/` and add `Rechnungsabruf/PLATFORM-INPUTS.json` with the hashes of
   the runtime lock (and of `launcher.c`) they were built from. The Windows builder compiles the launcher
   with zig; the Mac builder checks every Mach-O file for arm64 code, a code signature and relative library paths.
3. Review the runtime contents, then pin them:

       .\.venv\Scripts\python.exe packaging/build_release.py --refresh-runtimes

   The refresh refuses inputs without `PLATFORM-INPUTS.json` or built from other runtime-lock or launcher
   sources, and it checks the dependencies as above. The lock and the cache change only after both targets
   passed. An unreadable earlier lock does not block a refresh, because the refresh replaces it.
4. Build a release as in step 1. The changed lock gives a new build ID.

Rebuilding CPython itself from source and signed installers are outside this pipeline.

## 3. Native checks

Windows: unpack `goco_invoice_collector.zip`, run `goco invoice.exe`; the start screen shows the version
and build ID. To try it without touching the real profile, point `LOCALAPPDATA`, `APPDATA`, `USERPROFILE`
and `HOME` to an empty folder first.

Mac: the byte-for-byte build check does not establish native Mac compatibility. Use the list in
[macos-package.md](macos-package.md#open-checks-on-a-real-mac) on an Apple silicon Mac.

Persistent user profiles remain outside the package. Updating the package does not require shipping a
manager's local settings, OAuth client or tokens.
