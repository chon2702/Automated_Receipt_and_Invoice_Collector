"""Find vendor invoice PDFs in Gmail by product names and search aliases.

Gmail search only preselects messages. Every hit is checked again locally, PDF by
PDF: a vendor name and an invoice feature are both required before a document is
stored automatically. Anything ambiguous goes to the existing review flow.

Invoice mails without a PDF attachment are found by a second query family (names
plus invoice words). Their document links are chosen by visible link text only;
no vendor domain or URL layout is assumed.
"""

from dataclasses import dataclass
from pathlib import Path
import re

from goco.models import DocumentCandidate, InvoiceMetadata, MAX_BYTES
from goco.models import SourceRef
from .filename_patterns import FILENAME_SHAPES, match_filename, query_names
from .links import link_id, redact_url
from .mime import attachment_content, attachment_source

# Lowercase stems; they may be followed by more letters (invoices, Rechnungsnummer).
DOCUMENT_FEATURES = {
    'invoice': ('invoice', 'rechnung'),
    'receipt': ('receipt', 'zahlungsbeleg', 'zahlungsbestÃ¤tigung', 'zahlungsbestaetigung', 'quittung'),
    'credit_note': ('credit note', 'credit memo', 'gutschrift'),
}
MAX_QUERY_TERMS_LENGTH = 1000
_WORD = r'[^\W_]+'
_SEPARATOR = r'[\W_]+'
_START = r'(?<![^\W_])'
_END = r'(?![^\W_])'


def _phrase(text, whole_word=True):
    words = re.findall(_WORD, text.casefold())
    return re.compile(_START + _SEPARATOR.join(map(re.escape, words)) + (_END if whole_word else ''))


_FEATURES = {kind: tuple(_phrase(stem, whole_word=False) for stem in stems)
             for kind, stems in DOCUMENT_FEATURES.items()}


def search_names(account):
    """Product name first, then the optional aliases."""
    return (account['product'], *account.get('search_aliases', ()))


def document_types(text):
    """Document types whose feature words appear in the text."""
    folded = text.casefold()
    return {kind for kind, patterns in _FEATURES.items() if any(p.search(folded) for p in patterns)}


def search_queries(start_epoch, end_epoch, names, limit=MAX_QUERY_TERMS_LENGTH):
    """Bundle vendor names into as few Gmail queries as fit the length limit."""
    base = f'after:{start_epoch - 1} before:{end_epoch} has:attachment filename:pdf'
    return _bundle(base, names, limit, filenames=True)


# Words for invoice mails that carry a link instead of a PDF; Gmail matches whole words.
LINK_QUERY_WORDS = tuple(sorted({stem for stems in DOCUMENT_FEATURES.values() for stem in stems}
                                | {'invoices', 'receipts', 'rechnungen'}))


def link_search_queries(start_epoch, end_epoch, names, limit=MAX_QUERY_TERMS_LENGTH):
    """Queries for invoice mails without PDF attachment: vendor name and an invoice word."""
    words = ' '.join(f'"{word}"' if ' ' in word else word for word in LINK_QUERY_WORDS)
    return _bundle(f'after:{start_epoch - 1} before:{end_epoch} {{{words}}}', names, limit, filenames=False)


def _bundle(base, names, limit, filenames):
    terms, seen = [], set()
    for name in sorted(names, key=str.casefold):
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        terms.append(f'"{name}"')
        if filenames and name.isascii() and re.fullmatch(_WORD, name):
            terms.append(f'filename:{name.casefold()}')
    queries, chunk = [], []
    for term in terms:
        if chunk and len(' '.join(chunk + [term])) > limit:
            queries.append(chunk)
            chunk = []
        chunk.append(term)
    if chunk:
        queries.append(chunk)
    return [f'{base} {{{" ".join(chunk)}}}' for chunk in queries]


def pattern_accounts(vendor_id, name, accounts):
    """Configured accounts a file name pattern can belong to.

    An account belongs to the pattern's vendor by its vendor_id, or when its product
    name or an alias names the vendor ("LinkedIn Premium" for LinkedIn). Several such
    accounts make a pattern match a review case instead of picking one of them.
    """
    vendor = _phrase(name)
    return {account['id'] for account in accounts
            if account.get('vendor_id') == vendor_id
            or any(vendor.search(search_name.casefold()) for search_name in search_names(account))}


def pattern_search_names(accounts):
    """Extra Gmail preselection names for the file name patterns of these accounts' vendors.

    A PDF such as "97300_PRM GmbH_ZUZPQVRC-0010.pdf" names its vendor differently from
    the configured product; without these names the query could exclude it.
    """
    return [name for shape in FILENAME_SHAPES if pattern_accounts(shape.vendor_id, shape.name, accounts)
            for name in query_names(shape)]


