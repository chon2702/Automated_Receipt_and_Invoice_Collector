"""A Gmail login problem belongs to that mailbox, while other accounts continue."""
import json
from pathlib import Path

import pytest
from goco.controller import dispatch
from goco.controller.guided import GuidedCollect
from goco.models.accounts.config import load_config
from goco.models.integrations.mail.auth import AuthRequired
from test_gmail_pdf_search import FakeGmail, ANTHROPIC, gmail_account, write_config

@pytest.fixture
def two_mailboxes(config_file):
    write_config(config_file, [
        gmail_account('bad-claude', 'Claude', ['Anthropic'], vendor_id='anthropic', mailbox_id='bad'),
        gmail_account('good-claude', 'Claude', ['Anthropic'], vendor_id='anthropic', mailbox_id='good'),
    ])
    data = json.loads(config_file.read_text())
    base = data['mailboxes'][0]
    data['mailboxes'] = [dict(base, id=ident, address=ident+'@example.org', secret_ref=ident)
                         for ident in ('bad', 'good')]
    config_file.write_text(json.dumps(data))
    return config_file

@pytest.mark.parametrize('failure', ['credential_store_unavailable', 'login_failed', 'oauth_client_missing',
                                    'mailbox_identity_mismatch'])
def test_bad_login_does_not_prevent_good_mailbox_collection(two_mailboxes, monkeypatch, failure):
    from goco.controller import guided
    from goco.controller import runner
    connects = []
    client = FakeGmail([ANTHROPIC])
    def connect(mailbox, dry_run=False):
        connects.append(mailbox['id'])
        if mailbox['id'] == 'bad':
            raise AuthRequired(failure if failure == 'credential_store_unavailable' else 'login_required')
        return client
    monkeypatch.setattr(guided, 'make_client', connect)
    monkeypatch.setattr(runner, 'make_client', connect)
    monkeypatch.setattr(guided, 'require_oauth_client', lambda mailbox: None)
    def authorize(mailbox):
        raise AuthRequired(failure)
    monkeypatch.setattr(guided, 'authorize', authorize)
    result = dispatch(two_mailboxes, GuidedCollect('2026-10'))
    assert result.error is None
    assert result.exit_code == 1
    summary = result.data
    bad = [row for row in summary.outcomes if row['account_id'] == 'bad-claude']
    good = [row for row in summary.outcomes if row['account_id'] == 'good-claude']
    assert len(bad) == 1 and bad[0]['outcome'] == 'auth_required'
    assert bad[0]['reason'] == failure
    assert len([row for row in good if row['document_id']]) == 2
    assert connects == ['bad', 'good']
    assert next(c for c in summary.coverage if c['mailbox_id'] == 'bad')['success'] is False
    assert next(c for c in summary.coverage if c['mailbox_id'] == 'good')['success'] is True
    config = load_config(two_mailboxes)
    run = next((config.storage_root/'runs').glob('*.json'))
    assert json.loads(run.read_text())['outcomes'] == summary.outcomes

def test_missing_oauth_file_is_not_retried_and_other_mailbox_runs(two_mailboxes, monkeypatch):
    from goco.controller import guided
    client = FakeGmail([ANTHROPIC])
    monkeypatch.setattr(guided, 'make_client', lambda box: (_ for _ in ()).throw(AuthRequired('login_required'))
                        if box['id']=='bad' else client)
    monkeypatch.setattr(guided, 'authorize', lambda box: pytest.fail('Missing OAuth cannot open consent'))
    result = dispatch(two_mailboxes, GuidedCollect('2026-10'))
    assert result.error is None and result.exit_code == 1
    assert any(o['reason']=='oauth_client_missing' for o in result.data.outcomes)
    assert sum(o['account_id']=='good-claude' and bool(o['document_id']) for o in result.data.outcomes)==2

def test_keyboard_interrupt_still_cancels_the_whole_run(two_mailboxes, monkeypatch):
    from goco.controller import guided
    calls=[]
    def connect(box):
        calls.append(box['id'])
        raise KeyboardInterrupt
    monkeypatch.setattr(guided, 'make_client', connect)
    result = dispatch(two_mailboxes, GuidedCollect('2026-10'))
    assert result.error == 'operation_interrupted'
    assert calls == ['bad']


def test_ui_names_failed_mailbox_and_still_shows_saved_documents(two_mailboxes, monkeypatch):
    from datetime import date
    import io
    from goco.controller import guided
    from goco.view import interactive
    client = FakeGmail([ANTHROPIC])
    monkeypatch.setattr(guided, 'make_client', lambda box: (_ for _ in ()).throw(AuthRequired('credential_store_unavailable'))
                        if box['id']=='bad' else client)
    keys = iter(['enter', 'enter', 'esc'])
    output = io.StringIO()
    result = interactive.run(two_mailboxes, keys=lambda: next(keys), out=output, today=date(2026,11,12))
    assert result == 1
    text = output.getvalue()
    assert 'Postfach bad@example.org:' in text
    assert 'Die übrigen eingerichteten Postfächer werden weiter verarbeitet.' in text
    assert 'Claude (good@example.org)' in text
    assert '2 PDFs gespeichert' in text
    assert 'Claude (bad@example.org)' in text
    assert 'Abruf fehlgeschlagen' in text

def test_failed_mailbox_after_good_one_does_not_discard_success(two_mailboxes, monkeypatch):
    from goco.controller import guided
    data = json.loads(two_mailboxes.read_text())
    data['accounts'].reverse()
    two_mailboxes.write_text(json.dumps(data))
    client = FakeGmail([ANTHROPIC])
    monkeypatch.setattr(guided, 'make_client', lambda box: (_ for _ in ()).throw(AuthRequired('credential_store_unavailable'))
                        if box['id']=='bad' else client)
    result = dispatch(two_mailboxes, GuidedCollect('2026-10'))
    assert result.error is None and result.exit_code == 1
    assert sum(o['account_id']=='good-claude' and bool(o['document_id']) for o in result.data.outcomes) == 2

def test_successful_reauthorization_does_not_mark_mailbox_failed(two_mailboxes, monkeypatch):
    from goco.controller import guided
    calls=[]
    client=FakeGmail([ANTHROPIC])
    def connect(box):
        calls.append(box['id'])
        if box['id']=='bad' and calls.count('bad')==1:
            raise AuthRequired('login_required')
        return client
    monkeypatch.setattr(guided,'make_client',connect)
    monkeypatch.setattr(guided,'require_oauth_client',lambda box:None)
    authorized=[]
    monkeypatch.setattr(guided,'authorize',lambda box:authorized.append(box['id']))
    result=dispatch(two_mailboxes,GuidedCollect('2026-10'))
    assert result.error is None and result.exit_code==0
    assert authorized==['bad']
    assert all(c['success'] for c in result.data.coverage)
    assert not any(o['outcome']=='auth_required' for o in result.data.outcomes)
