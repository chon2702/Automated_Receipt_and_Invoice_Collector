"""Receipts, Drive folders, matching and ZIP export follow the person shown (VA, VL, Admin's choice)."""
import json
import zipfile
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from goco.controller.drive import DriveCollector
from goco.controller.payments import FOUND, MISSING, OPEN, REVIEW, PAYMENT, Invoice, Payment
from goco.controller.tui_workflows import Workflows
from goco.models import bank, card_users
from goco.models.receipt_scope import EVERYONE, ReceiptScope, drive_folders
from test_card_users import ADMIN, VA, VL, FakeDrive, admin_file, users_file

VA_FOLDER, VL_FOLDER = 'Kreditkarte LBBW VA', 'Kreditkarte LBBW VL -5384'
VA_OCT, VL_OCT = VA_FOLDER + '/2026/10_26', VL_FOLDER + '/2026_10'  # the people's month folders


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
    assert drive_folders(flow.config) == {'r-va': VA_OCT, 'r-vl': VL_OCT, 'r-root': ''}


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
    drive_state(flow, {'f-vl': VL_OCT, 'f-root': ''})
    va = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    # Same provider and amount, but in VL's folder or in no person's folder: never VA's evidence.
    assert va.payments[0].invoice is None and va.payments[0].candidates == []
    assert va.invoices == [] and [i.document_id for i in va.unclear] == [unclear]
    # In VA's own folder the same kind of receipt is found and shown.
    own = store_receipt(flow, 'google_drive', 'va-total-10', mailbox_id=mailbox, attachment_id='f-va')
    drive_state(flow, {'f-vl': VL_OCT, 'f-root': '', 'f-va': VA_OCT})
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
    drive_state(flow, {'f-va': VA_OCT})
    assert first == second and len(flow.store.documents()) == 1  # no second original
    overview = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    payment = overview.payments[0]
    assert payment.status == FOUND and set(payment.invoice.sources) == {'gmail', 'google_drive'}
    assert evidence_cell(payment, {}).plain == '1 Gmail/Drive'


def test_evidence_cell_separates_open_searches_from_searches_without_result():
    from goco.view.tui import evidence_cell
    payment = Payment('k', date(2026, 10, 5), date(2026, 10, 5), 'SHOP', '8292', '…8292', Decimal('-1'), None, None,
                      None, PAYMENT, status=REVIEW)
    assert evidence_cell(payment, {'gmail': True, 'google_drive': False}).plain == 'Abruf offen'
    assert evidence_cell(payment, {'gmail': True, 'google_drive': True}).plain == '–'
    payment.invoice = Invoice('d', 'v', 'P', 'S', 'f.pdf', None, ['2026-10'], ['manual'])
    assert evidence_cell(payment, {}).plain == '1 Import'
    payment.invoice.sources = ['gmail']
    assert evidence_cell(payment, {}).plain == '1 Gmail'
    payment.invoice, payment.status = None, FOUND
    payment.candidates = [Invoice(n, 'v', 'P', 'S', n + '.pdf', None, ['2026-10'], ['google_drive'], sha256=n)
                          for n in ('a', 'b', 'c')]
    assert evidence_cell(payment, {}).plain == '3 Drive'


def test_neighbouring_month_receipts_are_never_candidates(config_file, monkeypatch, tmp_path):
    two_people(config_file, monkeypatch, tmp_path, ['05.10.2026 06.10.2026 ANNUAL SUBSCRIPTION -10,00'], [])
    flow = Workflows(config_file, signed_in_email=VA)
    mailbox = flow.config.mailboxes[0]['id']
    late = store_receipt(flow, 'gmail', mailbox + ':m2:a1', month='2026-11', mailbox_id=mailbox)
    earlier = store_receipt(flow, 'gmail', mailbox + ':m3:a1', month='2026-09', mailbox_id=mailbox)
    overview = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    # Same service and the matching amount, but September and November: not October's receipts.
    assert {i.document_id for i in overview.invoices} == set()
    assert overview.payments[0].candidates == [] and overview.payments[0].status == OPEN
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
    drive_state(flow, {'f-va': VA_OCT, 'f-vl': VL_OCT})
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


