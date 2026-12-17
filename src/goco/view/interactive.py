"""Interactive German start screen for the manager test (goco --config FILE start)."""

import os
from pathlib import Path
import subprocess
import sys
import traceback

from ..controller import dispatch
from ..controller.guided import (AddMailbox, GuidedCollect, RemoveMailbox, mailbox_profiles,
                                 oauth_client_candidates, prepare_manager_profile, start_info)

MAC = sys.platform == 'darwin'

MONTH_NAMES = ('Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli',
               'August', 'September', 'Oktober', 'November', 'Dezember')

# Failure reason -> (what happened, next step). Unknown reasons fall back to the code.
NEXT_STEPS = {
    'monthly_output_failed': ('Ein Beleg konnte nicht in den Monatsordner geschrieben werden.',
                              'Schreibrechte und freien Speicher prüfen und denselben Monat erneut abrufen.'),
    'login_required': ('Die Gmail-Anmeldung fehlt oder ist abgelaufen.',
                       'Programm erneut starten und im Browser der Gmail-Freigabe zustimmen.'),
    'credential_refresh_failed': ('Die gespeicherte Gmail-Anmeldung konnte nicht erneuert werden.',
                                  'Programm erneut starten und im Browser der Gmail-Freigabe zustimmen.'),
    'mailbox_identity_mismatch': ('Im Browser wurde ein anderes Google-Konto angemeldet als oben angezeigt.',
                                  'Programm erneut starten und im Browser genau dieses Gmail-Konto auswählen.'),
    'login_failed': ('Die Google-Anmeldung wurde nicht abgeschlossen.',
                     'Programm erneut starten und die Anmeldung im Browser innerhalb von 3 Minuten bestätigen.'),
    'offline_consent_required': ('Google hat keinen dauerhaften Lesezugriff erteilt.',
                                 'Programm erneut starten und im Browser alle angefragten Zugriffe bestätigen.'),
    'oauth_client_missing': ('Die Datei „oauth-client.json“ für die Google-Anmeldung fehlt.',
                             'Die OAuth-Client-Datei wie in der ANLEITUNG beschrieben genau unter diesem Namen '
                             'im Ordner „Konfiguration“ ablegen und das Programm neu starten.'),
    'credential_store_unavailable': (
        ('Der macOS-Schlüsselbund ist gesperrt oder der Zugriff wurde abgelehnt.' if MAC
         else 'Die Windows-Anmeldeinformationsverwaltung ist nicht erreichbar.'),
        ('Mit dem eigenen Mac-Benutzer angemeldet sein, beim Schlüsselbund-Dialog „Immer erlauben“ wählen '
         'und erneut starten.' if MAC else 'Mit dem eigenen Windows-Benutzer anmelden und erneut starten.')),
    'credential_store_unsupported': ('Die Gmail-Anmeldung kann auf diesem Betriebssystem nicht sicher gespeichert werden.',
                                     'Das Programm auf einem Windows-PC oder einem Mac starten.'),
    'gmail_access_denied': ('Gmail hat den Zugriff verweigert.',
                            'Prüfen, ob dieses Google-Konto für den Test freigegeben ist, dann erneut starten.'),
    'gmail_daily_limit_exceeded': ('Das tägliche Gmail-Abfragelimit ist erreicht.', 'Morgen erneut starten.'),
    'gmail_rate_limit_exceeded': ('Gmail bremst zu viele Anfragen.', 'In etwa einer Stunde erneut starten.'),
    'gmail_retry_exhausted': ('Gmail hat wiederholt nicht geantwortet.', 'Später erneut starten.'),
    'gmail_network_failed': ('Keine Verbindung zu Gmail.', 'Internetverbindung prüfen und erneut starten.'),
    'gmail_response_too_large': ('Gmail hat eine ungewöhnlich große Antwort geliefert.',
                                 'Erneut starten; bleibt der Fehler, den Ansprechpartner informieren.'),
    'collection_failed': ('Beim Abruf ist ein unerwarteter Fehler aufgetreten.',
                          'Erneut starten; bleibt der Fehler, den Ansprechpartner informieren.'),
    'interrupted': ('Der Abruf wurde abgebrochen.', 'Programm erneut starten.'),
    'operation_failed: check file access, writer lock, or storage health': (
        'Der Belegordner ist gesperrt oder nicht beschreibbar.',
        'Prüfen, ob das Programm schon in einem anderen Fenster läuft, dann erneut starten.'),
    'operation_interrupted': ('Der Vorgang wurde abgebrochen.', 'Programm erneut starten.'),
}


