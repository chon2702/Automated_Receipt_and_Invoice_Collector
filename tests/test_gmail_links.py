from pdf_fixtures import valid_pdf
"""Invoice mails without PDF attachment: link extraction, the shared PDF downloader and the run.

All network traffic is local: a fake transport for the downloader rules, and a local
HTTPS server with a throwaway certificate for real redirects, pages and limits.
No vendor domain or URL layout is assumed; every URL uses example.test hosts.
"""

import datetime
import ipaddress
import json
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import requests

from goco.models import CollectRequest
from goco.models.integrations.download import LinkFetchError, LinkFetcher, checked_session, public_address
from goco.models.integrations.mail.links import extract_links, redact_url
from goco.models.integrations.mail.mime import normalize_message
from goco.models.integrations.mail.search import decide_links, link_search_queries

from test_gmail_pdf_search import ANTHROPIC, FakeGmail, gmail_account, load, pdf_part, raw_message, write_config

TOKEN = 'tok3n-Secret-9f8e7d6c5b4a'
RECEIPT_URL = f'https://billing.example.test/r/9f8e7d6c/pdf?access={TOKEN}'
SETTINGS_URL = 'https://app.example.test/settings/billing'
PDF = valid_pdf(b'%PDF-1.7 synthetic linked receipt')
PUBLIC = ipaddress.ip_address('93.184.216.34')

ACCOUNTS = [gmail_account('figma', 'Figma'), gmail_account('voiceflow', 'Voiceflow'),
            gmail_account('webflow', 'Webflow')]


def mail(ident, html=None, text='', subject='Your Figma receipt', sender='Figma <billing@example.test>',
         attachments=()):
    raw = raw_message(ident, sender, subject, list(attachments), text=text)
    alternative = raw['payload']['parts'][0]['parts']
    if not text:
        alternative.clear()
    if html is not None:
        import base64
        alternative.append({'mimeType': 'text/html', 'partId': 'h',
                            'body': {'data': base64.urlsafe_b64encode(html.encode()).decode(), 'size': len(html)}})
    return raw


# Shape described for Figma: invoice ID, period, seats and total, a "receipt here"
# link and a separate link to billing settings. Real link texts are not confirmed yet.
FIGMA = mail('figma-oct', html=(
    '<p>Invoice ID: 0A1B2C</p><p>Period: Oct 1 – Oct 31, 2026</p><p>Seats: 3</p><p>Total: $45.00</p>'
    f'<p>You can find your receipt <a href="{RECEIPT_URL.replace("&", "&amp;")}">here</a>.</p>'
    f'<p><a href="{SETTINGS_URL}">Billing settings</a></p><style>.x{{}}</style>'),
    text=f'Invoice ID: 0A1B2C\nYou can find your receipt here: {RECEIPT_URL}\nBilling settings: {SETTINGS_URL}\n')


def decided(raw, accounts=ACCOUNTS):
    return [(d.reason, d.account_ids, d.document_type, [link.url for link in d.links])
            for d in decide_links(normalize_message(raw), accounts)]


# Link extraction and classification (model).

def test_links_come_from_html_anchors_and_plain_text():
    links = extract_links(
        ['<a href="https://a.example.test/1">Download invoice</a><script><a href="https://evil.example.test">x</a></script>'
         '<a href="mailto:x@example.test">mail</a><a href="https://a.example.test/2"><img alt="Rechnung herunterladen"></a>'],
        ['Download invoice: https://a.example.test/1.\nReceipt:\n<https://a.example.test/3>'])
    pairs = {(link.url, link.text) for link in links}
    assert {('https://a.example.test/1', 'Download invoice'), ('https://a.example.test/2', 'Rechnung herunterladen'),
            ('https://a.example.test/3', 'Receipt')} <= pairs
    assert not any('evil' in link.url or link.url.startswith('mailto') for link in links)


@pytest.mark.parametrize('text, expected', [
    ('receipt here', 'receipt'), ('Download invoice', 'invoice'), ('Rechnung herunterladen', 'invoice'),
    ('View receipt', 'receipt'), ('Download PDF', None),
])
def test_document_link_texts_are_recognized(text, expected):
    raw = mail('m', html=f'<a href="https://d.example.test/x">{text}</a>', subject='Figma: your invoice')
    reason, accounts, kind, urls = decided(raw)[0]
    assert (reason, accounts, urls) == ('matched', ('figma',), ['https://d.example.test/x'])
    assert kind == (expected or 'invoice')  # without a type in the link text the subject decides


