"""Resolve company and service from an invoice PDF, retaining uncertain services."""
from dataclasses import replace
import re

from goco.models.documents.pdf_text import PdfTextError, extract_pdf_text, safe_details
from .mime import attachment_content
from .search import AttachmentDecision, _phrase, document_types, is_pdf, search_names, VendorMatcher, decide_attachments

from goco.models.vendors.catalog import COMPANY_NAMES


def company_names(account):
    return tuple(account.get('company_names') or COMPANY_NAMES.get(account['vendor_id'])
                 or (account['vendor_id'], *search_names(account)))

def company_search_names(accounts):
    return sorted({name for account in accounts for name in company_names(account)})

def _matches(names, text):
    return any(_phrase(name).search(text.casefold()) for name in names)

def _issuer_area(text):
    # Customer names and product line items cannot establish the issuer.
    area = []
    for line in text.splitlines()[:16]:
        if re.search(r'(?i)\b(bill(?:ed)? to|sold to|customer|kunde|rechnungsempfänger|ship to)\b', line):
            break
        area.append(line)
    return '\n'.join(area)

# Bump when recognition changes, so cached non-receipt results are checked again.
CLASSIFIER_VERSION = 2
# An address such as rechnung@customer.example names a mailbox, not a document type.
_EMAIL = re.compile(r'[^\s@]+@[^\s@]+')

# Receipt evidence for PDFs without a configured issuer: a document-type heading
# or a total/VAT line near the top, not a feature word inside running prose
# (terms, exam plans, boarding passes). No amount is parsed.
_TOTAL_LINE = re.compile(r'(?i)(total|gesamt|summe|gesamtbetrag|amount paid|mwst|ust|vat)\b')
RECEIPT_HEAD_LINES = 40

def receipt_evidence(text, filename):
    if document_types(filename):
        return True
    for line in text.splitlines()[:RECEIPT_HEAD_LINES]:
        line = line.strip()
        words = [w for w in re.findall(r'[^\W_]+', line) if not any(c.isdigit() for c in w)]
        if 1 <= len(words) <= 3 and (document_types(line) or _TOTAL_LINE.match(line)):
            return True
    return False

