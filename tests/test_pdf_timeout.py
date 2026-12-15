"""PDF extraction is isolated and bounded on Windows and macOS."""
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest
from goco.models.documents import pdf_text

def test_real_hanging_worker_is_killed_and_reaped(monkeypatch, tmp_path):
    pid_file = tmp_path / 'worker.pid'
    program = "import os,time;from pathlib import Path;Path(" + repr(str(pid_file)) + ").write_text(str(os.getpid()));time.sleep(60)"
    monkeypatch.setattr(pdf_text, '_worker_command', lambda: [sys.executable, '-I', '-c', program])
    from pdf_process_spy import record_processes
    launched=record_processes(monkeypatch)
    started = time.monotonic()
    with pytest.raises(pdf_text.PdfTextError, match='pdf_text_timeout'):
        pdf_text.extract_pdf_text(b'%PDF-test', timeout=1.5)
    assert time.monotonic()-started < 8
    assert len(launched)==1 and launched[0].poll() is not None

def test_real_worker_extracts_a_valid_pdf():
    from test_pdf_classification import pdf
    assert 'Google Ireland Limited' in pdf_text.extract_pdf_text(
        pdf(['Google Ireland Limited','Invoice','Workspace']), timeout=10)

def test_worker_failure_is_reported(monkeypatch):
    monkeypatch.setattr(pdf_text, '_worker_command', lambda: [sys.executable,'-I','-c','raise SystemExit(2)'])
    with pytest.raises(pdf_text.PdfTextError, match='pdf_text_worker_failed'):
        pdf_text.extract_pdf_text(b'%PDF-test')

def test_one_timeout_does_not_hide_the_next_invoice(config_file, monkeypatch):
    from goco.controller.runner import Runner
    from goco.models import CollectRequest
    from goco.models.persistence.storage import DocumentStore
    from goco.models.persistence.index import Index
    from goco.models.integrations.mail import pdf_classification
    from test_gmail_pdf_search import FakeGmail, gmail_account, raw_message, pdf_part, write_config, load
    from test_pdf_classification import pdf
    write_config(config_file, [gmail_account('google','Google')])
    config=load(config_file)
    content=pdf(['Google Ireland Limited','Invoice','Account charges'])
    raw=raw_message('m','Google <billing@google.com>','Invoice',[
        pdf_part('Invoice-slow.pdf',b'%PDF-slow'),pdf_part('Invoice-good.pdf',content)])
    original=pdf_text.inspect_pdf
    def extract(content):
        if content==b'%PDF-slow':
            result=pdf_text.base_assessment(content);result['reason']='pdf_validation_timeout';return result
        return original(content)
    monkeypatch.setattr(pdf_text,'inspect_pdf',extract)
    store=DocumentStore(config.storage_root,Index(config.state_dir/'index.sqlite3'))
    summary=Runner(config,{'mail':FakeGmail([raw])},store).collect(CollectRequest('2026-10',('google',)))
    assert len(store.documents())==1
    timeout=next(row for row in summary.outcomes if row['reason']=='pdf_validation_timeout')
    assert timeout['outcome']=='failed' and timeout['review_id']
    assert timeout['details']['filename']=='Invoice-slow.pdf'
    assert sum(row['outcome']=='failed' for row in summary.outcomes)==1
    assert summary.coverage[0]['success'] is False


def test_timeout_details_have_a_readable_reason_and_message_reference():
    from goco.view.diagnostics import pdf_problem_lines
    item=dict(account_id='google',outcome='review_required',reason='pdf_text_timeout',
              details=dict(filename='Invoice-slow.pdf',message_id='message1',mailbox_address='check@example.org'))
    text=chr(10).join(pdf_problem_lines([item],{'google':'Google'}))
    assert 'Invoice-slow.pdf' in text and '10 Sekunden' in text and '#all/message1' in text

def test_user_interrupt_kills_worker_and_is_propagated(monkeypatch):
    from goco.models.documents import pdf_process
    from pdf_process_spy import record_processes
    launched=record_processes(monkeypatch)
    def interrupt(*args,**kwargs):raise KeyboardInterrupt
    monkeypatch.setattr(pdf_process.queue.Queue,'get',interrupt)
    with pytest.raises(KeyboardInterrupt):
        pdf_text.extract_pdf_text(b'%PDF-test')
    assert launched and launched[0].poll() is not None


def test_linked_pdf_timeout_is_returned_as_a_review_decision(monkeypatch):
    from goco.models import DocumentCandidate,SourceRef
    from goco.models.integrations.mail import pdf_classification
    from goco.models.integrations.mail.mime import normalize_message
    from test_gmail_pdf_search import gmail_account,raw_message
    def timeout(content):
        raise pdf_text.PdfTextError('pdf_text_timeout')
    monkeypatch.setattr(pdf_classification,'extract_pdf_text',timeout)
    candidate=DocumentCandidate('google','google','invoice','Invoice.pdf',b'%PDF-test',
                                SourceRef('gmail_link','link1'))
    message=normalize_message(raw_message('m','Google <billing@google.com>','Invoice',[]))
    result,decision=pdf_classification.classify_candidate(candidate,message,[gmail_account('google','Google')])
    assert result==candidate and decision.reason=='pdf_text_timeout'