class VendorMatcher:
    def __init__(self, accounts):
        self.patterns = {account['id']: tuple(_phrase(name) for name in search_names(account))
                         for account in accounts if not account.get('company_only')}

        self.accounts = accounts
        self.fallbacks = [account for account in accounts if account.get('company_only')]

    def find(self, text):
        folded = text.casefold()
        matches = {account_id for account_id, patterns in self.patterns.items()
                   if any(pattern.search(folded) for pattern in patterns)}
        companies = {a['vendor_id'] for a in self.accounts if a['id'] in matches}
        for account in self.fallbacks:
            names = account.get('company_names', [account['vendor_id']])
            if account['vendor_id'] not in companies and any(_phrase(name).search(folded) for name in names):
                matches.add(account['id'])
        return matches


@dataclass(frozen=True)
class AttachmentDecision:
    part: dict
    account_ids: tuple[str, ...]
    document_type: str | None
    reason: str  # matched, ambiguous_vendor, document_type_unclear, no_invoice_feature
    pdf_validation: dict | None = None


def is_pdf(part):
    filename = part.get('filename')
    return (isinstance(filename, str) and Path(filename.replace('\\', '/')).suffix.casefold() == '.pdf'
            and not part.get('mimeType', '').startswith('image/'))


def decide_attachments(message, accounts):
    """Assign each PDF attachment to one vendor account and one document type, or say why not.

    A confirmed file name pattern (see ``filename_patterns``) decides vendor and type
    first; it only assigns accounts of the given mailbox. Otherwise the evidence order
    is: the attachment file name, then sender and subject, then the message text. A lower tier is used only when the higher tiers name no vendor at all, so a
    Stripe receipt names its vendor in the subject or file name even though Stripe sent it.
    """
    matcher = VendorMatcher(accounts)
    header_vendors = matcher.find(message.sender_header + '\n' + message.subject)
    body_vendors = None
    message_types = document_types(message.subject + '\n' + message.body_text)
    decisions = []
    for part in message.attachments:
        if not is_pdf(part):
            continue
        filename = Path(part['filename'].replace('\\', '/')).name
        file_vendors = matcher.find(filename)
        pattern = match_filename(filename)
        owners = pattern and pattern_accounts(pattern.vendor_id, pattern.name, accounts)
        if owners:
            # A confirmed file name shape names vendor and type. Another vendor in the
            # file name, several matching accounts or a credit-note mail go to review.
            vendors = owners | file_vendors
            if len(vendors) > 1:
                reason = 'ambiguous_vendor'
            elif 'credit_note' in message_types and pattern.document_type != 'credit_note':
                reason = 'document_type_unclear'
            else:
                reason = 'matched'
            kind = None if reason == 'document_type_unclear' else pattern.document_type
            decisions.append(AttachmentDecision(part, tuple(sorted(vendors)), kind, reason))
            continue
        if len(file_vendors) == 1:
            vendors = file_vendors
        else:
            vendors = file_vendors | header_vendors
        if not vendors:
            if body_vendors is None:
                body_vendors = matcher.find(message.body_text)
            vendors = body_vendors
        if not vendors:
            continue  # Gmail matched something else, for example text inside the PDF.
        types = document_types(filename)
        kind = next(iter(types)) if len(types) == 1 else None
        if len(vendors) > 1:
            reason = 'ambiguous_vendor'
        elif kind:
            reason = 'matched'
        elif types or message_types:
            reason = 'document_type_unclear'
        else:
            reason = 'no_invoice_feature'
        decisions.append(AttachmentDecision(part, tuple(sorted(vendors)), kind, reason))
    return decisions


def build_candidate(message, decision, account, mailbox_id, fetch_attachment, maximum=MAX_BYTES):
    """Download one matched PDF through the existing Gmail attachment path."""
    content, _ = attachment_content(message, decision.part, fetch_attachment, maximum)
    return DocumentCandidate(
        account['id'], account['vendor_id'], decision.document_type, decision.part['filename'], content,
        attachment_source(mailbox_id, message, decision.part),
        InvoiceMetadata(provenance='gmail_search'), owner_id=account['owner_id'],
        service_unassigned=account.get('company_only', False),
    )


# Document links in mails without PDF attachment.

# Link texts that name a document download. Account or billing settings never do.
DOCUMENT_LINK_CUES = tuple(_phrase(cue) for cue in (
    'receipt here', 'invoice here', 'download invoice', 'download receipt', 'download your invoice',
    'download your receipt', 'view invoice', 'view receipt', 'view your invoice', 'view your receipt',
    'rechnung herunterladen', 'beleg herunterladen', 'quittung herunterladen', 'rechnung ansehen',
    'rechnung anzeigen', 'beleg anzeigen', 'download pdf', 'pdf herunterladen',
))
_ACTION_WORDS = tuple(_phrase(word) for word in
                      ('download', 'herunterladen', 'here', 'hier', 'view', 'ansehen', 'anzeigen', 'open', 'Ã¶ffnen', 'pdf'))