# Review reason -> (what happened, next step), shown below the result table.
_MANUAL = 'E-Mail öffnen, den Beleg im Browser herunterladen und manuell ablegen.'
REVIEW_HINTS = {
    'pdf_text_timeout': ('Die PDF-Auswertung wurde nach 10 Sekunden beendet.',
                         'Die betreffende Datei aus der E-Mail manuell prüfen; die weiteren Belege wurden verarbeitet.'),
    'pdf_text_worker_failed': ('Die PDF-Auswertung konnte nicht abgeschlossen werden.',
                               'Die Datei manuell prüfen; bei mehreren betroffenen Dateien den Ansprechpartner informieren.'),
    'link_login_required': ('Der Rechnungslink verlangt eine Anmeldung beim Anbieter.', _MANUAL),
    'link_expired': ('Der Rechnungslink ist abgelaufen oder nicht mehr gültig.',
                     'Beleg im Kundenkonto des Anbieters herunterladen und manuell ablegen.'),
    'link_html_page': ('Der Link führt zu einer Webseite statt direkt zu einem PDF.', _MANUAL),
    'link_not_pdf': ('Hinter dem Link liegt keine gültige PDF-Datei.', _MANUAL),
    'ambiguous_document_link': ('Die E-Mail enthält mehrere mögliche Rechnungslinks.',
                                'E-Mail öffnen, den richtigen Beleg auswählen und manuell ablegen.'),
    'link_blocked_address': ('Der Link zeigt auf eine lokale oder interne Netzwerkadresse und wurde '
                             'aus Sicherheitsgründen nicht aufgerufen.', 'E-Mail prüfen und den Ansprechpartner informieren.'),
    'link_url_rejected': ('Der Link ist keine sichere HTTPS-Adresse und wurde nicht aufgerufen.',
                          'E-Mail prüfen und den Ansprechpartner informieren.'),
    'link_redirect_rejected': ('Der Link leitet auf eine unsichere Adresse weiter und wurde abgebrochen.',
                               'E-Mail prüfen und den Ansprechpartner informieren.'),
    'link_too_many_redirects': ('Der Link leitet zu oft weiter.', _MANUAL),
    'link_too_large': ('Die Datei hinter dem Link ist größer als erlaubt.', _MANUAL),
    'link_timeout': ('Der Rechnungslink hat nicht rechtzeitig geantwortet.', 'Später erneut starten.'),
    'link_unavailable': ('Der Server hinter dem Rechnungslink ist gerade nicht verfügbar.', 'Später erneut starten.'),
    'link_unreachable': ('Der Server hinter dem Rechnungslink wurde nicht gefunden.', 'Später erneut starten.'),
    'link_download_failed': ('Der Download über den Rechnungslink ist fehlgeschlagen.', 'Später erneut starten.'),
    'document_type_unclear': ('Es ist nicht eindeutig erkennbar, ob es eine Rechnung oder ein Zahlungsbeleg ist.',
                              'Dokumenttyp bei der Prüfung festlegen.'),
    'ambiguous_vendor': ('Die E-Mail passt zu mehreren Anbietern.', 'Bei der Prüfung den richtigen Anbieter zuordnen.'),
    'invalid_document': ('Die erhaltene Datei ist kein gültiges PDF.', _MANUAL),
}


def review_hints(outcomes):
    """(account_id, count, what, step) per account and review reason with a known explanation."""
    counts = {}
    for item in outcomes:
        if item['outcome'] == 'review_required' and item['reason'] in REVIEW_HINTS:
            key = (item['account_id'], item['reason'])
            counts[key] = counts.get(key, 0) + 1
    return [(account_id, count, *REVIEW_HINTS[reason]) for (account_id, reason), count in counts.items()]


def month_label(month):
    year, number = month.split('-')
    return f'{MONTH_NAMES[int(number) - 1]} {year}'


def explain(reason):
    return NEXT_STEPS.get(reason, (f'Fehlercode „{reason}“.',
                                   'Erneut starten; bleibt der Fehler, den Code an den Ansprechpartner melden.'))


def _drive_reason(reason):
    from .cli import DRIVE_MESSAGES
    return DRIVE_MESSAGES.get(reason) or explain(reason)[0]


