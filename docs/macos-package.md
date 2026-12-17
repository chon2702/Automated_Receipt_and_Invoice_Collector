# Portable macOS package for the manager test (Apple silicon)

The package lets a manager with an Apple silicon Mac (M1–M5, arm64) run the same interactive German Gmail collection as the Windows package by double-clicking `Rechnungsabruf starten.command`. The Mac needs no Python, Git or Terminal commands.

## Shipping release

Ship only ZIPs from the shared release command described in [release-build.md](release-build.md). It runs
on Windows or Linux; no Mac is needed to build:

    .\.venv\Scripts\python.exe packaging/build_release.py

It rebuilds the application part from source and reuses the pinned osx-arm64 runtime unchanged, so the
code signatures of its binaries stay valid. Executable modes and symlinks are kept in the ZIP. The result is
`dist/releases/<build-id>/goco_invoice_collector_macos_arm64.zip`, also copied to
`dist/goco_invoice_collector_macos_arm64.zip`. Building it is not a native test; see the open checks below.

## Platform input build (only to refresh the runtime)

```powershell
python packaging\macos\build_zip.py --forbid "<your own Gmail address>"
```

Needed only when `requirements-lock.txt` or `packaging/macos/runtime-lock.json` change; see "Refresh" in
[release-build.md](release-build.md). The script runs on Linux, macOS or Windows. It needs network access to
conda-forge and PyPI and the build tools of the Windows package (`pip install zstandard setuptools packaging`).
Without `--config` it uses the first-start template. It writes
`build/platform-inputs/goco_invoice_collector_macos_arm64.zip` and:

- downloads the osx-arm64 CPython 3.12.16 runtime from conda-forge, pinned with checksums in `packaging/macos/runtime-lock.json`. The files are unpacked unchanged, so the ad-hoc code signatures of the binaries stay valid; nothing is relinked. Tk, ncurses and readline are left out (their conda builds reference absolute build paths and the collection does not use them).
- installs the macOS arm64 wheels pinned in `requirements-lock.txt`, plus this project, and checks the macOS dependency markers.
- checks every Mach-O file: arm64 code present, code signature present, libraries only from macOS or relative to the package, and every `@rpath` library present in the package.
- checks the configuration (`storage_root`/`state_dir`, OAuth client file name, vendor list matching `config/manager.example.json`).
- records the runtime-lock hash in `Rechnungsabruf/PLATFORM-INPUTS.json`.

The build refuses to package OAuth client files, tokens, PDFs, index files, `Belege` or `Daten` folders, OAuth secrets in JSON files, or any text passed with `--forbid`. This ZIP is an input for `--refresh-runtimes`, not a package to ship.

ZIP layout:

```text
Rechnungsabruf/
  Rechnungsabruf starten.command   starter: runtime/bin/python3.12 -I -X utf8 -m goco --config Konfiguration/config.json start
  ANLEITUNG.txt                    short German guide (OAuth client, first start, run)
  BUILD-MANIFEST.json              hashes, modes and symlinks of every file, build ID and inputs
  Konfiguration/config.json        first-start template (persistent_profile) with the vendor catalog
  runtime/                         bundled Python and dependencies (arm64)
```

## What differs from Windows

| Area | Windows | macOS |
|---|---|---|
| Starter | `goco invoice.exe` (C launcher) | `Rechnungsabruf starten.command` (opens in Terminal) |
| Gmail token | Windows Credential Manager | login Keychain, service `goco-autoinvoices`, account = `secret_ref` |
| Document folder | Explorer (`os.startfile`) | Finder (`/usr/bin/open`) |
| OAuth client | created by the manager (see `ANLEITUNG.txt`) | created by the manager (see `ANLEITUNG.txt`) |
| First start | SmartScreen: "Weitere Informationen" → "Trotzdem ausführen" | System Settings → Privacy & Security → "Open Anyway", confirmed with the Mac password |

The starter checks for an Apple silicon Mac, the `runtime` folder and the configuration, removes the download quarantine flag from its own folder (only after the manager has allowed the starter), runs a self-check import of the runtime and then starts the German program. Each failure is shown as a German dialog and in the Terminal window.

The Keychain backend is chosen explicitly (`keyring.backends.macOS.Keyring`); there is no fallback to another store. The login still checks that the authorized Google account is the configured address before anything is stored.

If `Konfiguration/oauth-client.json` is missing, the start screen shows the expected full path and points out a downloaded `client_secret_….json` that only needs renaming.

## Open checks on a real Mac

The package is built on Windows or Linux. The release build checks the ZIP bytes, the manifest, that `runtime/bin/python3.12` contains arm64 code, file modes and symlinks; all Mach-O files (arm64, signature, relative library paths) are checked only when the platform input is built; the interactive flow was exercised only with Windows and Linux runtimes. No Apple silicon Mac has run this package yet. Before relying on it, check on an Apple silicon Mac:

1. `shasum -a 256 goco_invoice_collector_macos_arm64.zip` matches `SHA256SUMS.txt`. Unpack the ZIP from a browser download with Finder; `ls -l` shows the starter and `runtime/bin/python3.12` as executable and `runtime/bin/python3` as a symlink; double-click the starter; allow it in Privacy & Security; Terminal opens the German start screen.
2. Arrow keys, Enter and Esc in Terminal.
3. Google consent in the browser; a wrong Google account is refused; the token appears in Keychain Access under `goco-autoinvoices`; a second start runs without the browser.
4. A real collection for one month; "Belegordner öffnen" opens Finder.
5. TCC prompt for Documents/Downloads and any firewall prompt for the local sign-in callback.
6. The start screen shows the same version and build ID as `release.json`; `runtime/bin/python3.12 -I -m goco --version` in Terminal prints it too.

## Persistent first-start setup

Manager packages ship a persistent_profile template. The manager enters the Gmail address in the
interactive starter; no per-manager JSON editing is needed. See manager-gmail-setup.md for the profile
paths, additional mailboxes, OAuth client placement and upgrade behavior.
