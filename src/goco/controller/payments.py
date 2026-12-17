"""Presentation model for the payment view: one row per card transaction and its receipt status.

Shared by every interface (Textual now, a desktop GUI later). It only reads: kept card
statements, the collection folders and the stored originals.

The status is service-level receipt availability for the selected month: a payment of a
recognized service is "Gefunden" when at least one eligible receipt of that service, of the
person shown and of the selected month exists (receipt_scope.receipt_month), however many
there are and whatever their amounts. It does not claim the payment was matched to one
document. An exact one-to-one match (a labelled total with the matching explicit currency,
needed by no other payment) or a manual assignment is kept as an optional detail.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
import hashlib
import json
from collections import Counter
import re
from pathlib import Path

from goco.models import bank

FOUND, MISSING, REVIEW, UNASSIGNED, OPEN = 'Gefunden', 'Fehlt', 'Zu prüfen', 'Nicht zugeordnet', 'Abruf offen'
PAYMENT, CREDIT, SETTLEMENT = 'Zahlung', 'Gutschrift', 'Kartenausgleich'


@dataclass
class Invoice:
    document_id: str
    vendor_id: str
    provider: str
    service: str
    filename: str
    path: object
    months: list
    sources: list
    assigned_to: list = field(default_factory=list)
    sha256: str = ""
    document_type: str = "invoice"
    conflict: bool = False
    evidence: set = field(default_factory=set)
    aliases: list = field(default_factory=list)
    owners: set = field(default_factory=lambda: {'*'})  # people it belongs to (receipt_scope); '*' = any


@dataclass
class Payment:
    key: str
    booking_date: date
    transaction_date: date
    merchant: str
    card: str
    card_label: str
    amount: object
    currency: str | None
    foreign_amount: object
    fee: object
    kind: str
    vendor_id: str | None = None
    provider: str = ''
    status: str = ''
    reason: str = ''
    invoice: Invoice | None = None
    candidates: list = field(default_factory=list)
    merchant_label: str = ""


@dataclass
class CoverageGap:
    card: str
    card_label: str
    first: date
    last: date
    next_statement: bool  # the missing days lie after the card's latest statement
    # Only the month's last day is open because the card's billing cycle ends the day before:
    # the day belongs to the next statement. It stays uncovered, but is no action for the user.
    boundary: bool = False


@dataclass
class PeriodOverview:
    period: str
    months: list
    start: date
    end: date
    payments: list
    invoices: list
    gaps: list
    cards: dict
    complete: bool
    search_months: list = field(default_factory=list)
    collection_complete: bool = False
    user: str = ''           # person identified by the Gmail address, if card_users.json exists
    user_problem: str = ''   # why nobody's card is shown
    card_owners: dict = field(default_factory=dict)  # card -> person (VA, VL) for the cards shown
    context: str = ''        # Admin: the person whose data is shown (VA, VL)
    unclear: list = field(default_factory=list)       # receipts of the months whose person is unknown
    month_unclear: list = field(default_factory=list) # the person's receipts whose month is not reliably known
    source_complete: dict = field(default_factory=dict)  # 'gmail'/'google_drive' -> searched completely
    email: str = ''           # the authenticated Gmail address
    own_cards: list = field(default_factory=list)        # the person's cards (from card_users.json)
    statement_files: list = field(default_factory=list)  # kept statements of the person overlapping the period
    # The statement search of the last "Belege abrufen" for the period: '' (not yet searched),
    # 'searched' (Drive searched), 'failed' (Drive search failed), 'not_configured' (no Drive folder).
    statement_search: str = ''

    @property
    def open_gaps(self):
        """Coverage gaps the user can act on; billing-cycle boundaries are left out."""
        return [gap for gap in self.gaps if not gap.boundary]


def billing_boundary(first, last, latest):
    """Only a month's last day is open, right after the card's latest statement (cycle ends the day before)."""
    return (latest is not None and first == last == latest + timedelta(days=1)
            and (last + timedelta(days=1)).day == 1)


def provider_labels():
    """Readable provider name per vendor id (company name, else the single service label)."""
    from goco.models.vendors.catalog import COMPANY_NAMES, RETIRED_SERVICES, SERVICES
    labels = {}
    for service in SERVICES:
        labels.setdefault(service['account']['vendor_id'], []).append(service['label'])
    names = {vendor: (COMPANY_NAMES.get(vendor) or found)[0] if len(found) > 1 or vendor in COMPANY_NAMES
             else found[0] for vendor, found in labels.items()}
    retired = {s['vendor_id']: s['product'] for s in RETIRED_SERVICES}
    return names, retired


def service_labels():
    from goco.models.vendors.catalog import SERVICES
    return {service['account']['id']: service['label'] for service in SERVICES}


def card_label(card, labels):
    return f'…{card}' + (f' · {labels[card]}' if card in labels else '') if card else 'unbekannte Karte'


def build_overview(config, store, period, months, read_text, manual=None, progress=lambda done, total: None,
                   collection_complete=False, card_user=None, scope=None):
    """Payments of the period with invoice status; read_text(path) returns a PDF's text or ''."""
    from goco.controller.collect_period import card_labels
    from goco.controller.drive import STATEMENT_FOLDER
    manual = manual or {}
    start, end = bank.month_range(months)
    names = bank.provider_names(config.accounts)
    providers, retired = provider_labels()
    services = service_labels()
    labels = card_labels(config)
    kept = bank.kept_statements(store.root / STATEMENT_FOLDER)
    own_cards = None if card_user is None else set(card_user.cards)
    mine = lambda card: own_cards is None or card in own_cards
    # Coverage only for the person's card; invoices are assigned over every kept card so that an
    # invoice matched to the other person's payment is never assigned to this person's as well.
    expected = bank.expected_cards([item for item in kept if mine(item.card)], start, end)
    search = list(months)  # only the selected months: no neighbouring-month candidates
    match_start, match_end = start, end
    every, _ = bank.combine([bank.parse_statement(item.path.read_bytes()) for item in kept
                             if item.start <= match_end and match_start <= item.end])
    statements = [s for s in every if mine(s.card)]
    gaps = []
    for card, (first, last) in sorted(expected.items()):
        own = [s for s in statements if s.card == card]
        latest = max((s.end for s in own), default=None)
        for gap_start, gap_end in bank.coverage_gaps(first, last, own):
            gaps.append(CoverageGap(card, card_label(card, labels), gap_start, gap_end,
                                    latest is not None and gap_start > latest,
                                    billing_boundary(gap_start, gap_end, latest)))

    # Receipts of the selected months from the whole archive, by each receipt's own month (Drive
    # month folder, a month in the file name, the e-mail's month). A month folder copy is not
    # required: receipts stored by any earlier run count as soon as their person and month are known.
    from goco.models.receipt_scope import drive_folders, receipt_month
    paths = drive_folders(config)
    entries = store.inventory()
    collected = {doc.document_id: folders for folders, _name, doc in entries}
    invoices, by_sha, unknown_month = {}, {}, {}
    for _folders, _name, doc in entries:
        month = receipt_month(doc, paths, collected[doc.document_id])
        if month is None:
            if collected[doc.document_id] & set(months) and doc.document_id not in unknown_month:
                unknown_month[doc.document_id] = Invoice(
                    doc.document_id, doc.vendor_id, providers.get(doc.vendor_id, doc.vendor_id),
                    services.get(doc.account_id.rsplit('-', 1)[0], ''), doc.original_filename,
                    store.root / doc.original_path, [], sorted({s.get('method', '') for s in doc.sources}),
                    sha256=doc.sha256, document_type=doc.document_type, conflict=doc.conflict,
                    owners=scope.owners(doc) if scope is not None else {'*'})
            continue
        if month not in months:
            continue
        if doc.sha256 in by_sha:
            invoice = by_sha[doc.sha256]
        else:
            invoice = Invoice(doc.document_id, doc.vendor_id, providers.get(doc.vendor_id, doc.vendor_id),
                              services.get(doc.account_id.rsplit('-', 1)[0], ''), doc.original_filename, store.root / doc.original_path, [],
                              sorted({s.get('method', '') for s in doc.sources}), sha256=doc.sha256,
                              document_type=doc.document_type, conflict=doc.conflict,
                              owners=set() if scope is not None else {'*'})
            by_sha[doc.sha256] = invoices[doc.document_id] = invoice
        if scope is not None:  # identical bytes from several sources: every source's owner counts
            invoice.owners |= scope.owners(doc)
            invoice.sources = sorted(set(invoice.sources) | {s.get('method', '') for s in doc.sources})
        if doc.vendor_id != invoice.vendor_id or doc.conflict:
            invoice.conflict = True
        if doc.document_id not in invoice.aliases:
            invoice.aliases.append(doc.document_id)
        if month not in invoice.months:
            invoice.months.append(month)

    payments = []
    for statement in every:
        occurrences = Counter()
        for row in statement.transactions:
            if not match_start <= row.booking_date <= match_end:
                continue
            kind = SETTLEMENT if row.text.lower().startswith('ausgleich') else (CREDIT if row.amount > 0 else PAYMENT)
            signature = [statement.card, str(row.transaction_date), str(row.booking_date), row.text,
                         str(row.amount), row.currency, str(row.foreign_amount), str(row.fee)]
            base = json.dumps(signature, ensure_ascii=True)
            occurrences[base] += 1
            key = hashlib.sha256((base + '|' + str(occurrences[base])).encode()).hexdigest()
            payment = Payment(key, row.booking_date, row.transaction_date, row.text, statement.card or '',
                              card_label(statement.card, labels), row.amount, row.currency, row.foreign_amount,
                              row.fee, kind)
            if kind == PAYMENT:
                found, display, unconfigured = recognize_merchant(row.text, names, config.accounts)
                payment.merchant_label = display
                if len(found) == 1:
                    payment.vendor_id = next(iter(found))
                    payment.provider = display
                elif found:
                    payment.provider = ' / '.join(sorted(providers.get(v, v) for v in found))
                    payment.reason = 'Mehrere Anbieter möglich'
                else:
                    hit = next((name for vendor, name in retired.items()
                                if re.search(r'(?i)\b' + re.escape(vendor) + r'\b', row.text)), None)
                    payment.reason = (f'{unconfigured or hit} ist nicht als Dienst eingerichtet'
                                      if unconfigured or hit else 'Händler nicht erkannt')
            payments.append(payment)

    # Explicit manual references remain resolvable even if a collection-folder copy
    # is later removed. The authoritative archive UUID and hash are the reference.
    known = {ref for invoice in invoices.values() for ref in [invoice.document_id, *invoice.aliases]}
    requested = set()
    for payment in payments:
        record = manual.get(payment.key, {})
        ref = record if isinstance(record, str) else record.get('document_id')
        if ref and ref not in known:
            requested.add(ref)
    if requested:
        for doc in store.documents():
            if doc.document_id not in requested:
                continue
            invoice = by_sha.get(doc.sha256)
            if invoice is None:
                invoice = Invoice(doc.document_id, doc.vendor_id, providers.get(doc.vendor_id, doc.vendor_id),
                                  services.get(doc.account_id.rsplit('-', 1)[0], ''), doc.original_filename,
                                  store.root / doc.original_path, [],
                                  sorted({source.get('method', '') for source in doc.sources}), sha256=doc.sha256,
                                  document_type=doc.document_type, conflict=doc.conflict)
                by_sha[doc.sha256] = invoices[doc.document_id] = invoice
            invoice.aliases.append(doc.document_id)

    # Labelled totals with explicit currency are the only automatic amount evidence.
    relevant = [p for p in payments if p.vendor_id]
    pool = [i for i in invoices.values() if i.vendor_id in {p.vendor_id for p in relevant}]
    for done, invoice in enumerate(pool, 1):
        invoice.evidence = total_evidence(read_text(invoice.path) or '')
        progress(done, len(pool))
    assign_payments(payments, list(invoices.values()), manual, collection_complete,
                    scope.allowed if scope is not None else None,
                    [i for i in unknown_month.values() if i.document_type in ('invoice', 'receipt')])
    payments = [p for p in payments if mine(p.card)]  # the other person's rows are never shown or counted
    shown = sorted((p for p in payments if start <= p.booking_date <= end), key=lambda p: (p.booking_date, p.merchant, p.key))
    cards = {s.card: card_label(s.card, labels) for s in statements}
    # Receipts of the selected months that the person shown may see.
    own = set(card_user.cards) if card_user is not None else None
    person = next(iter({scope.card_owner.get(c) for c in own} - {None}), None) if scope is not None and own else None
    def visible(invoice):
        return scope is None or (scope.visible(invoice.owners, person) if person else '*' in invoice.owners)
    def listed(invoice):
        return visible(invoice) and bool(set(invoice.months) & set(months))
    unclear = [i for i in invoices.values() if scope is not None and not i.owners and set(i.months) & set(months)]
    overview = PeriodOverview(period, months, start, end, shown,
                              sorted((i for i in invoices.values() if listed(i)), key=lambda i: (i.provider, i.filename)),
                              gaps, cards, bool(statements) and not gaps, search, bool(collection_complete))
    if scope is not None:  # no person and no reliable month either: still listed for Admin
        unclear += [i for i in unknown_month.values() if not i.owners]
    overview.unclear = sorted(unclear, key=lambda i: (i.provider, i.filename))
    overview.statement_files = sorted(Path(str(item.path)).name for item in kept
                                      if mine(item.card) and item.start <= end and start <= item.end)
    overview.month_unclear = sorted((i for i in unknown_month.values() if i.owners and visible(i)),
                                    key=lambda i: (i.provider, i.filename))
    return overview