def _plural(count, one, many):
    return f'{count} {one if count == 1 else many}'


def describe(row, outcomes=()):
    """One result line for an account: stored, already present, review, skipped, no mail, failed."""
    if row['status'] in ('failed', 'auth_required'):
        what, step = explain(row['reason'])
        return f'Abruf fehlgeschlagen. {what} Nächster Schritt: {step}'
    parts = []
    if row['saved']:
        text = _plural(row['saved'], 'PDF gespeichert', 'PDFs gespeichert')
        if row.get('structural_review'):
            text += f" (bei {row['structural_review']} PDF-Strukturprüfung erforderlich)"
        if row['metadata_review']:
            text += f" (bei {row['metadata_review']} Prüfung der Rechnungsdaten ausstehend)"
        parts.append(text)
    if row['duplicate']:
        parts.append(_plural(row['duplicate'], 'PDF bereits vorhanden', 'PDFs bereits vorhanden'))
    if row['review']:
        parts.append(_plural(row['review'], 'Prüffall', 'Prüffälle'))
    no_link = sum(item['account_id'] == row['account_id'] and item['outcome'] == 'skipped'
                  and item['reason'] == 'no_document_link' for item in outcomes)
    if row['skipped'] - no_link:
        parts.append(_plural(row['skipped'] - no_link, 'PDF übersprungen (kein Rechnungsmerkmal)',
                             'PDFs übersprungen (kein Rechnungsmerkmal)'))
    if no_link:
        parts.append(_plural(no_link, 'E-Mail ohne PDF und ohne erkennbaren Rechnungslink',
                             'E-Mails ohne PDF und ohne erkennbaren Rechnungslink'))
    if row['manual']:
        parts.append(_plural(row['manual'], 'Beleg manuell abzulegen', 'Belege manuell abzulegen'))
    return ', '.join(parts) if parts else 'keine passenden E-Mails'


# Keyboard input.

def _windows_key():
    import msvcrt
    char = msvcrt.getwch()
    if char in ('\x00', '\xe0'):
        return {'H': 'up', 'P': 'down'}.get(msvcrt.getwch())
    return {'\r': 'enter', '\n': 'enter', '\x1b': 'esc', '\x03': 'esc'}.get(char)


def _posix_key():
    import select
    import termios
    import tty
    descriptor = sys.stdin.fileno()
    previous = termios.tcgetattr(descriptor)
    try:
        tty.setraw(descriptor)
        char = os.read(descriptor, 1)
        if char == b'\x1b':
            if not select.select([descriptor], [], [], 0.05)[0]:
                return 'esc'
            sequence = os.read(descriptor, 2)
            # Normal (ESC [) and application cursor mode (ESC O), as sent by macOS Terminal.
            return {b'[A': 'up', b'[B': 'down', b'OA': 'up', b'OB': 'down'}.get(sequence)
        return {b'\r': 'enter', b'\n': 'enter', b'\x03': 'esc'}.get(char)
    finally:
        termios.tcsetattr(descriptor, termios.TCSADRAIN, previous)


def _line_keys():
    """Fallback without a console: one line per choice (number, empty for Enter, q for Esc)."""
    while True:
        line = sys.stdin.readline()
        if not line:
            yield 'esc'
            return
        text = line.strip().casefold()
        if text in ('q', 'esc', 'abbrechen'):
            yield 'esc'
        elif text.isdigit():
            yield ('select', int(text))
        else:
            yield 'enter'


def _enable_ansi():
    if os.name != 'nt':
        return True
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


