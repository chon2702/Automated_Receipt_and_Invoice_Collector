"""Local comparison of card payments with collected receipts.

Only the BW-Bank/LBBW CorporateWorld Mastercard PDF statement is supported. Statements
are read with the existing PDF text extraction and never stored or sent anywhere.
"""
import hashlib
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

AMOUNT = r'(-?\d{1,3}(?:\.\d{3})*,\d\d)'
DATE = r'(\d\d\.\d\d\.\d{4})'
ROW = re.compile(rf'^{DATE} {DATE} (.+?) (?:([A-Z]{{3}}) {AMOUNT} (\d+,\d+) {AMOUNT}|{AMOUNT})$')
FEE = re.compile(rf'^{DATE} (\d+[.,]\d+ ?%) (.+?) {AMOUNT}$')
# The statement payment is printed without spaces: amount, text, then both dates.
SETTLEMENT = re.compile(rf'^{AMOUNT}(\D+?){DATE}{DATE}$')
PERIOD = re.compile(r'Abrechnungszeitraum:\s*(\d\d)\.(\d\d)\.\s*-\s*(\d\d)\.(\d\d)\.(\d{4})')
# Newer statements print the card, older ones only the card account; both end in the same four digits.
CARD = re.compile(r'(?:MasterCard|Kreditkartenkonto)\s+\d{4} \d\dXX XXXX (\d{4})', re.IGNORECASE)


PARSER_VERSION = 2
# Drive files with this name start are candidates; only the parser decides what is a statement.
STATEMENT_NAME = re.compile(r'(?i)^\s*kreditkartenabrechnung')


class StatementError(ValueError):
    """The statement cannot be used; the code is shown in German by the view."""


@dataclass(frozen=True)
class Transaction:
    transaction_date: date
    booking_date: date
    text: str
    amount: Decimal                # EUR, negative for an expense, positive for a credit
    currency: str | None = None    # original currency of a foreign transaction
    foreign_amount: Decimal | None = None
    fee: Decimal = Decimal('0')    # foreign transaction fee booked on the next line (negative)


@dataclass(frozen=True)
class Statement:
    sha256: str
    card: str | None
    start: date
    end: date
    opening: Decimal
    credits: Decimal
    expenses: Decimal
    closing: Decimal
    transactions: tuple


def money(text):
    return Decimal(text.replace('.', '').replace(',', '.'))


def _day(text):
    day, month, year = text.split('.')
    return date(int(year), int(month), int(day))


def _one(values, code):
    """A balance printed several times (summary and every page) must agree."""
    if not values or len(set(values)) != 1:
        raise StatementError(code)
    return values[0]


def parse_text(text, sha256=''):
    if 'CorporateWorld Mastercard' not in text or 'Abrechnungszeitraum' not in text:
        raise StatementError('unsupported_format')
    period = PERIOD.search(text)
    if not period:
        raise StatementError('unsupported_format')
    start_day, start_month, end_day, end_month, year = (int(g) for g in period.groups())
    end = date(year, end_month, end_day)
    start = date(year - (start_month > end_month), start_month, start_day)
    card = CARD.search(text)
    opening, closing, credits, expenses, rows = [], [], [], [], []
    for raw in text.splitlines():
        line = raw.replace('\xa0', ' ').strip()
        amounts = re.findall(AMOUNT, line)
        if line.startswith('Alter Kontostand') and amounts:
            opening.append(money(amounts[-1]))
        elif line.startswith('Neuer Kontostand') and amounts:
            closing.append(money(amounts[-1]))
        elif line.startswith('Gutschriften') and amounts:
            credits.append(money(amounts[-1]))
        elif line.startswith('Ausgaben') and amounts:
            expenses.append(money(amounts[-1]))
        elif match := ROW.match(line):
            first, booked, words, currency, foreign, _rate, converted, plain = match.groups()
            rows.append([_day(first), _day(booked), words, money(converted or plain), currency,
                         money(foreign) if foreign else None, Decimal('0')])
        elif match := FEE.match(line):
            if not rows:
                raise StatementError('fee_without_transaction')
            fee = money(match.group(4))
            if fee > 0:  # a refunded fee is a credit of its own, never a service payment
                day = _day(match.group(1))
                rows.append([day, day, match.group(3), fee, None, None, Decimal('0')])
            else:
                rows[-1][6] += fee
        elif match := SETTLEMENT.match(line):
            amount, words, first, booked = match.groups()
            rows.append([_day(first), _day(booked), words.strip(), money(amount), None, None, Decimal('0')])
        elif re.match(rf'^{DATE}\s', line):
            raise StatementError('unrecognized_line')  # a booking line the parser does not understand
    statement = Statement(sha256, card.group(1) if card else None, start, end,
                          _one(opening, 'balance_missing'), _one(credits, 'balance_missing'),
                          _one(expenses, 'balance_missing'), _one(closing, 'balance_missing'),
                          tuple(Transaction(*row) for row in rows))
    spent = sum((t.amount for t in statement.transactions if t.amount < 0), Decimal('0'))
    fees = sum((t.fee for t in statement.transactions), Decimal('0'))
    received = sum((t.amount for t in statement.transactions if t.amount > 0), Decimal('0'))
    if (statement.opening + statement.credits + statement.expenses != statement.closing
            or spent + fees != statement.expenses or received != statement.credits):
        raise StatementError('balance_mismatch')
    return statement


