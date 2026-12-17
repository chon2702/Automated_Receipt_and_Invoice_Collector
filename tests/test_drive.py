"""Google Drive folder link as an additional receipt source (no network calls)."""
from datetime import datetime
import json
from pathlib import Path
import pytest
from google.oauth2.credentials import Credentials

from goco.controller.drive import DriveCollector
from goco.models.integrations.drive import DriveClient, DriveError, folder_id_from_link, FOLDER, PDF
from goco.models.persistence.index import Index
from goco.models.persistence.storage import DocumentStore
from goco.view.cli import main
from test_gmail_pdf_search import gmail_account, write_config, load, FakeGmail, raw_message, pdf_part
from test_pdf_classification import pdf
from test_sender_independent import ACCOUNTS as BASE

FOLDER_ID = 'FolderAbc1234567890'
LINK = f'https://drive.google.com/drive/folders/{FOLDER_ID}?usp=sharing'
ACCOUNTS = [*BASE, gmail_account('miro', 'Miro')]
CLAUDE = pdf(['Anthropic, PBC', 'Receipt', 'Claude'])
MIRO = pdf(['Invoice', 'Invoice number CLR4ZTGR 0001', 'RealtimeBoard BV dba Miro', 'Bill to', 'Customer'])
UNKNOWN = pdf(['Hotel Example GmbH', 'Rechnung BR-1015', 'Rechnungsbetrag: 110,16 EUR'])
TERMS = pdf(['Allgemeine Geschaeftsbedingungen', '1. Geltungsbereich',
             'Kauf auf Rechnung bietet der Haendler in Zusammenarbeit mit einer Bank an.'])


@pytest.mark.parametrize('link', [
    LINK, f'https://drive.google.com/drive/u/1/folders/{FOLDER_ID}',
    f'https://drive.google.com/open?id={FOLDER_ID}',
    f'https://drive.google.com/drive/folders/{FOLDER_ID}?resourcekey=0-abc'])
def test_folder_links_from_any_owner_are_accepted(link):
    assert folder_id_from_link(link) == FOLDER_ID


@pytest.mark.parametrize('link', [
    '', 'not a link', f'http://drive.google.com/drive/folders/{FOLDER_ID}',
    f'https://example.test/drive/folders/{FOLDER_ID}', f'https://drive.google.com/file/d/{FOLDER_ID}/view',
    "https://drive.google.com/drive/folders/abc' or name contains 'x"])
def test_other_links_are_rejected(link):
    with pytest.raises(ValueError, match='drive_link_invalid'):
        folder_id_from_link(link)


class FakeDrive:
    """A folder tree owned by someone else; records every call."""

    def __init__(self, tree, files):
        self.tree, self.files, self.downloads, self.address = tree, files, [], 'finance@example.test'

    def folder(self, folder_id):
        if folder_id not in self.tree:
            raise DriveError('drive_folder_not_accessible')
        return {'id': folder_id, 'name': 'Belege', 'mimeType': FOLDER}

    def pdf_files(self, folder_id):
        result, pending = [], [(folder_id, '')]
        while pending:
            current, path = pending.pop()
            for item in self.tree[current]:
                if item['mimeType'] == FOLDER:
                    pending.append((item['id'], path + item['name'] + '/'))
                else:
                    result.append({**item, 'folder_path': path})
        return result

    def download(self, file_id, maximum):
        self.downloads.append(file_id)
        return self.files[file_id]


def entry(file_id, name, content, md5=None):
    return {'id': file_id, 'name': name, 'mimeType': PDF, 'md5Checksum': md5 or file_id + '-v1', 'size': str(len(content))}


def setup(config_file, link=LINK):
    data = write_config(config_file, ACCOUNTS)
    data['mailboxes'] = [{**data['mailboxes'][0], 'drive_folder_url': link}]  # never mutate the shared fixture
    config_file.write_text(json.dumps(data))
    cfg = load(config_file)
    store = DocumentStore(cfg.storage_root, Index(cfg.state_dir / 'index.sqlite3'))
    return cfg, store


