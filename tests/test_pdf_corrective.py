"""Blocking A2-R regressions: attribution, lifecycle, total IPC and late warnings."""
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from datetime import date
import ctypes as c
from ctypes import wintypes as w
import json,os,subprocess,sys
from types import SimpleNamespace
import pytest
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
from goco.models.documents import pdf_text,pdf_process
from goco.models import CollectRequest,InvoiceMetadata,RunSummary,DocumentCandidate,SourceRef
from goco.models.persistence.storage import DocumentStore
from goco.models.persistence.index import Index
from test_pdf_validation import generated_pdf


@pytest.mark.parametrize('reason',['pdf_invalid_structure','pdf_validation_timeout','pdf_worker_failed'])
@pytest.mark.parametrize('selected,reverse',[(('google','microsoft','unrelated'),False),(('microsoft','unrelated'),False),(('google','microsoft','unrelated'),True)])
def test_ambiguous_pdf_failure_has_no_owned_account_and_no_false_missing(config_file,monkeypatch,reason,selected,reverse):
    from goco.controller.runner import Runner
    from test_gmail_pdf_search import FakeGmail,gmail_account,raw_message,pdf_part,write_config,load
    from test_expectations import obligation
    from goco.models.reporting.expectations import evaluate
    accounts=[gmail_account('google','Google'),gmail_account('microsoft','Microsoft'),gmail_account('unrelated','Unrelated')]
    if reverse:accounts.reverse()
    write_config(config_file,accounts);config=load(config_file)
    def failure(content):
        r=pdf_text.base_assessment(content);r['reason']=reason
        if reason=='pdf_invalid_structure':r.update(structure='invalid',processing='completed')
        return r
    monkeypatch.setattr(pdf_text,'inspect_pdf',failure)
    raw=raw_message('m','forwarder@example.test','Google Microsoft invoice',[pdf_part('Google-Microsoft-invoice.pdf',b'%PDF-1.7\n')])
    store=DocumentStore(config.storage_root,Index(config.state_dir/'index.sqlite3'))
    summary=Runner(config,{'mail':FakeGmail([raw])},store).collect(CollectRequest('2026-10',selected))
    failures=[o for o in summary.outcomes if o['reason']==reason]
    assert len(failures)==1 and failures[0]['account_id']=='' and failures[0]['review_id']
    assert set(failures[0]['details']['candidate_account_ids'])=={'google','microsoft'}
    assert not failures[0]['document_id'] and not store.documents()
    assert failures[0]['outcome']==('review_required' if reason=='pdf_invalid_structure' else 'failed')
    coverage={r['account_id']:r['success'] for r in summary.coverage}
    assert coverage=={a:(a=='unrelated') for a in selected}
    assert sum(summary.counts.values())==1
    for a in selected:
        row=next(r for r in summary.account_results if r['account_id']==a)
        assert row['saved']==0
        if a!='unrelated':
            e=obligation();e['account_id']=a;e.update(discovery_start='2026-10-01',discovery_end='2026-11-01')
            result=evaluate([e],[],date(2026,12,15),summary.coverage)[0]
            assert result['status']=='unknown' and result['coverage_incomplete']


@pytest.mark.parametrize('value',[[],{},None])
def test_wrong_type_ipc_reason_is_controlled(monkeypatch,value):
    data=generated_pdf();real=pdf_text.inspect_pdf(data);real['reason']=value
    monkeypatch.setattr(pdf_text,'run_worker',lambda *a:json.dumps(real).encode())
    r=pdf_text.inspect_pdf(data)
    assert r['structure']=='inconclusive' and r['reason']=='pdf_worker_failed'


def late_warning_pdf():
    writer=PdfWriter();page=writer.add_blank_page(width=100,height=100)
    font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica'),NameObject('/Encoding'):NameObject('/UnsupportedEncoding')})
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
    stream=DecodedStreamObject();stream.set_data(b'BT /F1 12 Tf 10 50 Td (Invoice) Tj ET');page[NameObject('/Contents')]=writer._add_object(stream)
    out=BytesIO();writer.write(out);return out.getvalue()


