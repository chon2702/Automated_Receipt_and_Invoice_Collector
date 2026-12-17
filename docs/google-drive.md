# Google Drive als Belegquelle

Ein Ordner, den eine andere Person pflegt und für das Postfach-Konto freigibt, wird als zusätzliche Belegquelle gelesen. Ordnername, Eigentümer, Jahres- oder Dienststruktur werden nicht vorausgesetzt; Unterordner werden mitgelesen. Der übrige Drive-Inhalt wird nie durchsucht, und es werden nur Leseanfragen gesendet.

## Einrichtung

1. Im Google-Cloud-Projekt der vorhandenen OAuth-Anmeldung die **Google Drive API** aktivieren und im Zustimmungsbildschirm den Bereich `https://www.googleapis.com/auth/drive.readonly` ergänzen (im Testmodus genügt es, das Konto als Testnutzer einzutragen).
2. Ordnerlink hinterlegen oder ändern: `goco --config <config.json> drive set-folder "<Ordnerlink>"`
3. Lesezugriff erteilen (eigener Tresor-Eintrag `<secret_ref>-drive`, Gmail-Zugriff bleibt unverändert): `goco --config <config.json> drive login`
4. Zugriff prüfen, ohne etwas herunterzuladen: `goco --config <config.json> drive check`
5. Belege übernehmen: `goco --config <config.json> drive collect`

Bei mehreren Postfächern jeweils `--mailbox <id>` angeben.

## Verhalten

- Jede PDF durchläuft dieselbe Erkennung wie ein Gmail-Anhang (nur Dateiname und PDF-Text; Drive hat keinen Absender) und landet über die bestehende Ablage im Dienstordner `documents/<firma>/<dienst>/…`.
- Inhalte, die schon im Archiv liegen (auch aus Gmail), werden nicht erneut gespeichert; die Drive-Quelle wird am vorhandenen Dokument ergänzt.
- Unveränderte Dateien (gleiche Drive-Prüfsumme) werden beim nächsten Lauf nicht erneut heruntergeladen. Nicht-Belege und Prüffälle werden erneut geprüft, sobald sich der Dienstkatalog ändert. Der Stand liegt in `<state_dir>/drive/<mailbox>.json`.
- Belege nicht konfigurierter Dienste, unlesbare und verschlüsselte PDFs gehen in die Prüfung; PDFs ohne Belegmerkmal werden als „kein Beleg“ gelistet.