# --- Monthly scope and service-level availability -------------------------------------------

def test_month_of_a_receipt_from_drive_folder_file_name_or_email():
    from goco.models.receipt_scope import filename_month, folder_month, receipt_month
    assert folder_month(VA_FOLDER + '/2026/10_26/') == '2026-10' and folder_month(VL_FOLDER + '/2026_10') == '2026-10'
    assert folder_month(VA_FOLDER) is None and folder_month('Eingang 2024') is None
    assert folder_month(VA_FOLDER + '/2026/10_25') is None  # contradicting year
    assert filename_month('Adobe_Okt_2026.pdf') == '2026-10' and filename_month('Adobe_Sept_2026.pdf') == '2026-09'
    assert filename_month('github-receipt-2026-10-11.pdf') == '2026-10' and filename_month('Rechnung_10_2026.pdf') == '2026-10'
    assert filename_month('Atlassian_Invoice_IN-EU-003-634-958.pdf') is None and filename_month('G190578783.pdf') is None
    assert filename_month('Mail_2026.pdf') is None and filename_month('2026-09 bis 2026-10.pdf') is None
    drive = lambda name, file_id: SimpleNamespace(original_filename=name, sources=[
        {'method': 'google_drive', 'attachment_id': file_id}])
    paths = {'oct': VA_OCT, 'jun': VA_FOLDER + '/2026/06_26', 'top': VA_FOLDER}
    # Collected during October, filed under June: a June receipt.
    assert receipt_month(drive('Adobe_Juni_2026.pdf', 'jun'), paths, {'2026-10'}) == '2026-06'
    # The month folder decides before a month in the file name.
    assert receipt_month(drive('Adobe_Okt_2026.pdf', 'oct'), paths, {'2026-11'}) == '2026-10'
    # No month folder: the file name; nothing: unknown, never the upload or collection month.
    assert receipt_month(drive('Adobe_Okt_2026.pdf', 'top'), paths, {'2026-12'}) == '2026-10'
    assert receipt_month(drive('scan.pdf', 'top'), paths, {'2026-10'}) is None
    gmail = SimpleNamespace(original_filename='invoice.pdf', sources=[{'method': 'gmail'}])
    assert receipt_month(gmail, {}, {'2026-10'}) == '2026-10'          # the e-mail's month
    assert receipt_month(gmail, {}, {'2026-09', '2026-10'}) is None    # two e-mail months: unclear


def test_drive_collects_by_month_folder_not_upload_time(config_file):
    from test_drive import setup
    setup(config_file)
    flow = Workflows(config_file)
    mailbox = flow.config.mailboxes[0]['id']
    late = {'modifiedTime': '2026-12-02T10:00:00Z', 'createdTime': '2026-12-02T10:00:00Z'}
    early = {'modifiedTime': '2026-10-12T10:00:00Z', 'createdTime': '2026-10-12T10:00:00Z'}
    client = FakeDrive([
        {'id': 'oct-late', 'name': 'beleg.pdf', 'folder_path': VA_OCT + '/', 'md5Checksum': '1', **late},
        {'id': 'jun-in-oct', 'name': 'beleg-juni.pdf', 'folder_path': VA_FOLDER + '/2026/06_26/', 'md5Checksum': '2', **early}])
    from goco.models import parse_month
    window = parse_month('2026-10', 'Europe/Berlin')
    va = card_users.CardUser('VA', VA, VA_FOLDER, '8292')
    _, stats = DriveCollector(flow.config, flow.store, mailbox, client=client, card_user=va).collect(
        (window.start_epoch, window.end_epoch))
    # Uploaded in December into the October folder: October's; uploaded in October into June: not.
    assert client.downloads == ['oct-late'] and stats['outside_period'] == 1


