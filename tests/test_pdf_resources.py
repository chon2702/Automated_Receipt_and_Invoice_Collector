"""Real process/pipe and Windows Job Object acceptance, without production artifacts."""
import json
import os
import subprocess
import sys
import time
import pytest
from goco.models.documents import pdf_text,pdf_process
from test_pdf_validation import generated_pdf
from pdf_process_spy import record_processes


def command(program):
    return [sys.executable,'-I','-c','import sys; sys.stdin.buffer.read(1); '+program]


@pytest.mark.parametrize('program',[
    "raise SystemExit(2)","print('not json')",
    "sys.stdout.buffer.write(b'x'*(3*1024*1024));sys.stdout.buffer.flush();import time;time.sleep(60)"])
def test_bad_worker_output_and_exit_are_inconclusive(monkeypatch,program):
    launched=record_processes(monkeypatch)
    monkeypatch.setattr(pdf_text,'_worker_command',lambda:command(program))
    result=pdf_text.inspect_pdf(generated_pdf(),timeout=3)
    assert result['structure']=='inconclusive' and result['reason']=='pdf_worker_failed'
    assert launched and all(p.poll() is not None for p in launched)


def test_whole_lifecycle_deadline_and_reaping(monkeypatch):
    launched=record_processes(monkeypatch)
    monkeypatch.setattr(pdf_text,'_worker_command',lambda:command('import time;time.sleep(60)'))
    start=time.monotonic();result=pdf_text.inspect_pdf(generated_pdf(),timeout=.4)
    assert result['structure']=='inconclusive' and result['reason']=='pdf_validation_timeout'
    assert time.monotonic()-start<5 and launched[0].poll() is not None


def test_cancellation_reaps_actual_worker(monkeypatch):
    launched=record_processes(monkeypatch)
    def interrupt(*a,**kw):raise KeyboardInterrupt
    monkeypatch.setattr(pdf_process.queue.Queue,'get',interrupt)
    with pytest.raises(KeyboardInterrupt):pdf_process.run_worker(command('import time;time.sleep(60)'),b'x',10)
    assert launched[0].poll() is not None


@pytest.mark.skipif(os.name!='nt',reason='Windows Job Object contract')
def test_windows_guard_assignment_precedes_input_and_failure_is_closed(monkeypatch):
    from goco.models.documents import pdf_guard
    original=pdf_guard.resume;assigned=[]
    def resume(p):
        member=pdf_guard.w.BOOL()
        assert pdf_guard.k.IsProcessInJob(p._info.hProcess,p.job,pdf_guard.c.byref(member)) and member.value
        assigned.append(p.pid)
        from types import SimpleNamespace
        stream=p.stdin
        def write(data):
            assert p.pid in assigned
            return stream.write(data)
        p.stdin=SimpleNamespace(write=write,close=stream.close)
        return original(p)
    monkeypatch.setattr(pdf_guard,'resume',resume)
    assert pdf_text.inspect_pdf(generated_pdf())['structure']=='accessible'
    assert assigned
    def fail():raise OSError('guard unavailable')
    monkeypatch.setattr(pdf_guard,'create_job',fail)
    result=pdf_text.inspect_pdf(generated_pdf())
    assert result['structure']=='inconclusive' and result['reason']=='pdf_worker_failed'


@pytest.mark.skipif(os.name!='nt',reason='Windows Job Object contract')
def test_windows_512_mib_enforcement_and_hidden_launch(monkeypatch):
    from goco.models.documents import pdf_guard
    flags=[];original=pdf_guard.k.CreateProcessW
    def launch(*args):
        flags.append(args[5]);return original(*args)
    monkeypatch.setattr(pdf_guard.k,'CreateProcessW',launch)
    with pytest.raises(OSError):
        pdf_process.run_worker(command('x=bytearray(600*1024*1024)'),b'x',10)
    assert flags[0]&subprocess.CREATE_NO_WINDOW
    assert flags[0]&pdf_guard.CREATE_SUSPENDED and flags[0]&0x80000


@pytest.mark.skipif(os.name!='nt',reason='Windows Job Object contract')
def test_windows_nested_job_kill_on_close():
    from goco.models.documents import pdf_guard as g
    from ctypes import wintypes as w
    p=subprocess.Popen(command("import time;time.sleep(60);print('finished')"),stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    outer=g.k.CreateJobObjectW(None,None);inner=None
    try:
        assert g.k.AssignProcessToJobObject(outer,w.HANDLE(int(p._handle)))
        inner=g.guard(p);p.stdin.write(b'x');p.stdin.close();start=time.monotonic()
        g.close(inner);inner=None;p.wait(timeout=5)
        assert time.monotonic()-start<5 and p.stdout.read()==b''
    finally:
        if inner:g.close(inner)
        g.close(outer)
        if p.poll() is None:p.kill();p.wait()
        p.stdout.close()


@pytest.mark.skipif(os.name!='nt',reason='Windows Job Object contract')
def test_windows_parent_death_terminates_worker(tmp_path):
    from goco.models.documents import pdf_guard as g
    import ctypes as c
    from ctypes import wintypes as w
    marker=tmp_path/'finished'
    child="import time;from pathlib import Path;time.sleep(60);Path("+repr(str(marker))+").touch()"
    parent="from goco.models.documents import pdf_guard as g;import subprocess,sys,os;p=subprocess.Popen([sys.executable,'-I','-c',"+repr(child)+"],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);h=g.guard(p);print(p.pid,flush=True);os._exit(23)"
    p=subprocess.Popen([sys.executable,'-I','-c',parent],stdout=subprocess.PIPE)
    try:pid=int(p.stdout.readline());p.wait(timeout=5)
    finally:p.stdout.close()
    g.k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];g.k.OpenProcess.restype=w.HANDLE
    g.k.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD];g.k.WaitForSingleObject.restype=w.DWORD
    handle=g.k.OpenProcess(0x100000,False,pid)
    try:assert not handle or g.k.WaitForSingleObject(handle,5000)==0
    finally:
        if handle:g.close(handle)
    assert not marker.exists()