@pytest.mark.parametrize('verified',[True,False])
def test_actual_extraction_warning_is_visible_structural_review(tmp_path,capsys,verified):
    from goco.view.cli import _render_collection
    from goco.view.diagnostics import pdf_problem_lines
    data=late_warning_pdf();r=pdf_text.inspect_pdf(data)
    assert r['structure']=='accessible_with_warnings' and r['text_status']=='present'
    assert r['diagnostic_count']>0 and r['reason']=='pdf_recovered_structure'
    store=DocumentStore(tmp_path/'documents',Index(tmp_path/'state/index.sqlite3'))
    candidate=DocumentCandidate('sample','sample','invoice','Invoice.pdf',data,SourceRef('manual','synthetic'),InvoiceMetadata(issue_date='2026-10-12',period_start='2026-10-01',period_end='2026-10-31',verified=verified))
    outcome=store.ingest(candidate)
    assert outcome.outcome=='review_required' and outcome.reason=='pdf_recovered_structure'
    doc=store.documents()[0];assert (store.root/doc.original_path).read_bytes()==data
    assert doc.metadata['verified'] is verified
    summary=RunSummary('r','start','end',[asdict(outcome)],[],account_ids=['sample']);row=summary.account_results[0]
    assert row['structural_review']==1 and row['metadata_review']==int(not verified) and row['saved']==1
    _render_collection(summary,SimpleNamespace(format='text'))
    assert 'structural review=1' in capsys.readouterr().out
    assert 'manuell prüfen' in '\n'.join(pdf_problem_lines(summary.outcomes))


@pytest.mark.skipif(os.name!='nt',reason='Windows lifecycle')
def test_setup_allocation_failure_cannot_leave_suspended_process(monkeypatch):
    launched=[];original=subprocess.Popen
    def launch(*a,**kw):
        p=original(*a,**kw);launched.append(p);return p
    try:
        monkeypatch.setattr(subprocess,'Popen',launch)
        monkeypatch.setattr(pdf_process.queue,'Queue',lambda *a,**kw:(_ for _ in ()).throw(MemoryError()))
        with pytest.raises(MemoryError):pdf_process.run_worker([sys.executable,'-I','-c','import time;time.sleep(60)'],b'x',1)
        assert all(p.poll() is not None for p in launched)
    finally:
        for p in launched:
            if p.poll() is None:p.kill();p.wait()
            p.stdin.close();p.stdout.close()


@pytest.mark.skipif(os.name!='nt',reason='Windows lifecycle')
def test_cancellation_during_legacy_guard_assignment_closes_job(monkeypatch):
    from goco.models.documents import pdf_guard as g
    handles=[];create=g.k.CreateJobObjectW
    def tracked(*a):
        h=create(*a);handles.append(h);return h
    try:
        monkeypatch.setattr(g.k,'CreateJobObjectW',tracked)
        monkeypatch.setattr(g.k,'AssignProcessToJobObject',lambda *a:(_ for _ in ()).throw(KeyboardInterrupt()))
        with pytest.raises(KeyboardInterrupt):g.guard(SimpleNamespace(_handle=int(g.k.GetCurrentProcess())))
        g.k.GetHandleInformation.argtypes=[w.HANDLE,c.POINTER(w.DWORD)];g.k.GetHandleInformation.restype=w.BOOL
        flags=w.DWORD();assert not g.k.GetHandleInformation(handles[0],c.byref(flags))
    finally:
        for h in handles:
            flags=w.DWORD()
            if g.k.GetHandleInformation(h,c.byref(flags)):g.close(h)


