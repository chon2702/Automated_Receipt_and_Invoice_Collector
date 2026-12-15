from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

from goco.models.documents.pdf_text import extract_pdf_text
from goco.models.integrations.mail.mime import normalize_message
from goco.models.integrations.mail.pdf_classification import resolve_pdf
from test_gmail_pdf_search import gmail_account, raw_message, pdf_part, write_config, load, FakeGmail

ACCOUNTS = [
    gmail_account('workspace', 'Google Workspace', ['Workspace'], vendor_id='google'),
    gmail_account('ads', 'Google Ads', vendor_id='google'),
    gmail_account('google-unassigned', 'Google', vendor_id='google', company_only=True, company_names=['Google']),
    gmail_account('azure', 'Microsoft Azure', ['Azure'], vendor_id='microsoft'),
    gmail_account('m365', 'Microsoft 365', vendor_id='microsoft'),
    gmail_account('microsoft-unassigned', 'Microsoft', vendor_id='microsoft', company_only=True, company_names=['Microsoft']),
]

def pdf(lines):
    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=800)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'),
                             NameObject('/Subtype'): NameObject('/Type1'),
                             NameObject('/BaseFont'): NameObject('/Helvetica')})
    page[NameObject('/Resources')] = DictionaryObject({
        NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
    stream = DecodedStreamObject()
    commands = ['BT /F1 12 Tf 40 750 Td 16 TL']
    for line in lines:
        commands.append('<' + line.encode().hex() + '> Tj T*')
    stream.set_data((chr(10).join(commands) + chr(10) + 'ET').encode())
    page[NameObject('/Contents')] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()

def decision(lines):
    content = pdf(lines)
    message = normalize_message(raw_message('m', 'billing@example.test', 'Document', [pdf_part('123456.pdf',content)]))
    return resolve_pdf(message, message.attachments[0], ACCOUNTS, None, content)

@pytest.mark.parametrize('lines, account', [
    (['Google Ireland Limited', 'Invoice', 'Google Workspace subscription'], 'workspace'),
    (['Google Ireland Limited', 'Invoice', 'Google Ads advertising'], 'ads'),
    (['Microsoft Ireland Operations', 'Invoice', 'Microsoft Azure services'], 'azure'),
    (['Microsoft Ireland Operations', 'Invoice', 'Microsoft 365 subscription'], 'm365'),
    (['Google Ireland Limited', 'Invoice', 'Account charges'], 'google-unassigned'),
    (['Microsoft Ireland Operations', 'Invoice', 'Account charges'], 'microsoft-unassigned'),
    (['Google Ireland Limited', 'Invoice', 'Google Workspace and Google Ads'], 'google-unassigned'),
])
def test_numeric_filename_resolved_from_pdf(lines, account):
    result = decision(lines)
    assert result.account_ids == (account,)
    assert result.document_type == 'invoice'

def test_customer_is_not_the_issuer():
    result = decision(['Other Supplier Ltd', 'Invoice', 'Bill to:', 'Google Ireland Limited', 'Google Ads'])
    assert result.reason=='service_unrecognized' and result.account_ids==()
    assert result.document_type=='invoice'  # customer identity is never the issuer

def test_support_pdf_does_not_become_invoice():
    assert decision(['Google', 'Support instructions', 'Workspace troubleshooting']) is None

def test_multiple_issuers_require_review():
    result = decision(['Google and Microsoft', 'Invoice'])
    assert result.reason == 'ambiguous_vendor'

def test_pdf_without_text_and_malformed_pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=100,height=100)
    output = BytesIO()
    writer.write(output)
    assert extract_pdf_text(output.getvalue()) == ''
    assert extract_pdf_text(b'%PDF-broken') == ''

def test_runner_stores_company_fallback_and_retries_as_duplicate(config_file):
    from goco.controller.runner import Runner
    from goco.models import CollectRequest
    from goco.models.persistence.storage import DocumentStore
    from goco.models.persistence.index import Index
    write_config(config_file, ACCOUNTS)
    config = load(config_file)
    content = pdf(['Google Ireland Limited', 'Invoice', 'Unspecified account charges'])
    raw = raw_message('m', 'billing@google.com', 'Invoice', [pdf_part('123.pdf', content)])
    store = DocumentStore(config.storage_root, Index(config.state_dir / 'index.sqlite3'))
    client = FakeGmail([raw])
    runner = Runner(config, {'mail': client}, store)
    request = CollectRequest(month='2026-10', account_ids=tuple(a['id'] for a in ACCOUNTS))
    first = runner.collect(request)
    docs = store.documents()
    assert len(docs) == 1
    assert docs[0].service_unassigned
    assert '/google/nicht-zugeordnet/' in '/' + docs[0].original_path
    assert docs[0].account_id == 'google-unassigned'
    second = runner.collect(request)
    assert len(store.documents()) == 1
    assert any(o['outcome'] == 'duplicate' for o in second.outcomes)


def test_confirmed_receipt_can_reference_an_invoice():
    from goco.models.integrations.mail.search import AttachmentDecision
    content = pdf(['Google Ireland Limited', 'Receipt', 'Invoice number 123'])
    message = normalize_message(raw_message('m', 'billing@google.com', 'Receipt', [pdf_part('Receipt-123.pdf', content)]))
    part = message.attachments[0]
    previous = AttachmentDecision(part, ('google-unassigned',), 'receipt', 'matched')
    result = resolve_pdf(message, part, ACCOUNTS, previous, content)
    assert result.document_type == 'receipt'

def test_parser_never_downloads_during_dry_run(config_file):
    from goco.controller.runner import Runner
    from goco.models import CollectRequest
    from goco.models.persistence.storage import DocumentStore
    from goco.models.persistence.index import Index
    write_config(config_file, ACCOUNTS)
    config = load(config_file)
    raw = raw_message('m', 'billing@google.com', 'Invoice', [
        pdf_part('123.pdf', attachment_id='invoice')])
    client = FakeGmail([raw])
    store = DocumentStore(config.storage_root, Index(config.state_dir / 'index.sqlite3'))
    Runner(config, {'mail': client}, store).collect(CollectRequest(
        month='2026-10', account_ids=tuple(a['id'] for a in ACCOUNTS), dry_run=True))
    assert client.downloads == []
    assert store.documents() == []


def test_company_name_in_email_cannot_guess_microsoft_365():
    from goco.models.integrations.mail.search import AttachmentDecision
    content = pdf(['Microsoft Ireland Operations', 'Invoice', 'Account charges'])
    message = normalize_message(raw_message('m', 'Microsoft <billing@microsoft.com>', 'Microsoft Invoice', [
        pdf_part('Invoice-123.pdf', content)]))
    part = message.attachments[0]
    previous = AttachmentDecision(part, ('m365',), 'invoice', 'matched')
    result = resolve_pdf(message, part, ACCOUNTS, previous, content)
    assert result.account_ids == ('microsoft-unassigned',)


def test_invalid_attachment_does_not_hide_valid_invoice(config_file):
    from goco.controller.runner import Runner
    from goco.models import CollectRequest
    from goco.models.persistence.storage import DocumentStore
    from goco.models.persistence.index import Index
    write_config(config_file, ACCOUNTS)
    config = load(config_file)
    content = pdf(['Google Ireland Limited', 'Invoice', 'Account charges'])
    bad = pdf_part('broken.pdf')
    bad['body']['size'] = config.max_bytes + 1
    raw = raw_message('m', 'billing@google.com', 'Invoice', [bad, pdf_part('123.pdf', content)])
    store = DocumentStore(config.storage_root, Index(config.state_dir / 'index.sqlite3'))
    summary = Runner(config, {'mail': FakeGmail([raw])}, store).collect(CollectRequest(
        month='2026-10', account_ids=tuple(a['id'] for a in ACCOUNTS)))
    assert len(store.documents()) == 1
    assert any(o['reason'] == 'invalid_message_or_attachment' for o in summary.outcomes)


def test_amazon_web_services_is_not_confused_with_amazon_retail():
    accounts = [
        gmail_account('aws', 'AWS', ['Amazon Web Services'], vendor_id='aws'),
        gmail_account('amazon-retail', 'Amazon retail', ['Amazon'], vendor_id='amazon')]
    content = pdf(['Amazon Web Services', 'Invoice', 'AWS cloud usage'])
    message = normalize_message(raw_message('m', 'billing@example.test', 'Invoice', [pdf_part('123.pdf', content)]))
    result = resolve_pdf(message, message.attachments[0], accounts, None, content)
    assert result.account_ids == ('aws',)


def test_single_service_with_same_company_and_product_is_not_ambiguous():
    account = gmail_account('adobe', 'Adobe')
    content = pdf(['Adobe', 'Invoice', 'Account charges'])
    message = normalize_message(raw_message('m', 'Billing <billing@example.test>', 'Invoice', [
        pdf_part('5735641310.pdf', content)]))
    result = resolve_pdf(message, message.attachments[0], [account], None, content)
    assert result.account_ids == ('adobe',)
    assert result.document_type == 'invoice' and result.reason == 'matched'
