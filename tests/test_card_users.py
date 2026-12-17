"""Person identification by Gmail address and per-person credit card scope (synthetic data)."""
import json
from decimal import Decimal
from datetime import date

import pytest

from goco.controller.collect_period import reconcile_period
from goco.controller.drive import STATEMENT_FOLDER, DriveCollector
from goco.controller.tui_workflows import Workflows
from goco.models import bank, card_users
from goco.models.card_users import CardUser, CardUserError

VA, VL = 'va.person@example.test', 'vl.person@example.test'


def users_file(config_file, va=VA, vl=VL, **extra):
    data = {'VA': {'email': va, 'statement_folder': 'Kreditkarte LBBW VA', **extra.get('VA', {})},
            'VL': {'email': vl, 'statement_folder': 'Kreditkarte LBBW VL -5384', **extra.get('VL', {})}}
    path = card_users.path_for(config_file)
    path.write_text(json.dumps(data), encoding='utf-8')
    return path


def test_example_template_is_valid_and_unconfigured():
    from pathlib import Path
    users = card_users.load(Path(__file__).parents[1] / 'config' / 'card_users.example.json')
    assert [(u.name, u.statement_folder, u.card) for u in users] == [
        ('VA', 'Kreditkarte LBBW VA', '8292'), ('VL', 'Kreditkarte LBBW VL -5384', '5384')]
    assert all(card_users.is_placeholder(u.email) for u in users)
    with pytest.raises(CardUserError, match='card_user_unconfigured'):
        card_users.identify(users, ['someone@example.test'])


def test_identify_by_normalized_address(config_file):
    users = card_users.load(users_file(config_file, va='  VA.Person@Example.TEST '))
    assert card_users.identify(users, ['va.person@example.test']).name == 'VA'
    assert card_users.identify(users, [' VL.PERSON@example.test']).name == 'VL'


@pytest.mark.parametrize('va,vl,emails,reason', [
    ('VA_EMAIL_PLACEHOLDER', 'VL_EMAIL_PLACEHOLDER', [VA], 'card_user_unconfigured'),
    (VA, 'VL_EMAIL_PLACEHOLDER', ['other@example.test'], 'card_user_unknown'),
    (VA, VA, [VA], 'card_users_ambiguous'),
    (VA, VL, [VA, VL], 'card_user_ambiguous'),
    (VA, VL, [], 'card_user_unknown'),
])
def test_identification_failures(config_file, va, vl, emails, reason):
    users = card_users.load(users_file(config_file, va, vl))
    with pytest.raises(CardUserError, match=reason):
        card_users.identify(users, emails)


def test_invalid_or_ambiguous_files(config_file):
    path = card_users.path_for(config_file)
    path.write_text('{"VA": "x"}', encoding='utf-8')
    with pytest.raises(CardUserError, match='card_users_invalid'):
        card_users.load(path)
    path.write_text(json.dumps({'VA': {'email': VA, 'statement_folder': 'A'},
                                'VL': {'email': VL, 'statement_folder': ' a '}}), encoding='utf-8')
    with pytest.raises(CardUserError, match='card_users_ambiguous'):
        card_users.load(path)
    assert card_users.load(config_file.parent / 'absent.json') is None


def test_card_from_folder_or_file():
    users = [CardUser('VA', VA, 'Kreditkarte LBBW VA'), CardUser('VL', VL, 'Kreditkarte LBBW VL -5384')]
    folders = {'Kreditkarte LBBW VA': {'8292'}, 'Kreditkarte LBBW VL -5384': {'5384'}}
    assert card_users.with_card(users[0], users, folders).card == '8292'
    assert card_users.with_card(users[1], users, folders).card == '5384'
    assert card_users.with_card(users[0], users, {}).card is None
    with pytest.raises(CardUserError, match='card_user_card_ambiguous'):
        card_users.with_card(users[0], users, {'Kreditkarte LBBW VA': {'8292', '5384'}})
    fixed = CardUser('VA', VA, 'Kreditkarte LBBW VA', '1111')
    assert card_users.with_card(fixed, users, folders).card == '1111'


# Statements: synthetic, two cards, kept in the archive's statement folder.

def kept(store_root, card, first, last, tag='0'):
    folder = store_root / STATEMENT_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'Karte-{card}_{first}_{last}_{tag * 8}.pdf'
    path.write_bytes(b'%PDF-1.4 synthetic ' + card.encode())
    return path


