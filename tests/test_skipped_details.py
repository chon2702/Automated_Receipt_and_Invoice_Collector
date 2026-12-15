"""Skipped PDFs remain explainable after the collection has finished."""
import io
import json
from types import SimpleNamespace

from goco.models import CollectRequest
from test_gmail_pdf_search import FakeGmail, SUPPORT, scenario_runner

def test_skipped_pdf_has_filename_and_message_reference_and_is_persisted(config_file):
    runner, store = scenario_runner(config_file, FakeGmail([SUPPORT]), link_account=False)
    summary = runner.collect(CollectRequest('2026-10', ('anthropic-claude',)))
    skipped = next(item for item in summary.outcomes if item['outcome'] == 'skipped')
    details = skipped['details']
    part = SUPPORT['payload']['parts'][-1]
    assert details['filename'] == part['filename']
    assert details['message_id'] == SUPPORT['id']
    assert details['mailbox_id'] == 'mail'
    assert details['mailbox_address'] == 'finance@example.test'
    assert details['subject'] == next(h['value'] for h in SUPPORT['payload']['headers'] if h['name'] == 'Subject')
    runs = list((store.root/'runs').glob('*.json'))
    assert json.loads(runs[0].read_text())['outcomes'][0]['details'] == details
    assert not list((store.root/'review').glob('*.json'))
    assert store.documents() == []

def test_cli_and_interactive_render_filename_mailbox_reason_and_gmail_reference(config_file, capsys):
    from goco.view.cli import _render_collection
    from goco.view.diagnostics import skipped_lines
    runner, _ = scenario_runner(config_file, FakeGmail([SUPPORT]), link_account=False)
    summary = runner.collect(CollectRequest('2026-10', ('anthropic-claude',), dry_run=True))
    _render_collection(summary, SimpleNamespace(format='text'))
    text = capsys.readouterr().out
    lines = chr(10).join(skipped_lines(summary.outcomes, {'anthropic-claude': 'Claude'}))
    for value in (SUPPORT['id'], 'finance@example.test', 'Kein Rechnungsmerkmal', SUPPORT['payload']['parts'][-1]['filename']):
        assert value in text
        assert value in lines

def test_old_run_without_details_still_renders_and_terminal_codes_are_neutralized():
    from goco.view.diagnostics import skipped_lines
    old = dict(account_id='a', outcome='skipped', reason='no_invoice_feature')
    assert skipped_lines([old])
    detailed = dict(old, details=dict(filename='bad'+chr(27)+'[2J.pdf',
                     subject='subject'+chr(10)+'forged', message_id='a/b?token=bad',
                     mailbox_address='example@gmail.com'))
    text = chr(10).join(skipped_lines([detailed]))
    assert chr(27) not in text
    assert 'subject'+chr(10)+'forged' not in text
    assert 'a%2Fb%3Ftoken%3Dbad' in text


def test_interactive_flow_displays_skipped_details(config_file, monkeypatch):
    from datetime import date
    from goco.view import interactive
    from goco.controller import guided
    from goco.controller import runner as runner_module
    runner, _ = scenario_runner(config_file, FakeGmail([SUPPORT]), link_account=False)
    config_path = runner.config.path
    client = FakeGmail([SUPPORT])
    monkeypatch.setattr(guided, 'make_client', lambda mailbox: client)
    monkeypatch.setattr(runner_module, 'make_client', lambda mailbox, dry_run=False: client)
    keys = iter(['enter', 'enter', 'esc'])
    output = io.StringIO()
    assert interactive.run(config_path, keys=lambda: next(keys), out=output, today=date(2026,11,12)) == 0
    text = output.getvalue()
    assert 'Übersprungene Dateien und E-Mails:' in text
    assert SUPPORT['payload']['parts'][-1]['filename'] in text
    assert 'finance@example.test' in text
    assert '#all/' + SUPPORT['id'] in text

def test_dry_run_details_are_available_without_persisting(config_file):
    runner, store = scenario_runner(config_file, FakeGmail([SUPPORT]), link_account=False)
    summary = runner.collect(CollectRequest('2026-10', ('anthropic-claude',), dry_run=True))
    assert summary.outcomes[0]['details']['message_id'] == SUPPORT['id']
    assert not list(store.root.rglob('*.json'))

def test_json_output_contains_machine_readable_provenance(config_file, capsys):
    from goco.view.cli import _render_collection
    runner, _ = scenario_runner(config_file, FakeGmail([SUPPORT]), link_account=False)
    summary = runner.collect(CollectRequest('2026-10', ('anthropic-claude',), dry_run=True))
    _render_collection(summary, SimpleNamespace(format='json'))
    data = json.loads(capsys.readouterr().out)
    assert data['outcomes'][0]['details']['message_id'] == SUPPORT['id']
    assert data['accounts'][0]['skipped'] == 1
