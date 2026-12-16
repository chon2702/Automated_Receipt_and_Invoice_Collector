"""Receipts, Drive folders, matching and ZIP export follow the person shown (VA, VL, Admin's choice)."""
import json
import zipfile
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from goco.controller.drive import DriveCollector
from goco.controller.payments import FOUND, MISSING, REVIEW, PAYMENT, Invoice, Payment
from goco.controller.tui_workflows import Workflows
from goco.models import bank, card_users
from goco.models.receipt_scope import EVERYONE, ReceiptScope, drive_folders
from test_card_users import ADMIN, VA, VL, FakeDrive, admin_file, users_file

VA_FOLDER, VL_FOLDER = 'Kreditkarte LBBW VA', 'Kreditkarte LBBW VL -5384'


def doc(*sources):
    return SimpleNamespace(sources=list(sources))


def test_owners_come_from_drive_folder_or_own_mailbox():
    scope = ReceiptScope({'VA': ((VA_FOLDER,), ('8292',)), 'VL': ((VL_FOLDER,), ('5384',))},
                         {'f-va': VA_FOLDER, 'f-vl': VL_FOLDER, 'f-root': ''}, ['mail-own'])
    drive = lambda file_id: {'method': 'google_drive', 'attachment_id': file_id, 'mailbox_id': 'mail-own'}
    assert scope.owners(doc(drive('f-va'))) == {'VA'}
    assert scope.owners(doc(drive('f-vl'))) == {'VL'}
    assert scope.owners(doc(drive('f-root'))) == set()          # outside every person's folder
    assert scope.owners(doc(drive('f-never-listed'))) == set()  # no folder information
    assert scope.owners(doc({'method': 'gmail', 'mailbox_id': 'mail-own'})) == {EVERYONE}
    assert scope.owners(doc({'method': 'gmail', 'mailbox_id': 'mail-old'})) == set()  # mailbox no longer in the profile
    assert scope.owners(doc({'method': 'manual'})) == {EVERYONE}
    both = scope.owners(doc(drive('f-vl'), {'method': 'gmail', 'mailbox_id': 'mail-own'}))
    assert both == {'VL', EVERYONE}
    assert scope.allowed({'VL'}, '5384') and not scope.allowed({'VL'}, '8292') and scope.allowed({EVERYONE}, '8292')
    assert scope.visible({'VA'}, 'VA') and not scope.visible(set(), 'VA') and not scope.visible({'VL'}, 'VA')


def receipt_files():
    stamp = {'modifiedTime': '2026-10-12T10:00:00Z', 'createdTime': '2026-10-12T10:00:00Z'}
    return [{'id': 'r-va', 'name': 'rechnung-va.pdf', 'folder_path': VA_FOLDER + '/2026/10_26/', 'md5Checksum': '1', **stamp},
            {'id': 'r-vl', 'name': 'rechnung-vl.pdf', 'folder_path': VL_FOLDER + '/2026_10/', 'md5Checksum': '2', **stamp},
            {'id': 'r-root', 'name': 'rechnung-root.pdf', 'folder_path': '', 'md5Checksum': '3', **stamp}]


def test_drive_collects_only_the_persons_receipt_folder_and_records_every_folder(config_file):
    from test_drive import setup
    setup(config_file)
    flow = Workflows(config_file)
    mailbox = flow.config.mailboxes[0]['id']
    client = FakeDrive(receipt_files())
    va = card_users.CardUser('VA', VA, VA_FOLDER, '8292')
    _, stats = DriveCollector(flow.config, flow.store, mailbox, client=client, card_user=va).collect()
    assert client.downloads == ['r-va'] and stats['other_folder'] == 2
    assert drive_folders(flow.config) == {'r-va': VA_FOLDER, 'r-vl': VL_FOLDER, 'r-root': ''}


def two_people(config_file, monkeypatch, tmp_path, va_rows, vl_rows):
    from dataclasses import replace
    from test_bank_check import statement_text
    va = replace(bank.parse_text(statement_text(rows=va_rows, period='01.10. - 31.10.2026', card='8292')), sha256='a' * 64)
    vl = replace(bank.parse_text(statement_text(rows=vl_rows, period='01.10. - 31.10.2026', card='5384')), sha256='b' * 64)
    by_card = {'8292': va, '5384': vl}
    monkeypatch.setattr(bank, 'kept_statements', lambda folder: [SimpleNamespace(
        path=SimpleNamespace(read_bytes=lambda c=s.card: c.encode()), start=s.start, end=s.end, card=s.card)
        for s in (va, vl)])
    monkeypatch.setattr(bank, 'parse_statement', lambda content, *a: by_card[content.decode()])
    monkeypatch.setattr('goco.controller.tui_workflows.extract_pdf_text', lambda content: 'Total EUR 10.00')
    users_file(config_file, VA=dict(card_last4='8292'), VL=dict(card_last4='5384'))
    data = json.loads(config_file.read_text(encoding='utf-8'))
    from test_gmail_pdf_search import MAILBOX
    data['mailboxes'] = [MAILBOX]  # the profile's own Gmail mailbox
    config_file.write_text(json.dumps(data), encoding='utf-8')