def test_reconcile_and_coverage_use_only_the_persons_card(config_file, monkeypatch):
    workflows = Workflows(config_file)
    root = workflows.store.root
    kept(root, '8292', '2026-10-01', '2026-10-30')
    kept(root, '5384', '2026-09-01', '2026-09-30')  # VL: October missing
    read = []
    monkeypatch.setattr(bank, 'parse_statement', lambda content, *a: read.append(content) or
                        (_ for _ in ()).throw(bank.StatementError('stop')))
    va = CardUser('VA', VA, 'Kreditkarte LBBW VA', '8292')
    result = reconcile_period(workflows.config, workflows.store, '2026-10', ['2026-10'], None, va)
    assert read == [b'%PDF-1.4 synthetic 8292']  # the other card's statement is never read
    read.clear()
    vl = CardUser('VL', VL, 'Kreditkarte LBBW VL -5384', '5384')
    result = reconcile_period(workflows.config, workflows.store, '2026-10', ['2026-10'], None, vl)
    assert read == [] and result['status'] == 'no_coverage'
    assert [gap[0] for gap in result['gaps']] == ['5384']


def test_local_statement_of_other_card_is_refused(tmp_path, monkeypatch):
    fake = type('S', (), {'card': '5384', 'start': date(2026, 10, 1), 'end': date(2026, 10, 30),
                           'sha256': 'a' * 64, 'transactions': []})
    monkeypatch.setattr(bank, 'parse_statement', lambda content, *a: fake)
    written = []
    owner = lambda card: card_users.owns_card(CardUser('VA', VA, 'f', '8292'), card)
    with pytest.raises(bank.StatementError, match='statement_other_card'):
        bank.keep_statement(tmp_path, b'x', lambda p, c: written.append(p), owner=owner)
    assert written == []
    owner = lambda card: card_users.owns_card(CardUser('VL', VL, 'f', '5384'), card)
    assert bank.keep_statement(tmp_path, b'x', lambda p, c: written.append(p), owner=owner)[1] == 'added'


class FakeDrive:
    def __init__(self, files):
        self.files, self.downloads, self.address = files, [], 'drive@example.test'

    def folder(self, folder_id):
        return {'id': folder_id, 'name': 'Belege'}

    def pdf_files(self, folder_id):
        return self.files

    def download(self, file_id, max_bytes):
        self.downloads.append(file_id)
        return b'%PDF ' + file_id.encode()


def drive_files():
    return [{'id': 'va-oct', 'name': 'Kreditkartenabrechnung_Oktober.pdf', 'folder_path': 'Kreditkarte LBBW VA/2026',
             'modifiedTime': '2026-11-02T10:00:00Z', 'md5Checksum': 'a'},
            {'id': 'vl-oct', 'name': 'Kreditkartenabrechnung_Oktober.pdf', 'folder_path': 'Kreditkarte LBBW VL -5384/2026',
             'modifiedTime': '2026-11-02T10:00:00Z', 'md5Checksum': 'b'},
            {'id': 'va-wrong', 'name': 'Kreditkartenabrechnung_Falsch.pdf', 'folder_path': 'Kreditkarte LBBW VA',
             'modifiedTime': '2026-11-02T10:00:00Z', 'md5Checksum': 'c'}]


def fake_parse(content, *args):
    card = {b'%PDF va-oct': '8292', b'%PDF vl-oct': '5384', b'%PDF va-wrong': '5384'}[content]
    return type('S', (), {'card': card, 'start': date(2026, 10, 1), 'end': date(2026, 10, 30),
                          'sha256': (card * 16)[:64] + content.decode()[-2:], 'transactions': []})


def drive_config(config_file):
    from test_drive import setup
    setup(config_file)
    return Workflows(config_file)