def drive_tree():
    # No assumed structure: arbitrary nesting and names.
    files = {'f-claude': CLAUDE, 'f-miro': MIRO, 'f-unknown': UNKNOWN, 'f-terms': TERMS}
    tree = {FOLDER_ID: [{'id': 'Sub1234567890a', 'name': 'irgendwas', 'mimeType': FOLDER},
                        entry('f-claude', '123.pdf', CLAUDE),
                        {'id': 'doc-1', 'name': 'Notiz.pdf', 'mimeType': 'application/vnd.google-apps.document'}],
            'Sub1234567890a': [{'id': 'Sub1234567890b', 'name': 'tief', 'mimeType': FOLDER},
                               entry('f-miro', 'scan.pdf', MIRO), entry('f-terms', 'agb.pdf', TERMS)],
            'Sub1234567890b': [entry('f-unknown', 'BR-1015.pdf', UNKNOWN)]}
    tree[FOLDER_ID] = [i for i in tree[FOLDER_ID] if i['mimeType'] != 'application/vnd.google-apps.document']
    return tree, files


def test_collect_saves_new_receipts_in_service_folders_and_skips_unchanged(config_file):
    cfg, store = setup(config_file)
    tree, files = drive_tree()
    drive = FakeDrive(tree, files)
    summary, stats = DriveCollector(cfg, store, 'mail', drive).collect()
    docs = {d.account_id: d for d in store.documents()}
    assert set(docs) == {'anthropic-claude', 'miro'}
    for doc in docs.values():
        assert Path(doc.original_path).parts[2] == doc.account_id
        assert doc.sources[0]['method'] == 'google_drive'
    assert (store.root / docs['miro'].original_path).read_bytes() == MIRO
    reasons = {o['details']['filename']: o['reason'] for o in summary.outcomes}
    assert reasons['BR-1015.pdf'] == 'service_unrecognized' and reasons['agb.pdf'] == 'unrelated_pdf'
    review = next(o for o in summary.outcomes if o['reason'] == 'service_unrecognized')
    assert review['review_id'] and (store.root / 'review' / (review['review_id'] + '.json')).exists()
    assert stats == {'files': 4, 'downloaded': 4, 'unchanged': 0, 'outside_period': 0, 'period_unknown': 0,
                     'statements': 0, 'statements_downloaded': 0}

    again, stats = DriveCollector(cfg, store, 'mail', FakeDrive(tree, files)).collect()
    assert stats == {'files': 4, 'downloaded': 0, 'unchanged': 4, 'outside_period': 0, 'period_unknown': 0,
                     'statements': 0, 'statements_downloaded': 0}
    assert {d.document_id for d in store.documents()} == {d.document_id for d in docs.values()}
    assert {o['reason'] for o in again.outcomes} == {'drive_unchanged'}


def test_changed_file_is_downloaded_again_but_not_stored_twice(config_file):
    cfg, store = setup(config_file)
    tree, files = drive_tree()
    DriveCollector(cfg, store, 'mail', FakeDrive(tree, files)).collect()
    tree[FOLDER_ID] = [entry('f-claude', '123.pdf', CLAUDE, md5='new-revision')]
    drive = FakeDrive(tree, files)
    summary, stats = DriveCollector(cfg, store, 'mail', drive).collect()
    assert drive.downloads == ['f-claude'] and stats['downloaded'] == 1
    assert [o['outcome'] for o in summary.outcomes] == ['duplicate']
    assert len(store.documents()) == 2


def test_receipt_already_collected_from_gmail_is_reused(config_file):
    from goco.controller.runner import Runner
    from goco.models import CollectRequest
    cfg, store = setup(config_file)
    Runner(cfg, {'mail': FakeGmail([raw_message('m', 'a@example.test', 'Files', [pdf_part('r.pdf', CLAUDE)])])},
           store).collect(CollectRequest('2026-10', tuple(a['id'] for a in ACCOUNTS)))
    original, = store.documents()
    tree = {FOLDER_ID: [entry('f-claude', 'Beleg.pdf', CLAUDE)]}
    summary, _ = DriveCollector(cfg, store, 'mail', FakeDrive(tree, {'f-claude': CLAUDE})).collect()
    doc, = store.documents()
    assert doc.document_id == original.document_id and summary.outcomes[0]['outcome'] == 'duplicate'
    assert {s['method'] for s in doc.sources} == {'gmail', 'google_drive'}