def parse_statement(content, inspect=None):
    """Statement from PDF bytes; StatementError when it is unreadable, unsupported or incomplete."""
    if inspect is None:
        from goco.models.documents.pdf_text import inspect_pdf as inspect
    result = inspect(content)
    if result.get('reason') == 'pdf_encrypted_unsupported':
        raise StatementError('encrypted')
    if result.get('text_status') != 'present':
        raise StatementError('no_text' if result.get('structure') in ('accessible', 'accessible_with_warnings')
                             else 'unreadable')
    return parse_text(result['text'], hashlib.sha256(content).hexdigest())


def combine(statements):
    """Drop repeated statements; overlapping periods of one card are an error, not a guess.

    Returns (kept, duplicates). A statement counts as repeated when it has the same bytes, or
    the same card and period with the same transactions.
    """
    kept, duplicates = [], 0
    for statement in statements:
        twin = next((s for s in kept if s.sha256 == statement.sha256 or
                     (s.card, s.start, s.end, s.transactions) ==
                     (statement.card, statement.start, statement.end, statement.transactions)), None)
        if twin is not None:
            duplicates += 1
            continue
        if any(s.card == statement.card and s.start <= statement.end and statement.start <= s.end for s in kept):
            raise StatementError('overlapping_statements')
        kept.append(statement)
    return kept, duplicates


def month_range(months):
    """First and last day of consecutive 'YYYY-MM' months."""
    start = date(int(months[0][:4]), int(months[0][5:]), 1)
    year, month = int(months[-1][:4]), int(months[-1][5:])
    return start, date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)


def reconcile(statements, receipts, names, start, end, cards=()):
    """Combine statements, report coverage per card and compare providers with receipts.

    cards names further known cards whose missing statements count as coverage gaps; a mapping
    card -> (first day, last day) limits a card's gaps to the days it is expected to be in use.
    Raises StatementError for overlapping statements or when no statement touches the period.
    """
    kept, duplicates = combine(statements)
    if not any(s.start <= end and start <= s.end for s in kept):
        raise StatementError('no_coverage')
    windows = cards if isinstance(cards, dict) else {}
    cards = sorted({s.card or '' for s in kept} | {card for card in cards if card})
    result = {
        'statements': [{'card': s.card, 'start': s.start, 'end': s.end, 'transactions': len(s.transactions)}
                       for s in sorted(kept, key=lambda s: (s.card or '', s.start))],
        'duplicates': duplicates,
        'gaps': [(card or None, first, last) for card in cards
                 for first, last in coverage_gaps(*windows.get(card, (start, end)),
                                                  [s for s in kept if (s.card or '') == card])],
    }
    result['complete'] = not result['gaps']  # every known card covered on every day of the period
    result.update(compare(kept, receipts, names, start, end))
    return result


# Kept statement copies: Karte-<last4>_<first day>_<last day>_<sha256 prefix>.pdf
KEPT_NAME = re.compile(r'^Karte-(\d{4}|unbekannt)_(\d{4}-\d\d-\d\d)_(\d{4}-\d\d-\d\d)_([0-9a-f]{8})\.pdf$')
# A card counts as in use until this many days after its latest statement; older cards are not asked for.
ACTIVE_DAYS = 184


@dataclass(frozen=True)
class KeptStatement:
    path: object
    card: str | None
    start: date
    end: date
    sha_prefix: str


def kept_name(statement):
    return (f"Karte-{statement.card or 'unbekannt'}_{statement.start:%Y-%m-%d}_"
            f"{statement.end:%Y-%m-%d}_{statement.sha256[:8]}.pdf")


def kept_statements(folder):
    """Validated statements kept in folder, from Drive or provided locally (names carry the period)."""
    found = []
    for path in sorted(folder.glob('Karte-*.pdf')) if folder.is_dir() else ():
        match = KEPT_NAME.match(path.name)
        if match:
            card, first, last, prefix = match.groups()
            found.append(KeptStatement(path, None if card == 'unbekannt' else card, date.fromisoformat(first),
                                       date.fromisoformat(last), prefix))
    return found