def test_all_distinct_receipts_of_the_month_count_and_identical_bytes_once(config_file, monkeypatch, tmp_path):
    two_people(config_file, monkeypatch, tmp_path, ['05.10.2026 06.10.2026 ANNUAL SUBSCRIPTION -10,00',
                                                    '19.10.2026 20.10.2026 ANNUAL SUBSCRIPTION -21,42'], [])
    monkeypatch.setattr('goco.controller.tui_workflows.extract_pdf_text', lambda content: 'Total EUR 99.00')
    flow = Workflows(config_file, signed_in_email=VA)
    mailbox = flow.config.mailboxes[0]['id']
    import test_storage
    same = test_storage.valid_pdf(b'%PDF-1.7 identical')
    ids = [store_receipt(flow, 'google_drive', name, mailbox_id=mailbox, attachment_id=name)
           for name in ('inv-1', 'inv-2', 'inv-3')]
    twin_a = store_receipt(flow, 'google_drive', 'twin-a', content=same, mailbox_id=mailbox, attachment_id='twin-a')
    twin_b = store_receipt(flow, 'google_drive', 'twin-b', content=same, mailbox_id=mailbox, attachment_id='twin-b')
    assert twin_a == twin_b  # identical PDF: one original
    drive_state(flow, {n: VA_OCT for n in ('inv-1', 'inv-2', 'inv-3', 'twin-a', 'twin-b')})
    overview = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    # Two payments, four distinct receipts, no amount matches: both found, nothing to review.
    assert [p.status for p in overview.payments] == [FOUND, FOUND]
    assert all(p.reason == '4 Belege des Monats' and p.invoice is None for p in overview.payments)
    assert {i.document_id for i in overview.invoices} == {*ids, twin_a}


def test_missing_only_after_a_complete_search_and_unclear_month_is_review(config_file, monkeypatch, tmp_path):
    two_people(config_file, monkeypatch, tmp_path, ['05.10.2026 06.10.2026 ANNUAL SUBSCRIPTION -10,00'], [])
    data = json.loads(config_file.read_text(encoding='utf-8'))
    data['mailboxes'][0]['drive_folder_url'] = 'https://drive.google.com/drive/folders/abcdefghijklmnopqrstu'
    config_file.write_text(json.dumps(data), encoding='utf-8')  # the Drive folder scan covers every service
    flow = Workflows(config_file, signed_in_email=VA)
    assert flow.overview('2026-10').payments[0].status == OPEN  # not searched yet
    flow.coverage_path.parent.mkdir(parents=True, exist_ok=True)
    flow.coverage_path.write_text(json.dumps({'schema_version': 1, 'config_sha256': flow.fingerprint,
                                              'months': {'2026-10': True}, 'runs_sha256': flow.run_fingerprint(),
                                              'sources': {'2026-10': {'gmail': True, 'google_drive': True}}}),
                                  encoding='utf-8')
    complete = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    assert complete.payments[0].status == MISSING and complete.payments[0].reason.startswith('Kein Beleg')
    # A receipt of this service in the October collection folder, but no month folder or month in its name.
    mailbox = flow.config.mailboxes[0]['id']
    vague = store_receipt(flow, 'google_drive', 'scan', mailbox_id=mailbox, attachment_id='vague')
    drive_state(flow, {'vague': VA_FOLDER})
    unclear = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    assert unclear.payments[0].status == REVIEW and unclear.payments[0].reason == 'Beleg mit unklarem Monat'
    assert [i.document_id for i in unclear.month_unclear] == [vague] and unclear.invoices == []


def test_month_scoped_zip_takes_receipts_from_any_collection_folder(config_file, monkeypatch, tmp_path):
    two_people(config_file, monkeypatch, tmp_path, [], [])
    flow = Workflows(config_file, signed_in_email=VA)
    mailbox = flow.config.mailboxes[0]['id']
    october = store_receipt(flow, 'google_drive', 'oct-uploaded-nov', month='2026-11', mailbox_id=mailbox,
                            attachment_id='a')
    june = store_receipt(flow, 'google_drive', 'jun-uploaded-oct', month='2026-10', mailbox_id=mailbox,
                         attachment_id='b')
    drive_state(flow, {'a': VA_OCT, 'b': VA_FOLDER + '/2026/06_26'})
    flow.refresh()
    names = zipfile.ZipFile(flow.export('2026-10')['path']).namelist()
    assert any(october in n for n in names) and not any(june in n for n in names)


