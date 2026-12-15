# Gmail einrichten und Belege abrufen

Die Windows- und Mac-Pakete enthalten denselben Anbieterkatalog mit 39 Diensten
und zwei Firmenkonten für unklare Google- und Microsoft-Dienste. Ein eingetragenes
Suchkonto bestätigt noch keinen erfolgreichen Portaldownload.

1. Das passende ZIP vollständig entpacken.
2. Den eigenen Desktop-OAuth-Client in Google Cloud erstellen und als
   Konfiguration/oauth-client.json neben config.json ablegen.
3. Den Starter per Doppelklick öffnen. Beim ersten Start die eigene Gmail- oder
   Google-Workspace-Adresse eingeben. Mit q kann die Einrichtung abgebrochen werden.
4. Einen der letzten zwölf abgeschlossenen Monate wählen und den Abruf starten.
5. Für jedes neue Postfach einmal im Browser das passende Google-Konto wählen und
   den Lesezugriff bestätigen. Danach verwendet das Tool die gespeicherte Freigabe.

Die Adresse wird dauerhaft im persönlichen Benutzerprofil gespeichert:
- Windows: %LOCALAPPDATA%/goco_invoice_collector/config.json
- Mac: ~/Library/Application Support/goco_invoice_collector/config.json

Die Monatsausgabe liegt unter ~/Documents/goco_invoice_collector/Belege/YYYY-MM.
Der gewählte Abrufmonat bestimmt den Ordnernamen, nicht ein vermutetes Rechnungsdatum.
Unternehmen und Dienste bilden die Unterordner. Gespeicherte Originale und Metadaten
liegen weiterhin im internen documents-Archiv. Auch zuvor gespeicherte Duplikate
werden beim erneuten Abruf in die Monatsausgabe übernommen. Der Starter zeigt
den tatsächlichen Pfad vor dem Abruf an. Gmail-Tokens bleiben im Windows
Credential Manager beziehungsweise macOS Keychain. Der Desktop-OAuth-Client wird
beim Start separat aus dem Paket in das persönliche Profil kopiert, falls dort
noch keiner vorliegt.

Unter E-Mail-Konten verwalten können weitere Postfächer hinzugefügt oder aus dem
Abruf entfernt werden. Jedes zusätzliche Postfach erhält den ganzen Katalog und
eine eigene Google-Freigabe. Ein Lauf durchsucht alle eingerichteten Postfächer;
die Ergebniszeilen nennen bei mehreren Postfächern auch die jeweilige Adresse.
Das letzte Postfach kann erst entfernt werden, wenn ein weiteres eingerichtet ist.
Das Entfernen löscht keine Belege und widerruft keine Google-Freigabe. Wieder
hinzugefügte Adressen behalten ihre internen Identitäten für die Duplikaterkennung.

Bei einem Update das neue ZIP in einen neuen Ordner entpacken. Die persönliche
Konfiguration wird wiederverwendet; neu gelieferte Anbieter werden je Postfach
ergänzt. Der Speicherordner für Belege und die vorhandenen Postfächer bleiben
erhalten. Die CLI-Befehle collect und auth login mit einer ausdrücklich angegebenen
privaten Konfiguration verwenden weiterhin diese Datei. Die persistente
Einrichtung wird durch persistent_profile in der Startvorlage aktiviert.

Im externen Google-OAuth-Testmodus muss jede zusätzliche Adresse als Testnutzer
zugelassen sein. Jede Adresse muss ein tatsächlich erreichbares Gmail-Postfach
besitzen und beim ersten Abruf selbst autorisiert werden.


Nach dem Abruf zeigt die Liste „Übersprungene Dateien und E-Mails“ pro Treffer
den Dateinamen (falls vorhanden), Postfach, Betreff, Absender und Grund.
Der Gmail-Verweis hilft, die Originalnachricht im berechtigten Konto zu prüfen.
Die Angaben bleiben zusätzlich im lokalen Abrufprotokoll erhalten.


Ein Anmeldefehler betrifft nur das jeweilige Postfach. Das Programm nennt dessen
Adresse und den nächsten Schritt und verarbeitet die übrigen Konten weiter.
Im Ergebnis stehen die betroffenen Anbieter mit dem konkreten Anmeldefehler;
erfolgreiche Downloads der anderen Postfächer bleiben gespeichert. Nach der
Korrektur denselben Monat erneut abrufen. Bereits vorhandene Belege werden erkannt.
Ein Lauf mit mindestens einem fehlgeschlagenen Postfach endet mit Fehlerstatus.
Strg+C bricht den gesamten Lauf bewusst ab.
