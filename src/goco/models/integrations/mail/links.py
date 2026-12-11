"""Collect links from mail bodies and describe them without exposing private tokens.

Extraction is deliberately vendor-neutral: no vendor domain or URL layout is assumed.
Which link counts as a document link is decided from the visible link text in
``search.decide_links``; this module only finds links and gives them stable,
redacted identities for provenance.
"""

from dataclasses import dataclass
from html.parser import HTMLParser
import hashlib
import re
from urllib.parse import urlsplit

MAX_LINKS = 200
MAX_URL_LENGTH = 2048
MAX_LINK_TEXT = 200
_TEXT_URL = re.compile(r'https?://[^\s<>"\'\]\)]+', re.IGNORECASE)
_PLAIN_SEGMENT = re.compile(r'[a-z][a-z_-]{0,23}')  # lowercase words only; anything else may be a token


@dataclass(frozen=True)
class MailLink:
    url: str
    text: str  # visible link text, or for plain text the words in front of the URL
    context: str = ''  # HTML only: the words in front of the anchor ("your receipt" + "here")


def _clean(text):
    return ' '.join(text.split())[:MAX_LINK_TEXT]


class _AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self._href, self._text, self._skip = [], None, [], 0
        self._tail, self._context = '', ''

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ('script', 'style'):
            self._skip += 1
        elif tag == 'a':
            self._close()
            href = attrs.get('href')
            self._href = href.strip() if isinstance(href, str) else None
            self._text = [attrs.get('aria-label') or '', attrs.get('title') or '']
            self._context = _clean(self._tail)[-80:]
        elif tag == 'img' and self._href is not None:
            self._text.append(attrs.get('alt') or '')

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self._skip = max(0, self._skip - 1)
        elif tag == 'a':
            self._close()

    def handle_data(self, data):
        if self._skip:
            return
        if self._href is not None:
            self._text.append(data)
        self._tail = (self._tail + ' ' + data)[-200:]

    def _close(self):
        if self._href:
            self.links.append(MailLink(self._href, _clean(' '.join(self._text)), self._context))
        self._href, self._text = None, []

    def close(self):
        super().close()
        self._close()


def _html_links(source):
    parser = _AnchorParser()
    try:
        parser.feed(source)
        parser.close()
    except (AssertionError, ValueError):  # malformed markup: keep what was parsed
        pass
    return parser.links


def _text_links(source):
    links = []
    previous = ''
    for line in source.splitlines():
        position = 0
        for match in _TEXT_URL.finditer(line):
            url = match.group(0).rstrip('.,;:!?')
            before = _clean(line[position:match.start()].strip(' \t:<(-'))
            links.append(MailLink(url, before or previous))
            position = match.end()
        stripped = _clean(_TEXT_URL.sub(' ', line).strip(' \t:<(-'))
        if stripped:
            previous = stripped
    return links


def extract_links(html_parts, text_parts):
    """Web links from HTML anchors and plain-text URLs.

    The same URL can appear once per alternative (HTML and plain text) with different
    texts; the caller decides per URL which description identifies the document.
    """
    found = {}
    for link in [link for part in html_parts for link in _html_links(part)] + \
                [link for part in text_parts for link in _text_links(part)]:
        url = link.url
        if len(url) > MAX_URL_LENGTH or not url.isprintable() or not re.match(r'(?i)https?://', url):
            continue
        found.setdefault(link, None)
        if len(found) >= MAX_LINKS:
            break
    return tuple(found)


def link_id(url):
    """Stable short identity of a full URL; the URL itself cannot be recovered from it."""
    return hashlib.sha256(url.encode('utf-8', errors='replace')).hexdigest()[:24]


def redact_url(url):
    """scheme://host/path with token-like path segments replaced and the query removed."""
    try:
        parts = urlsplit(url)
        host = parts.hostname or ''
        port = f':{parts.port}' if parts.port not in (None, 443, 80) else ''
    except ValueError:
        return 'invalid-url'
    segments = [segment if _PLAIN_SEGMENT.fullmatch(segment) else '*'
                for segment in parts.path.split('/') if segment]
    path = '/' + '/'.join(segments) if segments else '/'
    return f'{parts.scheme.casefold()}://{host}{port}{path}' + ('?*' if parts.query else '')