def resolve_pdf(message, part, accounts, previous, content, inspect=None, context_allowed=False):
    try:
        if inspect is None:
            text = extract_pdf_text(content)
        else:
            if not content.startswith(b'%PDF-'):
                return previous or AttachmentDecision(part,(),None,'invalid_message_or_attachment')
            assessment=inspect(content)
            if assessment['structure'] not in ('accessible','accessible_with_warnings'):
                targets=previous.account_ids if previous else ()
                return AttachmentDecision(part,tuple(targets),None,assessment['reason'],safe_details(assessment))
            text=assessment['text']
    except PdfTextError as error:
        targets = previous.account_ids if previous else tuple(sorted(
            VendorMatcher(accounts).find(part['filename'] + ' ' + message.sender_header + ' ' +
                                         message.subject + ' ' + message.body_text)))
        return AttachmentDecision(part, tuple(targets), None, str(error))
    # Filename-only evidence may survive absent text; sender/email context is
    # discovery evidence and cannot establish the owner of arbitrary PDF bytes.
    contextual_previous=previous
    if not context_allowed:
        filename_message=replace(message,sender_header='',subject='',body_text='')
        filename_decisions=decide_attachments(filename_message,accounts)
        previous=next((d for d in filename_decisions if d.part is part),None)
    if not text:
        if previous:return previous
        if document_types(part['filename']):
            return AttachmentDecision(part,(),None,'service_unrecognized')
        if contextual_previous and contextual_previous.reason=='no_invoice_feature':
            return contextual_previous  # listed as skipped with its email context
        # No readable text and no evidence either way: never dropped silently.
        return AttachmentDecision(part,(),None,'pdf_text_unavailable')
    type_text = _EMAIL.sub(' ', text)
    kinds = document_types(type_text)
    # References to a payment receipt do not override an explicit invoice heading.
    heading_types = document_types('\n'.join(type_text.splitlines()[:6]))
    kind = next(iter(heading_types)) if len(heading_types) == 1 else (
        next(iter(kinds)) if len(kinds) == 1 else None)
    if kind is None and kinds:
        filename_types=document_types(part['filename'])
        if len(filename_types)==1:kind=next(iter(filename_types))
    if not kinds:
        return previous or (AttachmentDecision(part,contextual_previous.account_ids,None,'no_invoice_feature') if contextual_previous else None)
    issuer = _issuer_area(text)
    issuer_names = {}
    for account in accounts:
        matches = {name for name in company_names(account) if _matches([name], issuer)}
        if matches:
            issuer_names.setdefault(account['vendor_id'], set()).update(matches)
    companies = set(issuer_names)
    # A specific company phrase such as Amazon Web Services outranks Amazon.
    # Unrelated names such as Google and Microsoft remain ambiguous.
    for vendor, names in issuer_names.items():
        other_names = {name for other, values in issuer_names.items() if other != vendor for name in values}
        if all(any(name.casefold() != other.casefold() and _matches([name], other)
                   for other in other_names) for name in names):
            companies.discard(vendor)
    if len(companies) != 1:
        if len(companies) > 1:
            targets = tuple(a['id'] for a in accounts if a['vendor_id'] in companies)
            return AttachmentDecision(part, targets, None, 'ambiguous_vendor')
        if previous:
            return previous
        if not receipt_evidence(type_text, part['filename']):
            return AttachmentDecision(part,(),None,'unrelated_pdf')
        return AttachmentDecision(part,(),kind,'service_unrecognized')
    company = next(iter(companies))
    family = [a for a in accounts if a['vendor_id'] == company]
    aliases = {name.casefold() for a in family for name in company_names(a)}
    # Product names must add information beyond the company itself.
    services = [a for a in family if not a.get('company_only')
                and _matches([name for name in search_names(a) if name.casefold() not in aliases], text)]
    # A recognized issuer with exactly one configured service has no competing
    # service identity. Its product name can legitimately be the company name.
    if not services and len(family) == 1 and not family[0].get('company_only'):
        services = family
    if not services and previous and previous.reason == 'matched':
        existing = [a for a in family if a['id'] in previous.account_ids and not a.get('company_only')]
        if len(existing) == 1:
            names = [name for name in search_names(existing[0]) if name.casefold() not in aliases]
            specific_evidence = part['filename'] + (' ' + message.subject if context_allowed else '')
            if _matches(names, specific_evidence) or not any(a.get('company_only') for a in family):
                services = existing
    if len(services) == 1:
        chosen = services[0]
    else:
        fallback = [a for a in family if a.get('company_only')]
        if len(fallback) != 1:
            targets = tuple(a['id'] for a in (services or family))
            return AttachmentDecision(part, targets, None, 'ambiguous_vendor')
        chosen = fallback[0]
    if previous and previous.reason == 'matched':
        old_companies = {a['vendor_id'] for a in accounts if a['id'] in previous.account_ids}
        if old_companies and company not in old_companies:
            return AttachmentDecision(part, tuple(sorted(set(previous.account_ids) | {chosen['id']})),
                                      None, 'ambiguous_vendor')
        if previous.document_type and kind and previous.document_type != kind:
            return AttachmentDecision(part, (chosen['id'],), None, 'document_type_unclear')
    if kind is None and previous and previous.reason == 'matched':
        kind = previous.document_type
    return AttachmentDecision(part, (chosen['id'],), kind or 'unknown', 'matched')

def pdf_decisions(message, accounts, decisions, fetch_attachment, maximum, selected_ids, inspect=None):
    """Fetch once per PDF, refine decisions, and return a reusable attachment fetcher."""
    by_part = {id(item.part): item for item in decisions}
    fetched = {}
    def cached_fetch(message_id, attachment_id):
        key = (message_id, attachment_id)
        if key not in fetched:
            fetched[key] = fetch_attachment(message_id, attachment_id)
        return fetched[key]
    result = []
    for part in message.attachments:
        if not is_pdf(part):
            continue
        previous = by_part.get(id(part))
        if re.search(r'(?i)kreditkartenabrechnung|bank[_ -]statement', part['filename']):
            # Checked and not a receipt: listed like any other non-receipt PDF.
            result.append(AttachmentDecision(part, (), None, 'no_invoice_feature'))
            continue
        try:
            content, _ = attachment_content(message, part, cached_fetch, maximum)
        except ValueError:
            result.append(AttachmentDecision(part, previous.account_ids if previous else (), None, 'invalid_message_or_attachment'))
            continue
        decision = resolve_pdf(message, part, accounts, previous, content, inspect)
        # A readable PDF without any invoice wording is a checked non-receipt, not a silent drop.
        result.append(decision or AttachmentDecision(part, (), None, 'no_invoice_feature'))
    return result, cached_fetch

def classify_candidate(candidate, message, accounts, inspect=None):
    """Apply the same classifier to linked documents after downloading."""
    part = {'filename': candidate.original_filename}
    previous = AttachmentDecision(part, (candidate.account_id,), candidate.document_type, 'matched')
    decision = resolve_pdf(message, part, accounts, previous, candidate.content, inspect, context_allowed=True)
    if decision.reason != 'matched' or len(decision.account_ids) != 1:
        return candidate, decision
    account = next(a for a in accounts if a['id'] == decision.account_ids[0])
    return replace(candidate, account_id=account['id'], vendor_id=account['vendor_id'],
                   owner_id=account['owner_id'], document_type=decision.document_type,
                   service_unassigned=account.get('company_only', False)), decision