def test_catalog_change_rechecks_non_receipts_only(config_file):
    cfg, store = setup(config_file)
    tree, files = drive_tree()
    DriveCollector(cfg, store, 'mail', FakeDrive(tree, files)).collect()
    data = json.loads(config_file.read_text())
    data['accounts'].append(gmail_account('hotel', 'Hotel Example'))
    config_file.write_text(json.dumps(data))
    drive = FakeDrive(tree, files)
    DriveCollector(load(config_file), store, 'mail', drive).collect()
    assert sorted(drive.downloads) == ['f-terms', 'f-unknown']
    assert 'hotel' in {d.account_id for d in store.documents()}


def test_inaccessible_folder_stops_before_any_download(config_file):
    cfg, store = setup(config_file, 'https://drive.google.com/drive/folders/OtherFolder12345')
    drive = FakeDrive(*drive_tree())
    with pytest.raises(DriveError, match='drive_folder_not_accessible'):
        DriveCollector(cfg, store, 'mail', drive).collect()
    assert drive.downloads == [] and store.documents() == []


class Response:
    def __init__(self, status, body):
        self.status_code, self.content = status, json.dumps(body).encode() if not isinstance(body, bytes) else body
    def iter_content(self, size):
        yield self.content
    def close(self):
        pass


class Session:
    def __init__(self, responses):
        self.responses, self.calls = responses, []
    def get(self, url, params=None, headers=None, **options):
        self.calls.append((url, params))
        return self.responses.pop(0)
    def __getattr__(self, name):
        raise AssertionError('only GET requests are allowed: ' + name)


def test_client_only_reads_the_given_folder_tree():
    session = Session([
        Response(200, {'user': {'emailAddress': 'finance@example.test'}}),
        Response(200, {'files': [{'id': 'Child123456789', 'name': '2026', 'mimeType': FOLDER},
                                 {'id': 'File1234567890', 'name': 'a.pdf', 'mimeType': PDF, 'md5Checksum': 'x'}]}),
        Response(200, {'files': [{'id': 'File0987654321', 'name': 'b.PDF', 'mimeType': 'application/octet-stream'}]}),
        Response(200, b'%PDF-1.7 bytes'),
    ])
    client = DriveClient('token', 'finance@example.test', session=session)
    files = client.pdf_files(FOLDER_ID)
    assert [(f['id'], f['folder_path']) for f in files] == [('File1234567890', ''), ('File0987654321', '2026/')]
    assert client.download('File1234567890') == b'%PDF-1.7 bytes'
    queries = [params.get('q') for _, params in session.calls if params and 'q' in params]
    assert queries == [f"'{FOLDER_ID}' in parents and trashed = false", "'Child123456789' in parents and trashed = false"]


@pytest.mark.parametrize('status,body,code', [
    (404, {'error': {'errors': [{'reason': 'notFound'}]}}, 'drive_folder_not_accessible'),
    (403, {'error': {'errors': [{'reason': 'insufficientFilePermissions'}]}}, 'drive_folder_not_accessible'),
    (403, {'error': {'errors': [{'reason': 'accessNotConfigured'}]}}, 'drive_api_disabled'),
    (401, {}, 'drive_login_required'),
])
def test_drive_errors_have_stable_codes(status, body, code):
    session = Session([Response(200, {'user': {'emailAddress': 'finance@example.test'}}), Response(status, body)])
    client = DriveClient('token', 'finance@example.test', session=session, sleep=lambda s: None)
    with pytest.raises(DriveError, match=code):
        client.folder(FOLDER_ID)


def test_signed_in_account_must_be_the_mailbox_account():
    from goco.models.integrations.mail.auth import AuthRequired
    with pytest.raises(AuthRequired, match='mailbox_identity_mismatch'):
        DriveClient('token', 'finance@example.test', session=Session([Response(200, {'user': {'emailAddress': 'x@example.test'}})]))


def test_drive_token_is_separate_and_read_only():
    from goco.models.integrations.mail.auth import AuthRequired, DRIVE_READONLY, READONLY, ensure_credentials
    refs = []
    class Secrets:
        def __init__(self, scope): self.scope = scope
        def get(self, ref):
            refs.append(ref)
            return json.loads(Credentials('t', refresh_token='r', token_uri='https://oauth2.googleapis.com/token',
                                          client_id='c', client_secret='s', scopes=[self.scope],
                                          expiry=datetime(2099, 1, 1)).to_json())
    assert ensure_credentials({'secret_ref': 'mail'}, Secrets(DRIVE_READONLY), scope=DRIVE_READONLY).token == 't'
    assert refs == ['mail-drive']
    with pytest.raises(AuthRequired):
        ensure_credentials({'secret_ref': 'mail'}, Secrets(READONLY), scope=DRIVE_READONLY)