def store_receipt(flow, method, ident, month='2026-10', content=None, **source):
    import test_storage
    candidate = test_storage.DocumentCandidate(
        'sample', 'sample', 'invoice', f'{ident}.pdf',
        content or test_storage.valid_pdf(b'%PDF-1.7 ' + ident.encode()),
        test_storage.SourceRef(method, ident, **source), test_storage.InvoiceMetadata())
    document = flow.store.ingest(candidate).document_id
    flow.store.export_month(month, [document])
    return document


def drive_state(flow, folders):
    mailbox = flow.config.mailboxes[0]['id']
    path = flow.config.state_dir / 'drive' / (mailbox + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'schema_version': 1, 'folder_id': 'x', 'files': {}, 'folders': folders}), encoding='utf-8')


def test_other_persons_drive_receipt_is_never_matched_or_shown(config_file, monkeypatch, tmp_path):
    two_people(config_file, monkeypatch, tmp_path, ['05.10.2026 06.10.2026 ANNUAL SUBSCRIPTION -10,00'],
               ['07.10.2026 08.10.2026 OTHER SHOP -3,00'])
    flow = Workflows(config_file, signed_in_email=VA)
    mailbox = flow.config.mailboxes[0]['id']
    vl_receipt = store_receipt(flow, 'google_drive', 'vl-total-10', mailbox_id=mailbox, attachment_id='f-vl')
    unclear = store_receipt(flow, 'google_drive', 'root-total-10', mailbox_id=mailbox, attachment_id='f-root')
    drive_state(flow, {'f-vl': VL_FOLDER, 'f-root': ''})
    va = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    # Same provider and amount, but in VL's folder or in no person's folder: never VA's evidence.
    assert va.payments[0].invoice is None and va.payments[0].candidates == []
    assert va.invoices == [] and [i.document_id for i in va.unclear] == [unclear]
    # In VA's own folder the same kind of receipt is found and shown.
    own = store_receipt(flow, 'google_drive', 'va-total-10', mailbox_id=mailbox, attachment_id='f-va')
    drive_state(flow, {'f-vl': VL_FOLDER, 'f-root': '', 'f-va': VA_FOLDER})
    va = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    assert va.payments[0].status == FOUND and va.payments[0].invoice.document_id == own
    assert [i.document_id for i in va.invoices] == [own]
    assert vl_receipt not in {i.document_id for i in va.invoices}


def test_one_original_found_by_gmail_and_drive_keeps_both_sources(config_file, monkeypatch, tmp_path):
    import test_storage
    from goco.view.tui import evidence_cell
    two_people(config_file, monkeypatch, tmp_path, ['05.10.2026 06.10.2026 ANNUAL SUBSCRIPTION -10,00'], [])
    flow = Workflows(config_file, signed_in_email=VA)
    mailbox = flow.config.mailboxes[0]['id']
    content = test_storage.valid_pdf(b'%PDF-1.7 same bytes')
    first = store_receipt(flow, 'gmail', mailbox + ':m1:a1', content=content, mailbox_id=mailbox)
    second = store_receipt(flow, 'google_drive', 'drive-copy', content=content, mailbox_id=mailbox, attachment_id='f-va')
    drive_state(flow, {'f-va': VA_FOLDER})
    assert first == second and len(flow.store.documents()) == 1  # no second original
    overview = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    payment = overview.payments[0]
    assert payment.status == FOUND and set(payment.invoice.sources) == {'gmail', 'google_drive'}
    assert evidence_cell(payment, {}).plain == 'Gmail Drive'


def test_evidence_cell_separates_open_searches_from_searches_without_result():
    from goco.view.tui import evidence_cell
    payment = Payment('k', date(2026, 10, 5), date(2026, 10, 5), 'SHOP', '8292', '…8292', Decimal('-1'), None, None,
                      None, PAYMENT, status=REVIEW)
    assert evidence_cell(payment, {'gmail': True, 'google_drive': False}).plain == 'Abruf offen'
    assert evidence_cell(payment, {'gmail': True, 'google_drive': True}).plain == '–'
    payment.invoice = Invoice('d', 'v', 'P', 'S', 'f.pdf', None, [], ['manual'])
    assert evidence_cell(payment, {}).plain == 'Import'
    payment.invoice.sources = ['gmail']
    assert evidence_cell(payment, {}).plain == 'Gmail'