_SETTINGS = tuple(_phrase(stem, whole_word=False) for stem in (
    'setting', 'einstellung', 'account', 'konto', 'manage', 'verwalt', 'preference', 'prÃ¤ferenz',
    'unsubscribe', 'abbestell', 'abmelden', 'hilfe', 'support', 'privacy', 'datenschutz',
    'contact', 'kontakt', 'payment method', 'zahlungsmethode', 'upgrade',
)) + tuple(_phrase(word) for word in ('help', 'terms', 'agb', 'plan', 'plans'))
_GENERIC_LINK_TEXT = 3  # words; "here", "click here", "download" need the words in front


@dataclass(frozen=True)
class LinkDecision:
    links: tuple  # the document link to fetch, or every competing link when ambiguous
    account_ids: tuple[str, ...]
    document_type: str | None
    reason: str  # matched, ambiguous_vendor, ambiguous_document_link, no_document_link


def _describes_document(text):
    types = document_types(text)
    folded = text.casefold()
    named = (any(cue.search(folded) for cue in DOCUMENT_LINK_CUES)
             or (types and any(action.search(folded) for action in _ACTION_WORDS)))
    return named, (next(iter(types)) if len(types) == 1 else None)


def document_link(link):
    """(is a document link, document type named by the link text)."""
    if any(pattern.search(link.text.casefold()) for pattern in _SETTINGS):
        return False, None  # account and billing settings are never document links
    named, kind = _describes_document(link.text)
    if not named and link.context and len(link.text.split()) <= _GENERIC_LINK_TEXT:
        named, kind = _describes_document(link.context + ' ' + link.text)
    path = link.url.split('?', 1)[0].split('#', 1)[0].casefold()
    return (named or path.endswith('.pdf')), kind


def decide_links(message, accounts):
    """Assign the document link of a mail without PDF to one vendor account, or say why not.

    Vendor evidence: sender and subject first, the message text only when they name no
    vendor. One message yields at most one link per document type; several links that
    could be the same document make the whole message a review case.
    """
    matcher = VendorMatcher(accounts)
    vendors = matcher.find(message.sender_header + '\n' + message.subject) or matcher.find(message.body_text)
    if not vendors:
        return []
    best = {}  # one entry per URL; the HTML and plain-text alternatives may describe it differently
    for link in message.links:
        is_document, kind = document_link(link)
        if is_document and (link.url not in best or (kind and not best[link.url][1])):
            best[link.url] = (link, kind)
    candidates = list(best.values())
    message_types = document_types(message.subject + '\n' + message.body_text)
    if not candidates:
        return [LinkDecision((), tuple(sorted(vendors)), None, 'no_document_link')] if message_types else []
    if not message_types and not any(kind for _, kind in candidates):
        return []  # a PDF link without any invoice feature, for example a whitepaper
    account_ids = tuple(sorted(vendors))
    if len(vendors) > 1:
        return [LinkDecision(tuple(link for link, _ in candidates), account_ids, None, 'ambiguous_vendor')]
    typed = {}
    for link, kind in candidates:
        typed.setdefault(kind, []).append(link)
    if (None in typed and len(typed) > 1) or any(len(links) > 1 for links in typed.values()):
        return [LinkDecision(tuple(link for link, _ in candidates), account_ids, None, 'ambiguous_document_link')]
    fallback = next(iter(message_types)) if len(message_types) == 1 else None
    return [LinkDecision((links[0],), account_ids, kind or fallback, 'matched') for kind, links in typed.items()]


def link_source(mailbox_id, message, link):
    """Provenance of a linked document: Gmail message plus a redacted link and its hash."""
    ident = link_id(link.url)
    return SourceRef('gmail_link', f'{mailbox_id}:{message.message_id}:link-{ident}',
                     mailbox_id=mailbox_id, message_id=message.message_id, link_id=ident, link=redact_url(link.url))


def build_link_candidate(decision, account, fetched, source):
    """A downloaded link PDF as a document candidate; an unclear type is stored as unknown for review."""
    kind = decision.document_type
    if kind is None and fetched.filename:
        types = document_types(fetched.filename)
        kind = next(iter(types)) if len(types) == 1 else None
    filename = fetched.filename or f'{kind or "document"}-{source.link_id[:8]}.pdf'
    return DocumentCandidate(
        account['id'], account['vendor_id'], kind or 'unknown', filename, fetched.content, source,
        InvoiceMetadata(provenance='gmail_link'), owner_id=account['owner_id'],
        service_unassigned=account.get('company_only', False),
    )