class Console:
    def __init__(self, keys=None, out=None):
        self.out = out or sys.stdout
        if keys is not None:
            self.next_key, self.ansi, self.lines = keys, False, False
        elif sys.stdin.isatty():
            self.next_key = _windows_key if os.name == 'nt' else _posix_key
            self.ansi, self.lines = _enable_ansi(), False
        else:
            generator = _line_keys()
            self.next_key, self.ansi, self.lines = (lambda: next(generator)), False, True

    def write(self, text=''):
        self.out.write(text + '\n')
        self.out.flush()

    def read_text(self, question):
        self.write(question)
        try:
            value = input('> ').strip()
        except (EOFError, KeyboardInterrupt):
            return None
        return None if value.casefold() == 'q' else value

    def status(self, text):
        self.out.write('\r' + text.ljust(60))
        self.out.flush()

    def choose(self, question, options, hint='↑/↓ auswählen · Enter bestätigen · Esc abbrechen'):
        """Return the chosen index (the first option is preselected), or None for Esc."""
        selected = 0
        self.write(question)
        if self.lines:
            hint = 'Nummer eingeben, Enter für 1, q zum Abbrechen'
        while True:
            for index, option in enumerate(options):
                marker = '>' if index == selected else ' '
                number = f'{index + 1}. ' if self.lines else ''
                self.write(f'  {marker} {number}{option}')
            self.write(f'  ({hint})')
            try:
                key = self.next_key()
            except (KeyboardInterrupt, EOFError, StopIteration):
                key = 'esc'
            if key == 'esc':
                return None
            if key == 'enter':
                return selected
            if isinstance(key, tuple) and 1 <= key[1] <= len(options):
                return key[1] - 1
            if key == 'up':
                selected = (selected - 1) % len(options)
            elif key == 'down':
                selected = (selected + 1) % len(options)
            if self.ansi:
                # Redraw the options in place.
                self.out.write(f'\x1b[{len(options) + 1}F\x1b[J')


def open_folder(path):
    """Show the document folder in Explorer or Finder; False where that is not possible."""
    path.mkdir(parents=True, exist_ok=True)
    if os.name == 'nt':
        os.startfile(path)  # noqa: S606 - opens Explorer on the document folder
        return True
    if MAC:
        try:
            return subprocess.run(['/usr/bin/open', str(path)], check=False, timeout=30).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    return False


def run(config_path, keys=None, out=None, today=None, opener=open_folder):
    """The interactive flow. Returns the process exit code; the window stays open on errors."""
    console = Console(keys, out)
    _set_title('Rechnungsabruf', console)
    try:
        return _run(console, config_path, today, opener)
    except Exception:
        console.write()
        console.write('Unerwarteter Fehler. Bitte diese Meldung an den Ansprechpartner senden:')
        console.write(''.join(traceback.format_exc(limit=8)).rstrip())
        console.choose('', ['Beenden'], 'Enter beendet')
        return 3


def _set_title(title, console):
    if os.name == 'nt':
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW(title)
        except Exception:
            pass
    elif console.ansi:
        console.out.write(f'\x1b]0;{title}\x07')
        console.out.flush()


def _show_missing_oauth_client(console, paths):
    for path in paths:
        console.write(f'  Erwarteter Speicherort: {path}')
        found = oauth_client_candidates(path)
        if found:
            console.write('  Im Ordner liegt bereits: ' + ', '.join(found))
            console.write('  Diese Datei in „oauth-client.json“ umbenennen.')


def _run(console, config_path, today, opener):
    console.write('Rechnungsabruf')
    console.write('=' * 14)
    from goco.build_info import version_label
    console.write(version_label())
    try:
        config_path = prepare_manager_profile(config_path)
        _, first_run = mailbox_profiles(config_path)
        if first_run:
            console.write('Einmalige Einrichtung: Welches Gmail-Postfach soll durchsucht werden?')
            if not _add_mailbox(console, config_path):
                console.write('Abgebrochen. Es wurde nichts abgerufen.')
                return 0
        info = start_info(config_path, today)
    except (ValueError, OSError) as error:
        console.write(f'Die Konfiguration konnte nicht geladen werden: {error}')
        console.write(f'Nächster Schritt: Datei „{config_path}“ nach der Anleitung prüfen.')
        console.choose('', ['Beenden'], 'Enter beendet')
        return 2

    console.write('Gmail-Konto: ' + ', '.join(info.addresses) if info.addresses else 'Gmail-Konto: keines konfiguriert')
    if info.missing_oauth_clients:
        console.write()
        console.write('Hinweis: Die Datei „oauth-client.json“ fehlt noch. Sie wird für die erste Google-Anmeldung benötigt.')
        _show_missing_oauth_client(console, info.missing_oauth_clients)
    console.write()
    while True:
        console.write('Hauptmenü')
        result = _collect_month(console, config_path, today, opener, info)
        if result is not None:
            return result
        info = start_info(config_path, today)