def _shift(month, delta):
    year, number = int(month[:4]), int(month[5:]) + delta
    year, number = year + (number - 1) // 12, (number - 1) % 12 + 1
    return [f'{year:04d}-{number:02d}']


# Recognition is a display/routing hint only. It never establishes invoice evidence.
ALIASES = ((r'\bFACEBK\b', 'meta', 'Meta'),
           (r'\bPRM\s+GMBH\b', 'prm', 'ParkRaum-Management'),
           (r'\bOPENAI\b', 'openai', 'OpenAI'))


def recognize_merchant(text, names, accounts):
    enabled = {a['vendor_id'] for a in accounts}
    for pattern, vendor, label in ALIASES:
        if re.search(pattern, text, re.I):
            return ([vendor], label, None) if vendor in enabled else ([], label, label)
    found = bank.providers_for(text, names)
    labels, retired = provider_labels()
    if len(found) == 1:
        return found, labels.get(found[0], found[0]), None
    for vendor, label in retired.items():
        if re.search(r'(?i)\b' + re.escape(vendor) + r'\b', text):
            return [], label, label
    # Keep unknown names recognizable; control characters never reach the terminal.
    label = re.sub(r'\s+', ' ', ''.join(c for c in text if c.isprintable())).strip()
    label = re.split(r'\s{1,}[A-Z]{2}\s+\d{4,}', label)[0]
    return found, label[:36] or 'Unbekannter Händler', None


