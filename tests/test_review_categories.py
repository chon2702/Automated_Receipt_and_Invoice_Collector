"""Review results distinguish receipts, unconfigured receipts, unrelated and unreadable PDFs."""
from pathlib import Path
import pytest
from goco.controller.runner import Runner
from goco.models import CollectRequest
from goco.models.persistence.storage import DocumentStore
from goco.models.persistence.index import Index
from goco.models.vendors.catalog import SERVICES
from goco.view.diagnostics import REASONS
from test_gmail_pdf_search import FakeGmail, gmail_account, raw_message, pdf_part, write_config, load
from test_pdf_classification import pdf
from test_sender_independent import ACCOUNTS as BASE
from pdf_fixtures import valid_pdf

ACCOUNTS = [*BASE, gmail_account('miro', 'Miro')]


def run(config_file, messages):
    write_config(config_file, ACCOUNTS, ()); cfg = load(config_file)
    store = DocumentStore(cfg.storage_root, Index(cfg.state_dir / 'index.sqlite3'))
    summary = Runner(cfg, {'mail': FakeGmail(messages)}, store).collect(
        CollectRequest('2026-10', tuple(a['id'] for a in ACCOUNTS)))
    return store, summary


def single(config_file, filename, data, sender='someone@example.test', subject='Files'):
    return run(config_file, [raw_message('m', sender, subject, [pdf_part(filename, data)])])


@pytest.mark.parametrize('lines', [
    # Exam timetable: "Rechnungswesen" is a course, not an invoice heading.
    ['Fakultaet Informatik Pruefungsplanung', 'Stand 15.01.2026',
     'WIN1 40310 Externes Rechnungswesen Mittwoch 11.02.2026 KL 09:00 O-102'],
    # Terms and conditions: invoice words only inside running prose.
    ['Allgemeine Geschaeftsbedingungen', '1. Geltungsbereich',
     'Der Kunde erhaelt eine Gutschrift ueber den bezahlten Kaufpreis zurueck.',
     'Kauf auf Rechnung bietet der Haendler in Zusammenarbeit mit einer Bank an.'],
    # Boarding pass.
    ['Boarding Pass', 'Konstanz - Zuerich', 'Den Befoerderer findest Du in der Rechnung zu Deiner Buchung.'],
])
def test_unrelated_pdf_is_listed_but_not_a_receipt_review(config_file, lines):
    store, summary = single(config_file, 'document.pdf', pdf(lines))
    assert store.documents() == []
    assert not any(o['reason'] == 'service_unrecognized' for o in summary.outcomes)
    unrelated = [o for o in summary.outcomes if o['reason'] == 'unrelated_pdf']
    assert len(unrelated) == 1 and unrelated[0]['outcome'] == 'skipped' and not unrelated[0]['review_id']
    assert unrelated[0]['details']['filename'] == 'document.pdf'


@pytest.mark.parametrize('filename,lines', [
    ('BR-1015.pdf', ['Hotel Example GmbH', 'Musterstrasse 1', 'Rechnung BR-1015', 'Rechnungsbetrag: 110,16 EUR']),
    ('ticket.pdf', ['Example Store B.V.', 'Hamburg', 'MWST 19,00%', 'GESAMT 119,00',
                    'Auf Wunsch erstellen wir Ihnen gern eine Rechnung.']),
    ('Receipt_1111.pdf', ['Travel Portal AB', 'Quittung', 'Summe 271,29 EUR']),
])
def test_receipt_of_unconfigured_service_needs_review(config_file, filename, lines):
    store, summary = single(config_file, filename, pdf(lines))
    assert store.documents() == []
    review = [o for o in summary.outcomes if o['reason'] == 'service_unrecognized']
    assert len(review) == 1 and review[0]['outcome'] == 'review_required' and review[0]['review_id']


def test_textless_pdf_is_not_silently_dropped(config_file):
    store, summary = single(config_file, 'scan.pdf', valid_pdf('scan'))
    assert store.documents() == []
    review = [o for o in summary.outcomes if o['reason'] == 'pdf_text_unavailable']
    assert len(review) == 1 and review[0]['outcome'] == 'review_required' and review[0]['review_id']


@pytest.mark.parametrize('sender', ['RealtimeBoard BV dba Miro <invoice+statements@stripe.com>',
                                    'colleague@example.test'])
def test_miro_receipts_are_saved_in_the_miro_folder_regardless_of_sender(config_file, sender):
    invoice = pdf(['Page 1 of 1', 'Invoice', 'Invoice number CLR4ZTGR 0001', 'RealtimeBoard BV dba Miro',
                   'Amsterdam', 'Bill to', 'Example Customer'])
    receipt = pdf(['Page 1 of 1', 'Receipt', 'Invoice number CLR4ZTGR 0001', 'RealtimeBoard BV dba Miro',
                   'Amsterdam', 'Bill to', 'Example Customer'])
    message = raw_message('m', sender, 'Files', [pdf_part('Invoice-CLR4ZTGR-0001.pdf', invoice),
                                                 pdf_part('Receipt-2339-9040.pdf', receipt)])
    store, summary = run(config_file, [message])
    docs = store.documents()
    assert {(d.account_id, d.document_type) for d in docs} == {('miro', 'invoice'), ('miro', 'receipt')}
    assert all(Path(d.original_path).parts[1:3] == ('miro', 'miro') for d in docs)
    _, again = run(config_file, [message])
    assert {d.document_id for d in store.documents()} == {d.document_id for d in docs}
    assert again.counts.get('duplicate') == 2


def test_miro_is_a_catalog_service_and_reasons_are_explained():
    assert any(row['account'] == {'id': 'miro', 'vendor_id': 'miro', 'product': 'Miro'} for row in SERVICES)
    for reason in ('service_unrecognized', 'unrelated_pdf', 'pdf_text_unavailable', 'pdf_encrypted_unsupported'):
        assert reason in REASONS