def _collect_month(console, config_path, today, opener, info):
    while True:
        # The newest closed month is December of last year only in January.
        current = int(info.months[0][:4]) + info.months[0].endswith('-12') if info.months else None
        years = [str(current), str(current - 1)] if current else []
        periods = list(info.months) + years
        choice = console.choose('Für welchen Zeitraum sollen die Belege abgerufen werden?',
                                [month_label(month) for month in info.months]
                                + [f'Ganzes Jahr {y}' for y in years] + ['E-Mail-Konten verwalten'])
        if choice is None:
            console.write('Abgebrochen. Es wurde nichts abgerufen.')
            return 0
        if choice < len(periods):
            break
        _manage_mailboxes(console, config_path)
        info = start_info(config_path, today)
        console.write('Eingerichtete Gmail-Konten: ' + ', '.join(info.addresses))
    month = periods[choice]
    is_year = len(month) == 4
    output_dir = info.documents_dir.parent if is_year else info.documents_dir.parent / month
    console.write()
    console.write(f'Zeitraum:    Ganzes Jahr {month}' if is_year else f'Monat:       {month_label(month)}')
    console.write(f'Zielordner:  {output_dir}')
    console.write()
    if console.choose('Wie möchten Sie fortfahren?', ['Abruf starten', 'Beenden']) != 0:
        console.write('Beendet. Es wurde nichts abgerufen.')
        return 0

    def on_login(mailbox):
        console.write()
        console.write(f'Gmail-Anmeldung für {mailbox["address"]} erforderlich.')
        console.write('Der Browser öffnet sich jetzt. Bitte melden Sie sich an und stimmen Sie dem Lesezugriff zu;')
        console.write('danach geht der Abruf hier automatisch weiter.')

    def on_mailbox_error(mailbox, reason):
        console.write()
        what, step = explain(reason)
        console.write(f'Postfach {mailbox["address"]}: {what}')
        console.write(f'Nächster Schritt: {step}')
        if reason == 'oauth_client_missing':
            _show_missing_oauth_client(console, [Path(mailbox['oauth_client_file'])])
        console.write('Die übrigen eingerichteten Postfächer werden weiter verarbeitet.')

    def on_drive_login(mailbox):
        console.write()
        console.write(f'Google-Drive-Anmeldung für {mailbox.get("drive_account") or mailbox["address"]} erforderlich.')
        console.write('Der Browser öffnet sich jetzt. Bitte dem Lesezugriff auf Google Drive zustimmen.')

    def on_drive_error(mailbox, reason):
        console.write()
        console.write(f'Google Drive: {_drive_reason(reason)} Gmail wird trotzdem abgerufen.')

    def progress(mailbox_id, checked):
        console.status(f'  Abruf läuft … {_plural(checked, "E-Mail", "E-Mails")} geprüft' if checked
                       else '  Abruf läuft … Gmail wird durchsucht')

    console.write()
    console.status('  Abruf wird vorbereitet …')
    result = dispatch(config_path, GuidedCollect(month, on_login, progress, on_mailbox_error,
                                                 on_drive_login, on_drive_error))
    console.write()
    console.write()
    if result.error is not None:
        what, step = explain(result.error)
        console.write(f'Der Abruf konnte nicht durchgeführt werden. {what}')
        if result.error == 'oauth_client_missing':
            _show_missing_oauth_client(console, info.missing_oauth_clients)
        console.write(f'Nächster Schritt: {step}')
    else:
        rows = result.data.account_results
        from .diagnostics import period_summary_lines
        for line in period_summary_lines(result.data, lambda reason: _drive_reason(reason)):
            console.write(line)
        console.write()
        console.write(f'Ergebnis für {"das Jahr " + month if is_year else month_label(month)}:')
        width = max(len(info.products.get(row['account_id'], row['account_id'])) for row in rows)
        for row in rows:
            name = info.products.get(row['account_id'], row['account_id'])
            console.write(f'  {name.ljust(width)}  {describe(row, result.data.outcomes)}')
        console.write()
        from .diagnostics import pdf_problem_lines, skipped_lines
        skipped = skipped_lines(result.data.outcomes, info.products)
        if skipped:
            console.write('Übersprungene Dateien und E-Mails:')
            for line in skipped:
                console.write(line)
            console.write()
        problems = pdf_problem_lines(result.data.outcomes, info.products)
        if problems:
            console.write('PDF-Auswertung zur Prüfung:')
            for line in problems:
                console.write(line)
            console.write()
        hints = review_hints(result.data.outcomes)
        if hints:
            console.write('Hinweise zu den Prüffällen:')
            for account_id, count, what, step in hints:
                name = info.products.get(account_id, account_id)
                prefix = f'{count}× ' if count > 1 else ''
                console.write(f'  {name}: {prefix}{what} Nächster Schritt: {step}')
            console.write()
        if any(row['status'] in ('failed', 'auth_required') for row in rows):
            console.write('Mindestens ein Abruf ist fehlgeschlagen; der nächste Schritt steht in der jeweiligen Zeile.')
        if any(row['review'] for row in rows):
            console.write(f'Prüffälle liegen zur Durchsicht im Ordner {info.documents_dir.parent / "review"}.')
        if any(row['metadata_review'] for row in rows):
            console.write('Gespeicherte PDFs mit ausstehender Prüfung: Rechnungsdaten werden später ergänzt.')
    console.write()
    if result.error is None:
        _ask_missing_statements(console, config_path, month, result.data.bank)
    while True:
        choice = console.choose('Was möchten Sie tun?',
                                ['Hauptmenü', 'Belegordner öffnen', 'ZIP-Datei erstellen', 'Beenden'])
        if choice == 0:
            return None
        if choice == 2:
            from goco.controller.commands import ExportPeriod
            from .diagnostics import zip_summary_lines
            exported = dispatch(config_path, ExportPeriod(month))
            if exported.error is None:
                for line in zip_summary_lines(exported.data):
                    console.write(line)
            else:
                console.write(f'Die ZIP-Datei konnte nicht erstellt werden: {exported.error}')
            continue
        if choice != 1:
            return result.exit_code
        if not opener(output_dir):
            console.write(f'Belegordner: {output_dir}')