def test_figma_shape_picks_the_receipt_link_and_ignores_billing_settings():
    assert decided(FIGMA) == [('matched', ('figma',), 'receipt', [RECEIPT_URL])]


@pytest.mark.parametrize('text', ['Billing settings', 'Abrechnungseinstellungen', 'Manage your account',
                                  'Konto verwalten', 'Invoice settings'])
def test_settings_links_are_never_document_links(text):
    raw = mail('s', html=f'<p>Your invoice is ready.</p><a href="https://app.example.test/x">{text}</a>')
    assert decided(raw) == [('no_document_link', ('figma',), None, [])]


def test_several_links_for_one_document_are_ambiguous_but_invoice_and_receipt_are_two():
    two = mail('two', html='<a href="https://d.example.test/1">Download invoice</a>'
                           '<a href="https://d.example.test/2">Download invoice</a>')
    assert decided(two)[0][0] == 'ambiguous_document_link'
    pair = mail('pair', html='<a href="https://d.example.test/1">Download invoice</a>'
                             '<a href="https://d.example.test/2">Download receipt</a>')
    assert sorted(d[2] for d in decided(pair)) == ['invoice', 'receipt']


def test_vendor_is_required_and_competing_vendors_are_reviewed():
    stranger = mail('x', html='<a href="https://d.example.test/1">Download invoice</a>', sender='a@b.example',
                    subject='Your invoice')
    assert decided(stranger) == []
    both = mail('y', html='<a href="https://d.example.test/1">Download invoice</a>', sender='a@b.example',
                subject='Invoices for Voiceflow and Webflow')
    assert decided(both)[0][:2] == ('ambiguous_vendor', ('voiceflow', 'webflow'))


def test_pdf_link_without_invoice_feature_is_ignored():
    raw = mail('w', html='<a href="https://d.example.test/whitepaper.pdf">Our whitepaper</a>',
               subject='Figma newsletter')
    assert decided(raw) == []


def test_link_query_uses_names_and_invoice_words_without_attachment_filter():
    query, = link_search_queries(100, 200, ['Figma', 'Make.com'])
    assert query.startswith('after:99 before:200 {') and 'has:attachment' not in query
    assert ' receipt ' in query and ' rechnung ' in query and '"Figma"' in query and 'filename:' not in query


def test_redacted_link_keeps_host_and_words_only():
    assert redact_url(RECEIPT_URL) == 'https://billing.example.test/r/*/pdf?*'
    assert TOKEN not in redact_url(RECEIPT_URL)


# Shared downloader with a fake transport.

class Response:
    def __init__(self, status=200, body=b'', headers=None):
        self.status_code, self.body, self.headers = status, body, headers or {}

    def iter_content(self, size):
        for start in range(0, len(self.body), 7):
            yield self.body[start:start + 7]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class Session:
    def __init__(self, routes):
        self.routes, self.calls = routes, []
        self.cookies = requests.cookies.RequestsCookieJar()

    def get(self, url, **options):
        assert options['allow_redirects'] is False and options['stream'] is True and options['timeout']
        self.calls.append(url)
        route = self.routes[url]
        if isinstance(route, Exception):
            raise route
        return route


def fetcher(routes, resolver=None, **options):
    session = Session(routes)
    hosts = {'10.example.test': '10.0.0.5', 'meta.example.test': '169.254.169.254', 'local.example.test': '::1',
             'mapped.example.test': '::ffff:127.0.0.1', 'localhost': '127.0.0.1'}

    def resolve(host):
        if host == 'missing.example.test':
            raise OSError('no such host')
        return {ipaddress.ip_address(hosts.get(host, str(PUBLIC)))}
    return LinkFetcher(session, resolver or resolve, **options), session


def reason(routes, url='https://d.example.test/a', **options):
    link_fetcher, session = fetcher(routes, **options)
    with pytest.raises(LinkFetchError) as error:
        link_fetcher.fetch(url, 1000)
    assert 'example.test' not in str(error.value) and TOKEN not in str(error.value)
    return error.value.reason, session.calls


