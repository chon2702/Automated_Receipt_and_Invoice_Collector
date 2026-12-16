import io
import json
from pathlib import Path
from datetime import date

import pytest
from goco.models.accounts.config import load_config
from goco.models.accounts.profiles import add_mailbox, needs_setup, prepare_profile, remove_mailbox

TEMPLATE = Path(__file__).resolve().parents[1] / 'config' / 'manager.example.json'

@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: tmp_path / 'home'))
    template = tmp_path / 'package' / 'Konfiguration' / 'config.json'
    template.parent.mkdir(parents=True)
    template.write_bytes(TEMPLATE.read_bytes())
    return template, tmp_path / 'profile'

def test_setup_survives_restart_and_a_different_package_location(profile, tmp_path):
    template, root = profile
    saved = prepare_profile(template, root)
    assert needs_setup(saved)
    add_mailbox(saved, 'First.Manager@gmail.com')
    assert not needs_setup(saved)
    second_package = tmp_path / 'new-version' / 'config.json'
    second_package.parent.mkdir()
    second_package.write_bytes(template.read_bytes())
    assert prepare_profile(second_package, root) == saved
    config = load_config(saved)
    assert config.mailboxes[0]['address'] == 'first.manager@gmail.com'
    assert len(config.accounts) == 41
    assert config.storage_root == Path.home() / 'Documents' / 'goco_invoice_collector' / 'Belege'
    assert json.loads(template.read_text())['mailboxes'][0]['address'] == 'manager@example.test'

def test_additional_mailbox_has_all_services_and_separate_identity(profile):
    template, root = profile
    saved = prepare_profile(template, root)
    add_mailbox(saved, 'first@gmail.com')
    add_mailbox(saved, 'second@gmail.com')
    config = load_config(saved)
    assert len(config.accounts) == 82
    assert len({box['secret_ref'] for box in config.mailboxes}) == 2
    assert len({a['id'] for a in config.accounts}) == 82
    for box in config.mailboxes:
        family = [a for a in config.accounts if a['mailbox_id'] == box['id']]
        assert len(family) == 41
        assert len({a['owner_id'] for a in family}) == 1
    assert len({a['owner_id'] for a in config.accounts}) == 2
    prepare_profile(template, root)
    assert len(load_config(saved).accounts) == 82
    assert 'refresh_token' not in saved.read_text()

def test_updates_add_new_services_to_every_mailbox(profile):
    template, root = profile
    saved = prepare_profile(template, root)
    add_mailbox(saved, 'first@gmail.com')
    add_mailbox(saved, 'second@gmail.com')
    data = json.loads(template.read_text())
    data['accounts'].append(dict(id='new-vendor', vendor_id='new-vendor', product='New Vendor'))
    template.write_text(json.dumps(data))
    prepare_profile(template, root)
    config = load_config(saved)
    assert len(config.accounts) == 84
    assert len([a for a in config.accounts if a['product'] == 'New Vendor']) == 2

@pytest.mark.parametrize('address', ['bad', 'user@', 'manager@example.test'])
def test_bad_address_does_not_change_config(profile, address):
    template, root = profile
    saved = prepare_profile(template, root)
    before = saved.read_bytes()
    with pytest.raises(ValueError):
        add_mailbox(saved, address)
    assert saved.read_bytes() == before

def test_duplicate_address_rejected_without_changes(profile):
    template, root = profile
    saved = prepare_profile(template, root)
    add_mailbox(saved, 'first@gmail.com')
    before = saved.read_bytes()
    with pytest.raises(ValueError, match='bereits'):
        add_mailbox(saved, 'FIRST@gmail.com')
    assert saved.read_bytes() == before

def test_removing_mailbox_keeps_other_mailbox_and_saved_files(profile):
    template, root = profile
    saved = prepare_profile(template, root)
    add_mailbox(saved, 'first@gmail.com')
    add_mailbox(saved, 'second@gmail.com')
    config = load_config(saved)
    config.storage_root.mkdir(parents=True)
    document = config.storage_root / 'existing.pdf'
    document.write_bytes(b'original')
    remove_mailbox(saved, config.mailboxes[0]['id'])
    current = load_config(saved)
    assert [box['address'] for box in current.mailboxes] == ['second@gmail.com']
    assert len(current.accounts) == 41
    assert document.read_bytes() == b'original'
    with pytest.raises(ValueError, match='letzte'):
        remove_mailbox(saved, current.mailboxes[0]['id'])

def test_first_run_prompts_once_and_second_run_reuses_address(profile, monkeypatch):
    from goco.view import interactive
    template, root = profile
    original = prepare_profile
    monkeypatch.setattr(interactive, 'prepare_manager_profile', lambda path: original(path, root))
    entries = iter(['first@gmail.com'])
    monkeypatch.setattr('builtins.input', lambda prompt: next(entries))
    output = io.StringIO()
    assert interactive.run(template, keys=lambda: 'esc', out=output, today=date(2026,12,10)) == 0
    assert 'Einmalige Einrichtung' in output.getvalue()
    monkeypatch.setattr('builtins.input', lambda prompt: pytest.fail('A saved mailbox must not be requested again'))
    output = io.StringIO()
    assert interactive.run(template, keys=lambda: 'esc', out=output, today=date(2026,12,10)) == 0
    assert 'first@gmail.com' in output.getvalue()
    assert 'Einmalige Einrichtung' not in output.getvalue()