def test_cli_sets_and_changes_folder_link_with_german_messages(config_file, capsys):
    write_config(config_file, ACCOUNTS)
    assert main(['--config', str(config_file), 'drive', 'set-folder', LINK]) == 0
    assert 'Google-Drive-Ordner gespeichert' in capsys.readouterr().out
    other = 'https://drive.google.com/drive/folders/AnotherFolder123'
    assert main(['--config', str(config_file), 'drive', 'set-folder', other]) == 0
    assert 'geändert' in capsys.readouterr().out
    assert load(config_file).mailboxes[0]['drive_folder_url'] == other
    assert main(['--config', str(config_file), 'drive', 'set-folder', 'https://drive.google.com/file/d/abcdefghijk/view']) == 2
    assert 'kein Google-Drive-Ordnerlink' in capsys.readouterr().err
    assert load(config_file).mailboxes[0]['drive_folder_url'] == other


def test_cli_explains_missing_folder_and_shows_collection(config_file, capsys, monkeypatch):
    write_config(config_file, ACCOUNTS)
    assert main(['--config', str(config_file), 'drive', 'check']) == 1
    assert 'noch kein Google-Drive-Ordner' in capsys.readouterr().err
    setup(config_file)
    tree, files = drive_tree()
    monkeypatch.setattr('goco.controller.drive.make_drive_client', lambda mailbox: FakeDrive(tree, files))
    assert main(['--config', str(config_file), 'drive', 'collect']) == 0
    out = capsys.readouterr().out
    assert '4 PDF-Dateien gefunden, 4 heruntergeladen' in out and 'Neu gespeichert: 2' in out
    assert 'irgendwas/tief/BR-1015.pdf · Beleg eines nicht konfigurierten Dienstes' in out
    assert main(['--config', str(config_file), 'drive', 'collect']) == 0
    assert '0 heruntergeladen, 4 unverändert übersprungen' in capsys.readouterr().out


def test_folder_can_belong_to_another_google_account(config_file, capsys, monkeypatch):
    from goco.controller import drive as drive_module
    from goco.models.integrations.mail import auth
    write_config(config_file, ACCOUNTS)
    assert main(['--config', str(config_file), 'drive', 'set-folder', LINK, '--account', 'person@company.test']) == 0
    assert 'person@company.test' in capsys.readouterr().out
    mailbox = load(config_file).mailboxes[0]
    assert auth.drive_account(mailbox) == 'person@company.test' and mailbox['address'] == 'finance@example.test'
    seen = []
    monkeypatch.setattr(drive_module, 'ensure_credentials', lambda mailbox, secrets, scope: type('C', (), {'token': 't'})())
    monkeypatch.setattr(drive_module, 'CredentialStore', lambda: None)
    monkeypatch.setattr(drive_module, 'DriveClient', lambda token, address: seen.append(address))
    drive_module.make_drive_client(mailbox)
    assert seen == ['person@company.test']


def test_invalid_drive_account_is_rejected(config_file):
    from goco.models.accounts.config import ConfigError
    data = write_config(config_file, ACCOUNTS)
    data['mailboxes'] = [{**data['mailboxes'][0], 'drive_account': 'not-an-address'}]
    config_file.write_text(json.dumps(data))
    with pytest.raises(ConfigError, match='drive_account'):
        load(config_file)


def test_customer_billing_address_is_not_a_document_type(config_file):
    # Real GitHub receipts name the customer's rechnung@ mailbox; the file name says receipt.
    cfg, store = setup(config_file)
    data = pdf(['GitHub', 'Thanks for your purchase!', 'Account billed goconut (rechnung@company.test)', 'Total $51.85'])
    tree = {FOLDER_ID: [entry('f-gh', 'github-company-receipt-2026-12-11.pdf', data)]}
    summary, _ = DriveCollector(cfg, store, 'mail', FakeDrive(tree, {'f-gh': data})).collect()
    doc, = store.documents()
    assert (doc.account_id, doc.document_type) == ('github', 'receipt')