def test_direct_pdf_and_relative_redirects():
    link_fetcher, session = fetcher({
        RECEIPT_URL: Response(302, headers={'Location': '/download?sig=1'}),
        'https://billing.example.test/download?sig=1': Response(303, headers={'Location': 'https://cdn.example.test/f.pdf'}),
        'https://cdn.example.test/f.pdf': Response(200, PDF, {'Content-Disposition': 'attachment; filename="Receipt-0A1B.pdf"'}),
    })
    session.cookies.set('stale', '1')
    fetched = link_fetcher.fetch(RECEIPT_URL + '#frag', 1000)
    assert (fetched.content, fetched.filename, fetched.redirects) == (PDF, 'Receipt-0A1B.pdf', 2)
    assert session.calls[0] == RECEIPT_URL and not session.cookies


@pytest.mark.parametrize('routes, expected', [
    ({'https://d.example.test/a': Response(401)}, 'link_login_required'),
    ({'https://d.example.test/a': Response(403)}, 'link_login_required'),
    ({'https://d.example.test/a': Response(200, b'<html><form><input type="password" name="p"></form></html>')},
     'link_login_required'),
    ({'https://d.example.test/a': Response(200, b'<!doctype html><title>Sign in</title>')}, 'link_login_required'),
    ({'https://d.example.test/a': Response(404)}, 'link_expired'),
    ({'https://d.example.test/a': Response(410)}, 'link_expired'),
    ({'https://d.example.test/a': Response(200, b'<html><p>This link has expired.</p></html>')}, 'link_expired'),
    ({'https://d.example.test/a': Response(200, b'<html><p>Your receipt</p></html>')}, 'link_html_page'),
    ({'https://d.example.test/a': Response(200, b'PK\x03\x04 zip archive')}, 'link_not_pdf'),
    ({'https://d.example.test/a': Response(503)}, 'link_unavailable'),
    ({'https://d.example.test/a': Response(200, PDF + b'x' * 2000)}, 'link_too_large'),
    ({'https://d.example.test/a': Response(200, PDF, {'Content-Length': '5000'})}, 'link_too_large'),
    ({'https://d.example.test/a': requests.Timeout(f'timeout for {RECEIPT_URL}')}, 'link_timeout'),
    ({'https://d.example.test/a': requests.ConnectionError(f'failed {RECEIPT_URL}')}, 'link_download_failed'),
])
def test_pages_errors_and_limits_become_reasons(routes, expected):
    assert reason(routes)[0] == expected


@pytest.mark.parametrize('url', ['http://d.example.test/a', 'https://user:pw@d.example.test/a',
                                 'https://d.example.test:8443/a', 'https://d.example.test/a b', 'ftp://d.example.test/a'])
def test_only_plain_https_links_are_called(url):
    assert reason({}, url) == ('link_url_rejected', [])


@pytest.mark.parametrize('host', ['localhost', '10.example.test', 'meta.example.test', 'local.example.test',
                                  'mapped.example.test', '127.0.0.1', '[::1]'])
def test_local_and_private_targets_are_blocked_before_any_request(host):
    def resolve(name):
        mapping = {'10.example.test': '10.0.0.5', 'meta.example.test': '169.254.169.254',
                   'local.example.test': '::1', 'mapped.example.test': '::ffff:127.0.0.1', 'localhost': '127.0.0.1'}
        return {ipaddress.ip_address(mapping.get(name, name))}
    assert reason({}, f'https://{host}/a', resolver=resolve) == ('link_blocked_address', [])


def test_redirect_targets_are_checked_again():
    assert reason({'https://d.example.test/a': Response(302, headers={'Location': 'https://10.example.test/x'})}) == (
        'link_blocked_address', ['https://d.example.test/a'])
    assert reason({'https://d.example.test/a': Response(302, headers={'Location': 'http://d.example.test/x'})})[0] == \
        'link_redirect_rejected'
    loop = {f'https://d.example.test/{n}': Response(302, headers={'Location': f'/{n + 1}'}) for n in range(10)}
    assert reason(loop, 'https://d.example.test/0', max_redirects=3) == (
        'link_too_many_redirects', [f'https://d.example.test/{n}' for n in range(4)])


