"""Simulated installation through the real CLI, profile, OAuth, runner and storage.

Only Google browser consent, Gmail transport and the OS credential vault are
replaced. No real mailbox, browser, credential or user profile is accessed.
"""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date, datetime
import io
import json
from pathlib import Path
import re

import pytest
from google.oauth2.credentials import Credentials

from goco.models.accounts.config import load_config
from goco.models.documents.pdf_text import _extract_pdf_text
from goco.models.persistence.storage import read_documents, read_runs
from goco.models.vendors.generated import manager_template
from test_gmail_pdf_search import raw_message, pdf_part
from test_pdf_classification import pdf

FIRST = 'manager-one@example.org'
SECOND = 'manager-two@example.org'

class TestVault:
    __test__ = False

    def __init__(self, path):
        self.path = path

    def get_password(self, service, key):
        values = json.loads(self.path.read_text()) if self.path.exists() else {}
        return values.get(service + ':' + key)

    def set_password(self, service, key, value):
        values = json.loads(self.path.read_text()) if self.path.exists() else {}
        values[service + ':' + key] = value
        self.path.write_text(json.dumps(values))

class Inbox:
    """Subset of Gmail query behavior used here, with duplicate hits and pagination.

    Quoted vendor terms are matched against headers, body, filenames and
    independently extracted PDF text, approximating Gmail PDF indexing.
    This local evaluator is not a proof of Google's indexing behavior.
    """
    def __init__(self, messages):
        self.messages = {message['id']: message for message in messages}
        self.queries = []
        self.reads = []
        self.downloads = []
        self.pdf_texts = {}
        self.attachments = {}
        for message in messages:
            text = []
            for part in message['payload']['parts']:
                if part.get('filename'):
                    ident = part['body']['attachmentId']
                    content = part.pop('_test_content')
                    self.attachments[(message['id'], ident)] = content
                    text.append(_extract_pdf_text(content))
            self.pdf_texts[message['id']] = chr(10).join(text)

    def list_messages(self, query, page_token=None):
        self.queries.append(query)
        phrases = re.findall(r'"([^"]+)"', query)
        matched = []
        for ident, message in self.messages.items():
            timestamp = int(message['internalDate']) // 1000
            after = re.search(r'after:([0-9]+)', query)
            before = re.search(r'before:([0-9]+)', query)
            if after and timestamp <= int(after[1]):
                continue
            if before and timestamp >= int(before[1]):
                continue
            headers = ' '.join(header['value'] for header in message['payload']['headers'])
            filenames = ' '.join(part.get('filename', '') for part in message['payload']['parts'])
            searchable = (headers + ' ' + filenames + ' ' + self.pdf_texts[ident]).casefold()
            if phrases and not any(phrase.casefold() in searchable for phrase in phrases):
                continue
            matched.append(ident)
        start = int(page_token or 0)
        result = {'messages': [{'id': ident} for ident in sorted(matched)[start:start+7]]}
        if start + 7 < len(matched):
            result['nextPageToken'] = str(start + 7)
        return result

    def get_message(self, ident, metadata_only=False):
        self.reads.append(ident)
        assert not metadata_only
        return deepcopy(self.messages[ident])

    def get_attachment(self, message_id, attachment_id):
        self.downloads.append((message_id, attachment_id))
        return self.attachments[(message_id, attachment_id)]

def catalog_messages():
    from goco.models.integrations.mail.pdf_classification import company_names
    messages = []
    expected = {}
    for index, account in enumerate(manager_template()['accounts']):
        issuer = company_names(account)[0]
        lines = [issuer, 'Invoice', account['product'], 'Reference test-' + account['id']]
        if account.get('company_only'):
            lines = [issuer, 'Invoice', 'Unspecified account charges', 'Reference fallback-' + account['vendor_id']]
        content = pdf(lines)
        # Generic names exercise the PDF parser rather than the six known shapes.
        part = pdf_part(str(10000000 + index) + '.pdf', content, attachment_id='pdf-' + account['id'])
        part['_test_content'] = content
        ident = 'invoice-' + account['id']
        message = raw_message(ident, issuer + ' Billing <billing@example.test>',
                              account['product'] + ' invoice', [part], text='Please see the attached invoice.')
        # The template helper's original destination is replaced for this simulation.
        next(h for h in message['payload']['headers'] if h['name'] == 'To')['value'] = FIRST
        messages.append(message)
        expected[ident] = account
    # A document outside the selected month must not leak into its output.
    outside = deepcopy(messages[0])
    outside['id'] = 'outside-month'
    outside['internalDate'] = '1780000000000'
    outside['payload']['parts'][-1]['_test_content'] = messages[0]['payload']['parts'][-1]['_test_content']
    messages.append(outside)
    return messages, expected