def test_drive_downloads_only_the_persons_statements(config_file, monkeypatch):
    monkeypatch.setattr(bank, 'parse_statement', fake_parse)
    workflows = drive_config(config_file)
    mailbox = workflows.config.mailboxes[0]['id']
    va = CardUser('VA', VA, 'Kreditkarte LBBW VA', '8292')
    client = FakeDrive(drive_files())
    collector = DriveCollector(workflows.config, workflows.store, mailbox, client=client, card_user=va)
    summary, stats = collector.collect(statements_only=True)
    assert client.downloads == ['va-oct', 'va-wrong']  # VL's folder is never downloaded
    assert stats['statements_other_user'] == 1
    status = {s['file_id']: s['status'] for s in collector.statements}
    assert status == {'va-oct': 'valid', 'va-wrong': 'statement_other_card'}
    kept_cards = {k.card for k in bank.kept_statements(workflows.store.root / STATEMENT_FOLDER)}
    assert kept_cards == {'8292'}
    # Repeat: unchanged files are not downloaded again; VL is still skipped.
    client.downloads.clear()
    collector = DriveCollector(workflows.config, workflows.store, mailbox, client=client, card_user=va)
    collector.collect(statements_only=True)
    assert client.downloads == []
    # VL afterwards: VA's kept statement stays, VL's is added.
    vl = CardUser('VL', VL, 'Kreditkarte LBBW VL -5384', '5384')
    collector = DriveCollector(workflows.config, workflows.store, mailbox, client=client, card_user=vl)
    collector.collect(statements_only=True)
    assert client.downloads == ['vl-oct']
    assert {k.card for k in bank.kept_statements(workflows.store.root / STATEMENT_FOLDER)} == {'8292', '5384'}


def test_workflows_identify_and_switch(config_file, monkeypatch):
    monkeypatch.setattr(bank, 'parse_statement', fake_parse)
    workflows = drive_config(config_file)
    users_file(config_file)
    DriveCollector(workflows.config, workflows.store, workflows.config.mailboxes[0]['id'],
                   client=FakeDrive(drive_files()[:2])).collect(statements_only=True)  # unscoped: both folders known
    seen = []
    for email in (VA, VL, VA):
        flow = Workflows(config_file, signed_in_email=email)
        seen.append((flow.card_user.name, flow.card_user.card, flow.user_problem))
    assert seen == [('VA', '8292', ''), ('VL', '5384', ''), ('VA', '8292', '')]
    flow = Workflows(config_file, signed_in_email='nobody@example.test')
    assert flow.card_user.card is None and flow.user_problem == 'card_user_unknown'
    # The profile's own Gmail address is used when nothing is injected.
    users_file(config_file, va=json.loads(config_file.read_text(encoding='utf-8'))['mailboxes'][0]['address'])
    assert Workflows(config_file).card_user.name == 'VA'
    card_users.path_for(config_file).unlink()
    assert Workflows(config_file).card_user is None  # no file: earlier behaviour


def test_folder_with_two_cards_identifies_nobody(config_file, monkeypatch):
    monkeypatch.setattr(bank, 'parse_statement', fake_parse)
    workflows = drive_config(config_file)
    users_file(config_file)
    DriveCollector(workflows.config, workflows.store, workflows.config.mailboxes[0]['id'],
                   client=FakeDrive(drive_files())).collect(statements_only=True)  # VA folder also holds card 5384
    flow = Workflows(config_file, signed_in_email=VA)
    assert flow.card_user.card is None and flow.user_problem == 'card_user_card_ambiguous'
    users_file(config_file, VA=dict(card_last4='8292'), VL=dict(card_last4='5384'))
    assert Workflows(config_file, signed_in_email=VA).card_user.card == '8292'


# Overview, statistics, coverage and assignments per person (synthetic statements).