def test_manual_assignment_to_another_months_receipt_is_kept_but_no_evidence(config_file, monkeypatch, tmp_path):
    from goco.view.tui import evidence_cell
    two_people(config_file, monkeypatch, tmp_path, ['05.10.2026 06.10.2026 ANNUAL SUBSCRIPTION -10,00'], [])
    flow = Workflows(config_file, signed_in_email=VA)
    mailbox = flow.config.mailboxes[0]['id']
    september = store_receipt(flow, 'gmail', mailbox + ':m5:a1', month='2026-09', mailbox_id=mailbox)
    payment = flow.overview('2026-10').payments[0]
    flow.assignments.set(payment.key, september, next(d.sha256 for d in flow.store.documents()))
    after = Workflows(config_file, signed_in_email=VA)
    overview = after.overview('2026-10')
    p = overview.payments[0]
    # The assignment stays, but it is no October receipt: not found, not listed, not in October's ZIP.
    assert p.invoice is not None and p.invoice.document_id == september
    assert p.status == OPEN and 'anderen Monat' in p.reason
    assert evidence_cell(p, {}).plain == 'Abruf offen'
    assert september not in {i.document_id for i in overview.invoices}
    names = zipfile.ZipFile(after.export('2026-10')['path']).namelist()
    assert not any(september in n for n in names)
    assert after.assignments.load()[p.key]['document_id'] == september


def test_stored_receipt_is_found_regardless_of_coverage_and_survives_a_failed_collection(
        config_file, monkeypatch, tmp_path):
    """Status precedence: an eligible stored receipt -> Gefunden, before Abruf offen and Fehlt."""
    from types import SimpleNamespace as NS
    two_people(config_file, monkeypatch, tmp_path, ['05.10.2026 06.10.2026 ANNUAL SUBSCRIPTION -82,64'], [])
    flow = Workflows(config_file, signed_in_email=VA)
    mailbox = flow.config.mailboxes[0]['id']
    # Only in Drive, not yet collected: nothing local to show, the month was not searched.
    assert flow.overview('2026-10').payments[0].status == OPEN
    # Stored from VA's October folder; no amount match is needed and no collection has completed.
    own = store_receipt(flow, 'google_drive', 'va-oct', mailbox_id=mailbox, attachment_id='f-va')
    drive_state(flow, {'f-va': VA_OCT})
    before = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    assert before.payments[0].status == FOUND and [i.document_id for i in before.payments[0].candidates] == [own]
    # A later collection of the month fails: the receipt stays found, listed and openable.
    monkeypatch.setattr('goco.controller.guided.connect_drive', lambda *a, **k: ({}, {}))
    class Failing:
        def __init__(self, *args, **kwargs): pass
        def collect(self, period):
            return NS(failed=True, sources={'gmail': NS(status='failed'), 'google_drive': NS(status='failed')})
    monkeypatch.setattr('goco.controller.tui_workflows.PeriodCollector', Failing)
    after_failure = Workflows(config_file, signed_in_email=VA)
    after_failure.collect('2026-10')
    assert after_failure.coverage()['2026-10'] is False
    overview = after_failure.overview('2026-10')
    assert overview.payments[0].status == FOUND
    assert [i.document_id for i in overview.invoices] == [own] and overview.invoices[0].path.is_file()
    # A complete search does not turn an existing receipt into "Fehlt" either.
    flow.coverage_path.write_text(json.dumps({'schema_version': 1, 'config_sha256': flow.fingerprint,
                                              'months': {'2026-10': True}, 'runs_sha256': flow.run_fingerprint(),
                                              'sources': {'2026-10': {'gmail': True, 'google_drive': True}}}),
                                  encoding='utf-8')
    assert Workflows(config_file, signed_in_email=VA).overview('2026-10').payments[0].status == FOUND
    # The other person never sees it; nor does it count in another month.
    assert Workflows(config_file, signed_in_email=VL).overview('2026-10').invoices == []
    assert Workflows(config_file, signed_in_email=VA).overview('2026-09').invoices == []