@pytest.fixture
def installation(tmp_path, monkeypatch):
    from goco.models.accounts import profiles
    from goco.models.integrations.mail import auth, gmail
    from goco.controller import guided

    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: home))
    for variable in ('LOCALAPPDATA', 'APPDATA', 'USERPROFILE', 'HOME', 'XDG_CONFIG_HOME'):
        monkeypatch.setenv(variable, str(home))
    package = tmp_path / 'installed' / 'Konfiguration'
    package.mkdir(parents=True)
    template = package / 'config.json'
    data = manager_template()
    data['storage_root'] = '../Belege'
    data['state_dir'] = '../Daten'
    template.write_text(json.dumps(data))
    monkeypatch.setattr(guided, 'today_in', lambda zone: date(2026,11,12))

    vault = TestVault(tmp_path / 'simulated-vault.json')
    monkeypatch.setattr(auth, 'system_backend', lambda platform=None: vault)
    messages, expected = catalog_messages()
    first_inbox = Inbox(messages)
    second_inbox = Inbox([])
    inboxes = {FIRST: first_inbox, SECOND: second_inbox}
    consent = []

    class Flow:
        def run_local_server(self, **options):
            assert options['open_browser'] is True
            assert options['access_type'] == 'offline'
            address = options['login_hint']
            consent.append(address)
            return Credentials(
                token='test-token-' + address, refresh_token='test-refresh-' + address,
                token_uri=auth.TOKEN_URI, client_id='test-client', client_secret='test-secret',
                scopes=[auth.READONLY], expiry=datetime(2099,1,1))

    def create_flow(data, scopes):
        assert data['installed']['client_id'] == 'test-client'
        assert scopes == [auth.READONLY]
        return Flow()
    monkeypatch.setattr(auth.InstalledAppFlow, 'from_client_config', create_flow)

    def gmail_client(token, address):
        assert token == 'test-token-' + address
        return inboxes[address]
    monkeypatch.setattr(gmail, 'GmailClient', gmail_client)

    from goco.view.cli import main
    def start(entries, config=template):
        monkeypatch.setattr('sys.stdin', io.StringIO(entries))
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(['--config', str(config), 'start'])
        return code, output.getvalue()

    return dict(start=start, template=template, profile=profiles.profile_directory()/'config.json',
                vault=vault, consent=consent, expected=expected, inbox=first_inbox, home=home)

def test_full_install_oauth_all_services_restart_and_update(installation):
    setup = installation
    start = setup['start']

    # First start: address is saved even though the OAuth file is still absent.
    code, first = start(FIRST + chr(10) + '1'+chr(10)+'1'+chr(10)+'2'+chr(10))
    assert code == 1
    assert 'Einmalige Einrichtung' in first
    assert 'oauth-client.json' in first
    assert setup['consent'] == []
    initial = load_config(setup['profile'])
    assert initial.mailboxes[0]['address'] == FIRST
    assert len(initial.accounts) == 41
    assert not read_documents(initial.storage_root)

    # User places the downloaded client next to the package config, as instructed.
    client = dict(installed=dict(client_id='test-client', client_secret='test-secret',
        auth_uri='https://accounts.google.com/o/oauth2/auth', token_uri='https://oauth2.googleapis.com/token'))
    setup['template'].with_name('oauth-client.json').write_text(json.dumps(client))
    code, second = start('1'+chr(10)+'1'+chr(10)+'2'+chr(10))
    assert code == 0, second
    assert 'Einmalige Einrichtung' not in second
    assert FIRST in second and 'Der Browser öffnet sich jetzt' in second
    assert setup['consent'] == [FIRST]

    config = load_config(setup['profile'])
    docs = read_documents(config.storage_root)
    expected = setup['expected']
    by_source = {source['message_id']: doc for doc in docs for source in doc.sources}
    assert set(by_source) == set(expected), {
        'missing': sorted(set(expected)-set(by_source)), 'extra': sorted(set(by_source)-set(expected))}
    assert len(docs) == 41
    assert {doc.account_id for doc in docs} == {a['id'] for a in config.accounts}
    for ident, account in expected.items():
        doc = by_source[ident]
        assert doc.vendor_id == account['vendor_id'], (ident, doc.vendor_id)
        assert doc.document_type == 'invoice', ident
        assert doc.service_unassigned == account.get('company_only', False), ident
    assert len(list((config.storage_root/'2026-10').rglob('*.pdf'))) == 41
    assert len(set(setup['inbox'].reads)) == 41
    assert len(setup['inbox'].downloads) == 41
    assert {ident for ident, _ in setup['inbox'].downloads} == set(expected)
    assert any(token in setup['vault'].path.read_text() for token in ('test-refresh-',))
    assert 'test-refresh-' not in setup['profile'].read_text()
    assert 'test-token-' not in setup['profile'].read_text()
    assert config.storage_root.is_relative_to(setup['home'])

    # A later launch uses the existing email and OS-vault authorization.
    setup['inbox'].reads.clear()
    code, third = start('1'+chr(10)+'1'+chr(10)+'2'+chr(10))
    assert code == 0, third
    assert 'Einmalige Einrichtung' not in third
    assert 'Der Browser öffnet sich jetzt' not in third
    assert setup['consent'] == [FIRST]
    runs = read_runs(config.storage_root)
    last = max(runs, key=lambda run: run['completed_at'])
    assert sum(o['outcome']=='duplicate' for o in last['outcomes']) == 41
    assert len(read_documents(config.storage_root)) == 41
    assert len(list((config.storage_root/'2026-10').rglob('*.pdf'))) == 41

    # A replacement package uses the same profile.
    updated = setup['template'].parents[1].parent/'new-package/Konfiguration/config.json'
    updated.parent.mkdir(parents=True)
    updated.write_bytes(setup['template'].read_bytes())
    code, fourth = start('q'+chr(10), config=updated)
    assert code == 0 and FIRST in fourth
    assert 'Einmalige Einrichtung' not in fourth

    # The previously checked invoices are retained even if no messages are currently
    # returned by either mailbox. The second account is still independently authorized.
    setup['inbox'].messages.clear()
    # Add a second authorized mailbox. Its empty inbox is a successful no-match scan.
    sequence = chr(10).join(['13','1',SECOND,'3','1','1','3'])+chr(10)
    code, fifth = start(sequence, config=updated)
    assert code == 0, fifth
    config = load_config(setup['profile'])
    assert len(config.accounts) == 82
    assert {box['address'] for box in config.mailboxes} == {FIRST,SECOND}
    assert setup['consent'] == [FIRST,SECOND]
    assert 'keine passenden E-Mails' in fifth
    assert len(read_documents(config.storage_root)) == 41