@pytest.mark.skipif(os.name!='nt',reason='Windows lifecycle')
@pytest.mark.parametrize('boundary',['native_return','before_resume','running_descendant'])
def test_parent_death_at_process_creation_boundary_cannot_orphan(tmp_path,boundary):
    from goco.models.documents import pdf_guard as g
    marker=tmp_path/'descendant.pid'
    worker="import os,time;from pathlib import Path;Path("+repr(str(marker))+ ").write_text(str(os.getpid()));time.sleep(60)"
    program="""from goco.models.documents import pdf_process as p,pdf_guard as g
import os,sys,ctypes as c,json,time
from pathlib import Path
boundary=BOUNDARY
marker=Path(MARKER)
if hasattr(g,'GuardedProcess'):
 if boundary=='native_return':
  original=g.k.CreateProcessW
  def create(*a):
   result=original(*a)
   if result:print(json.dumps([c.cast(a[-1],c.POINTER(g.PROCESS_INFORMATION)).contents.dwProcessId]),flush=True)
   os._exit(91)
  g.k.CreateProcessW=create
 else:
  original=g.resume
  def resume(child):
   ids=[child.pid]
   if boundary=='running_descendant':
    original(child)
    end=time.monotonic()+5
    while not marker.exists() and time.monotonic()<end:time.sleep(.01)
    if not marker.exists():raise RuntimeError('descendant not ready')
    ids.append(int(marker.read_text()))
   print(json.dumps(ids),flush=True);os._exit(91)
  g.resume=resume
else:
 def die(child):
  print(json.dumps([child.pid]),flush=True);os._exit(91)
 g.guard=die
p.run_worker([sys.executable,'-I','-c',WORKER],b'x',10)
""".replace('BOUNDARY',repr(boundary)).replace('MARKER',repr(str(marker))).replace('WORKER',repr(worker))
    parent=subprocess.Popen([sys.executable,'-I','-c',program],stdout=subprocess.PIPE)
    try:ids=json.loads(parent.stdout.readline());parent.wait(timeout=10)
    finally:parent.stdout.close()
    g.k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];g.k.OpenProcess.restype=w.HANDLE
    g.k.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD];g.k.WaitForSingleObject.restype=w.DWORD
    g.k.TerminateProcess.argtypes=[w.HANDLE,w.UINT];g.k.TerminateProcess.restype=w.BOOL
    for pid in ids:
        h=g.k.OpenProcess(0x100000|1,False,pid)
        try:assert not h or g.k.WaitForSingleObject(h,1000)==0
        finally:
            if h:
                if g.k.WaitForSingleObject(h,0)==258:g.k.TerminateProcess(h,92);g.k.WaitForSingleObject(h,5000)
                g.close(h)


@pytest.fixture(scope='module')
def real_response():
    data=generated_pdf();response=pdf_text.inspect_pdf(data)
    assert response['structure']=='accessible'
    return data,response


@pytest.mark.parametrize('field,value',[
    ('reason',[]),('reason',{}),('reason',None),('structure',[]),('text_status',{}),('processing',None),
    ('protocol_version',True),('byte_count',True),('byte_count','1'),('page_count',True),('page_count',-1),
    ('encrypted',0),('traversal_complete',1),('diagnostic_count',True),('diagnostic_count',-1),
    ('diagnostics',{}),('diagnostics',[{}]),('diagnostics',['unknown']),
    ('diagnostics_truncated',1),('limits',[]),('limits',{'input_bytes':True}),
    ('parser',{}),('parser','other'),('parser_version','stale'),('policy','stale'),('sha256','0'*64),
    ('text',[]),('text','x'*(pdf_text.MAX_TEXT+1)),('protocol_version',2),
])
def test_all_wrong_type_and_mismatched_response_fields_fail_closed(monkeypatch,real_response,field,value):
    from copy import deepcopy
    data,real=real_response;r=deepcopy(real);r[field]=value
    monkeypatch.setattr(pdf_text,'run_worker',lambda *a:json.dumps(r).encode())
    result=pdf_text.inspect_pdf(data)
    assert result['structure']=='inconclusive' and result['reason']=='pdf_worker_failed'


