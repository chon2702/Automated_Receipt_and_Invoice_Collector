"""A2 admission and assessment acceptance using real synthetic PDFs."""
from io import BytesIO
from dataclasses import replace
import pytest
from pypdf import PdfWriter
from goco.models import DocumentCandidate, SourceRef
from goco.models.persistence.storage import DocumentStore
from goco.models.persistence.index import Index
from goco.models.documents import pdf_text


def generated_pdf(*, pages=1, password=None):
    writer=PdfWriter()
    for _ in range(pages): writer.add_blank_page(width=100,height=100)
    if password is not None: writer.encrypt(password)
    output=BytesIO();writer.write(output);return output.getvalue()


def candidate(content, method='manual'):
    return DocumentCandidate('sample','sample','invoice','Invoice.pdf',content,SourceRef(method,'source'))


def store_at(tmp_path):
    return DocumentStore(tmp_path/'documents',Index(tmp_path/'state/index.sqlite3'))


@pytest.mark.parametrize('content,reason',[(b'%PDF-1.7\n','pdf_invalid_structure'),
    (generated_pdf(pages=0),'pdf_no_pages'),(generated_pdf(password='secret'),'pdf_encrypted_unsupported')])
def test_new_ingestion_rejects_unusable_pdf(tmp_path,content,reason):
    store=store_at(tmp_path)
    with pytest.raises(ValueError,match=reason):store.ingest(candidate(content))
    assert store.documents()==[]
    assert not list(store.root.rglob('original.pdf'))


def test_vendor_candidate_cannot_bypass_structure(tmp_path):
    with pytest.raises(ValueError,match='pdf_invalid_structure'):
        store_at(tmp_path).ingest(candidate(b'%PDF-1.7\n','aws'))


def test_empty_text_and_parser_failure_have_distinct_assessments():
    inspect=getattr(pdf_text,'inspect_pdf',None)
    assert callable(inspect),'Missing typed structural assessment API'
    blank=inspect(generated_pdf());broken=inspect(b'%PDF-1.7\n')
    assert blank['structure']=='accessible' and blank['text_status']=='none'
    assert broken['structure']=='invalid' and broken['reason']=='pdf_invalid_structure'


def test_unattributed_pdf_failure_remains_visible(config_file):
    from goco.controller.runner import Runner
    from goco.models import CollectRequest
    from test_gmail_pdf_search import FakeGmail,gmail_account,raw_message,pdf_part,write_config,load
    write_config(config_file,[gmail_account('google','Google')]);config=load(config_file)
    raw=raw_message('m','forwarder@example.test','Document',[pdf_part('123.pdf',b'%PDF-1.7\n')])
    store=DocumentStore(config.storage_root,Index(config.state_dir/'index.sqlite3'))
    summary=Runner(config,{'mail':FakeGmail([raw])},store).collect(CollectRequest('2026-10',('google',)))
    failures=[x for x in summary.outcomes if x['reason']=='pdf_invalid_structure']
    assert failures and failures[0]['review_id']
    assert failures[0]['account_id']==''
    assert not summary.coverage[0]['success']
    assert store.documents()==[]


@pytest.mark.parametrize('mode,structure,text_status',[
    ('blank','accessible','none'),('text','accessible','present'),
    ('zero','empty','none'),('encrypted','not_assessed','not_attempted'),
    ('empty-password','not_assessed','not_attempted'),('truncated','invalid','not_attempted'),
    ('header','invalid','not_attempted'),('html','invalid','not_attempted'),
    ('empty','invalid','not_attempted'),('recovery','accessible_with_warnings','present')])