def two_cards(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from test_bank_check import statement_text
    va = bank.parse_text(statement_text(rows=['01.10.2026 02.10.2026 SAMPLE -10,00', '05.10.2026 06.10.2026 SAMPLE -20,00'],
                                        period='01.10. - 30.10.2026', card='8292'))
    vl = bank.parse_text(statement_text(rows=['03.09.2026 04.09.2026 OTHER SHOP -7,00'],
                                        period='01.09. - 30.09.2026', card='5384'))
    from dataclasses import replace
    va, vl = replace(va, sha256='a' * 64), replace(vl, sha256='b' * 64)  # parse_text has no file bytes
    by_card = {'8292': va, '5384': vl}
    monkeypatch.setattr(bank, 'kept_statements', lambda folder: [SimpleNamespace(
        path=SimpleNamespace(read_bytes=lambda c=s.card: c.encode()), start=s.start, end=s.end, card=s.card)
        for s in (va, vl)])
    monkeypatch.setattr(bank, 'parse_statement', lambda content, *a: by_card[content.decode()])
    return va, vl


def test_overview_statistics_and_gaps_are_per_person(config_file, monkeypatch, tmp_path):
    two_cards(monkeypatch, tmp_path)
    users_file(config_file, VA=dict(card_last4='8292'), VL=dict(card_last4='5384'))
    va = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    vl = Workflows(config_file, signed_in_email=VL).overview('2026-10')
    assert va.user == 'VA' and vl.user == 'VL' and not va.user_problem and not vl.user_problem
    assert {p.card for p in va.payments} == {'8292'} and len(va.payments) == 2
    assert sum(p.amount for p in va.payments) == Decimal('-30.00')
    assert vl.payments == [] and set(va.cards) == {'8292'}
    # VA: only the month-end boundary (Step 1), no warning. VL: October missing, warning.
    assert [(g.card, g.boundary) for g in va.gaps] == [('8292', True)] and va.open_gaps == []
    assert [(g.card, g.first.isoformat(), g.last.isoformat()) for g in vl.open_gaps] == [('5384', '2026-10-01', '2026-10-31')]
    september = Workflows(config_file, signed_in_email=VL).overview('2026-09')
    assert [(p.card, p.amount) for p in september.payments] == [('5384', Decimal('-7.00'))]
    assert Workflows(config_file, signed_in_email=VA).overview('2026-09').payments == []
    card_users.path_for(config_file).unlink()
    legacy = Workflows(config_file).overview('2026-10')
    assert {p.card for p in legacy.payments} == {'8292'} and {g.card for g in legacy.gaps} == {'8292', '5384'}


def test_unidentified_person_sees_no_payments_but_receipts(config_file, monkeypatch, tmp_path):
    from test_storage import candidate
    two_cards(monkeypatch, tmp_path)
    users_file(config_file, va='VA_EMAIL_PLACEHOLDER', vl='VL_EMAIL_PLACEHOLDER')
    flow = Workflows(config_file, signed_in_email=VA)
    flow.store.export_month('2026-10', [flow.store.ingest(candidate()).document_id])
    overview = flow.overview('2026-10')
    assert overview.payments == [] and overview.gaps == [] and overview.user == ''
    assert overview.user_problem == 'card_user_unconfigured'
    assert len(overview.invoices) == 1  # the shared receipt archive stays usable


def test_manual_assignments_survive_switching(config_file, monkeypatch, tmp_path):
    from test_storage import candidate
    two_cards(monkeypatch, tmp_path)
    users_file(config_file, VA=dict(card_last4='8292'), VL=dict(card_last4='5384'))
    va = Workflows(config_file, signed_in_email=VA)
    document = va.store.ingest(candidate()).document_id
    va.store.export_month('2026-10', [document])
    payment = va.overview('2026-10').payments[0]
    va.assign(payment, document)
    before = (va.config.state_dir / 'payment-assignments.json').read_bytes()
    vl = Workflows(config_file, signed_in_email=VL)
    assert vl.overview('2026-10').payments == []
    assert len(vl.overview('2026-10').invoices) == 1  # same shared archive for VL
    again = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    assert next(p for p in again.payments if p.key == payment.key).invoice.document_id == document
    assert (va.config.state_dir / 'payment-assignments.json').read_bytes() == before


def test_tui_shows_person_and_identification_problem(config_file, monkeypatch, tmp_path):
    import asyncio
    from textual.widgets import Static
    from goco.view.tui import GocoApp
    two_cards(monkeypatch, tmp_path)
    users_file(config_file, VA=dict(card_last4='8292'), VL=dict(card_last4='5384'))

    def run(email, check):
        async def scenario():
            app = GocoApp(config_file, '2026-10', workflows=Workflows(config_file, signed_in_email=email))
            async with app.run_test(size=(120, 40)) as pilot:
                for _ in range(100):
                    await pilot.pause(0.05)
                    if app.overview is not None and not app.busy:
                        break
                await pilot.pause(0.1)
                check(app)
        asyncio.run(scenario())

    def va(app):
        assert app.sub_title.endswith(VA) and 'Angemeldet' not in app.sub_title
        assert app.query_one('#notice', Static).has_class('hidden')
    run(VA, va)

    def unknown(app):
        assert app.sub_title.endswith('someone@example.test')
        notice = app.query_one('#notice', Static)
        assert not notice.has_class('hidden') and 'keiner Person zugeordnet' in str(notice.render())
    run('someone@example.test', unknown)


# Final Step 2 corrections: strict app, global assignment conflicts, CLI scope.

def test_app_without_mapping_shows_no_payments_but_receipts(config_file, monkeypatch, tmp_path):
    import asyncio
    from textual.widgets import DataTable, Static, TabbedContent
    from goco.view.tui import GocoApp
    from test_storage import candidate
    two_cards(monkeypatch, tmp_path)
    flow = Workflows(config_file, require_card_users=True)
    flow.store.export_month('2026-10', [flow.store.ingest(candidate()).document_id])
    assert flow.user_problem == 'card_users_missing'
    overview = flow.overview('2026-10')
    assert overview.payments == [] and overview.gaps == [] and len(overview.invoices) == 1
    assert Workflows(config_file).overview('2026-10').payments  # CLI-style workflows: unchanged

    async def scenario():
        app = GocoApp(config_file, '2026-10')  # the normal application requires the mapping
        async with app.run_test(size=(120, 40)) as pilot:
            for _ in range(100):
                await pilot.pause(0.05)
                if app.overview is not None and not app.busy:
                    break
            await pilot.pause(0.1)
            assert app.query_one('#table', DataTable).row_count == 0
            notice = app.query_one('#notice', Static)
            assert not notice.has_class('hidden') and 'card_users.json' in str(notice.render())
            app.query_one('#tabs', TabbedContent).active = 'invoices'
            await pilot.pause(0.05)
            assert app.query_one('#invoice-table', DataTable).row_count == 1
    asyncio.run(scenario())


def conflict_setup(config_file, monkeypatch):
    """VL paid the sample service 10.00 (invoice total 10.00 matches it), VA paid it 12.00."""
    from dataclasses import replace
    from types import SimpleNamespace
    from test_bank_check import statement_text
    from test_storage import candidate
    va = replace(bank.parse_text(statement_text(rows=['05.10.2026 06.10.2026 ANNUAL SUBSCRIPTION -12,00'],
                                                period='01.10. - 31.10.2026', card='8292')), sha256='a' * 64)
    vl = replace(bank.parse_text(statement_text(rows=['03.10.2026 04.10.2026 ANNUAL SUBSCRIPTION -10,00'],
                                                period='01.10. - 31.10.2026', card='5384')), sha256='b' * 64)
    by_card = {'8292': va, '5384': vl}
    monkeypatch.setattr(bank, 'kept_statements', lambda folder: [SimpleNamespace(
        path=SimpleNamespace(read_bytes=lambda c=s.card: c.encode()), start=s.start, end=s.end, card=s.card)
        for s in (va, vl)])
    monkeypatch.setattr(bank, 'parse_statement', lambda content, *a: by_card[content.decode()])
    monkeypatch.setattr('goco.controller.tui_workflows.extract_pdf_text', lambda content: 'Total EUR 10.00')
    users_file(config_file, VA=dict(card_last4='8292'), VL=dict(card_last4='5384'))
    import test_storage
    flow = Workflows(config_file, signed_in_email=VA)
    sample = test_storage.DocumentCandidate('sample', 'sample', 'invoice', 'rechnung.pdf',
                                            test_storage.valid_pdf(b'%PDF-1.7 sample invoice'),
                                            test_storage.SourceRef('manual', 'one'), test_storage.InvoiceMetadata())
    document = flow.store.ingest(sample).document_id
    flow.store.export_month('2026-10', [document])
    return document


def test_invoice_of_the_other_persons_payment_is_not_assigned_again(config_file, monkeypatch):
    from goco.controller.payments import FOUND
    document = conflict_setup(config_file, monkeypatch)
    vl = Workflows(config_file, signed_in_email=VL).overview('2026-10')
    assert [(p.card, p.status) for p in vl.payments] == [('5384', FOUND)]
    va_flow = Workflows(config_file, signed_in_email=VA)
    va = va_flow.overview('2026-10')
    assert [p.card for p in va.payments] == ['8292'] and va.payments[0].status != FOUND
    assert va.payments[0].invoice is None
    invoice = next(i for i in va.invoices if i.document_id == document)
    assert invoice.assigned_to  # taken, without showing whose payment it is
    with pytest.raises(ValueError, match='document_already_assigned'):
        va_flow.assign(va.payments[0], document)
    # The manual store stays empty; VL's automatic assignment is unchanged.
    assert va_flow.assignments.load() == {}
    assert Workflows(config_file, signed_in_email=VL).overview('2026-10').payments[0].status == FOUND


def test_manual_claim_of_one_person_blocks_the_other(config_file, monkeypatch):
    document = conflict_setup(config_file, monkeypatch)
    monkeypatch.setattr('goco.controller.tui_workflows.extract_pdf_text', lambda content: '')  # no automatic match
    va_flow = Workflows(config_file, signed_in_email=VA)
    va_flow.assign(va_flow.overview('2026-10').payments[0], document)
    vl_flow = Workflows(config_file, signed_in_email=VL)
    with pytest.raises(ValueError, match='document_already_assigned'):
        vl_flow.assign(vl_flow.overview('2026-10').payments[0], document)


def test_cli_reconciliation_follows_the_mapping(config_file, monkeypatch):
    from goco.controller import dispatch
    from goco.controller.commands import BankCheck, ReconcilePeriod
    from test_drive import setup
    setup(config_file)
    address = json.loads(config_file.read_text(encoding='utf-8'))['mailboxes'][0]['address']
    root = Workflows(config_file).store.root
    kept(root, '8292', '2026-10-01', '2026-10-31', 'a')
    kept(root, '5384', '2026-10-01', '2026-10-31', 'b')
    from dataclasses import replace
    from test_bank_check import statement_text
    read = []
    def parse(content, *args):
        card = content[-4:].decode()
        read.append(card)
        return replace(bank.parse_text(statement_text(card=card)), sha256=card * 16)
    monkeypatch.setattr(bank, 'parse_statement', parse)

    result = dispatch(config_file, ReconcilePeriod('2026-10'))  # no mapping: earlier combined behaviour
    assert sorted(read) == ['5384', '8292']
    users_file(config_file, va='VA_EMAIL_PLACEHOLDER', vl='VL_EMAIL_PLACEHOLDER')
    read.clear()
    result = dispatch(config_file, ReconcilePeriod('2026-10'))
    assert read == [] and (result.data['status'], result.data['reason']) == ('failed', 'card_user_unconfigured')
    users_file(config_file, va=address, VA=dict(card_last4='8292'), VL=dict(card_last4='5384'))
    read.clear()
    result = dispatch(config_file, ReconcilePeriod('2026-10'))
    assert read == ['8292'] and result.data['status'] == 'completed'
    # An explicit statement check stays a standalone diagnostic: it reads exactly the given files.
    statement = root / STATEMENT_FOLDER / 'Karte-5384_2026-10-01_2026-10-31_bbbbbbbb.pdf'
    read.clear()
    dispatch(config_file, BankCheck('2026-10', (str(statement),)))
    assert read == ['5384']


def test_template_is_a_release_input():
    # The template ships in the package (Konfiguration/card_users.example.json) and is part of
    # the build identity, so a changed template changes the release candidate.
    import sys
    from pathlib import Path
    packaging = str(Path(__file__).resolve().parents[1] / 'packaging')
    if packaging not in sys.path:
        sys.path.insert(0, packaging)
    from release_common import is_source_input
    assert is_source_input('config/card_users.example.json')


# Admin: one entry with both cards; VA and VL keep one card each.

ADMIN = 'admin.person@example.test'


def admin_file(config_file, folders=('Kreditkarte LBBW VL -5384', 'Kreditkarte LBBW VA'), cards=('5384', '8292'),
               email=ADMIN):
    path = users_file(config_file, VA=dict(card_last4='8292'), VL=dict(card_last4='5384'))
    data = json.loads(path.read_text(encoding='utf-8'))
    data['Admin'] = {'email': email, 'statement_folder': list(folders), 'card_last4': list(cards)}
    path.write_text(json.dumps(data), encoding='utf-8')
    return path


def test_admin_entry_with_both_cards(config_file):
    users = card_users.load(admin_file(config_file))
    admin = card_users.identify(users, [' Admin.Person@Example.test '])
    assert admin.name == 'Admin' and set(admin.cards) == {'5384', '8292'}
    assert card_users.owns_folder(admin, 'Kreditkarte LBBW VA') and card_users.owns_folder(admin, 'kreditkarte lbbw vl -5384')
    assert card_users.owns_card(admin, '8292') and card_users.owns_card(admin, '5384')
    va = card_users.identify(users, [VA])
    assert va.cards == ('8292',) and not card_users.owns_card(va, '5384')
    assert not card_users.owns_folder(va, 'Kreditkarte LBBW VL -5384')
    assert card_users.card_owners(card_users.path_for(config_file).parent / 'config.json', admin) == {
        '5384': 'VL', '8292': 'VA'}


@pytest.mark.parametrize('folders,cards,reason', [
    (('Kreditkarte LBBW VL -5384', 'Kreditkarte LBBW VA'), ('8292', '5384'), 'card_users_ambiguous'),  # swapped pair
    (('Kreditkarte LBBW VA',), ('8292', '5384'), 'card_users_invalid'),  # lists of different length
    (('Kreditkarte LBBW VA', 'Kreditkarte LBBW VA'), ('8292', '8292'), 'card_users_ambiguous'),
    (('Kreditkarte LBBW VA', 'Kreditkarte LBBW VL -5384'), ('8292', '53x4'), 'card_users_invalid')])
def test_admin_mapping_must_match_the_personal_entries(config_file, folders, cards, reason):
    with pytest.raises(CardUserError, match=reason):
        card_users.load(admin_file(config_file, folders, cards))


def test_unknown_or_shared_address_never_becomes_admin(config_file):
    users = card_users.load(admin_file(config_file))
    with pytest.raises(CardUserError, match='card_user_unknown'):
        card_users.identify(users, ['admin.person@example.test.evil', 'admin@example.test'])
    with pytest.raises(CardUserError, match='card_users_ambiguous'):
        card_users.identify(card_users.load(admin_file(config_file, email=VA)), [VA])


def test_admin_works_in_one_persons_view_at_a_time(config_file, monkeypatch, tmp_path):
    two_cards(monkeypatch, tmp_path)
    admin_file(config_file)
    flow = Workflows(config_file, signed_in_email=ADMIN)
    assert [u.name for u in flow.people] == ['VA', 'VL'] and flow.identity.name == 'Admin'
    october = flow.overview('2026-10')  # default: the first person
    assert october.user == 'Admin' and october.context == 'VA' and not october.user_problem
    assert {p.card for p in october.payments} == {'8292'} and len(october.payments) == 2
    assert {(g.card, g.boundary) for g in october.gaps} == {('8292', True)} and october.open_gaps == []
    flow.set_context('VL')
    september = flow.overview('2026-09')
    assert september.context == 'VL' and [(p.card, p.amount) for p in september.payments] == [('5384', Decimal('-7.00'))]
    assert [g.card for g in flow.overview('2026-10').open_gaps] == ['5384']  # VL's October statement is missing
    # The choice is kept locally; the Gmail identity stays Admin's.
    again = Workflows(config_file, signed_in_email=ADMIN)
    assert again.card_user.name == 'VL' and again.identity.name == 'Admin'
    with pytest.raises(ValueError, match='context_unknown'):
        again.set_context('Admin')
    # VA and VL have no view selection and only their own card.
    va = Workflows(config_file, signed_in_email=VA)
    assert va.people == [] and va.overview('2026-10').context == ''
    with pytest.raises(ValueError, match='context_unknown'):
        va.set_context('VL')
    assert {p.card for p in va.overview('2026-10').payments} == {'8292'}
    assert Workflows(config_file, signed_in_email=VL).overview('2026-09').card_owners == {'5384': 'VL'}


def test_admin_drive_discovery_takes_both_folders(config_file, monkeypatch):
    monkeypatch.setattr(bank, 'parse_statement', fake_parse)
    workflows = drive_config(config_file)
    mailbox = workflows.config.mailboxes[0]['id']
    admin = card_users.load(admin_file(config_file))[-1]
    client = FakeDrive(drive_files())
    collector = DriveCollector(workflows.config, workflows.store, mailbox, client=client, card_user=admin)
    collector.collect(statements_only=True)
    assert sorted(client.downloads) == ['va-oct', 'va-wrong', 'vl-oct']
    status = {s['file_id']: s['status'] for s in collector.statements}
    # A statement of the VL card inside the VA folder is a mismatch, even for Admin.
    assert status['va-oct'] == 'valid' and status['vl-oct'] == 'valid'
    assert {k.card for k in bank.kept_statements(workflows.store.root / STATEMENT_FOLDER)} == {'8292', '5384'}


def test_admin_view_selector_only_in_settings(config_file, monkeypatch, tmp_path):
    import asyncio
    from textual.widgets import Label, Select
    from goco.view.tui import GocoApp
    two_cards(monkeypatch, tmp_path)
    admin_file(config_file)

    def run(email, period, check, size=(120, 40)):
        async def scenario():
            app = GocoApp(config_file, period, workflows=Workflows(config_file, signed_in_email=email))
            async with app.run_test(size=size) as pilot:
                for _ in range(100):
                    await pilot.pause(0.05)
                    if app.overview is not None and not app.busy:
                        break
                await pilot.pause(0.1)
                await check(app, pilot)
        asyncio.run(scenario())

    async def wait(app, pilot):
        for _ in range(100):
            await pilot.pause(0.05)
            if not app.busy:
                break
        await pilot.pause(0.1)

    async def admin(app, pilot):
        assert not app.query('#card-filter')  # no card filter in the payment view
        assert app.sub_title.endswith(ADMIN) and 'Ansicht' not in app.sub_title
        assert 'Person VA' in str(app.query_one('#counts', Label).render())  # small context hint in Zahlungen
        select = app.query_one('#working-context', Select)
        assert [str(o[0]) for o in select._options] == ['VA · Karte …8292', 'VL · Karte …5384']
        assert {p.card for p in app.visible_payments()} == {'8292'}
        select.value = 'VL'
        await wait(app, pilot)
        assert app.sub_title.endswith(ADMIN)  # switching keeps the authenticated Gmail account
        assert list(app.visible_payments()) == []
        counts = str(app.query_one('#counts', Label).render())
        assert '0 Zahlungen' in counts and 'Person VL' in counts and 'Abrechnung wird beim Abruf gesucht' in counts
        # VL's October statement is missing, but nothing was searched yet: no warning before collection
        assert app.query_one('#import-statement').has_class('hidden')
        assert app.query_one('#notice').has_class('hidden')
    run(ADMIN, '2026-10', admin)

    async def va(app, pilot):
        assert not app.query('#working-context') and app.sub_title.endswith(VA)
        assert app.query_one('#import-statement').has_class('hidden')
    run(VA, '2026-10', va)


def test_admin_assignments_keep_the_cross_card_conflict_protection(config_file, monkeypatch):
    from goco.controller.payments import FOUND
    document = conflict_setup(config_file, monkeypatch)
    admin_file(config_file)
    flow = Workflows(config_file, signed_in_email=ADMIN)

    def both(flow):
        found = {}
        for person in ('VA', 'VL'):
            flow.set_context(person)
            found.update({p.card: p for p in flow.overview('2026-10').payments})
        return found
    by_card = both(flow)
    assert set(by_card) == {'8292', '5384'}  # both people's payments, one view at a time
    # The invoice matches VL's payment; Admin does not get it a second time on VA's payment.
    assert by_card['5384'].status == FOUND and by_card['8292'].invoice is None
    flow.set_context('VA')
    with pytest.raises(ValueError, match='document_already_assigned'):
        flow.assign(by_card['8292'], document)
    # Without the automatic match (no amount in the PDF text) Admin can assign it manually to VA's payment.
    monkeypatch.setattr('goco.controller.tui_workflows.extract_pdf_text', lambda content: '')
    flow = Workflows(config_file, signed_in_email=ADMIN)  # fresh: no cached PDF text
    by_card = both(flow)
    flow.set_context('VA')
    flow.assign(by_card['8292'], document)
    assert both(flow)['8292'].status == FOUND
    # VA sees the same assignment; VL can no longer claim it.
    assert Workflows(config_file, signed_in_email=VA).overview('2026-10').payments[0].status == FOUND
    vl_flow = Workflows(config_file, signed_in_email=VL)
    with pytest.raises(ValueError, match='document_already_assigned'):
        vl_flow.assign(vl_flow.overview('2026-10').payments[0], document)
