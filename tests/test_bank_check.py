"""Card statement check against collected receipts (synthetic statements only, no network)."""
from datetime import date
from decimal import Decimal
import re

import pytest

from goco.models import bank
from goco.models.bank import StatementError, combine, compare, coverage_gaps, parse_statement, parse_text, \
    provider_names
from goco.view.cli import main
from test_collect_period import collector, drive_files, gmail_with
from test_drive import ACCOUNTS, CLAUDE, MIRO, setup
from test_pdf_classification import pdf

TITLE = 'Ihre detaillierte CorporateWorld Mastercard (Kreditkarte) Abrechnung'
COLUMNS = 'Beleg Buchung Buchungstext/Ort W�h-rung Betrag Kurs Betragin EUR'
ROWS = [
    '01.10.2026 02.10.2026 GITHUB, INC. SAN FRANCISCO USD -23,00 1,15000 -20,00',
    '02.10.2026 1,75% Auslandseinsatzentgelt -0,35',
    '03.10.2026 04.10.2026 MIRO.COM AMSTERDAM -16,00',
    '100,00Ausgleich Kreditkartenabrechnung05.10.202605.10.2026',
    '06.10.2026 07.10.2026 GITHUB MIRO BUNDLE -5,00',
    '08.10.2026 09.10.2026 BAECKEREI BEISPIEL STUTTGART -4,50',
    '10.10.2026 11.10.2026 MICROSOFT*365 DUBLIN IRL -12,00',
    '12.10.2026 13.10.2026 Erstattung MIRO.COM AMSTERDAM 6,00',
]


def amounts(line):
    return [Decimal(a.replace('.', '').replace(',', '.')) for a in re.findall(r'-?\d{1,3}(?:\.\d{3})*,\d\d', line)]


def statement_text(rows=ROWS, period='01.10. - 31.10.2026', opening=Decimal('-100.00'), card='4321',
                   page_break=3, closing_shift=Decimal('0')):
    """A statement in the inspected layout; balances are computed from the rows."""
    last = [amounts(r)[-1] for r in rows if amounts(r)]
    spent = sum((a for a in last if a < 0), Decimal('0'))
    received = sum((a for a in last if a > 0), Decimal('0'))
    closing = opening + received + spent + closing_shift
    money = lambda d: f'{d:,.2f}'.replace(',', '#').replace('.', ',').replace('#', '.')
    page = [TITLE, f'Abrechnungszeitraum: {period}, Karteninhaber: TEST',
            f'Alter Kontostand vom 30.09.2026 in EUR {money(opening)}', COLUMNS]
    return '\n'.join([
        'Kreditkartenkonto-�bersicht',
        f'Alter Kontostand {money(opening)}\xa0EUR', f'Gutschriften/Zahlungseing�nge {money(received)}\xa0EUR',
        f'Ausgaben {money(spent)}\xa0EUR', f'Neuer Kontostand {money(closing)}\xa0EUR',
        *page, f'MasterCard  5587 88XX XXXX {card} TEST', *rows[:page_break],
        '<[@Seite@]>', *page, *rows[page_break:],  # repeated header after the page break
        f'Neuer Kontostand zum 31.10.2026 in EUR {money(closing)}',
        'Ihr kumulierter Jahresumsatz in EUR 12.345,67'])


NAMES = provider_names(ACCOUNTS)


def test_expenses_credits_foreign_amounts_and_fees_across_a_page_break():
    statement = parse_text(statement_text())
    assert (statement.card, statement.start, statement.end) == ('4321', date(2026, 10, 1), date(2026, 10, 31))
    assert len(statement.transactions) == 7  # fee line and repeated header are not transactions
    github = statement.transactions[0]
    assert (github.amount, github.currency, github.foreign_amount, github.fee) == (
        Decimal('-20.00'), 'USD', Decimal('-23.00'), Decimal('-0.35'))
    assert github.booking_date == date(2026, 10, 2) and github.transaction_date == date(2026, 10, 1)
    assert [t.amount for t in statement.transactions if t.amount > 0] == [Decimal('100.00'), Decimal('6.00')]
    assert statement.expenses == Decimal('-57.85') and statement.credits == Decimal('106.00')


