"""Observe the actual process owner without replacing native creation behavior."""
import os
import subprocess

def record_processes(monkeypatch):
    launched=[]
    if os.name=='nt':
        from goco.models.documents import pdf_guard
        original=pdf_guard.GuardedProcess.start
        def start(process,*args,**kwargs):
            launched.append(process)
            return original(process,*args,**kwargs)
        monkeypatch.setattr(pdf_guard.GuardedProcess,'start',start)
    else:
        original=subprocess.Popen
        def launch(*args,**kwargs):
            process=original(*args,**kwargs);launched.append(process);return process
        monkeypatch.setattr(subprocess,'Popen',launch)
    return launched
