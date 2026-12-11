"""Resolve company and service from an invoice PDF, retaining uncertain services."""
from dataclasses import replace
import re

from goco.models.documents.pdf_text import extract_pdf_text
from .mime import attachment_content
from .search import AttachmentDecision, _phrase, document_types, is_pdf, search_names

COMPANY_NAMES = {
    'google': ('Google',),
    'microsoft': ('Microsoft',),
    'anthropic': ('Anthropic',),
    'aws': ('Amazon Web Services', 'AWS'),
    'linkedin': ('LinkedIn',),
    'prm': ('PRM GmbH', 'ParkRaum-Management'),
}

def company_names(account):
    return tuple(account.get('company_names') or COMPANY_NAMES.get(account['vendor_id'])
                 or (account['vendor_id'],))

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

def resolve_pdf(message, part, accounts, previous, content):
    text = extract_pdf_text(content)
    if not text:
        return previous
    kinds = document_types(text)
    # References to a payment receipt do not override an explicit invoice heading.
    heading_types = document_types('\n'.join(text.splitlines()[:6]))
    kind = next(iter(heading_types)) if len(heading_types) == 1 else (
        next(iter(kinds)) if len(kinds) == 1 else None)
    if not kinds:
        return previous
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
        return previous
    company = next(iter(companies))
    family = [a for a in accounts if a['vendor_id'] == company]
    aliases = {name.casefold() for a in family for name in company_names(a)}
    # Product names must add information beyond the company itself.
    services = [a for a in family if not a.get('company_only')
                and _matches([name for name in search_names(a) if name.casefold() not in aliases], text)]
    if not services and previous and previous.reason == 'matched':
        existing = [a for a in family if a['id'] in previous.account_ids and not a.get('company_only')]
        if len(existing) == 1:
            names = [name for name in search_names(existing[0]) if name.casefold() not in aliases]
            specific_evidence = part['filename'] + ' ' + message.subject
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

def pdf_decisions(message, accounts, decisions, fetch_attachment, maximum, selected_ids):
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
            continue
        if previous and not set(previous.account_ids).intersection(selected_ids):
            result.append(previous)
            continue
        try:
            content, _ = attachment_content(message, part, cached_fetch, maximum)
        except ValueError:
            if previous:
                result.append(AttachmentDecision(part, previous.account_ids, None, 'invalid_message_or_attachment'))
            continue
        decision = resolve_pdf(message, part, accounts, previous, content)
        if decision:
            result.append(decision)
    return result, cached_fetch

def classify_candidate(candidate, message, accounts):
    """Apply the same classifier to linked documents after downloading."""
    part = {'filename': candidate.original_filename}
    previous = AttachmentDecision(part, (candidate.account_id,), candidate.document_type, 'matched')
    decision = resolve_pdf(message, part, accounts, previous, candidate.content)
    if decision.reason != 'matched' or len(decision.account_ids) != 1:
        return candidate, decision
    account = next(a for a in accounts if a['id'] == decision.account_ids[0])
    return replace(candidate, account_id=account['id'], vendor_id=account['vendor_id'],
                   owner_id=account['owner_id'], document_type=decision.document_type,
                   service_unassigned=account.get('company_only', False)), decision