def test_archived_receipt_without_month_folder_copy_counts_and_is_exported(config_file, monkeypatch, tmp_path):
    """Receipts stored by any earlier run (no copy in the month folder) are part of the inventory."""
    import test_storage
    two_people(config_file, monkeypatch, tmp_path, ['05.10.2026 06.10.2026 ANNUAL SUBSCRIPTION -10,00'], [])
    flow = Workflows(config_file, signed_in_email=VA)
    mailbox = flow.config.mailboxes[0]['id']
    candidate = test_storage.DocumentCandidate(
        'sample', 'sample', 'invoice', 'only-archived.pdf', test_storage.valid_pdf(b'%PDF-1.7 only-archived'),
        test_storage.SourceRef('google_drive', 'only-archived', mailbox_id=mailbox, attachment_id='f-arch'),
        test_storage.InvoiceMetadata())
    own = flow.store.ingest(candidate).document_id  # archived, never copied into a month folder
    drive_state(flow, {'f-arch': VA_OCT})
    assert not (flow.store.root / '2026-10').exists()
    overview = Workflows(config_file, signed_in_email=VA).overview('2026-10')
    assert overview.payments[0].status == FOUND
    assert [i.document_id for i in overview.payments[0].candidates] == [own]
    assert Workflows(config_file, signed_in_email=VL).overview('2026-10').invoices == []  # still VA's only
    assert Workflows(config_file, signed_in_email=VA).overview('2026-11').invoices == []  # still October only
    result = Workflows(config_file, signed_in_email=VA).export('2026-10')
    with zipfile.ZipFile(result['path']) as archive:
        names = [n for n in archive.namelist() if n != 'LIESMICH.txt']
    assert result['documents'] == 1 and len(names) == 1 and own in names[0] and names[0].startswith('sample/')


def test_settled_review_files_never_leave_months_incomplete(config_file, monkeypatch):
    """A first run and a repeat run judge the same files the same; an open case blocks its month only."""
    from types import SimpleNamespace as NS
    monkeypatch.setattr('goco.controller.guided.connect_drive', lambda *a, **k: ({}, {}))
    gmail = [dict(account_id=a['id'], success=True, start_epoch=0, end_epoch=2**40)
             for a in Workflows(config_file).config.accounts if a['collection'] == 'gmail']

    def collector(outcomes):
        class Collector:
            def __init__(self, *args, **kwargs): pass
            def collect(self, period):
                return NS(failed=False, outcomes=outcomes, coverage=gmail,
                          sources={'gmail': NS(status='completed'), 'google_drive': NS(status='completed', statements=[])})
        return Collector
    settled = dict(outcome='review_required', reason='ambiguous_vendor', document_id=None, details={'drive_month': '2026-03'})
    open_case = dict(outcome='review_required', reason='invalid_document', document_id=None, details={'drive_month': '2026-05'})
    flow = Workflows(config_file)
    monkeypatch.setattr('goco.controller.tui_workflows.PeriodCollector', collector([settled]))
    flow.collect('2026')
    assert all(flow.coverage()[f'2026-{m:02d}'] is True for m in range(1, 13))
    monkeypatch.setattr('goco.controller.tui_workflows.PeriodCollector', collector([settled, open_case]))
    flow.collect('2026')
    coverage = flow.coverage()
    assert coverage['2026-05'] is False and coverage['2026-03'] is True and coverage['2026-04'] is True


def test_collection_state_for_the_status_line(config_file, monkeypatch, tmp_path):
    two_people(config_file, monkeypatch, tmp_path, ['05.10.2026 06.10.2026 ANNUAL SUBSCRIPTION -10,00'], [])
    flow = Workflows(config_file, signed_in_email=VA)
    assert flow.overview('2026-10').collection_state == 'never'
    flow.coverage_path.parent.mkdir(parents=True, exist_ok=True)

    def months(value):
        flow.coverage_path.write_text(json.dumps({'schema_version': 1, 'config_sha256': flow.fingerprint,
                                                  'months': value, 'runs_sha256': flow.run_fingerprint()}), encoding='utf-8')
    months({'2026-10': True})
    assert flow.overview('2026-10').collection_state == 'stored'
    assert flow.overview('2026-11').collection_state == 'never'
    months({'2026-10': False})
    assert flow.overview('2026-10').collection_state == 'incomplete'
    months({'2026-10': True, '2026-03': False})
    assert flow.overview('2026').collection_state == 'incomplete'