# Deliberately bounded: no subtotal, tax, balance due, unit price, or arbitrary occurrence.
TOTAL_LABEL = re.compile(r'^(?:invoice total|total amount|grand total|amount paid|payment amount|'
                         r'total paid|total|rechnungsbetrag|gesamtbetrag|gesamtsumme|'
                         r'zahlungsbetrag|gezahlter betrag)\s*:?[ \t]*(.*)$', re.I)
MONEY = re.compile(r'(?<![\w.,])(?:(EUR|USD|GBP|CHF|CAD|AUD|JPY|€|US\$)\s*)?'
                   r'(-?\d+(?:[.,]\d{3})*(?:[.,]\d{2}))'
                   r'(?:\s*(EUR|USD|GBP|CHF|CAD|AUD|JPY|€|US\$))?(?![\w.,])')


def total_evidence(text):
    evidence = set()
    lines = text.splitlines()
    for index, line in enumerate(lines):
        label = TOTAL_LABEL.fullmatch(line.strip())
        if not label:
            continue
        tail = label.group(1).strip()
        if not tail and index + 1 < len(lines):
            tail = lines[index + 1].strip()
        match = MONEY.fullmatch(tail)
        if not match:
            continue
        first, number, last = match.groups()
        currencies = { {'€': 'EUR', 'US$': 'USD'}.get(c.upper(), c.upper())
                      for c in (first, last) if c }
        if len(currencies) != 1 or number.startswith('-'):
            continue
        # Last punctuation is the decimal separator; preceding ones are grouping.
        clean = re.sub(r'[.,]', '', number[:-3]) + '.' + number[-2:]
        evidence.add((Decimal(clean), currencies.pop()))
    return evidence