@pytest.mark.parametrize('changes',[
    {'processing':'failed'}, {'encrypted':True}, {'traversal_complete':False}, {'page_count':0},
    {'text_status':'present','text':''}, {'text_status':'none','text':'Invoice'},
    {'structure':'accessible_with_warnings','reason':'pdf_recovered_structure'},
    {'structure':'empty','reason':'pdf_no_pages'},
    {'structure':'not_assessed','reason':'pdf_encrypted_unsupported'},
    {'structure':'inconclusive','reason':'pdf_validation_error','processing':'failed'},
    {'diagnostics':['pdf_parser_warning'],'diagnostic_count':0},
    {'diagnostic_count':17,'diagnostics':['pdf_parser_warning'],'diagnostics_truncated':False},
    {'diagnostics':['pdf_parser_warning','pdf_parser_warning'],'diagnostic_count':2},
])
def test_inconsistent_response_states_fail_closed(monkeypatch,real_response,changes):
    from copy import deepcopy
    data,real=real_response;r=deepcopy(real);r.update(changes)
    monkeypatch.setattr(pdf_text,'run_worker',lambda *a:json.dumps(r).encode())
    result=pdf_text.inspect_pdf(data)
    assert result['structure']=='inconclusive' and result['reason']=='pdf_worker_failed'


@pytest.mark.parametrize('payload',[b'null',b'[]',b'1',b'{}',b'"text"',b'\xff',b'{',b'['*2000+b'0'+b']'*2000])
def test_malformed_root_or_encoding_is_controlled(monkeypatch,real_response,payload):
    data,_=real_response
    monkeypatch.setattr(pdf_text,'run_worker',lambda *a:payload)
    result=pdf_text.inspect_pdf(data)
    assert result['structure']=='inconclusive' and result['reason']=='pdf_worker_failed'


def test_missing_fields_and_invalid_nested_limit_types(monkeypatch,real_response):
    from copy import deepcopy
    data,real=real_response
    mutations=[]
    for key in real:
        r=deepcopy(real);del r[key];mutations.append(r)
    for value in (None,False,[],{},'100'):
        r=deepcopy(real);r['limits']['text_pages']=value;mutations.append(r)
    for r in mutations:
        monkeypatch.setattr(pdf_text,'run_worker',lambda *a,r=r:json.dumps(r).encode())
        assert pdf_text.inspect_pdf(data)['reason']=='pdf_worker_failed'


def test_ipc_cancellation_is_propagated(monkeypatch,real_response):
    data,_=real_response
    def interrupt(*a):raise KeyboardInterrupt
    monkeypatch.setattr(pdf_text,'run_worker',interrupt)
    with pytest.raises(KeyboardInterrupt):pdf_text.inspect_pdf(data)


@pytest.mark.parametrize('names,selected,expected_owner,affected',[
    ('Google Microsoft',('google','microsoft','unrelated'),'',{'google','microsoft'}),
    ('Google',('google','microsoft','unrelated'),'google',{'google'}),
    ('',('google','microsoft','unrelated'),'',{'google','microsoft','unrelated'}),
    ('Google Microsoft',('microsoft','unrelated'),'',{'microsoft'}),
])
def test_multiple_source_failures_are_counted_once_each_and_archive_evidence_still_satisfies(config_file,monkeypatch,names,selected,expected_owner,affected):
    from goco.controller.runner import Runner
    from test_gmail_pdf_search import FakeGmail,gmail_account,raw_message,pdf_part,write_config,load
    from test_expectations import obligation
    from goco.models.reporting.expectations import evaluate
    write_config(config_file,[gmail_account('google','Google'),gmail_account('microsoft','Microsoft'),gmail_account('unrelated','Unrelated')]);config=load(config_file)
    store=DocumentStore(config.storage_root,Index(config.state_dir/'index.sqlite3'))
    original=store.ingest(DocumentCandidate('microsoft','microsoft','invoice','old.pdf',generated_pdf(),SourceRef('manual','verified'),InvoiceMetadata(period_start='2026-10-01',period_end='2026-10-31',verified=True)))
    raw=raw_message('m','forwarder@example.test',names+' invoice',[pdf_part(names+'-invoice-1.pdf',b'%PDF-1.7\n'),pdf_part(names+'-invoice-2.pdf',b'%PDF-1.7\n')])
    summary=Runner(config,{'mail':FakeGmail([raw])},store).collect(CollectRequest('2026-10',selected))
    bad=[x for x in summary.outcomes if x['reason']=='pdf_invalid_structure']
    assert len(bad)==2 and len({x['review_id'] for x in bad})==2
    assert all(x['account_id']==expected_owner and not x['document_id'] for x in bad)
    assert len(store.documents())==1 and all(r['saved']==0 for r in summary.account_results)
    assert {x['account_id'] for x in summary.coverage if not x['success']}==affected
    e=obligation();e['account_id']='microsoft';e.update(discovery_start='2026-10-01',discovery_end='2026-11-01')
    result=evaluate([e],store.documents(),date(2026,12,15),summary.coverage)[0]
    assert result['status']=='satisfied' and result['document_ids']==[original.document_id]


