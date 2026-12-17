"""Confirmed attachment file name patterns: vendor and document type from stable name parts.

All mails are local synthetic examples; no Gmail request is made.
"""

import pytest

from goco.models import CollectRequest
from goco.models.integrations.mail.filename_patterns import FILENAME_PATTERNS, match_filename

from test_gmail_pdf_search import FakeGmail, gmail_account, load, pdf_part, raw_message, write_config

# The manager accounts concerned, as configured in config/manager.example.json.
ACCOUNTS = [
    gmail_account('anthropic-claude', 'Claude', ['Anthropic'], vendor_id='anthropic'),
    gmail_account('elevenlabs', 'ElevenLabs'),
    gmail_account('linkedin-ads', 'LinkedIn Ads', ['LinkedIn'], vendor_id='linkedin'),
    gmail_account('prm-parking', 'ParkRaum-Management PRM', ['ParkRaum-Management'], vendor_id='prm'),
    gmail_account('webflow', 'Webflow'),
    gmail_account('voiceflow', 'Voiceflow'),
]

CONFIRMED = [
    ('97300_Anthropic_9BF0758D-7309299.pdf', 'anthropic-claude', 'invoice'),
    ('97300_Anthropic_9BF0758D-7613994.pdf', 'anthropic-claude', 'invoice'),
    ('97300_Anthropic_9BF0758D-7613994_Zahlungsbeleg.pdf', 'anthropic-claude', 'receipt'),
    ('97300_ElevenLabs_XJOKDJTW-0002.pdf', 'elevenlabs', 'invoice'),
    ('97300_ElevenLabs_XJOKDJTW-0004_Zahlungsbeleg.pdf', 'elevenlabs', 'receipt'),
    ('97300_LinkedIn_P3096393149.pdf', 'linkedin-ads', 'invoice'),
    ('97300_LinkedIn_P3109840991.pdf', 'linkedin-ads', 'invoice'),
    ('97300_PRM GmbH_ZUZPQVRC-0010.pdf', 'prm-parking', 'invoice'),
    ('Webflow-in_0ULl1To2ZNzxqgUAaSpdiKvn.pdf', 'webflow', 'invoice'),
    ('Webflow-in_0UWzpxo2ZNzxqgUAw3IEe8tc.pdf', 'webflow', 'invoice'),
]

# Other invoice numbers and identifiers, other case, without or with the optional prefix.
VARIED = [
    ('Anthropic_1A2B3C4D-0000001.pdf', 'anthropic-claude', 'invoice'),
    ('97300_ANTHROPIC_ffffffff-1234_ZAHLUNGSBELEG.PDF', 'anthropic-claude', 'receipt'),
    ('elevenlabs_ab12cd34-0099.pdf', 'elevenlabs', 'invoice'),
    ('ElevenLabs_QWERTYUI-0101_zahlungsbeleg.pdf', 'elevenlabs', 'receipt'),
    ('LINKEDIN_p1234567890.pdf', 'linkedin-ads', 'invoice'),
    ('97300_linkedin_P555000111_Zahlungsbeleg.pdf', 'linkedin-ads', 'receipt'),
    ('PRM GmbH_ABCDEFGH-0001.pdf', 'prm-parking', 'invoice'),
    ('97300_prm_gmbh_abcdefgh-0123.pdf', 'prm-parking', 'invoice'),
    ('webflow-IN_1aB2cD3eF4gH5iJ6kL7mN8oP.pdf', 'webflow', 'invoice'),
    ('97300_Webflow-in_0ULl1To2ZNzxqgUAaSpdiKvn.pdf', 'webflow', 'invoice'),
]


def decisions(raw, accounts=ACCOUNTS):
    from goco.models.integrations.mail.mime import normalize_message
    from goco.models.integrations.mail.search import decide_attachments
    return [(d.part['filename'], d.account_ids, d.document_type, d.reason)
            for d in decide_attachments(normalize_message(raw), accounts)]


def forwarded(*filenames, subject='Belege Oktober', text='Anbei die Belege.'):
    """A neutral mail without vendor or invoice words outside the file names."""
    return raw_message('fw', 'Buchhaltung <buchhaltung@example.test>', subject,
                       [pdf_part(name) for name in filenames], text=text)


@pytest.mark.parametrize('filename, account_id, kind', CONFIRMED + VARIED)
def test_confirmed_file_names_give_vendor_and_type(filename, account_id, kind):
    assert decisions(forwarded(filename)) == [(filename, (account_id,), kind, 'matched')]


def test_receipt_pattern_comes_before_invoice_pattern():
    first_invoice = min(i for i, p in enumerate(FILENAME_PATTERNS) if p.document_type == 'invoice')
    assert all(p.document_type == 'receipt' for p in FILENAME_PATTERNS[:first_invoice])
    assert match_filename('97300_Anthropic_9BF0758D-7613994_Zahlungsbeleg.pdf').document_type == 'receipt'
    raw = forwarded('97300_Anthropic_9BF0758D-7613994.pdf', '97300_Anthropic_9BF0758D-7613994_Zahlungsbeleg.pdf')
    assert [(d[2], d[3]) for d in decisions(raw)] == [('invoice', 'matched'), ('receipt', 'matched')]


