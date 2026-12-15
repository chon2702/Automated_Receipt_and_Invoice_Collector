"""Product acceptance through real PDF parsing, Gmail discovery and storage."""
from pathlib import Path
import json
import pytest
from goco.controller.runner import Runner
from goco.models import CollectRequest
from goco.models.persistence.storage import DocumentStore
from goco.models.persistence.index import Index
from test_gmail_pdf_search import FakeGmail,gmail_account,raw_message,pdf_part,write_config,load,link_rule
from test_pdf_classification import pdf

ACCOUNTS=[gmail_account('anthropic-claude','Claude',['Anthropic'],vendor_id='anthropic'),
          gmail_account('github','GitHub'),gmail_account('microsoft-365','Microsoft 365',['Microsoft'],vendor_id='microsoft')]


def run(config_file,messages,rules=(),client=None,selected=None,dry_run=False):
    write_config(config_file,ACCOUNTS,rules);cfg=load(config_file)
    store=DocumentStore(cfg.storage_root,Index(cfg.state_dir/'index.sqlite3'))
    client=client or FakeGmail(messages);runner=Runner(cfg,{'mail':client},store)
    summary=runner.collect(CollectRequest('2026-10',tuple(selected or [a['id'] for a in ACCOUNTS]),dry_run))
    return cfg,store,client,runner,summary


@pytest.mark.parametrize('sender',['billing@anthropic.test','colleague@example.test','private@example.test'])
def test_each_attachment_uses_its_own_receipt_identity(config_file,sender):
    data={'1.pdf':pdf(['Anthropic, PBC','Receipt','Claude']),
          '2.pdf':pdf(['GitHub, Inc.','Receipt','GitHub']),
          '3.pdf':pdf(['Microsoft Ireland Operations','Receipt','Microsoft 365'])}
    message=raw_message('m',sender,'Your billing documents are available',[pdf_part(n,b) for n,b in data.items()])
    rule=link_rule('anthropic-claude',sender_addresses=['billing@anthropic.test'])
    cfg,store,client,runner,summary=run(config_file,[message],[rule])
    docs=store.documents()
    assert {(d.original_filename,d.account_id,d.document_type) for d in docs}=={
        ('1.pdf','anthropic-claude','receipt'),('2.pdf','github','receipt'),('3.pdf','microsoft-365','receipt')}
    for doc in docs:
        assert Path(doc.original_path).parts[2]==doc.account_id
        assert (store.root/doc.original_path).read_bytes()==data[doc.original_filename]
        assert len(list((store.root/'2026-10'/doc.vendor_id/doc.account_id).glob('*.pdf')))==1
    ids={d.document_id for d in docs}
    again=runner.collect(CollectRequest('2026-10',tuple(a['id'] for a in ACCOUNTS)))
    assert again.counts=={'duplicate':3} and {d.document_id for d in store.documents()}==ids


@pytest.mark.parametrize('sender,subject,body',[
    ('unknown@example.test','FYI about Claude',''),('billing@anthropic.test','Files',''),
    ('unknown@example.test','Files','We discussed Claude yesterday')])
def test_email_name_cannot_turn_unrelated_pdf_into_a_receipt(config_file,sender,subject,body):
    data=pdf(['Hiking Club','Weekend itinerary','Bring comfortable shoes'])
    _,store,_,_,summary=run(config_file,[raw_message('m',sender,subject,[pdf_part('Invoice.pdf',data)],text=body)])
    assert store.documents()==[] and not any(o['document_id'] for o in summary.outcomes)


def test_unknown_receipt_is_visible_without_guessed_destination(config_file):
    message=raw_message('m','unknown@example.test','Files',[pdf_part('123.pdf',pdf(['Unknown Vendor','Receipt','Subscription']))])
    cfg,store,_,_,summary=run(config_file,[message])
    unresolved=[o for o in summary.outcomes if o['reason']=='service_unrecognized']
    assert len(unresolved)==1 and unresolved[0]['account_id']=='' and unresolved[0]['review_id']
    assert not unresolved[0]['document_id'] and not store.documents()
    assert not any(c['success'] for c in summary.coverage)
    review=json.loads((store.root/'review'/(unresolved[0]['review_id']+'.json')).read_text())
    assert review['source']['message_id']=='m'