def test_unresolvable_host_is_reported():
    assert reason({}, 'https://missing.example.test/a') == ('link_unreachable', [])


def test_public_address_policy():
    for address in ('127.0.0.1', '10.1.2.3', '172.16.0.1', '192.168.1.1', '169.254.169.254', '100.64.0.1',
                    '0.0.0.0', '224.0.0.1', '::1', 'fe80::1', 'fc00::1', '::ffff:10.0.0.1'):
        assert not public_address(ipaddress.ip_address(address)), address
    assert public_address(PUBLIC) and public_address(ipaddress.ip_address('2606:4700:4700::1111'))


# Shared downloader against a real local HTTPS server.

@pytest.fixture(scope='module')
def https_server(tmp_path_factory):
    x509 = pytest.importorskip('cryptography.x509')
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'localhost')])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName('localhost')]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    folder = tmp_path_factory.mktemp('tls')
    (folder / 'cert.pem').write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (folder / 'key.pem').write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                       serialization.NoEncryption()))
    requests_seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            requests_seen.append(self.path)
            path = self.path.split('?', 1)[0]
            routes = {
                '/pdf': (200, {'Content-Type': 'application/pdf'}, PDF),
                '/redirect': (302, {'Location': '/pdf'}, b''),
                '/login': (200, {'Content-Type': 'text/html'},
                           b'<html><title>Log in</title><form><input type="password"></form></html>'),
                '/gone': (410, {}, b''),
                '/big': (200, {'Content-Type': 'application/pdf'}, PDF + b'0' * 5000),
                '/to-private': (302, {'Location': 'https://10.0.0.5/pdf'}, b''),
            }
            status, headers, body = routes.get(path, (404, {}, b''))
            self.send_response(status)
            for key_, value in headers.items():
                self.send_header(key_, value)
            if path != '/big':
                self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(folder / 'cert.pem', folder / 'key.pem')
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield dict(base=f'https://localhost:{server.server_address[1]}', port=server.server_address[1],
               ca=str(folder / 'cert.pem'), seen=requests_seen)
    server.shutdown()
    server.server_close()


def local_fetcher(server, address_allowed=lambda address: address.is_loopback, resolver=None):
    """Loopback is allowed only for this test server; the default policy blocks it."""
    def resolve(host):
        return {ipaddress.ip_address('127.0.0.1')} if host == 'localhost' else {ipaddress.ip_address('10.0.0.5')}
    return LinkFetcher(checked_session(address_allowed, verify=server['ca']), resolver or resolve,
                       address_allowed=address_allowed, ports=(None, 443, server['port']), timeout=(3, 3))


@pytest.mark.parametrize('path, expected', [
    ('/login', 'link_login_required'), ('/gone', 'link_expired'), ('/big', 'link_too_large'),
    ('/to-private', 'link_blocked_address'),
])
def test_local_https_pages_errors_and_limits(https_server, path, expected):
    with pytest.raises(LinkFetchError) as error:
        local_fetcher(https_server).fetch(https_server['base'] + path, 1000)
    assert error.value.reason == expected


def test_local_https_direct_pdf_and_redirect(https_server):
    link_fetcher = local_fetcher(https_server)
    assert link_fetcher.fetch(https_server['base'] + '/pdf?token=' + TOKEN, 1000).content == PDF
    redirected = link_fetcher.fetch(https_server['base'] + '/redirect', 1000)
    assert (redirected.content, redirected.redirects) == (PDF, 1)


def test_default_policy_never_reaches_a_local_server(https_server):
    before = len(https_server['seen'])
    # The host resolves to loopback: refused before connecting.
    with pytest.raises(LinkFetchError) as error:
        LinkFetcher(ports=(None, 443, https_server['port'])).fetch(https_server['base'] + '/pdf', 1000)
    assert error.value.reason == 'link_blocked_address'
    # A resolver that claims a public address (DNS rebinding) is caught at the connection.
    with pytest.raises(LinkFetchError) as error:
        LinkFetcher(checked_session(verify=https_server['ca']), resolver=lambda host: {PUBLIC},
                    ports=(None, 443, https_server['port'])).fetch(https_server['base'] + '/pdf', 1000)
    assert error.value.reason == 'link_blocked_address'
    assert len(https_server['seen']) == before