@pytest.mark.parametrize('filename', [
    'Anthropic.pdf', 'Anthropic usage report.pdf', 'Anthropic_Support_Ticket.pdf', 'LinkedIn_Profile.pdf',
    'LinkedIn_P12.pdf', 'Anthropic_9BF0758D-7309299_Mahnung.pdf', 'Anthropic_9BF0758D.pdf',
    'x97300_Anthropic_9BF0758D-7309299.pdf', '97300_Anthropic_9BF0758D-7309299.pdf.zip',
    'Webflow-in_short.pdf', 'Webflow-export_0ULl1To2ZNzxqgUAaSpdiKvn.pdf', 'PRM_ZUZPQVRC-0010.pdf',
    '5735641310.pdf', 'Kreditkartenabrechnung_558788XXXXXX5384_20261030.pdf',
])
def test_patterns_have_clear_boundaries(filename):
    assert match_filename(filename) is None


@pytest.mark.parametrize('filename', ['Anthropic usage report.pdf', 'LinkedIn_Profile.pdf', 'Webflow export.pdf'])
def test_support_pdf_with_vendor_name_is_not_an_invoice(filename):
    raw = raw_message('s', 'Support <support@example.test>', 'Re: your question', [pdf_part(filename)],
                      text='Here is the document you asked for.')
    (name, accounts, kind, reason), = decisions(raw)
    assert kind is None and reason == 'no_invoice_feature'


def test_number_only_name_stays_unclear_without_further_features():
    plain = raw_message('n', 'Anthropic <billing@example.test>', 'Your documents', [pdf_part('5735641310.pdf')])
    worded = raw_message('w', 'Anthropic <billing@example.test>', 'Your invoice', [pdf_part('5735641310.pdf')])
    assert decisions(plain) == [('5735641310.pdf', ('anthropic-claude',), None, 'no_invoice_feature')]
    assert decisions(worded) == [('5735641310.pdf', ('anthropic-claude',), None, 'document_type_unclear')]
    assert decisions(forwarded('5735641310.pdf')) == []


@pytest.mark.parametrize('text', ['Abrechnung Oktober', 'Umsätze: Anthropic 20,00 EUR, LinkedIn 50,00 EUR, Webflow 14,00 EUR'])
def test_card_statement_is_never_an_invoice_of_a_vendor(text):
    name = 'Kreditkartenabrechnung_558788XXXXXX5384_20261030.pdf'
    raw = raw_message('k', 'Bank <service@bank.example>', 'Ihre Kreditkartenabrechnung', [pdf_part(name)], text=text)
    assert all(kind is None and reason != 'matched' for _, _, kind, reason in decisions(raw))


def test_linkedin_alone_does_not_force_ads_when_several_linkedin_products_exist():
    premium = gmail_account('linkedin-premium', 'LinkedIn Premium', vendor_id='linkedin-premium')
    raw = forwarded('97300_LinkedIn_P3096393149.pdf', subject='LinkedIn Ads Rechnung')
    assert decisions(raw, ACCOUNTS + [premium]) == [
        ('97300_LinkedIn_P3096393149.pdf', ('linkedin-ads', 'linkedin-premium'), 'invoice', 'ambiguous_vendor')]


def test_several_accounts_of_the_same_vendor_are_reviewed():
    second = gmail_account('anthropic-api', 'Claude API', vendor_id='anthropic')
    raw = forwarded('97300_Anthropic_9BF0758D-7309299.pdf')
    assert decisions(raw, ACCOUNTS + [second]) == [
        ('97300_Anthropic_9BF0758D-7309299.pdf', ('anthropic-api', 'anthropic-claude'), 'invoice', 'ambiguous_vendor')]


def test_pattern_assigns_only_accounts_of_the_mailbox():
    # OpenAI is outside the manager scope; its bare numbered filename is not assigned.
    others = [a for a in ACCOUNTS if a['id'] != 'openai']


def test_contradicting_features_are_reviewed():
    # Another configured vendor in the same file name.
    clash = gmail_account('gmbh-tools', 'GmbH Tools', ['GmbH'])
    raw = forwarded('97300_PRM GmbH_ZUZPQVRC-0010.pdf')
    assert decisions(raw, ACCOUNTS + [clash]) == [
        ('97300_PRM GmbH_ZUZPQVRC-0010.pdf', ('gmbh-tools', 'prm-parking'), 'invoice', 'ambiguous_vendor')]
    # An invoice name in a credit-note mail.
    credit = forwarded('97300_ElevenLabs_XJOKDJTW-0002.pdf', subject='Gutschrift zu Ihrer Rechnung')
    assert decisions(credit) == [('97300_ElevenLabs_XJOKDJTW-0002.pdf', ('elevenlabs',), None, 'document_type_unclear')]


