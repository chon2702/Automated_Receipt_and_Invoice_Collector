"""Declarative attachment file name patterns: vendor and document type from a stable name shape.

Some vendors' PDFs carry neither an invoice word nor a reliable sender, for example
``97300_Anthropic_9BF0758D-7309299.pdf``. A pattern names the vendor and the
document type for such names. Invoice numbers and other identifiers are matched by
their shape only, never by fixed values, and the whole file name must match: a PDF
that merely contains a vendor name (``Anthropic usage report.pdf``) is not an
invoice through these patterns.

Patterns only add evidence. Accounts are still the configured ones of the mailbox
(see ``search.decide_attachments``); the manager configuration names no file patterns.
"""

from dataclasses import dataclass
import re
from goco.models.vendors.catalog import FILENAME_SHAPES as CATALOG_SHAPES

# Optional accounting prefix in front of the vendor part.
OPTIONAL_PREFIX = r'(?:97300_)?'
# Confirmed rule: this suffix marks the payment receipt of the same document.
RECEIPT_SUFFIX = r'_zahlungsbeleg'


@dataclass(frozen=True)
class FilenameShape:
    """One confirmed file name shape of a vendor's invoices."""
    vendor_id: str     # matches the configured account's vendor_id
    name: str          # vendor name; also finds accounts whose product or aliases name it
    shape: str         # regular expression for the name without prefix, suffix and extension
    query_names: tuple[str, ...] = ()  # extra Gmail preselection names; default: name


# Confirmed from original e-mail attachments. Add a vendor only when its document
# type is certain.
FILENAME_SHAPES = tuple(
    FilenameShape(vendor_id, item['name'], item['shape'], tuple(item.get('query_names', ())))
    for vendor_id, item in CATALOG_SHAPES.items()
)


@dataclass(frozen=True)
class FilenamePattern:
    vendor_id: str
    name: str
    document_type: str
    regex: re.Pattern


def _compile(shapes):
    # The specific receipt patterns come before every general invoice pattern.
    patterns = []
    for document_type, suffix in (('receipt', RECEIPT_SUFFIX), ('invoice', '')):
        for item in shapes:
            regex = re.compile(OPTIONAL_PREFIX + '(?:' + item.shape + ')' + suffix + r'\.pdf', re.IGNORECASE)
            patterns.append(FilenamePattern(item.vendor_id, item.name, document_type, regex))
    return tuple(patterns)


FILENAME_PATTERNS = _compile(FILENAME_SHAPES)


def match_filename(filename, patterns=FILENAME_PATTERNS):
    """The first pattern that matches the whole file name, or None."""
    for pattern in patterns:
        if pattern.regex.fullmatch(filename):
            return pattern
    return None


def query_names(shape):
    return shape.query_names or (shape.name,)
