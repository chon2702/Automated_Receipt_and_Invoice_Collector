# Portable Windows package for the manager test

The package lets a manager run the Gmail collection by double-clicking `goco invoice.exe`. The target computer needs no Git, Python or PowerShell.

## Shipping release

Ship only ZIPs from the shared release command described in [release-build.md](release-build.md):

    .\.venv\Scripts\python.exe packaging/build_release.py

It rebuilds the application part from source and reuses the pinned Windows runtime (CPython, wheels and
the compiled launcher). The result is `dist/releases/<build-id>/goco_invoice_collector.zip`, also copied to
`dist/goco_invoice_collector.zip`.

ZIP layout:

```text
Rechnungsabruf\
  goco invoice.exe            launcher: runtime\python.exe -I -X utf8 -m goco --config Konfiguration\config.json start
  ANLEITUNG.txt               short German guide for the manager
  BUILD-MANIFEST.json         hashes of every file, build ID and inputs
  goco.cmd                    command line: runtime\python.exe -I -X utf8 -m goco --config "%LOCALAPPDATA%\goco_invoice_collector\config.json" <args>
                              (prints a German hint and exits 2 before the first start; --version and --help always run)
  Konfiguration\config.json   first-start template (persistent_profile) with the vendor catalog
  runtime\                    bundled Python, dependencies and this project
```

At run time, the manager's profile, documents and index live outside the unpacked folder (see
[manager-gmail-setup.md](manager-gmail-setup.md)). The Gmail token goes to the Windows Credential Manager
under the mailbox's `secret_ref`. The package never contains an OAuth client file, a token or documents;
the manager creates the OAuth client as described in `ANLEITUNG.txt`. While the Google app is in testing
mode, every Gmail address must be a test user.

The launcher is not code-signed. Windows SmartScreen may therefore warn on first start; `ANLEITUNG.txt`
tells the manager how to continue.

## Platform input build (only to refresh the runtime)

```powershell
python packaging\windows\build_zip.py --forbid "<your own Gmail address>"
```

Needed only when `requirements-lock.txt`, `packaging/windows/runtime-lock.json` or `launcher.c` change;
see "Refresh" in [release-build.md](release-build.md). The script also runs on Linux. It needs network
access to conda-forge and PyPI and writes `build/platform-inputs/goco_invoice_collector.zip`. It:

- downloads the Windows CPython 3.12 runtime from conda-forge, pinned with checksums in `packaging/windows/runtime-lock.json`
- installs the Windows wheels pinned in `requirements-lock.txt`, plus this project
- compiles the launcher from `packaging/windows/launcher.c` with `ziglang` (`pip install ziglang zstandard setuptools packaging`)
- records the runtime-lock and launcher source hashes in `Rechnungsabruf/PLATFORM-INPUTS.json`

The build refuses to package OAuth client files, tokens, `Belege` or `Daten` folders, or any text passed
with `--forbid`. This ZIP is an input for `--refresh-runtimes`, not a package to ship.

## What the manager sees

1. The configured Gmail address, then the question "Für welchen Monat sollen die Belege abgerufen werden?" with the last twelve completed calendar months. The newest is preselected, and the time zone is the configured one. Arrow keys and Enter choose; Esc cancels before anything is retrieved.
2. The month and target folder, with "Abruf starten" and "Beenden".
3. If the Gmail sign-in is missing, expired or for another account, the browser opens the Google consent and the same run continues afterwards. A progress line counts the e-mails checked.
4. One line per vendor:
   - PDFs stored, with a note when invoice data still needs review
   - PDFs already present
   - review cases
   - skipped PDFs
   - no matching e-mails
   - a failed retrieval, with its next step
5. "Belegordner öffnen" and "Beenden".

The same flow runs from a project checkout with `goco --config private\va.json start`. The existing `collect` command is unchanged.

## Persistent first-start setup

Manager packages ship a persistent_profile template. The manager enters the Gmail address in the
interactive starter; no per-manager JSON editing is needed. See manager-gmail-setup.md for the profile
paths, additional mailboxes, OAuth client placement and upgrade behavior.
