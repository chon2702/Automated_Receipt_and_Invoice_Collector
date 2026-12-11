"""Shared downloader for direct PDF links (for example document links in invoice mails).

Safety rules, all enforced here so every caller gets them:

* HTTPS only, default port, no user name or password in the URL.
* Redirects are followed manually and at most ``MAX_REDIRECTS`` times; every target
  is checked again.
* The host of every hop is resolved first, and the request is refused when any
  address is loopback, private, link-local, shared, reserved or multicast. The
  connection itself checks the peer address again, so a DNS answer that changes
  between the check and the connect cannot reach a local network.
* Connect/read timeouts, an overall deadline and a size limit.
* No cookies or credentials from the environment; no proxy settings are read.
* The received bytes must pass the existing PDF document check.

Errors carry only a short reason code. URLs, which may contain private access
tokens, never appear in exception messages.
"""

from dataclasses import dataclass
import ipaddress
import re
import socket
import time
from pathlib import PurePosixPath
from urllib.parse import unquote, urljoin, urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool

from goco.models.documents.types import MAX_BYTES
from goco.models.documents.validation import validate_content

MAX_REDIRECTS = 5
TIMEOUT = (10, 30)  # connect, read (seconds per network operation)
DEADLINE = 120  # seconds for one link including redirects
SNIFF_BYTES = 64 * 1024
USER_AGENT = 'goco-invoice-collector'

_LOGIN = re.compile(r'<input[^>]+type\s*=\s*["\']?password|\b(sign[ -]?in|log[ -]?in|anmelden|einloggen|anmeldung)\b',
                    re.IGNORECASE)
_EXPIRED = re.compile(r'\b(expired|abgelaufen|no longer (valid|available)|nicht mehr (gültig|verfügbar))\b',
                      re.IGNORECASE)