def handle_count():
    import gc
    from goco.models.documents import pdf_guard as g
    gc.collect();subprocess._cleanup();n=w.DWORD()
    g.k.GetProcessHandleCount.argtypes=[w.HANDLE,c.POINTER(w.DWORD)];g.k.GetProcessHandleCount.restype=w.BOOL
    assert g.k.GetProcessHandleCount(g.k.GetCurrentProcess(),c.byref(n))
    return n.value


@pytest.mark.skipif(os.name!='nt',reason='Windows lifecycle')
@pytest.mark.parametrize('phase',['job','attributes','create','resume','pipe','buffer','thread1','thread2'])
@pytest.mark.parametrize('interrupt',[False,True])
def test_initialization_failure_and_cancellation_release_all_resources(monkeypatch,phase,interrupt):
    from goco.models.documents import pdf_guard as g
    from pdf_process_spy import record_processes
    launched=record_processes(monkeypatch);before=handle_count();calls=[]
    error=KeyboardInterrupt if interrupt else OSError
    def fail(*a,**kw):raise error('controlled setup fault')
    if phase=='job':monkeypatch.setattr(g.k,'SetInformationJobObject',fail)
    if phase=='attributes':monkeypatch.setattr(g.k,'UpdateProcThreadAttribute',fail)
    if phase=='create':
        original=g.k.CreateProcessW
        def create(*a):
            value=original(*a)
            if value:raise error('created but caller interrupted')
            return value
        monkeypatch.setattr(g.k,'CreateProcessW',create)
    if phase=='resume':monkeypatch.setattr(g,'resume',fail)
    if phase=='pipe':
        original=g.os.pipe
        def pipe():
            calls.append(1)
            if len(calls)==2:raise error('pipe setup')
            return original()
        monkeypatch.setattr(g.os,'pipe',pipe)
    if phase=='buffer':monkeypatch.setattr(g.c,'create_string_buffer',fail)
    if phase.startswith('thread'):
        original=pdf_process.threading.Thread.start
        def start(thread):
            calls.append(1)
            if len(calls)==int(phase[-1]):raise error('thread startup')
            return original(thread)
        monkeypatch.setattr(pdf_process.threading.Thread,'start',start)
    with pytest.raises(error):pdf_process.run_worker([sys.executable,'-I','-c','import sys;sys.stdin.buffer.read();print("ok")'],b'x',3)
    assert all(p._info.hProcess is None and p.job is None for p in launched)
    assert handle_count()<=before


@pytest.mark.skipif(os.name!='nt',reason='Windows lifecycle')
@pytest.mark.parametrize('operation',['CreateJobObjectW','SetInformationJobObject','InitializeProcThreadAttributeList','UpdateProcThreadAttribute','CreateProcessW','ResumeThread'])
def test_native_false_returns_are_closed(monkeypatch,operation):
    from goco.models.documents import pdf_guard as g
    before=handle_count()
    value=0xFFFFFFFF if operation=='ResumeThread' else 0
    monkeypatch.setattr(g.k,operation,lambda *a:value)
    with pytest.raises(OSError):pdf_process.run_worker([sys.executable,'-I','-c','print("never")'],b'x',3)
    assert handle_count()<=before


