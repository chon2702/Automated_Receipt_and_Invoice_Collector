"""Bounded pipe transport; input is released only after the Windows guard exists."""
import os
import queue
import subprocess
import threading
import time

MAX_RESPONSE = 2 * 1024 * 1024


def run_worker(command, content, timeout):
    deadline = time.monotonic() + timeout
    options = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if os.name == 'nt':
        from . import pdf_guard
    # Allocate bookkeeping before creating any child. Native Windows creation
    # itself is exception-owned and attaches JOB_LIST atomically.
    threads = []
    result = queue.Queue(maxsize=1)
    process = None
    try:
        if os.name == 'nt':
            process = pdf_guard.GuardedProcess()
            process.start(command)
            pdf_guard.resume(process)
        else:
            process = subprocess.Popen(command, **options)

        def write():
            try:
                process.stdin.write(content)
                process.stdin.close()
            except (OSError, ValueError):
                pass

        def read():
            try:
                result.put(process.stdout.read(MAX_RESPONSE + 1))
            except (OSError, ValueError):
                result.put(None)

        for action in (read, write):
            thread = threading.Thread(target=action, daemon=True)
            threads.append(thread)
            thread.start()
        try:
            output = result.get(timeout=max(0, deadline-time.monotonic()))
        except queue.Empty:
            raise TimeoutError('pdf_validation_timeout') from None
        if output is None or len(output) > MAX_RESPONSE:
            raise ValueError('pdf_worker_protocol')
        try:
            process.wait(timeout=max(0, deadline-time.monotonic()))
        except subprocess.TimeoutExpired:
            raise TimeoutError('pdf_validation_timeout') from None
        if process.returncode != 0:
            raise OSError('pdf_worker_failed')
        return output
    finally:
        try:
            if process is not None:
                if os.name == 'nt':
                    # Kill the whole job before waiting: descendants may own pipes.
                    job,process.job=process.job,None
                    if job:pdf_guard.close(job)
                    # Job termination is asynchronous; a second TerminateProcess
                    # races it and can return ACCESS_DENIED during teardown.
                    process.wait()
                else:
                    if process.poll() is None:process.kill()
                    process.wait()
        finally:
            try:
                for thread in threads:
                    if thread.ident is not None:thread.join(timeout=1)
            finally:
                if process is not None:
                    if os.name == 'nt':process.close()
                    else:
                        for stream in (process.stdin,process.stdout):
                            if stream is not None:stream.close()
