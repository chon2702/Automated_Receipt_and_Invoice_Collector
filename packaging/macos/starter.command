#!/bin/bash
# "Rechnungsabruf starten.command": starts the interactive German collection on a Mac
# with Apple silicon. A double-click in Finder opens it in Terminal. It runs the bundled
# Python with the bundled manager configuration:
#
#     runtime/bin/python3.12 -I -X utf8 -m goco --config Konfiguration/config.json start
#
# Every problem the manager can fix is shown as a German dialog and in the window.

TITEL="Rechnungsabruf"

meldung() {
    printf '\n%s\n\n' "$1"
    if [ -x /usr/bin/osascript ]; then
        /usr/bin/osascript - "$1" "$TITEL" >/dev/null 2>&1 <<'APPLESCRIPT'
on run argv
    display dialog (item 1 of argv) with title (item 2 of argv) buttons {"OK"} default button "OK" with icon stop
end run
APPLESCRIPT
    fi
    printf 'Dieses Fenster kann jetzt geschlossen werden.\n'
}

DIR="$(cd "$(dirname "$0")" 2>/dev/null && pwd -P)"
PY="$DIR/runtime/bin/python3.12"
CONFIG="$DIR/Konfiguration/config.json"
printf '\033]0;%s\007' "$TITEL"

if [ "$(uname -s)" = "Darwin" ] && [ "$(/usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null)" != "1" ]; then
    meldung "Dieses Paket läuft nur auf Macs mit Apple-Chip (M1 bis M5). Auf diesem Mac kann es nicht gestartet werden."
    exit 4
fi
if [ -z "$DIR" ] || [ ! -f "$PY" ]; then
    meldung "Der Ordner „runtime“ fehlt. Bitte die ZIP-Datei im Finder per Doppelklick vollständig entpacken und den Starter im entpackten Ordner „Rechnungsabruf“ öffnen."
    exit 4
fi
if [ ! -f "$CONFIG" ]; then
    meldung "Die Datei „Konfiguration/config.json“ fehlt. Bitte die ZIP-Datei erneut entpacken."
    exit 4
fi

# Files unpacked from a downloaded ZIP carry the quarantine flag. After the starter itself
# was allowed in System Settings, remove the flag from the bundled runtime so macOS does
# not block each of its program files separately. Only this folder is touched.
if [ -x /usr/bin/xattr ]; then
    /usr/bin/xattr -dr com.apple.quarantine "$DIR" 2>/dev/null
fi
[ -x "$PY" ] || chmod u+x "$PY" 2>/dev/null

cd "$DIR" || exit 4

# Self-check of the bundled runtime before the German program starts.
CHECK="$("$PY" -I -X utf8 -c 'import ssl, json, zoneinfo, goco.view.interactive, goco.models.integrations.mail.auth, google_auth_oauthlib.flow' 2>&1)"
CODE=$?
if [ $CODE -ne 0 ]; then
    printf '%s\n' "$CHECK" | tail -n 5
    if [ $CODE -ge 128 ]; then
        meldung "macOS hat das mitgelieferte Programm blockiert (Code $CODE). Bitte den Ordner „Rechnungsabruf“ löschen, die ZIP-Datei im Finder erneut entpacken und den Starter wie in der ANLEITUNG beschrieben über „Systemeinstellungen > Datenschutz & Sicherheit > Dennoch öffnen“ freigeben."
    else
        meldung "Die mitgelieferte Laufzeit konnte nicht geladen werden (Code $CODE). Bitte die ZIP-Datei erneut entpacken. Bleibt der Fehler, ein Bildschirmfoto dieses Fensters an den Ansprechpartner senden."
    fi
    exit 4
fi

# Ctrl+C belongs to Python; the starter only waits for it. A handler (not "ignore") keeps
# the default signal behaviour for the child process.
trap ':' INT
"$PY" -I -X utf8 -m goco --config "$CONFIG" start
CODE=$?
trap - INT

# 0-3 are the program's own results; it has already shown them and waited for Enter.
case $CODE in
    0|1|2|3) printf '\nDas Fenster kann jetzt geschlossen werden.\n' ;;
    130) printf '\nAbgebrochen. Das Fenster kann jetzt geschlossen werden.\n' ;;
    *) meldung "Der Rechnungsabruf wurde unerwartet beendet (Code $CODE). Bitte erneut starten. Bleibt der Fehler, ein Bildschirmfoto dieses Fensters an den Ansprechpartner senden." ;;
esac
exit $CODE