def assign_payments(payments, invoices, manual, collection_complete=False, allowed=None, unclear=()):
    """Service-level status per payment; invoices are the selected months' receipts (months set).

    unclear: receipts of these collection folders whose own month is not known; a service with
    only such receipts is "Zu prüfen", never "Fehlt".
    """
    by_id = {ref: i for i in invoices for ref in [i.document_id, *i.aliases]}
    matches, claims = {}, {}
    for invoice in invoices:
        invoice.assigned_to.clear()
    for p in payments:
        p.invoice = None
        p.candidates = [i for i in invoices if i.vendor_id == p.vendor_id and i.months
                        and i.document_type in ('invoice', 'receipt')
                        and (allowed is None or allowed(i.owners, p.card))]
        if p.kind != PAYMENT:
            continue
        value = abs(p.foreign_amount) if p.foreign_amount is not None else abs(p.amount)
        currency = p.currency if p.foreign_amount is not None else 'EUR'
        exact = [i for i in p.candidates if not i.conflict and (value, currency) in i.evidence
                 and not (p.currency and p.foreign_amount is None)]
        matches[p.key] = exact
        for i in exact:
            claims.setdefault(i.document_id, set()).add(p.key)
    # Manual claims reserve an original even if that transaction is outside this view.
    manual_claims = {}
    resolved = {}
    for key, record in manual.items():
        if isinstance(record, str):  # prototype call compatibility
            record = {'document_id': record}
        ref = record.get('document_id')
        invoice = by_id.get(ref)
        if invoice and record.get('sha256') and record['sha256'] != invoice.sha256:
            invoice = None
        resolved[key] = invoice
        if ref:
            canonical = invoice.document_id if invoice else ref
            manual_claims.setdefault(canonical, set()).add(key)
    card_of = {p.key: p.card for p in payments}

    def available(p):
        """Service-level: at least one eligible receipt of the service, person and month.

        A receipt exactly or manually assigned to a payment on another card belongs to that
        payment (e.g. the other person's) and does not count here.
        """
        usable = [i for i in p.candidates if not i.conflict
                  and all(card_of.get(key, p.card) == p.card for key in i.assigned_to)]
        if usable:
            count = len({i.sha256 or i.document_id for i in usable})
            return FOUND, f'{count} Beleg' + ('e' if count != 1 else '') + ' des Monats'
        if any(i.conflict for i in p.candidates):
            return REVIEW, 'Beleg ist als widersprüchliche Version gespeichert'
        if p.candidates:
            return REVIEW, 'Beleg ist bereits einer Zahlung der anderen Karte zugeordnet'
        if any(i.vendor_id == p.vendor_id and (allowed is None or allowed(i.owners, p.card)) for i in unclear):
            return REVIEW, 'Beleg mit unklarem Monat'
        if collection_complete is True or (isinstance(collection_complete, set) and p.vendor_id in collection_complete):
            return MISSING, 'Kein Beleg im vollständig abgerufenen Monat'
        return OPEN, 'Belegsuche für den Monat nicht vollständig'

    service_level = []
    for p in payments:
        if p.kind != PAYMENT:
            continue
        if p.key in manual:
            record = manual[p.key]
            ref = record if isinstance(record, str) else record.get('document_id')
            invoice = resolved[p.key]
            if not ref:  # the exact assignment was removed: the service-level status stays
                if p.vendor_id:
                    service_level.append(p)
                else:
                    p.status, p.reason = UNASSIGNED, 'Zuordnung manuell entfernt'
            elif invoice is None:
                p.status, p.reason = REVIEW, 'Manuell zugeordnete Rechnung fehlt oder wurde verändert'
            elif invoice.conflict or invoice.document_type not in ('invoice', 'receipt'):
                p.status, p.reason = REVIEW, 'Rechnung ist als widersprüchliche Version gespeichert'
            elif len(manual_claims[invoice.document_id]) > 1:
                p.status, p.reason = REVIEW, 'Widersprüchliche manuelle Zuordnungen'
            elif not invoice.months:
                # Kept, but a receipt of another month is no evidence for this month.
                p.invoice = invoice
                if p.vendor_id:
                    service_level.append(p)
                else:
                    p.status, p.reason = UNASSIGNED, 'Manuell zugeordneter Beleg gehört zu einem anderen Monat'
            else:
                p.status, p.invoice, p.reason = FOUND, invoice, 'Manuell bestätigt'
        elif not p.vendor_id:
            p.status = REVIEW if p.reason == 'Mehrere Anbieter möglich' else UNASSIGNED
        else:
            service_level.append(p)
            exact = matches[p.key]  # optional detail: the one receipt with this exact total
            if len(exact) == 1 and len(claims[exact[0].document_id]) == 1 and not manual_claims.get(exact[0].document_id):
                p.invoice = exact[0]
        if p.invoice:
            p.invoice.assigned_to.append(p.key)
    for p in service_level:
        p.status, p.reason = available(p)
        if p.invoice is not None and not p.invoice.months:
            p.reason += ' · manuell zugeordneter Beleg gehört zu einem anderen Monat'
        elif p.invoice is not None:
            p.reason += ' · Betrag passt zu ' + p.invoice.filename