def test_balance_mismatch_and_missing_lines_are_errors_not_results():
    with pytest.raises(StatementError, match='balance_mismatch'):
        parse_text(statement_text(closing_shift=Decimal('0.01')))
    dropped = statement_text().replace(ROWS[2] + '\n', '').replace('Ausgaben -57,85', 'Ausgaben -73,85')
    with pytest.raises(StatementError, match='balance_mismatch'):  # one booking not read
        parse_text(dropped)
    with pytest.raises(StatementError, match='unrecognized_line'):
        parse_text(statement_text(rows=[*ROWS, '14.10.2026 15.10.2026 KAPUTT -1,0']))
    with pytest.raises(StatementError, match='fee_without_transaction'):
        parse_text(statement_text(rows=[ROWS[1], *ROWS[2:]], page_break=0))
    with pytest.raises(StatementError, match='unsupported_format'):
        parse_text('Kontoauszug Girokonto\n01.10.2026 Lastschrift -5,00')


def test_unreadable_encrypted_and_text_free_pdfs_are_reported():
    with pytest.raises(StatementError, match='unreadable'):
        parse_statement(b'not a pdf')
    with pytest.raises(StatementError, match='encrypted'):
        parse_statement(b'%PDF-', inspect=lambda c: {'reason': 'pdf_encrypted_unsupported'})
    with pytest.raises(StatementError, match='no_text'):
        parse_statement(b'%PDF-', inspect=lambda c: {'structure': 'accessible', 'text_status': 'none'})
    real = parse_statement(pdf(statement_text().split('\n')))  # real PDF through the existing extraction
    assert len(real.transactions) == 7


def test_providers_unique_unknown_and_ambiguous_with_receipt_comparison():
    result = compare([parse_text(statement_text())], {'github': 2, 'anthropic': 1}, NAMES,
                     date(2026, 10, 1), date(2026, 10, 31))
    assert result['providers']['github'] == {'payments': 1, 'amount': Decimal('20.00'), 'receipts': 2}
    assert result['providers']['microsoft']['payments'] == 1  # provider level, not "Microsoft 365"
    assert result['paid_with_receipts'] == ['github']
    assert result['paid_without_receipts'] == ['microsoft', 'miro']
    assert result['receipts_without_payment'] == ['anthropic']
    assert [u['text'] for u in result['unknown']] == ['BAECKEREI BEISPIEL STUTTGART']
    assert [a['providers'] for a in result['ambiguous']] == [['github', 'miro']]
    assert result['credits'] == 2 and result['fees'] == Decimal('0.35')  # fees are no service payments


def test_month_and_year_selection_by_booking_date():
    statement = parse_text(statement_text())
    early = compare([statement], {}, NAMES, date(2026, 10, 1), date(2026, 10, 5))
    assert early['providers']['github']['payments'] == 1 and early['outside_period'] == 4
    year = compare([statement], {}, NAMES, date(2026, 1, 1), date(2026, 12, 31))
    assert year['outside_period'] == 0
    assert coverage_gaps(date(2026, 1, 1), date(2026, 12, 31), [statement]) == [
        (date(2026, 1, 1), date(2026, 9, 30)), (date(2026, 11, 1), date(2026, 12, 31))]
    assert coverage_gaps(date(2026, 10, 1), date(2026, 10, 31), [statement]) == []


def test_repeated_statements_count_once_and_overlaps_are_refused():
    october = parse_text(statement_text(), 'a' * 64)
    again = parse_text(statement_text(), 'b' * 64)  # same content from another download
    kept, duplicates = combine([october, october, again])
    assert len(kept) == 1 and duplicates == 2
    overlapping = parse_text(statement_text(rows=ROWS[:3], period='15.10. - 14.11.2026'), 'c' * 64)
    with pytest.raises(StatementError, match='overlapping_statements'):
        combine([october, overlapping])
    other_card = parse_text(statement_text(card='9999'), 'd' * 64)
    assert len(combine([october, other_card])[0]) == 2