def test_neighbouring_month_receipts_only_when_they_concern_a_payment(config_file, monkeypatch, tmp_path):
    two_people(config_file, monkeypatch, tmp_path, ['05.10.2026 06.10.2026 ANNUAL SUBSCRIPTION -10,00'], [])
    flow = Workflows(config_file, signed_in_email=VA)
    mailbox = flow.config.mailboxes[0]['id']
    late = store_receipt(flow, 'gmail', mailbox + ':m2:a1', month='2026-11', mailbox_id=mailbox)
    monkeypatch.setattr('goco.controller.tui_workflows.extract_pdf_text', lambda content: 'Total EUR 99.00')
    unrelated = store_receipt(flow, 'gmail', mailbox + ':m3:a1', month='2026-09', mailbox_id=mailbox)
    overview = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    shown = {i.document_id for i in overview.invoices}
    # Both are candidates of October's payment of the same provider, so both are shown;
    # a neighbouring-month receipt of another provider is not.
    assert {late, unrelated} <= shown
    # Receipts of the selected month stay listed even without a payment.
    lone = store_receipt(flow, 'gmail', mailbox + ':m4:a1', month='2026-10', mailbox_id=mailbox)
    assert lone in {i.document_id for i in Workflows(config_file, signed_in_email=VA).overview('2026-10').invoices}
    # September's view does not list the November receipt.
    assert late not in {i.document_id for i in Workflows(config_file, signed_in_email=VA).overview('2026-09').invoices}


def test_admin_chosen_person_scopes_export_and_coverage(config_file, monkeypatch, tmp_path):
    two_people(config_file, monkeypatch, tmp_path, ['05.10.2026 06.10.2026 ANNUAL SUBSCRIPTION -10,00'],
               ['07.10.2026 08.10.2026 ANNUAL SUBSCRIPTION -10,00'])
    admin_file(config_file)
    flow = Workflows(config_file, signed_in_email=ADMIN)
    mailbox = flow.config.mailboxes[0]['id']
    va_doc = store_receipt(flow, 'google_drive', 'va-receipt', mailbox_id=mailbox, attachment_id='f-va')
    vl_doc = store_receipt(flow, 'google_drive', 'vl-receipt', mailbox_id=mailbox, attachment_id='f-vl')
    shared = store_receipt(flow, 'gmail', mailbox + ':m9:a1', mailbox_id=mailbox)
    drive_state(flow, {'f-va': VA_FOLDER, 'f-vl': VL_FOLDER})
    flow.refresh()
    assert flow.card_user.name == 'VA' and flow.coverage_path.name == 'payment-collection-coverage-VA.json'
    result = flow.export('2026-10')
    assert result['path'].endswith('Belege-VA-2026-10.zip') and result['other_person'] == 1
    names = zipfile.ZipFile(result['path']).namelist()
    assert any(va_doc in n for n in names) and any(shared in n for n in names) and not any(vl_doc in n for n in names)
    flow.set_context('VL')
    assert flow.coverage_path.name == 'payment-collection-coverage-VL.json'
    names = zipfile.ZipFile(flow.export('2026-10')['path']).namelist()
    assert any(vl_doc in n for n in names) and not any(va_doc in n for n in names)
    assert {i.document_id for i in flow.overview('2026-10').invoices} == {vl_doc, shared}
    # Global protection stays: the shared Gmail receipt is claimed once over both people.
    va_view = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    assert va_view.payments[0].status in (FOUND, REVIEW, MISSING)


def test_one_persons_collection_keeps_the_others_coverage(config_file, monkeypatch, tmp_path):
    two_people(config_file, monkeypatch, tmp_path, [], [])
    admin_file(config_file)
    flow = Workflows(config_file, signed_in_email=ADMIN)
    flow.coverage_path.parent.mkdir(parents=True, exist_ok=True)
    before = flow.run_fingerprint()
    flow.coverage_path.write_text(json.dumps({'schema_version': 1, 'config_sha256': flow.fingerprint,
                                              'months': {'2026-10': True}, 'runs_sha256': before}), encoding='utf-8')
    assert flow.coverage() == {'2026-10': True}
    flow.set_context('VL')
    (flow.store.root / 'runs').mkdir(parents=True, exist_ok=True)
    (flow.store.root / 'runs' / 'vl-run.json').write_text('{}', encoding='utf-8')  # VL's collection in this app
    flow.carry_other_coverage(before)
    flow.set_context('VA')
    assert flow.coverage() == {'2026-10': True}
    (flow.store.root / 'runs' / 'outside.json').write_text('{}', encoding='utf-8')  # a run from elsewhere
    assert flow.coverage() == {}