def test_existing_paths_still_work_next_to_patterns():
    # Anthropic regression: Stripe-style invoice and receipt names keep their types.
    anthropic = raw_message('a', 'Anthropic, PBC <invoice+statements@mail.anthropic.com>', 'Your receipt from Anthropic, PBC',
                            [pdf_part('Invoice-6XL5CWJJ-0008.pdf'), pdf_part('Receipt-2955-7394-3842.pdf')])
    assert decisions(anthropic) == [
        ('Invoice-6XL5CWJJ-0008.pdf', ('anthropic-claude',), 'invoice', 'matched'),
        ('Receipt-2955-7394-3842.pdf', ('anthropic-claude',), 'receipt', 'matched'),
    ]
    # Vendor from the subject, type from a general feature word in the file name.
    stripe = raw_message('s', 'Stripe <receipts@stripe.com>', 'Your Voiceflow receipt', [pdf_part('receipt-1.pdf')])
    assert decisions(stripe) == [('receipt-1.pdf', ('voiceflow',), 'receipt', 'matched')]
    # Alias in the file name plus a general feature word.
    linkedin = forwarded('LinkedIn-Rechnung-Oktober.pdf')
    assert decisions(linkedin) == [('LinkedIn-Rechnung-Oktober.pdf', ('linkedin-ads',), 'invoice', 'matched')]


def test_preselection_includes_pattern_names():
    from goco.models.integrations.mail.search import pattern_search_names, search_names, search_queries
    extra = pattern_search_names(ACCOUNTS)
    assert {'PRM GmbH', 'PRM', 'Anthropic', 'LinkedIn', 'ElevenLabs', 'Webflow'} <= set(extra)
    assert pattern_search_names([gmail_account('voiceflow', 'Voiceflow')]) == []
    names = [name for account in ACCOUNTS for name in search_names(account)]
    query, = search_queries(100, 200, names + extra)
    for term in ('"PRM GmbH"', 'filename:prm', 'filename:anthropic', 'filename:linkedin', 'filename:webflow'):
        assert term in query
    assert query.count('"Anthropic"') == 1


def test_collect_stores_pattern_pdfs_and_widens_the_query(config_file):
    from goco.controller.runner import Runner
    from goco.models.persistence.index import Index
    from goco.models.persistence.storage import DocumentStore
    raw = raw_message('prm', 'Buchhaltung <buchhaltung@example.test>', 'Belege', [
        pdf_part('97300_PRM GmbH_ZUZPQVRC-0010.pdf', attachment_id='att-prm'),
        pdf_part('97300_Anthropic_9BF0758D-7613994_Zahlungsbeleg.pdf', attachment_id='att-anthropic'),
        pdf_part('Kreditkartenabrechnung_558788XXXXXX5384_20261030.pdf', attachment_id='att-card'),
    ])
    write_config(config_file, ACCOUNTS)
    config = load(config_file)
    store = DocumentStore(config.storage_root, Index(config.state_dir / 'index.sqlite3'))
    client = FakeGmail([raw])
    summary = Runner(config, {'mail': client}, store).collect(
        CollectRequest('2026-10', ('prm-parking', 'anthropic-claude')))
    pdf_queries = [q for q in client.queries if 'has:attachment' in q]
    assert any('"PRM GmbH"' in q for q in pdf_queries)
    stored = {(doc.account_id, doc.document_type, doc.original_filename) for doc in store.documents()}
    assert stored == {('prm-parking', 'invoice', '97300_PRM GmbH_ZUZPQVRC-0010.pdf'),
                      ('anthropic-claude', 'receipt', '97300_Anthropic_9BF0758D-7613994_Zahlungsbeleg.pdf')}
    assert ('prm', 'att-card') not in client.downloads
    assert summary.outcomes


@pytest.mark.parametrize('sender', [
    'Colleague <colleague@example.test>',
    'Someone <other@unrelated.test>',
    'billing@another-vendor.test',
])
def test_forwarded_filename_collected_even_when_account_has_sender_rule(config_file, sender):
    from goco.controller.runner import Runner
    from goco.models.persistence.index import Index
    from goco.models.persistence.storage import DocumentStore
    from test_gmail_pdf_search import link_rule
    account = ACCOUNTS[0]
    rule = link_rule(account_id=account['id'], sender_addresses=['billing@anthropic.test'])
    filename = '97300_Anthropic_9BF0758D-7613994_Zahlungsbeleg.pdf'
    raw = raw_message('forwarded', sender, 'Fwd: documents', [pdf_part(filename, attachment_id='receipt')])
    write_config(config_file, [account], [rule])
    config = load(config_file)
    store = DocumentStore(config.storage_root, Index(config.state_dir / 'index.sqlite3'))
    client = FakeGmail([raw])
    summary = Runner(config, {'mail': client}, store).collect(CollectRequest('2026-10', (account['id'],)))
    assert [(d.account_id, d.document_type, d.original_filename) for d in store.documents()] == [
        (account['id'], 'receipt', filename)]
    assert any(o['document_id'] and o['reason'] == 'metadata_unverified' for o in summary.outcomes)
    filename_queries = [q for q in client.queries if 'filename:pdf' in q]
    assert filename_queries and all('from:' not in query for query in filename_queries)