# Orchestration: search, download, storage, review and output.

class FakeFetcher:
    def __init__(self, result=None):
        self.result, self.calls = result, []

    def fetch(self, url, maximum):
        self.calls.append(url)
        if isinstance(self.result, Exception):
            raise self.result
        from goco.models.integrations.download import FetchedDocument
        return self.result or FetchedDocument(PDF, None, 0)


def link_runner(config_file, client, link_fetcher):
    from goco.controller.runner import Runner
    from goco.models.persistence.index import Index
    from goco.models.persistence.storage import DocumentStore
    write_config(config_file, ACCOUNTS + [gmail_account('anthropic-claude', 'Claude', ['Anthropic'])])
    config = load(config_file)
    store = DocumentStore(config.storage_root, Index(config.state_dir / 'index.sqlite3'))
    return Runner(config, {'mail': client}, store, fetcher=link_fetcher), store


def stored_text(store):
    return ''.join(path.read_text(encoding='utf-8') for path in store.root.rglob('*.json'))


def test_linked_receipt_is_saved_with_provenance_and_not_fetched_again(config_file):
    client, link_fetcher = FakeGmail([FIGMA, ANTHROPIC]), FakeFetcher()
    runner, store = link_runner(config_file, client, link_fetcher)

    first = runner.collect(CollectRequest('2026-10', ('figma', 'anthropic-claude')))
    assert len(client.queries) == 3 and sorted(i for i, _ in client.fetched) == ['claude-oct', 'figma-oct']
    assert link_fetcher.calls == [RECEIPT_URL]
    figma = [o for o in first.outcomes if o['account_id'] == 'figma']
    assert [(o['outcome'], o['reason']) for o in figma] == [('review_required', 'metadata_unverified')]
    document, = [d for d in store.documents() if d.account_id == 'figma']
    assert (document.document_type, (store.root / document.original_path).read_bytes()) == ('receipt', PDF)
    source, = document.sources
    assert source['method'] == 'gmail_link' and source['message_id'] == 'figma-oct' and source['mailbox_id'] == 'mail'
    assert source['link'] == 'https://billing.example.test/r/*/pdf?*' and len(source['link_id']) == 24
    assert document.metadata['provenance'] == 'gmail_link'
    assert TOKEN not in stored_text(store)
    # The attachment path is unchanged: the Anthropic PDFs are stored and no link is called for them.
    assert sorted(d.document_type for d in store.documents() if d.account_id == 'anthropic-claude') == ['invoice', 'receipt']

    second = runner.collect(CollectRequest('2026-10', ('figma',)))
    assert [(o['outcome'], o['reason'], o['document_id']) for o in second.outcomes] == [
        ('duplicate', 'already_present', document.document_id)]
    assert link_fetcher.calls == [RECEIPT_URL]  # not called again, even if the link has expired meanwhile


def test_dry_run_recognizes_links_without_calling_them(config_file):
    link_fetcher = FakeFetcher(AssertionError('no network in a dry run'))
    runner, store = link_runner(config_file, FakeGmail([FIGMA]), link_fetcher)
    summary = runner.collect(CollectRequest('2026-10', ('figma',), True))
    assert [(o['outcome'], o['reason']) for o in summary.outcomes] == [('review_required', 'dry_run_potential_link_receipt')]
    assert link_fetcher.calls == [] and not store.root.exists()


@pytest.mark.parametrize('error', ['link_login_required', 'link_expired', 'link_html_page', 'link_blocked_address'])
def test_link_problems_become_review_cases_without_tokens(config_file, error):
    runner, store = link_runner(config_file, FakeGmail([FIGMA]), FakeFetcher(LinkFetchError(error)))
    summary = runner.collect(CollectRequest('2026-10', ('figma',)))
    item, = summary.outcomes
    assert (item['outcome'], item['reason']) == ('review_required', error)
    review = json.loads((store.root / 'review' / (item['review_id'] + '.json')).read_text())
    assert review['source']['message_id'] == 'figma-oct' and review['source']['link'].startswith('https://billing.example.test/')
    assert TOKEN not in stored_text(store) and store.documents() == []
    assert summary.coverage[0]['success'] is False