class LinkFetchError(Exception):
    """A link did not yield a PDF. ``reason`` is a stable code for review records and views."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class BlockedAddress(Exception):
    """Raised inside the connection when the peer address is not public."""


@dataclass(frozen=True)
class FetchedDocument:
    content: bytes
    filename: str | None  # sanitized *.pdf name from the server, if any
    redirects: int


def public_address(address):
    """True only for globally routable unicast addresses."""
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return (address.is_global and not address.is_multicast and not address.is_reserved
            and not address.is_loopback and not address.is_link_local and not address.is_private
            and not address.is_unspecified)


def resolve_host(host):
    """All addresses a host name resolves to (port 443, TCP)."""
    infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return {ipaddress.ip_address(info[4][0].split('%', 1)[0]) for info in infos}


def checked_url(url, ports=(None, 443)):
    """Return the URL without fragment when it may be requested, else None."""
    if not isinstance(url, str) or not url or not url.isascii() or not url.isprintable():
        return None
    if any(char.isspace() or char == '\\' for char in url):
        return None
    try:
        parts = urlsplit(url)
        if (parts.scheme != 'https' or not parts.hostname or parts.username is not None
                or parts.password is not None or parts.port not in ports):
            return None
    except ValueError:
        return None
    return parts._replace(fragment='').geturl()


def checked_session(address_allowed=public_address, verify=True):
    """A requests session whose HTTPS connections refuse non-public peer addresses."""

    class Connection(HTTPSConnection):
        def _new_conn(self):
            sock = super()._new_conn()
            try:
                peer = ipaddress.ip_address(sock.getpeername()[0].split('%', 1)[0])
                allowed = address_allowed(peer)
            except (OSError, ValueError):
                allowed = False
            if not allowed:
                sock.close()
                raise BlockedAddress()
            return sock

    class Pool(HTTPSConnectionPool):
        ConnectionCls = Connection

    class Adapter(HTTPAdapter):
        def init_poolmanager(self, *args, **kwargs):
            super().init_poolmanager(*args, **kwargs)
            self.poolmanager.pool_classes_by_scheme = {'http': HTTPConnectionPool, 'https': Pool}

    session = requests.Session()
    session.trust_env = False  # no proxy variables, no .netrc credentials
    session.verify = verify
    session.mount('https://', Adapter(max_retries=0))
    session.mount('http://', HTTPAdapter(max_retries=0))  # never used: plain HTTP is rejected earlier
    return session


def _filename(response, url):
    header = response.headers.get('Content-Disposition', '')
    match = (re.search(r"filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)", header)
             or re.search(r'filename\s*=\s*"([^"]+)"', header)
             or re.search(r'filename\s*=\s*([^;\s]+)', header))
    candidates = [unquote(match.group(1)) if match else '', unquote(urlsplit(url).path)]
    for candidate in candidates:
        name = PurePosixPath(candidate.replace('\\', '/')).name
        if (name.casefold().endswith('.pdf') and 4 < len(name) <= 120 and name.isprintable()
                and not name.startswith('.')):
            return name
    return None


def _classify_page(head):
    text = head.decode('utf-8', errors='replace')
    if _EXPIRED.search(text):
        return 'link_expired'
    if _LOGIN.search(text):
        return 'link_login_required'
    if re.search(r'(?i)<(!doctype html|html|head|body)\b', text):
        return 'link_html_page'
    return 'link_not_pdf'


class LinkFetcher:
    """Download one PDF behind a link, or raise LinkFetchError with a reason code."""

    def __init__(self, session=None, resolver=resolve_host, address_allowed=public_address,
                 max_redirects=MAX_REDIRECTS, timeout=TIMEOUT, deadline=DEADLINE, clock=time.monotonic,
                 ports=(None, 443)):
        self.session = session if session is not None else checked_session(address_allowed)
        self.resolver = resolver
        self.address_allowed = address_allowed
        self.max_redirects = max_redirects
        self.timeout = timeout
        self.deadline = deadline
        self.clock = clock
        self.ports = ports  # only the HTTPS default port; tests add a local port

    def _check_host(self, url):
        host = urlsplit(url).hostname
        try:
            addresses = self.resolver(host)
        except (OSError, UnicodeError, ValueError):
            raise LinkFetchError('link_unreachable') from None
        if not addresses or not all(self.address_allowed(address) for address in addresses):
            raise LinkFetchError('link_blocked_address')

    def fetch(self, url, maximum=MAX_BYTES):
        try:
            return self._fetch(url, maximum)
        except LinkFetchError:
            raise
        except BlockedAddress:
            raise LinkFetchError('link_blocked_address') from None
        except requests.Timeout:
            raise LinkFetchError('link_timeout') from None
        except Exception:  # noqa: BLE001 - library messages can contain the URL; keep only a code
            raise LinkFetchError('link_download_failed') from None

    def _fetch(self, url, maximum):
        started = self.clock()
        current = checked_url(url, self.ports)
        if current is None:
            raise LinkFetchError('link_url_rejected')
        self.session.cookies.clear()  # cookies live for one link only
        for redirects in range(self.max_redirects + 1):
            if self.clock() - started > self.deadline:
                raise LinkFetchError('link_timeout')
            self._check_host(current)
            with self.session.get(current, stream=True, timeout=self.timeout, allow_redirects=False,
                                  headers={'Accept': 'application/pdf, */*;q=0.1', 'User-Agent': USER_AGENT}) as response:
                status = response.status_code
                if status in (301, 302, 303, 307, 308):
                    location = response.headers.get('Location')
                    target = checked_url(urljoin(current, location), self.ports) if location else None
                    if target is None:
                        raise LinkFetchError('link_redirect_rejected')
                    current = target
                    continue
                if status in (401, 403):
                    raise LinkFetchError('link_login_required')
                if status in (404, 410):
                    raise LinkFetchError('link_expired')
                if status == 429 or status >= 500:
                    raise LinkFetchError('link_unavailable')
                if status != 200:
                    raise LinkFetchError('link_download_failed')
                declared = response.headers.get('Content-Length')
                if declared and declared.isdigit() and int(declared) > maximum:
                    raise LinkFetchError('link_too_large')
                content = bytearray()
                for chunk in response.iter_content(64 * 1024):
                    content.extend(chunk)
                    if len(content) > maximum:
                        raise LinkFetchError('link_too_large')
                    if self.clock() - started > self.deadline:
                        raise LinkFetchError('link_timeout')
                    if not content.startswith(b'%PDF-'[:len(content)]) and len(content) >= SNIFF_BYTES:
                        break  # clearly not a PDF; enough to classify the page
                content = bytes(content)
                if not content.startswith(b'%PDF-'):
                    raise LinkFetchError(_classify_page(content[:SNIFF_BYTES]))
                try:
                    validate_content(content, '.pdf', 'unknown', maximum)
                except ValueError:
                    raise LinkFetchError('link_not_pdf') from None
                return FetchedDocument(content, _filename(response, current), redirects)
        raise LinkFetchError('link_too_many_redirects')