def test_generic_filename_discovery_is_broad_paginated_and_period_bounded(config_file):
    from goco.models import parse_month
    window=parse_month('2026-10','Europe/Berlin')
    messages=[raw_message('first','unknown@example.test','Files',[pdf_part('Invoice.pdf',pdf(['GitHub, Inc.','Receipt','GitHub']))]),
              raw_message('second','private@example.test','Files',[pdf_part('123.pdf',pdf(['Anthropic, PBC','Receipt','Claude']))]),
              raw_message('outside','unknown@example.test','Files',[pdf_part('old.pdf',pdf(['GitHub, Inc.','Receipt','GitHub']))],received=(window.end_epoch+1)*1000)]
    broad=f'after:{window.start_epoch-1} before:{window.end_epoch} has:attachment filename:pdf'
    class QueryAware(FakeGmail):
        def list_messages(self,query,token=None):
            self.queries.append(query)
            if query!=broad:return {}
            if token is None:return {'messages':[{'id':'first'}],'nextPageToken':'page2'}
            assert token=='page2'
            return {'messages':[{'id':'second'},{'id':'outside'}]}
    client=QueryAware(messages)
    _,store,_,_,summary=run(config_file,messages,client=client)
    assert broad in client.queries and client.queries.count(broad)==2
    assert {d.account_id for d in store.documents()}=={'github','anthropic-claude'}
    assert not any(d.original_filename=='old.pdf' for d in store.documents())
    assert len(client.fetched)==3


@pytest.mark.parametrize('filename,expected',[
    ('97300_Anthropic_9BF0758D-7613994_Zahlungsbeleg.pdf','anthropic-claude'),
    ('GitHub-receipt.pdf','github'),('Invoice.pdf',None)])
def test_no_text_pdf_needs_its_own_service_evidence(config_file,filename,expected):
    from pdf_fixtures import valid_pdf
    data=valid_pdf('scan')
    message=raw_message('m','billing@anthropic.test','Claude receipt',[pdf_part(filename,data)])
    _,store,_,_,summary=run(config_file,[message])
    if expected:
        doc,=store.documents();assert doc.account_id==expected
        assert (store.root/doc.original_path).read_bytes()==data
    else:
        assert store.documents()==[]
        assert any(o['reason']=='service_unrecognized' and not o['account_id'] for o in summary.outcomes)


def test_unselected_email_context_does_not_hide_selected_receipt(config_file):
    data=pdf(['GitHub, Inc.','Receipt','GitHub subscription'])
    message=raw_message('m','billing@anthropic.test','Claude receipt',[pdf_part('Receipt.pdf',data)])
    _,store,_,_,_=run(config_file,[message],selected=['github'])
    assert [d.account_id for d in store.documents()]==['github']


def test_forwarded_copy_reuses_uuid_and_adds_source(config_file):
    data=pdf(['GitHub, Inc.','Receipt','GitHub subscription'])
    messages=[raw_message('original','github@example.test','GitHub receipt',[pdf_part('Receipt.pdf',data)]),
              raw_message('forwarded','colleague@example.test','Files',[pdf_part('copy.pdf',data)])]
    _,store,_,_,summary=run(config_file,messages)
    doc,=store.documents()
    assert doc.account_id=='github' and len(doc.sources)==2
    assert {s['message_id'] for s in doc.sources}=={'original','forwarded'}
    assert summary.counts=={'review_required':1,'duplicate':1}
    assert {o['document_id'] for o in summary.outcomes}=={doc.document_id}
    assert (store.root/doc.original_path).read_bytes()==data


def test_ambiguous_receipt_remains_review_not_a_guessed_folder(config_file):
    data=pdf(['Anthropic and GitHub','Receipt','Claude GitHub'])
    _,store,_,_,summary=run(config_file,[raw_message('m','private@example.test','Files',[pdf_part('Invoice.pdf',data)])])
    assert store.documents()==[]
    assert {o['account_id'] for o in summary.outcomes}=={'github','anthropic-claude'}
    assert all(o['reason']=='ambiguous_vendor' and o['review_id'] and not o['document_id'] for o in summary.outcomes)


def test_broad_discovery_dry_run_does_not_download_or_write(config_file):
    message=raw_message('m','private@example.test','Files',[pdf_part('Invoice.pdf',attachment_id='a')])
    _,store,client,_,_=run(config_file,[message],dry_run=True)
    assert not client.downloads and not store.root.exists()
    assert any(q.endswith('has:attachment filename:pdf') and 'from:' not in q for q in client.queries)


def test_unrecognized_diagnostic_is_visible_in_german(config_file):
    from goco.view.diagnostics import pdf_problem_lines
    message=raw_message('m','private@example.test','Files',[pdf_part('Invoice.pdf',pdf(['Unknown Vendor','Receipt']))])
    _,_,_,_,summary=run(config_file,[message])
    assert 'Dienst nicht eindeutig zugeordnet' in '\n'.join(pdf_problem_lines(summary.outcomes))