def test_bank_check_cli_compares_with_collected_receipts_without_downloads(config_file, tmp_path, capsys,
                                                                           monkeypatch):
    cfg, store = setup(config_file)
    collector(cfg, store, gmail_with(), drive_files(('f-miro', 'scan.pdf', MIRO, '2026-10-20T09:00:00Z'))
              ).collect('2026-10')

    def no_network(*args, **kwargs):
        raise AssertionError('no download for a bank check')

    monkeypatch.setattr('goco.controller.runner.make_client', no_network)
    monkeypatch.setattr('goco.controller.drive.make_drive_client', no_network)
    path = tmp_path / 'abrechnung.pdf'
    path.write_bytes(pdf(statement_text().split('\n')))
    copy = tmp_path / 'kopie.pdf'
    copy.write_bytes(path.read_bytes())
    assert main(['--config', str(config_file), 'bank-check', '2026-10', str(path), str(copy)]) == 0
    out = capsys.readouterr().out
    assert 'Abrechnung Karte …4321: 01.10.2026–31.10.2026, 7 Buchungen, Kontostände geprüft' in out
    assert '1 doppelt angegebene Abrechnung(en) nur einmal gezählt' in out
    assert 'Bezahlt, Beleg vorhanden (1):\n  miro' in out
    assert 'Bezahlt, kein Beleg im Zeitraum (2):\n  github' in out
    assert 'Beleg vorhanden, keine Zahlung auf der Karte erkannt (1):\n  anthropic' in out
    assert 'nicht nach Rechnungsdatum' in out and 'kein Nachweis fehlender Rechnungen' in out
    assert main(['--config', str(config_file), 'bank-check', '2026-09', str(path)]) == 1
    assert 'Keine Abrechnung deckt den gewählten Zeitraum ab.' in capsys.readouterr().out
    broken = tmp_path / 'kaputt.pdf'
    broken.write_bytes(b'%PDF-1.4 kaputt')
    assert main(['--config', str(config_file), 'bank-check', '2026', str(path), str(broken)]) == 1
    out = capsys.readouterr().out
    assert 'kaputt.pdf: Datei nicht lesbar.' in out and 'Kein Abgleich erstellt.' in out


def test_older_layout_card_account_refunded_fee_and_charged_settlement_row():
    rows = [*ROWS[:2], '02.10.2026 1,75% Auslandseinsatzentgelt 0,35',  # fee refunded: a credit
            '-22,00Ruecklastschrift Kreditkartenabrechnung08.10.202608.10.2026',  # printed like the payment
            *ROWS[2:]]
    text = statement_text(rows=rows).replace('MasterCard  5587 88XX XXXX 4321 TEST', 'Kreditkartenkonto 5587 88XX XXXX 4321')
    statement = parse_text(text)
    assert statement.card == '4321'
    refund = [t for t in statement.transactions if t.text == 'Auslandseinsatzentgelt']
    assert [t.amount for t in refund] == [Decimal('0.35')]
    charged = [t for t in statement.transactions if t.text.startswith('Ruecklastschrift')]
    assert [t.amount for t in charged] == [Decimal('-22.00')]
    result = compare([statement], {}, NAMES, date(2026, 10, 1), date(2026, 10, 31))
    assert result['credits'] == 3 and 'Ruecklastschrift Kreditkartenabrechnung' in [u['text'] for u in result['unknown']]


def test_known_card_without_statement_is_a_coverage_gap():
    result = bank.reconcile([parse_text(statement_text())], {}, NAMES, date(2026, 10, 1), date(2026, 10, 31),
                            cards={'4321', '8888'})
    assert result['gaps'] == [('8888', date(2026, 10, 1), date(2026, 10, 31))]