def test_actual_validation_matrix(mode,structure,text_status):
    from test_pdf_classification import pdf
    import re,hashlib
    data=pdf(['Google Ireland Limited','Invoice','Workspace']) if mode in ('text','recovery','truncated') else generated_pdf()
    if mode=='zero':data=generated_pdf(pages=0)
    if mode=='encrypted':data=generated_pdf(password='secret')
    if mode=='empty-password':data=generated_pdf(password='')
    if mode=='truncated':data=data[:len(data)//2]
    if mode=='header':data=b'%PDF-1.7\n'
    if mode=='html':data=b'<html>invoice</html>'
    if mode=='empty':data=b''
    if mode=='recovery':data=re.sub(rb'startxref\s+\d+',b'startxref\n0',data)
    result=pdf_text.inspect_pdf(data)
    assert result['structure']==structure
    assert result['text_status']==text_status
    assert result['sha256']==hashlib.sha256(data).hexdigest() and result['byte_count']==len(data)
    assert result['policy']==pdf_text.POLICY and result['parser_version']==pdf_text.PARSER_VERSION
    assert len(result['diagnostics'])<=16 and 'text' not in pdf_text.safe_details(result)
    if structure.startswith('accessible'):assert result['traversal_complete'] and result['page_count']==1
    if structure=='not_assessed':assert result['encrypted'] and result['reason']=='pdf_encrypted_unsupported'


def test_image_only_pdf_is_accessible_without_text():
    from pypdf.generic import DictionaryObject,NameObject,NumberObject,DecodedStreamObject
    writer=PdfWriter();page=writer.add_blank_page(width=100,height=100)
    image=DecodedStreamObject();image.set_data(bytes([255,0,0]))
    image.update({NameObject('/Type'):NameObject('/XObject'),NameObject('/Subtype'):NameObject('/Image'),
        NameObject('/Width'):NumberObject(1),NameObject('/Height'):NumberObject(1),
        NameObject('/ColorSpace'):NameObject('/DeviceRGB'),NameObject('/BitsPerComponent'):NumberObject(8)})
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/XObject'):DictionaryObject({NameObject('/Im1'):writer._add_object(image)})})
    stream=DecodedStreamObject();stream.set_data(b'q 100 0 0 100 0 0 cm /Im1 Do Q')
    page[NameObject('/Contents')]=writer._add_object(stream)
    out=BytesIO();writer.write(out)
    result=pdf_text.inspect_pdf(out.getvalue())
    assert result['structure']=='accessible' and result['text_status']=='none'


def test_recovery_admission_preserves_bytes_and_financial_flag(tmp_path):
    import re
    from test_pdf_classification import pdf
    data=re.sub(rb'startxref\s+\d+',b'startxref\n0',pdf(['Invoice','Example']))
    store=store_at(tmp_path);outcome=store.ingest(candidate(data))
    assert outcome.outcome=='review_required' and outcome.reason=='pdf_recovered_structure'
    doc=store.documents()[0]
    assert (store.root/doc.original_path).read_bytes()==data
    assert doc.metadata['verified'] is False
    assert outcome.details['pdf_validation']['diagnostic_count']>0
    assert 'text' not in outcome.details['pdf_validation']


def test_page_budget_and_text_budget_are_independent():
    too_many=pdf_text.inspect_pdf(generated_pdf(pages=1001))
    assert too_many['structure']=='inconclusive' and too_many['reason']=='pdf_validation_limit'
    assert not too_many['traversal_complete']
    bounded=pdf_text.inspect_pdf(generated_pdf(pages=31))
    assert bounded['structure']=='accessible' and bounded['page_count']==31
    assert bounded['text_status']=='limited' and bounded['traversal_complete']


def test_oversize_never_launches_worker(monkeypatch):
    monkeypatch.setattr(pdf_text,'run_worker',lambda *a:pytest.fail('oversize worker launched'))
    result=pdf_text.inspect_pdf(b'%PDF-'+b'x'*pdf_text.MAX_PDF_BYTES)
    assert result['structure']=='invalid'


@pytest.mark.parametrize('mutation',[{'sha256':'0'*64},{'policy':'fake'},{'parser_version':'fake'},
    {'byte_count':7},{'structure':'accessible','encrypted':True},{'text':'x'*(pdf_text.MAX_TEXT+1)}])
def test_mismatched_worker_assessment_fails_closed(monkeypatch,mutation):
    import json
    data=generated_pdf();good=pdf_text.inspect_pdf(data);good.update(mutation)
    monkeypatch.setattr(pdf_text,'run_worker',lambda *a:json.dumps(good).encode())
    result=pdf_text.inspect_pdf(data)
    assert result['structure']=='inconclusive' and result['reason']=='pdf_worker_failed'


def test_cache_binding_capacity_mutation_and_operation_scope(tmp_path,monkeypatch):
    store=store_at(tmp_path);original=pdf_text.inspect_pdf;calls=[]
    def inspect(data):calls.append(data);return original(data)
    monkeypatch.setattr(pdf_text,'inspect_pdf',inspect)
    data=generated_pdf()
    with store.pdf_operation():
        assessment=store.assess_pdf(data);assessment['structure']='invalid'
        first=store.ingest(candidate(data))
        again=store.ingest(candidate(data))
        assert len(calls)==1 and first.document_id==again.document_id and again.outcome=='duplicate'
        for i in range(17):
            from pdf_fixtures import valid_pdf
            store.assess_pdf(valid_pdf(str(i)))
        assert len(store._pdf_cache)==16
    assert not store._pdf_cache
    store.ingest(candidate(data));assert len(calls)==18


def test_transient_failures_are_not_cached(tmp_path,monkeypatch):
    store=store_at(tmp_path);data=generated_pdf();calls=[];original=pdf_text.inspect_pdf
    def inspect(content):
        calls.append(content)
        if len(calls)==1:
            result=pdf_text.base_assessment(content);result['reason']='pdf_validation_timeout';return result
        return original(content)
    monkeypatch.setattr(pdf_text,'inspect_pdf',inspect)
    with store.pdf_operation():
        with pytest.raises(pdf_text.PdfAdmissionError,match='pdf_validation_timeout'):store.ingest(candidate(data))
        assert store.ingest(candidate(data)).document_id
    assert len(calls)==2


def test_legacy_original_reads_rebuilds_exports_and_dedups_without_parser(tmp_path,monkeypatch):
    import hashlib,json
    store=store_at(tmp_path);outcome=store.ingest(candidate(generated_pdf()));doc=store.documents()[0]
    path=store.root/doc.original_path;old=b'%PDF-1.7 historical original'
    path.write_bytes(old);sidecar=path.parent/'metadata.json';raw=json.loads(sidecar.read_text())
    raw.update(sha256=hashlib.sha256(old).hexdigest(),byte_count=len(old));sidecar.write_text(json.dumps(raw))
    before=sidecar.read_bytes()
    monkeypatch.setattr(pdf_text,'inspect_pdf',lambda *a:pytest.fail('legacy parser invoked'))
    assert store.documents()[0].document_id==outcome.document_id
    store.index.rebuild(store.root)
    assert store.export_month('2026-10',[outcome.document_id])==[]
    assert store.ingest(candidate(old)).outcome=='duplicate'
    assert sidecar.read_bytes()==before and path.read_bytes()==old


def test_unexpected_parser_failure_is_inconclusive(monkeypatch):
    def fail(*a,**kw):raise RuntimeError('private document text')
    monkeypatch.setattr(pdf_text,'PdfReader',fail)
    result=pdf_text._assess(generated_pdf())
    assert result['structure']=='inconclusive' and result['reason']=='pdf_validation_error'
    assert 'private' not in repr(result)


def test_text_failure_does_not_invalidate_accessible_structure(monkeypatch):
    def fail(*a,**kw):raise RuntimeError('private')
    monkeypatch.setattr(pdf_text.PageObject,'extract_text',fail)
    result=pdf_text._assess(generated_pdf())
    assert result['structure']=='accessible' and result['text_status']=='failed'
    assert result['traversal_complete']


def test_diagnostic_capture_is_bounded_and_safe(monkeypatch):
    import logging
    original=pdf_text.PdfReader
    def reader(*a,**kw):
        for i in range(100):logging.getLogger('pypdf').warning('private account %s',i)
        return original(*a,**kw)
    monkeypatch.setattr(pdf_text,'PdfReader',reader)
    result=pdf_text._assess(generated_pdf())
    assert result['structure']=='accessible_with_warnings'
    assert result['diagnostic_count']==100 and result['diagnostics_truncated']
    assert result['diagnostics']==['pdf_parser_warning'] and 'private' not in repr(result)


@pytest.mark.parametrize('route',['manual','gmail','link','aws','azure','google_ads'])
@pytest.mark.parametrize('kind',['blank','invalid','encrypted'])
def test_source_parity(config_file,tmp_path,monkeypatch,route,kind):
    import json
    from goco.models.accounts.config import load_config
    from goco.models.documents.importer import import_file,ImportMetadata
    from goco.controller.runner import Runner
    from goco.models import CollectRequest
    from test_gmail_pdf_search import FakeGmail,gmail_account,raw_message,pdf_part,write_config
    data=generated_pdf(password='secret') if kind=='encrypted' else (b'%PDF-1.7\n' if kind=='invalid' else generated_pdf())
    valid=kind=='blank'
    if route=='manual':
        config=load_config(config_file);store=DocumentStore(config.storage_root,Index(config.state_dir/'index.sqlite3'))
        source=tmp_path/'Invoice.pdf';source.write_bytes(data)
        if valid:assert import_file(source,ImportMetadata(config.account('sample'),'invoice'),store).document_id
        else:
            with pytest.raises(pdf_text.PdfAdmissionError):import_file(source,ImportMetadata(config.account('sample'),'invoice'),store)
        assert source.read_bytes()==data
    else:
        if route=='link':
            from test_gmail_links import FakeFetcher,FIGMA,link_runner
            from goco.models.integrations.download import FetchedDocument
            runner,store=link_runner(config_file,FakeGmail([FIGMA]),FakeFetcher(FetchedDocument(data,'Invoice.pdf',0)))
            request=CollectRequest('2026-10',('figma',))
        elif route=='gmail':
            write_config(config_file,[gmail_account('google','Google')]);config=load_config(config_file)
            raw=raw_message('m','colleague@example.test','Google invoice',[pdf_part('Google-invoice.pdf',data)])
            store=DocumentStore(config.storage_root,Index(config.state_dir/'index.sqlite3'))
            runner=Runner(config,{'mail':FakeGmail([raw])},store);request=CollectRequest('2026-10',('google',))
        else:
            raw=json.loads(config_file.read_text());a=raw['accounts'][0];a['collection']=route
            if route=='aws':a.update(aws_profile='test',aws_account_id='123456789012')
            if route=='azure':a.update(azure_billing_account='test-account',azure_billing_profile='test-profile')
            if route=='google_ads':a.update(google_ads_customer_id='1234567890',google_ads_billing_setup_id='1234567890123456')
            config_file.write_text(json.dumps(raw));config=load_config(config_file)
            from importlib import import_module
            adapter=import_module('goco.models.integrations.vendors.'+route)
            monkeypatch.setattr(adapter,'collect',lambda *a:iter([candidate(data,route)]))
            store=DocumentStore(config.storage_root,Index(config.state_dir/'index.sqlite3'))
            runner=Runner(config,{},store);request=CollectRequest('2026-10',('sample',))
        summary=runner.collect(request)
        if valid:
            assert any(o['document_id'] for o in summary.outcomes)
            assert not any(o['outcome']=='failed' for o in summary.outcomes)
        else:
            assert all(not o['document_id'] for o in summary.outcomes)
            reason='pdf_encrypted_unsupported' if kind=='encrypted' else 'pdf_invalid_structure'
            bad=next(o for o in summary.outcomes if o['reason']==reason)
            assert bad['outcome']=='review_required' and bad['review_id']
            assert 'text' not in bad['details']['pdf_validation']
        if route in ('gmail','link'):assert summary.coverage[0]['success']==valid
        else:assert summary.coverage==[]
    docs=store.documents();assert len(docs)==int(valid)
    if valid:assert (store.root/docs[0].original_path).read_bytes()==data


def test_gmail_classification_and_gate_share_one_parse(config_file,monkeypatch):
    from goco.controller.runner import Runner
    from goco.models import CollectRequest
    from test_gmail_pdf_search import FakeGmail,gmail_account,raw_message,pdf_part,write_config,load
    write_config(config_file,[gmail_account('google','Google')]);config=load(config_file)
    data=generated_pdf();raw=raw_message('m','colleague@example.test','Google invoice',[pdf_part('Google-invoice.pdf',data)])
    store=DocumentStore(config.storage_root,Index(config.state_dir/'index.sqlite3'));calls=[];original=pdf_text.inspect_pdf
    def inspect(data):calls.append(data);return original(data)
    monkeypatch.setattr(pdf_text,'inspect_pdf',inspect)
    summary=Runner(config,{'mail':FakeGmail([raw])},store).collect(CollectRequest('2026-10',('google',)))
    assert len(calls)==1 and len(store.documents())==1
    assert not store._pdf_cache


def test_structural_review_counts_are_separate_from_metadata_review(tmp_path):
    import re
    from dataclasses import asdict
    from goco.models import RunSummary,InvoiceMetadata
    data=re.sub(rb'startxref\s+\d+',b'startxref\n0',generated_pdf())
    store=store_at(tmp_path)
    outcome=store.ingest(replace(candidate(data),metadata=InvoiceMetadata(verified=True)))
    summary=RunSummary('r','start','end',[asdict(outcome)],[],account_ids=['sample'])
    row=summary.account_results[0]
    assert row['saved']==1 and row['structural_review']==1 and row['metadata_review']==0 and row['review']==0
    assert store.documents()[0].metadata['verified'] is True


@pytest.mark.parametrize('phase',['reader','text'])
def test_memory_failure_is_not_an_accessible_pdf(monkeypatch,phase):
    def fail(*a,**kw):raise MemoryError()
    if phase=='reader':monkeypatch.setattr(pdf_text,'PdfReader',fail)
    else:monkeypatch.setattr(pdf_text.PageObject,'extract_text',fail)
    result=pdf_text._assess(generated_pdf())
    assert result['structure']=='inconclusive' and result['reason']=='pdf_validation_limit'
    assert result['processing']=='failed'


@pytest.mark.parametrize('kind,expected_exit,expected_outcome',[('timeout',1,'failed'),('invalid',0,'review_required')])
def test_cli_preserves_exit_contract_and_run_failure_visibility(config_file,monkeypatch,capsys,kind,expected_exit,expected_outcome):
    import json
    import goco.controller.runner as module
    from goco.view.cli import main
    from test_gmail_pdf_search import FakeGmail,gmail_account,raw_message,pdf_part,write_config
    write_config(config_file,[gmail_account('google','Google')])
    data=generated_pdf() if kind=='timeout' else b'%PDF-1.7\n'
    raw=raw_message('m','forwarder@example.test','Google invoice',[pdf_part('Google-invoice.pdf',data)])
    monkeypatch.setattr(module,'make_client',lambda *a:FakeGmail([raw]))
    if kind=='timeout':
        def timeout(content):
            result=pdf_text.base_assessment(content);result['reason']='pdf_validation_timeout';return result
        monkeypatch.setattr(pdf_text,'inspect_pdf',timeout)
    code=main(['--config',str(config_file),'collect','--month','2026-10','--all','--format','json'])
    assert code==expected_exit
    report=json.loads(capsys.readouterr().out)
    assert report['outcomes'][0]['outcome']==expected_outcome and not report['outcomes'][0]['document_id']
    assert not report['coverage'][0]['success'] and report['accounts'][0]['saved']==0
    assert report['outcomes'][0]['review_id']
