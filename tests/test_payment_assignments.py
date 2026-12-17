from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from goco.controller.payments import (Invoice, Payment, PAYMENT, FOUND, REVIEW, MISSING, OPEN,
                                      assign_payments, total_evidence, recognize_merchant)
from goco.models.payment_assignments import AssignmentStore


def payment(key='one', amount='-10.00', currency=None, foreign=None):
    return Payment(key, date(2026, 10, 2), date(2026, 10, 1), 'SAMPLE', '1234', '…1234',
                   Decimal(amount), currency, Decimal(foreign) if foreign else None, Decimal('0'),
                   PAYMENT, vendor_id='sample', provider='Sample')


def invoice(ref='doc', text='Total EUR 10.00', vendor='sample'):
    return Invoice(ref, vendor, 'Sample', 'Service', ref+'.pdf', Path(ref+'.pdf'), ['2026-10'], [],
                   sha256=ref, evidence=total_evidence(text))


@pytest.mark.parametrize('text', ['Total EUR 10.00', 'Invoice total: 10,00 €', 'Amount paid\nUSD 10.00',
                                  'Gesamtbetrag: 1.234,56 EUR', 'Total US$ 10.00'])
def test_labelled_amount_evidence(text):
    assert total_evidence(text)


@pytest.mark.parametrize('text', ['Unit price EUR 10.00', 'Subtotal EUR 10.00', '10.00',
                                  'Total $10.00', 'Total EUR 10.00 USD', 'Tax 10.00 EUR',
                                  'Total -10.00 EUR', 'Your order 10.00 EUR'])
def test_arbitrary_amount_is_not_confirmation(text):
    # The service's receipt of the month is found; an arbitrary amount is no exact match.
    p = payment()
    assign_payments([p], [invoice(text=text)], {})
    assert p.status == FOUND and p.invoice is None and 'Betrag passt' not in p.reason


def test_currency_and_foreign_fee_are_not_confused():
    p = payment(amount='-9.20', currency='USD', foreign='10.00')
    p.fee = Decimal('-0.20')
    wrong = invoice(text='Total EUR 9.20\nTotal EUR 0.20')
    assign_payments([p], [wrong], {})
    assert p.status == FOUND and p.invoice is None
    correct = invoice(text='Amount paid USD 10.00')
    assign_payments([p], [correct], {})
    assert p.status == FOUND and p.invoice is correct


def test_unique_total_only_and_provider_required():
    p = payment()
    assign_payments([p], [invoice()], {})
    assert p.status == FOUND and p.invoice is not None
    # Several receipts of the service: found, no single exact receipt claimed.
    assign_payments([p], [invoice(), invoice('other')], {})
    assert p.status == FOUND and p.invoice is None and p.reason == '2 Belege des Monats'
    assign_payments([p], [invoice(vendor='another')], {})
    assert p.status == OPEN and not p.candidates


def test_identical_separate_payments_compete():
    first, second = payment('one'), payment('two')
    assign_payments([first, second], [invoice()], {})
    assert [first.status, second.status] == [FOUND, FOUND]
    assert first.invoice is None and second.invoice is None  # neither claims the one receipt exactly


def test_missing_requires_collection_not_card_coverage():
    p = payment()
    assign_payments([p], [], {})
    assert p.status == OPEN
    assign_payments([p], [], {}, True)
    assert p.status == MISSING
    assign_payments([p], [invoice()], {}, False)
    assert p.status == FOUND


def test_manual_roundtrip_correction_removal_and_conflicts(tmp_path):
    store = AssignmentStore(tmp_path)
    store.set('one', 'doc', 'doc')
    first, second = payment('one'), payment('two')
    docs = [invoice(), invoice('replacement')]
    assign_payments([first, second], docs, AssignmentStore(tmp_path).load())
    assert first.status == FOUND and first.reason == 'Manually confirmed'.replace('Manually confirmed', 'Manuell bestätigt')
    assert second.status == FOUND and second.invoice is None  # same card: the service has receipts this month
    with pytest.raises(ValueError, match='already_assigned'):
        store.set('two', 'doc')
    store.set('one', 'replacement', 'replacement')
    assign_payments([first], docs, AssignmentStore(tmp_path).load())
    assert first.invoice.document_id == 'replacement'
    store.set('one', None)
    assign_payments([first], [invoice()], AssignmentStore(tmp_path).load())
    assert first.status == FOUND and first.invoice is None
    assert not list(tmp_path.glob('*.tmp'))


def test_missing_changed_and_conflicting_references():
    p, other = payment(), payment('two')
    for record in ({'document_id': 'gone'}, {'document_id': 'doc', 'sha256': 'changed'}):
        assign_payments([p], [invoice()], {p.key: record})
        assert p.status == REVIEW and p.invoice is None
    assign_payments([p, other], [invoice()], {p.key: {'document_id': 'doc'}, other.key: {'document_id': 'doc'}})
    assert p.status == other.status == REVIEW


def test_corrupt_persistence_never_overwritten(tmp_path):
    store = AssignmentStore(tmp_path)
    store.path.write_text('{broken')
    with pytest.raises(ValueError, match='assignment_file_invalid'):
        store.set('one', 'doc')
    assert store.path.read_text() == '{broken'


@pytest.mark.parametrize('merchant,vendor,label', [('FACEBK *123', 'meta', 'Meta'),
    ('PRM GMBH KONSTANZ', 'prm', 'ParkRaum-Management')])
def test_fixed_aliases_do_not_enable_services(merchant, vendor, label):
    found, readable, unconfigured = recognize_merchant(merchant, [], [{'vendor_id': vendor}])
    assert found == [vendor] and readable == label and unconfigured is None
    assert recognize_merchant(merchant, [], [])[0] == []


def test_openai_and_unknown_display():
    assert recognize_merchant('OPENAI *CHATGPT', [], []) == ([], 'OpenAI', 'OpenAI')
    assert recognize_merchant('LOCAL SHOP KONSTANZ', [], [])[1] == 'LOCAL SHOP KONSTANZ'
