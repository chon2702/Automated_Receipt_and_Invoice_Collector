"""Interactive German start: month choice, cancel, sign-in, progress and result lines."""

from datetime import date, datetime, timezone
import os
import io
import json

import pytest

from goco.models.time import recent_closed_months
from test_gmail_pdf_search import ACCOUNTS, ANTHROPIC, AMBIGUOUS, STRIPE, SUPPORT, FakeGmail, write_config


@pytest.mark.parametrize('today, expected', [
    (date(2026, 11, 12), ['2026-10', '2026-09', '2026-08']),
    (date(2027, 1, 1), ['2026-12', '2026-11', '2026-10']),
    (date(2027, 2, 28), ['2027-01', '2026-12', '2026-11']),
    (date(2026, 3, 31), ['2026-02', '2026-01', '2025-12']),
])
def test_last_three_closed_months_newest_first(today, expected):
    assert recent_closed_months(today)[:3] == expected
    assert len(recent_closed_months(today)) == 12
    assert recent_closed_months(today, count=3) == expected


def test_today_uses_configured_time_zone(monkeypatch):
    import goco.models.time as time_module

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            # 30 November, 23:30 UTC is already 1 December in Berlin.
            return datetime(2026, 11, 30, 23, 30, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(time_module, 'datetime', Clock)
    assert time_module.today_in('Europe/Berlin') == date(2026, 12, 1)
    assert recent_closed_months(time_module.today_in('Europe/Berlin'))[0] == '2026-11'
    assert recent_closed_months(time_module.today_in('UTC'))[0] == '2026-10'


@pytest.fixture
def manager(config_file):
    write_config(config_file, ACCOUNTS)
    data = json.loads(config_file.read_text())
    data['mailboxes'][0]['address'] = 'manager@example.org'
    data['mailboxes'][0]['oauth_client_file'] = 'oauth-client.json'
    config_file.write_text(json.dumps(data))
    return config_file


def keys(*names):
    sequence = iter(names)
    return lambda: next(sequence)


def start(config_file, *names, today=date(2026, 11, 12), opened=None):
    from goco.view.interactive import run
    out = io.StringIO()
    opener = (lambda path: opened.append(path) or True) if opened is not None else (lambda path: True)
    code = run(config_file, keys(*names), out, today, opener)
    return code, out.getvalue()


@pytest.fixture
def gmail(monkeypatch):
    """Patch Gmail access in both the guided controller and the runner."""
    import goco.controller.guided as guided
    import goco.controller.runner as runner
    monkeypatch.setattr(guided, 'require_oauth_client', lambda mailbox: None)

    state = {'client': FakeGmail([ANTHROPIC, STRIPE, SUPPORT, AMBIGUOUS]), 'connect': [], 'logins': []}

    def connect(mailbox, dry_run=False):
        state['connect'].append(mailbox['id'])
        failure = state.get('fail')
        if failure:
            raise failure.pop(0) if isinstance(failure, list) else failure
        return state['client']

    monkeypatch.setattr(guided, 'make_client', connect)
    monkeypatch.setattr(runner, 'make_client', connect)
    monkeypatch.setattr(guided, 'authorize', lambda mailbox: state['logins'].append(mailbox['address']))
    return state


def test_start_shows_address_and_three_months_with_newest_preselected(manager, gmail):
    code, out = start(manager, 'esc')
    assert code == 0
    assert 'Gmail-Konto: manager@example.org' in out
    assert 'Für welchen Zeitraum sollen die Belege abgerufen werden?' in out
    assert '  > Oktober 2026\n    September 2026\n    August 2026\n' in out
    assert 'Abgebrochen. Es wurde nichts abgerufen.' in out
    assert gmail['connect'] == []


def test_january_offers_previous_year(manager, gmail):
    _, out = start(manager, 'esc', today=date(2027, 1, 15))
    assert '  > Dezember 2026\n    November 2026\n    Oktober 2026\n' in out


def test_arrow_keys_choose_month_and_quit_before_collection(manager, gmail):
    # Down wraps from August back to Oktober, up wraps from Oktober to August.
    code, out = start(manager, 'down', 'down', 'down', 'up', 'up', 'enter', 'down', 'enter')
    assert code == 0
    assert 'Monat:       September 2026' in out
    assert f'Zielordner:  {manager.parent / "documents" / "2026-09"}' in out
    assert '  > Abruf starten\n    Beenden\n' in out
    assert 'Beendet. Es wurde nichts abgerufen.' in out
    assert gmail['connect'] == []


def test_esc_at_confirmation_cancels_before_collection(manager, gmail):
    code, out = start(manager, 'enter', 'esc')
    assert code == 0 and 'Beendet. Es wurde nichts abgerufen.' in out
    assert gmail['connect'] == [] and not (manager.parent / 'documents').exists()


def test_run_shows_one_line_per_vendor_and_opens_folder(manager, gmail):
    opened = []
    code, out = start(manager, 'enter', 'enter', 'down', 'enter', 'down', 'down', 'down', 'enter', opened=opened)
    assert code == 0
    assert 'Abruf läuft … 4 E-Mails geprüft' in out
    assert 'Ergebnis für Oktober 2026:' in out
    lines = [line.strip() for line in out.splitlines()]
    assert ('Claude          2 PDFs gespeichert (bei 2 Prüfung der Rechnungsdaten ausstehend), '
            '1 PDF übersprungen (kein Rechnungsmerkmal)') in lines
    assert 'Voiceflow       1 PDF gespeichert (bei 1 Prüfung der Rechnungsdaten ausstehend), 1 Prüffall' in lines
    assert 'Webflow         1 Prüffall' in lines
    assert 'Make / Celonis  keine passenden E-Mails' in lines
    assert any(line.startswith('Prüffälle liegen zur Durchsicht im Ordner') for line in lines)
    assert '  > Hauptmenü\n    Belegordner öffnen\n    ZIP-Datei erstellen\n    Beenden\n' in out
    assert opened == [manager.parent / 'documents' / '2026-10']

    code, out = start(manager, 'enter', 'enter', 'esc')
    lines = [line.strip() for line in out.splitlines()]
    assert 'Claude          2 PDFs bereits vorhanden, 1 PDF übersprungen (kein Rechnungsmerkmal)' in lines


def test_missing_login_opens_browser_and_continues_same_run(manager, gmail):
    from goco.models.integrations.mail.auth import AuthRequired
    gmail['fail'] = [AuthRequired('login_required')]
    code, out = start(manager, 'enter', 'enter', 'esc')
    assert code == 0
    assert gmail['logins'] == ['manager@example.org']
    assert 'Der Browser öffnet sich jetzt.' in out
    assert 'Claude          2 PDFs gespeichert' in out
    runs = list((manager.parent / 'documents' / 'runs').glob('*.json'))
    assert len(runs) == 1


def test_failed_retrieval_stays_visible_with_next_step(manager, gmail):
    from goco.models.integrations.mail.gmail import TransportError
    gmail['fail'] = TransportError('gmail_network_failed')
    code, out = start(manager, 'enter', 'enter', 'esc')
    assert code == 1
    assert ('Claude          Abruf fehlgeschlagen. Keine Verbindung zu Gmail. '
            'Nächster Schritt: Internetverbindung prüfen und erneut starten.') in out
    assert 'Mindestens ein Abruf ist fehlgeschlagen' in out
    assert out.rstrip().endswith('(↑/↓ auswählen · Enter bestätigen · Esc abbrechen)')


def test_sign_in_problem_is_explained(manager, gmail, monkeypatch):
    import goco.controller.guided as guided
    from goco.models.integrations.mail.auth import AuthRequired

    def missing(mailbox):
        raise AuthRequired('oauth_client_missing')

    monkeypatch.setattr(guided, 'authorize', missing)
    gmail['fail'] = [AuthRequired('login_required')]
    code, out = start(manager, 'enter', 'enter', 'esc')
    assert code == 1
    assert 'Die Datei „oauth-client.json“ für die Google-Anmeldung fehlt.' in out
    assert 'Nächster Schritt: Die OAuth-Client-Datei wie in der ANLEITUNG beschrieben' in out


def test_missing_oauth_client_is_reported_before_announcing_browser(manager, monkeypatch):
    import goco.controller.guided as guided
    import goco.controller.runner as runner
    from goco.models.integrations.mail.auth import AuthRequired

    def no_login(mailbox, dry_run=False):
        raise AuthRequired('login_required')

    monkeypatch.setattr(guided, 'make_client', no_login)
    monkeypatch.setattr(runner, 'make_client', no_login)
    code, out = start(manager, 'enter', 'enter', 'esc')
    assert code == 1
    assert 'Der Browser öffnet sich' not in out
    assert 'Die Datei „oauth-client.json“ für die Google-Anmeldung fehlt.' in out
    expected = manager.parent / 'oauth-client.json'
    # The location is shown on the start screen and again with the failure.
    assert out.count(f'Erwarteter Speicherort: {expected}') == 2


def test_misnamed_oauth_client_download_is_pointed_out(manager):
    (manager.parent / 'client_secret_123-abc.apps.googleusercontent.com.json').write_text('{}')
    code, out = start(manager, 'esc')
    assert code == 0
    assert 'Hinweis: Die Datei „oauth-client.json“ fehlt noch.' in out
    assert 'Im Ordner liegt bereits: client_secret_123-abc.apps.googleusercontent.com.json' in out
    assert 'Diese Datei in „oauth-client.json“ umbenennen.' in out


def test_present_oauth_client_shows_no_hint(manager):
    (manager.parent / 'oauth-client.json').write_text('{}')
    code, out = start(manager, 'esc')
    assert code == 0 and 'oauth-client.json' not in out


def test_missing_oauth_client_file_is_detected(tmp_path):
    from goco.controller.guided import authorize
    from goco.models.integrations.mail.auth import AuthRequired
    with pytest.raises(AuthRequired, match='oauth_client_missing'):
        authorize({'oauth_client_file': str(tmp_path / 'oauth-client.json')})


def test_broken_configuration_names_next_step(tmp_path):
    code, out = start(tmp_path / 'missing.json', 'enter')
    assert code == 2
    assert 'Die Konfiguration konnte nicht geladen werden' in out and 'Nächster Schritt' in out


def test_cli_start_command_and_collect_unchanged(manager, gmail, monkeypatch, capsys):
    from goco.view import cli
    import goco.view.interactive as interactive
    calls = []
    monkeypatch.setattr(interactive, 'run', lambda path: calls.append(path) or 0)
    assert cli.main(['--config', str(manager), 'start']) == 0
    assert calls == [str(manager)]
    assert cli.main(['--config', str(manager), 'collect', '--all', '--month', '2026-10', '--format', 'json']) == 0
    assert json.loads(capsys.readouterr().out)['counts']['review_required'] >= 3


def test_unexpected_error_keeps_window_open(manager, gmail, monkeypatch):
    import goco.view.interactive as interactive
    monkeypatch.setattr(interactive, 'dispatch', lambda *args: 1 / 0)
    code, out = start(manager, 'enter', 'enter', 'enter')
    assert code == 3
    assert 'Unerwarteter Fehler' in out and 'ZeroDivisionError' in out
    assert out.rstrip().endswith('(Enter beendet)')


def test_windows_console_keys_are_decoded(monkeypatch):
    import sys
    import types
    from goco.view import interactive
    # msvcrt.getwch returns a prefix (\xe0 or \x00) and a scan code for arrow keys.
    stream = iter(['\xe0', 'H', '\x00', 'P', '\r', '\x1b', 'x'])
    monkeypatch.setitem(sys.modules, 'msvcrt', types.SimpleNamespace(getwch=lambda: next(stream)))
    assert [interactive._windows_key() for _ in range(5)] == ['up', 'down', 'enter', 'esc', None]


@pytest.mark.skipif(os.name != "posix", reason="Requires a POSIX terminal (pty and termios)")
def test_mac_terminal_arrow_keys_are_decoded(monkeypatch):
    """macOS Terminal sends ESC [ A, or ESC O A in application cursor mode."""
    import pty
    import sys
    import threading
    from goco.view import interactive
    leader, follower = pty.openpty()
    try:
        with open(follower, 'rb', buffering=0, closefd=False) as stream:
            monkeypatch.setattr(sys, 'stdin', stream)
            results = []
            for data in (b'\x1b[A', b'\x1bOB', b'\x1bOA', b'\r', b'\x1b', b'\x03'):
                # Type after the reader switched to raw mode, which discards earlier input.
                typing = threading.Timer(0.2, os.write, (leader, data))
                typing.start()
                results.append(interactive._posix_key())
                typing.join()
    finally:
        os.close(leader)
        os.close(follower)
    assert results == ['up', 'down', 'up', 'enter', 'esc', 'esc']


def test_mac_opens_document_folder_in_finder(monkeypatch, tmp_path):
    from goco.view import interactive
    calls = []

    class Done:
        returncode = 0

    monkeypatch.setattr(interactive, 'MAC', True)
    monkeypatch.setattr(interactive.os, 'name', 'posix')
    monkeypatch.setattr(interactive.subprocess, 'run', lambda command, **options: calls.append(command) or Done())
    folder = tmp_path / 'Belege' / 'documents'
    assert interactive.open_folder(folder) is True
    assert folder.is_dir() and calls == [['/usr/bin/open', str(folder)]]



def test_twelve_months_and_return_to_main_menu_after_collection(manager, gmail):
    code, out = start(manager, 'enter', 'enter', 'enter', 'esc')
    assert code == 0
    assert 'November 2025' in out
    assert 'Oktober 2025' not in out
    assert out.count('Für welchen Zeitraum sollen die Belege abgerufen werden?') == 2
    assert out.count('Hauptmenü') >= 3
    assert len(gmail['connect']) == 1


def test_failed_collection_can_return_to_main_menu(manager, gmail):
    from goco.models.integrations.mail.gmail import TransportError
    gmail['fail'] = TransportError('gmail_network_failed')
    code, out = start(manager, 'enter', 'enter', 'enter', 'esc')
    assert code == 0  # Explicitly left from the main menu after seeing the error.
    assert 'Mindestens ein Abruf ist fehlgeschlagen' in out
    assert out.count('Für welchen Zeitraum sollen die Belege abgerufen werden?') == 2