def _ask_missing_statements(console, config_path, period, bank):
    """Offer to provide a missing card statement; only the comparison is repeated."""
    from goco.controller.commands import ReconcilePeriod
    from .diagnostics import period_bank_lines, provided_lines
    while bank and bank.get('gaps'):
        choice = console.choose('Kreditkartenabrechnung fehlt – wie weiter?',
                                ['Lokale PDF-Datei angeben', 'PDF liegt jetzt im Drive-Ordner – erneut suchen',
                                 'Überspringen (Zahlungsabgleich bleibt unvollständig)'])
        if choice == 0:
            path = console.read_text('Pfad zur Kreditkartenabrechnung (PDF), q = zurück:')
            if not path:
                continue
            command = ReconcilePeriod(period, (path.strip().strip('"'),))
        elif choice == 1:
            command = ReconcilePeriod(period, rescan_drive=True)
        else:
            console.write('Der Zahlungsabgleich bleibt unvollständig. Die Belege sind gesammelt.')
            return
        again = dispatch(config_path, command)
        if again.error is not None:
            console.write(f'Der Abgleich konnte nicht wiederholt werden: {again.error}')
            continue
        for line in provided_lines(again.data) + period_bank_lines(again.data):
            console.write(line)
        console.write()
        bank = again.data


def _add_mailbox(console, config_path):
    while True:
        address = console.read_text('Gmail- oder Google-Workspace-Adresse eingeben (q zum Abbrechen):')
        if address is None:
            return False
        result = dispatch(config_path, AddMailbox(address))
        if result.error is None:
            console.write('Postfach gespeichert. Beim Abruf wird es einmal über Google freigegeben.')
            return True
        console.write(result.error)

def _manage_mailboxes(console, config_path):
    while True:
        boxes, _ = mailbox_profiles(config_path)
        console.write('Eingerichtete Postfächer: ' + ', '.join(address for _, address in boxes))
        choice = console.choose('E-Mail-Konten verwalten', [
            'Postfach hinzufügen', 'Postfach aus dem Abruf entfernen', 'Zurück'])
        if choice is None or choice == 2:
            return
        if choice == 0:
            _add_mailbox(console, config_path)
            continue
        selected = console.choose('Welches Postfach soll nicht mehr abgerufen werden?',
                                  [address for _, address in boxes] + ['Zurück'])
        if selected is None or selected == len(boxes):
            continue
        if console.choose('Postfach aus dem Abruf entfernen?', ['Abbrechen', 'Entfernen']) != 1:
            continue
        result = dispatch(config_path, RemoveMailbox(boxes[selected][0]))
        console.write(result.error or 'Postfach aus dem Abruf entfernt. Gespeicherte Belege bleiben erhalten.')