@pytest.mark.skipif(os.name!='nt',reason='Windows lifecycle')
def test_atomic_guard_precedes_execution_and_repeated_pipe_lifecycle_is_bounded(tmp_path,monkeypatch):
    from goco.models.documents import pdf_guard as g
    marker=tmp_path/'executed';original=g.k.CreateProcessW;checks=[]
    def create(*a):
        result=original(*a)
        if result:
            info=c.cast(a[-1],c.POINTER(g.PROCESS_INFORMATION)).contents
            assert not marker.exists()
            owner=next(p for p in launched if p.pid==info.dwProcessId)
            member=w.BOOL();assert g.k.IsProcessInJob(info.hProcess,owner.job,c.byref(member)) and member.value
            checks.append(True)
        return result
    from pdf_process_spy import record_processes
    launched=record_processes(monkeypatch);before=handle_count()
    monkeypatch.setattr(g.k,'CreateProcessW',create)
    program='from pathlib import Path;import sys;Path('+repr(str(marker))+').touch();sys.stdin.buffer.read();print("ok")'
    assert pdf_process.run_worker([sys.executable,'-I','-c',program],b'x',3).strip()==b'ok'
    assert marker.exists() and checks==[True]
    monkeypatch.setattr(g.k,'CreateProcessW',original)
    for _ in range(10):
        program="import sys;sys.stdin.buffer.read();sys.stderr.buffer.write(b'x'*(3*1024*1024));print('ok')"
        assert pdf_process.run_worker([sys.executable,'-I','-c',program],b'x',3).strip()==b'ok'
    assert all(p.poll() is not None and p._info.hProcess is None for p in launched)
    assert handle_count()<=before


@pytest.mark.parametrize('payload',[None,123,{},[],b'x'*(2*1024*1024+1)])
def test_invalid_transport_envelope_is_controlled(monkeypatch,real_response,payload):
    data,_=real_response
    monkeypatch.setattr(pdf_text,'run_worker',lambda *a:payload)
    result=pdf_text.inspect_pdf(data)
    assert result['structure']=='inconclusive' and result['reason']=='pdf_worker_failed'


@pytest.mark.skipif(os.name!='nt',reason='Windows lifecycle')
def test_memory_denial_is_observed_inside_the_actual_guarded_worker():
    program="""import sys
sys.stdin.buffer.read()
try:
 value=bytearray(600*1024*1024)
 print('unexpected_allocation')
except MemoryError:
 print('memory_denied')
"""
    assert pdf_process.run_worker([sys.executable,'-I','-c',program],b'x',5).strip()==b'memory_denied'


@pytest.mark.skipif(os.name!='nt',reason='Windows lifecycle')
def test_atomic_creation_with_explicit_outer_job_is_compatible():
    program="""from goco.models.documents import pdf_guard as g,pdf_process as p
import sys,ctypes as c
from ctypes import wintypes as w
outer=g.k.CreateJobObjectW(None,None)
try:
 assert g.k.AssignProcessToJobObject(outer,g.k.GetCurrentProcess())
 member=w.BOOL();assert g.k.IsProcessInJob(g.k.GetCurrentProcess(),outer,c.byref(member)) and member.value
 result=p.run_worker([sys.executable,'-I','-c','import sys;sys.stdin.buffer.read();print("nested_ok")'],b'x',5)
 assert result.strip()==b'nested_ok'
 print('nested_ok')
finally:g.close(outer)
"""
    result=subprocess.run([sys.executable,'-I','-c',program],capture_output=True,timeout=10)
    assert result.returncode==0 and result.stdout.strip()==b'nested_ok'


@pytest.mark.parametrize('failure',[MemoryError,OSError])
def test_parent_initialization_resource_failure_has_typed_outcome(monkeypatch,real_response,failure):
    data,_=real_response
    def fail(*a):raise failure('setup resource failure')
    monkeypatch.setattr(pdf_text,'run_worker',fail)
    result=pdf_text.inspect_pdf(data)
    assert result['structure']=='inconclusive' and result['processing']=='failed'
    assert result['reason']==('pdf_validation_limit' if failure is MemoryError else 'pdf_worker_failed')