def expected_cards(kept, start, end):
    """Cards that should have statements in [start, end], each with the days to cover.

    A card is expected from its first statement until ACTIVE_DAYS after its latest one, so a
    card that stopped long ago or started later is not asked for outside that time.
    """
    spans = {}
    for item in kept:
        if item.card:
            first, last = spans.get(item.card, (item.start, item.end))
            spans[item.card] = (min(first, item.start), max(last, item.end))
    windows = {}
    for card, (first, last) in spans.items():
        window = (max(start, first), min(end, last + timedelta(days=ACTIVE_DAYS)))
        if window[0] <= window[1]:
            windows[card] = window
    return windows


def keep_statement(folder, content, write, inspect=None, owner=None):
    """Validate and keep one statement; returns (statement, 'added'|'duplicate').

    The same statement from another source (same bytes, or same card, period and rows) is a
    duplicate. A different statement for days of that card already covered is refused.
    """
    statement = parse_statement(content, inspect)
    if owner is not None and not owner(statement.card):
        raise StatementError('statement_other_card')
    for item in kept_statements(folder):
        if item.card != statement.card or item.end < statement.start or statement.end < item.start:
            continue
        if item.sha_prefix == statement.sha256[:8] or (item.start, item.end) == (statement.start, statement.end):
            other = parse_statement(item.path.read_bytes(), inspect)
            if other.sha256 == statement.sha256 or other.transactions == statement.transactions:
                return statement, 'duplicate'
        raise StatementError('overlapping_statements')
    write(folder / kept_name(statement), content)
    return statement, 'added'


def coverage_gaps(start, end, statements):
    """Date ranges inside [start, end] that no statement covers."""
    gaps, day = [], start
    for statement in sorted(statements, key=lambda s: s.start):
        if statement.end < day:
            continue
        if statement.start > day:
            gaps.append((day, min(end, statement.start - timedelta(days=1))))
        day = max(day, statement.end + timedelta(days=1))
        if day > end:
            break
    if day <= end:
        gaps.append((day, end))
    return [gap for gap in gaps if gap[0] <= gap[1] and gap[0] <= end]


def provider_names(accounts):
    """Catalog search names to provider (vendor) ids; services of one provider share it."""
    names = {}
    for account in accounts:
        for name in (account['product'], *account.get('search_aliases', ())):
            names.setdefault(name.casefold(), set()).add(account['vendor_id'])
    return [(re.compile(r'(?<![0-9a-z])' + re.escape(name) + r'(?![0-9a-z])'), vendors)
            for name, vendors in names.items()]


def providers_for(text, names):
    folded = text.casefold()
    return sorted({vendor for pattern, vendors in names if pattern.search(folded) for vendor in vendors})


def compare(statements, receipts, names, start, end):
    """Provider-level comparison of expenses booked in [start, end] with receipt counts.

    receipts maps provider id to the number of receipts collected for the period. Counts
    are review hints: a payment is never matched to an individual invoice.
    """
    providers, unknown, ambiguous = {}, [], []
    credits = outside = 0
    fees = Decimal('0')
    for statement in statements:
        for item in statement.transactions:
            if not start <= item.booking_date <= end:
                outside += 1
                continue
            if item.amount > 0:
                credits += 1
                continue
            fees += item.fee
            found = providers_for(item.text, names)
            if len(found) == 1:
                entry = providers.setdefault(found[0], {'payments': 0, 'amount': Decimal('0'), 'receipts': 0})
                entry['payments'] += 1
                entry['amount'] += -item.amount
            else:
                (ambiguous if found else unknown).append(
                    {'booking_date': item.booking_date, 'text': item.text, 'amount': -item.amount,
                     'providers': found})
    for vendor, count in receipts.items():
        providers.setdefault(vendor, {'payments': 0, 'amount': Decimal('0'), 'receipts': 0})['receipts'] = count
    return {
        'providers': dict(sorted(providers.items())),
        'paid_with_receipts': [v for v, e in sorted(providers.items()) if e['payments'] and e['receipts']],
        'paid_without_receipts': [v for v, e in sorted(providers.items()) if e['payments'] and not e['receipts']],
        'receipts_without_payment': [v for v, e in sorted(providers.items()) if e['receipts'] and not e['payments']],
        'unknown': unknown, 'ambiguous': ambiguous, 'credits': credits, 'fees': -fees, 'outside_period': outside,
    }