def test_oauth_client_copied_separately_and_not_overwritten(profile):
    template, root = profile
    client = template.parent / 'oauth-client.json'
    client.write_text(json.dumps({'installed': {'client_id': 'example', 'client_secret': 'example'}}))
    saved = prepare_profile(template, root)
    assert (root / 'oauth-client.json').is_file()
    assert 'client_secret' not in saved.read_text()
    before = (root / 'oauth-client.json').read_bytes()
    client.write_text(json.dumps({'installed': {'client_id': 'another'}}))
    prepare_profile(template, root)
    assert (root / 'oauth-client.json').read_bytes() == before


def test_readding_an_address_reuses_document_and_credential_identity(profile):
    template, root = profile
    saved = prepare_profile(template, root)
    add_mailbox(saved, 'first@gmail.com')
    original = load_config(saved)
    add_mailbox(saved, 'second@gmail.com')
    remove_mailbox(saved, original.mailboxes[0]['id'])
    add_mailbox(saved, 'first@gmail.com')
    current = load_config(saved)
    box = next(box for box in current.mailboxes if box['address'] == 'first@gmail.com')
    assert box['id'] == original.mailboxes[0]['id']
    assert box['secret_ref'] == original.mailboxes[0]['secret_ref']
    assert {a['id'] for a in current.accounts if a['mailbox_id'] == box['id']} == {a['id'] for a in original.accounts}


def test_interactive_menu_adds_another_mailbox(profile, monkeypatch):
    from goco.view import interactive
    template, root = profile
    saved = prepare_profile(template, root)
    add_mailbox(saved, 'first@gmail.com')
    monkeypatch.setattr(interactive, 'prepare_manager_profile', lambda path: saved)
    monkeypatch.setattr('builtins.input', lambda prompt: 'second@gmail.com')
    sequence = iter([('number', 15), 'enter', ('number', 3), 'esc'])  # 12 months, 2 years, mailboxes
    output = io.StringIO()
    assert interactive.run(template, keys=lambda: next(sequence), out=output, today=date(2026,12,10)) == 0
    assert {box['address'] for box in load_config(saved).mailboxes} == {'first@gmail.com', 'second@gmail.com'}
    assert 'E-Mail-Konten verwalten' in output.getvalue()


def test_scope_update_removes_old_generated_extras_but_preserves_files_and_custom_ids(profile):
    from goco.models.vendors.catalog import RETIRED_SERVICES
    template, root = profile
    saved = prepare_profile(template, root)
    add_mailbox(saved, 'first@gmail.com')
    config = load_config(saved)
    mailbox = config.mailboxes[0]
    owner = config.accounts[0]['owner_id']
    import hashlib
    suffix = hashlib.sha256(mailbox['address'].encode()).hexdigest()[:10]
    data = json.loads(saved.read_text())
    for item in RETIRED_SERVICES:
        data['accounts'].append(dict(item, id=item['id']+'-'+suffix, owner_id=owner,
                                      collection='gmail', mailbox_id=mailbox['id']))
    data['accounts'].append(dict(id='custom-account',vendor_id='custom',product='Custom Provider',
                                 owner_id=owner,collection='gmail',mailbox_id=mailbox['id']))
    saved.write_text(json.dumps(data))
    config.storage_root.mkdir(parents=True)
    old = config.storage_root/'old-original.pdf'
    old.write_bytes(b'preserved original')
    prepare_profile(template, root)
    current = load_config(saved)
    assert len(current.accounts)==42
    assert current.account('custom-account')['product']=='Custom Provider'
    assert not any(a['id']==item['id']+'-'+suffix for item in RETIRED_SERVICES for a in current.accounts)
    assert old.read_bytes()==b'preserved original'
    assert current.mailboxes==config.mailboxes
    before=saved.read_bytes()
    prepare_profile(template, root)
    assert saved.read_bytes()==before


def internal_users(email='va.person@example.test'):
    return {'VA': {'email': email, 'statement_folder': 'Kreditkarte LBBW VA', 'card_last4': '8292'},
            'VL': {'email': 'vl.person@example.test', 'statement_folder': 'Kreditkarte LBBW VL -5384',
                   'card_last4': '5384'},
            'Admin': {'email': 'admin.person@example.test',
                      'statement_folder': ['Kreditkarte LBBW VL -5384', 'Kreditkarte LBBW VA'],
                      'card_last4': ['5384', '8292']}}


def test_internal_card_users_installed_on_first_start_and_kept_on_update(profile):
    template, root = profile
    packaged = template.parent / 'card_users.json'
    packaged.write_text(json.dumps(internal_users()), encoding='utf-8')
    prepare_profile(template, root)
    local = root / 'card_users.json'
    assert json.loads(local.read_text(encoding='utf-8')) == internal_users()
    # The owner edits the local file; an update with a newer packaged file keeps the local one.
    local.write_text(json.dumps(internal_users('changed.locally@example.test')), encoding='utf-8')
    before = local.read_bytes()
    packaged.write_text(json.dumps(internal_users('newer.package@example.test')), encoding='utf-8')
    prepare_profile(template, root)
    assert local.read_bytes() == before


def test_generic_package_and_damaged_packaged_file_install_nothing(profile):
    template, root = profile
    prepare_profile(template, root)
    assert not (root / 'card_users.json').exists()  # generic build: only the example ships
    (template.parent / 'card_users.json').write_text('{"VA": {"email": "x@example.test"}}', encoding='utf-8')
    from goco.models.card_users import CardUserError
    with pytest.raises(CardUserError):
        prepare_profile(template, root)
    assert not (root / 'card_users.json').exists()