def test_ambiguous_links_and_unclear_type(config_file):
    from goco.models.integrations.download import FetchedDocument
    ambiguous = mail('amb', html='<a href="https://d.example.test/1">Download invoice</a>'
                                 '<a href="https://d.example.test/2">Download invoice</a>')
    unclear = mail('unclear', subject='Figma billing', html='<p>Thanks.</p><a href="https://d.example.test/doc.pdf">Download</a>'
                                                            '<p>Invoice and receipt attached</p>')
    link_fetcher = FakeFetcher(FetchedDocument(PDF, 'statement-10.pdf', 0))
    runner, store = link_runner(config_file, FakeGmail([ambiguous, unclear]), link_fetcher)
    summary = runner.collect(CollectRequest('2026-10', ('figma',)))
    assert sorted((o['outcome'], o['reason'], bool(o['document_id'])) for o in summary.outcomes) == [
        ('review_required', 'ambiguous_document_link', False), ('review_required', 'document_type_unclear', True)]
    assert link_fetcher.calls == ['https://d.example.test/doc.pdf']
    assert [(d.document_type, d.original_filename) for d in store.documents()] == [('unknown', 'statement-10.pdf')]


def test_mail_with_invoice_pdf_uses_the_attachment_only(config_file):
    both = mail('both', html='<a href="https://d.example.test/1">Download invoice</a>',
                attachments=[pdf_part('Figma-invoice.pdf', valid_pdf(b'%PDF-1.7 attached'))])
    link_fetcher = FakeFetcher()
    runner, store = link_runner(config_file, FakeGmail([both]), link_fetcher)
    summary = runner.collect(CollectRequest('2026-10', ('figma',)))
    assert link_fetcher.calls == [] and [o['reason'] for o in summary.outcomes] == ['metadata_unverified']


def test_mail_without_pdf_or_document_link_is_reported_as_skipped(config_file):
    settings_only = mail('settings', html=f'<p>Your invoice is ready.</p><a href="{SETTINGS_URL}">Billing settings</a>')
    runner, store = link_runner(config_file, FakeGmail([settings_only]), FakeFetcher())
    summary = runner.collect(CollectRequest('2026-10', ('figma',)))
    assert [(o['outcome'], o['reason']) for o in summary.outcomes] == [('skipped', 'no_document_link')]


def test_cli_output_never_contains_link_tokens(config_file, capsys, monkeypatch):
    import goco.controller.runner as runner_module
    from goco.view.cli import main
    link_runner(config_file, FakeGmail([]), None)
    monkeypatch.setattr(runner_module, 'make_client', lambda mailbox, dry_run=False: FakeGmail([FIGMA]))
    monkeypatch.setattr(runner_module, 'LinkFetcher', lambda: FakeFetcher(LinkFetchError('link_login_required')))
    outputs = []
    for extra in ([], ['--format', 'json'], ['--dry-run']):
        code = main(['--config', str(config_file), 'collect', '--month', '2026-10', '--account', 'figma', *extra])
        captured = capsys.readouterr()
        assert code == 0 and TOKEN not in captured.out + captured.err and 'example.test' not in captured.out
        outputs.append(captured.out)
    assert any(line.startswith('figma | review_required | link_login_required | review=') for line in outputs[0].splitlines())
    assert json.loads(outputs[1])['outcomes'][0]['reason'] == 'link_login_required'
    assert 'figma | review_required | dry_run_potential_link_receipt | review=-' in outputs[2].splitlines()


def test_interactive_view_explains_link_review_cases():
    from goco.view.interactive import describe, review_hints
    outcomes = [dict(account_id='figma', outcome='review_required', reason='link_login_required', document_id=None),
                dict(account_id='figma', outcome='skipped', reason='no_document_link', document_id=None)]
    row = dict(account_id='figma', status='completed', reason=None, saved=0, metadata_review=0, duplicate=0,
               review=1, skipped=1, manual=0)
    assert describe(row, outcomes) == '1 Prüffall, 1 E-Mail ohne PDF und ohne erkennbaren Rechnungslink'
    (account_id, count, what, step), = review_hints(outcomes)
    assert account_id == 'figma' and 'Anmeldung' in what and step
