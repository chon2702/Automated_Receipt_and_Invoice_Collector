"""Private Windows Job Object guard; handle is never inherited by the worker."""
import ctypes as c
from ctypes import wintypes as w

k=c.WinDLL('kernel32',use_last_error=True)
class BASIC(c.Structure):
 _fields_=[('PerProcessUserTimeLimit',c.c_longlong),('PerJobUserTimeLimit',c.c_longlong),('LimitFlags',w.DWORD),('MinimumWorkingSetSize',c.c_size_t),('MaximumWorkingSetSize',c.c_size_t),('ActiveProcessLimit',w.DWORD),('Affinity',c.c_size_t),('PriorityClass',w.DWORD),('SchedulingClass',w.DWORD)]
class IO(c.Structure):
 _fields_=[(x,c.c_ulonglong) for x in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
class EXT(c.Structure):
 _fields_=[('BasicLimitInformation',BASIC),('IoInfo',IO),('ProcessMemoryLimit',c.c_size_t),('JobMemoryLimit',c.c_size_t),('PeakProcessMemoryUsed',c.c_size_t),('PeakJobMemoryUsed',c.c_size_t)]
class JobHandle(w.HANDLE):
    """Owning native result, including a return interrupted before assignment."""
    def close(self):
        value=self.value;self.value=None
        if value:k.CloseHandle(value)
    def __del__(self):
        try:self.close()
        except Exception:pass

k.CreateJobObjectW.argtypes=[c.c_void_p,w.LPCWSTR];k.CreateJobObjectW.restype=JobHandle
k.SetInformationJobObject.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD];k.SetInformationJobObject.restype=w.BOOL
k.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE];k.AssignProcessToJobObject.restype=w.BOOL
k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
k.IsProcessInJob.argtypes=[w.HANDLE,w.HANDLE,c.POINTER(w.BOOL)];k.IsProcessInJob.restype=w.BOOL
k.GetCurrentProcess.restype=w.HANDLE

def create_job():
    """Return a configured non-inheritable job, closing it on setup cancellation."""
    h=k.CreateJobObjectW(None,None)
    if not h:raise OSError(c.get_last_error(),'pdf_resource_guard_failed')
    transferred=False
    try:
        limits=EXT();limits.BasicLimitInformation.LimitFlags=0x100|0x2000
        limits.ProcessMemoryLimit=512*1024*1024
        if not k.SetInformationJobObject(h,9,c.byref(limits),c.sizeof(limits)):
            raise OSError(c.get_last_error(),'pdf_resource_guard_failed')
        transferred=True
        return h
    finally:
        if not transferred:close(h)


def guard(p):
    """Compatibility helper; production creates membership atomically instead."""
    h=create_job();transferred=False
    try:
        if not k.AssignProcessToJobObject(h,w.HANDLE(int(p._handle))):
            raise OSError(c.get_last_error(),'pdf_resource_guard_failed')
        transferred=True
        return h
    finally:
        if not transferred:close(h)


def close(handle):
 if isinstance(handle,JobHandle):handle.close()
 elif handle:k.CloseHandle(handle)


CREATE_SUSPENDED = 0x00000004
TH32CS_SNAPTHREAD = 0x00000004
THREAD_SUSPEND_RESUME = 0x0002

class THREADENTRY32(c.Structure):
    _fields_ = [('dwSize',w.DWORD),('cntUsage',w.DWORD),('th32ThreadID',w.DWORD),
                ('th32OwnerProcessID',w.DWORD),('tpBasePri',w.LONG),
                ('tpDeltaPri',w.LONG),('dwFlags',w.DWORD)]

k.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD]
k.CreateToolhelp32Snapshot.restype=w.HANDLE
k.Thread32First.argtypes=[w.HANDLE,c.POINTER(THREADENTRY32)]
k.Thread32First.restype=w.BOOL
k.Thread32Next.argtypes=[w.HANDLE,c.POINTER(THREADENTRY32)]
k.Thread32Next.restype=w.BOOL
k.OpenThread.argtypes=[w.DWORD,w.BOOL,w.DWORD]
k.OpenThread.restype=w.HANDLE
k.ResumeThread.argtypes=[w.HANDLE]
k.ResumeThread.restype=w.DWORD


def resume(process):
    """Popen closes its initial thread handle; locate that still-suspended thread."""
    if isinstance(process,GuardedProcess):
        if k.ResumeThread(process._info.hThread)!=1:raise OSError('pdf_resource_guard_failed')
        return
    snapshot=k.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD,0)
    if snapshot==w.HANDLE(-1).value:raise OSError(c.get_last_error(),'pdf_resource_guard_failed')
    try:
        entry=THREADENTRY32();entry.dwSize=c.sizeof(entry)
        found=k.Thread32First(snapshot,c.byref(entry))
        while found:
            if entry.th32OwnerProcessID==process.pid:
                thread=k.OpenThread(THREAD_SUSPEND_RESUME,False,entry.th32ThreadID)
                if not thread:raise OSError(c.get_last_error(),'pdf_resource_guard_failed')
                try:
                    if k.ResumeThread(thread)!=1:raise OSError('pdf_resource_guard_failed')
                finally:close(thread)
                return
            found=k.Thread32Next(snapshot,c.byref(entry))
        raise OSError('pdf_resource_guard_failed')
    finally:close(snapshot)


# Python 3.12 exposes only HANDLE_LIST in subprocess.STARTUPINFO. Use the
# documented native extended startup API for JOB_LIST as well, without hooks
# into process-global subprocess functions or a new dependency.
import io
import os
import msvcrt
import subprocess

class STARTUPINFO(c.Structure):
    _fields_=[('cb',w.DWORD),('lpReserved',w.LPWSTR),('lpDesktop',w.LPWSTR),('lpTitle',w.LPWSTR),
              ('dwX',w.DWORD),('dwY',w.DWORD),('dwXSize',w.DWORD),('dwYSize',w.DWORD),
              ('dwXCountChars',w.DWORD),('dwYCountChars',w.DWORD),('dwFillAttribute',w.DWORD),
              ('dwFlags',w.DWORD),('wShowWindow',w.WORD),('cbReserved2',w.WORD),
              ('lpReserved2',c.c_void_p),('hStdInput',w.HANDLE),('hStdOutput',w.HANDLE),('hStdError',w.HANDLE)]
class STARTUPINFOEX(c.Structure):
    _fields_=[('StartupInfo',STARTUPINFO),('lpAttributeList',c.c_void_p)]
class PROCESS_INFORMATION(c.Structure):
    _fields_=[('hProcess',w.HANDLE),('hThread',w.HANDLE),('dwProcessId',w.DWORD),('dwThreadId',w.DWORD)]

k.InitializeProcThreadAttributeList.argtypes=[c.c_void_p,w.DWORD,w.DWORD,c.POINTER(c.c_size_t)]
k.InitializeProcThreadAttributeList.restype=w.BOOL
k.UpdateProcThreadAttribute.argtypes=[c.c_void_p,w.DWORD,c.c_size_t,c.c_void_p,c.c_size_t,c.c_void_p,c.c_void_p]
k.UpdateProcThreadAttribute.restype=w.BOOL
k.DeleteProcThreadAttributeList.argtypes=[c.c_void_p]
k.DeleteProcThreadAttributeList.restype=None
k.CreateProcessW.argtypes=[w.LPCWSTR,w.LPWSTR,c.c_void_p,c.c_void_p,w.BOOL,w.DWORD,c.c_void_p,w.LPCWSTR,c.c_void_p,c.POINTER(PROCESS_INFORMATION)]
k.CreateProcessW.restype=w.BOOL
k.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD];k.WaitForSingleObject.restype=w.DWORD
k.GetExitCodeProcess.argtypes=[w.HANDLE,c.POINTER(w.DWORD)];k.GetExitCodeProcess.restype=w.BOOL
k.TerminateProcess.argtypes=[w.HANDLE,w.UINT];k.TerminateProcess.restype=w.BOOL

class _Pipe:
    """Borrow a parent's fd; the process owns its lifetime even on IO failure."""
    def __init__(self,owner,attribute,mode):
        self.owner=owner;self.attribute=attribute
        raw=io.FileIO(getattr(owner,attribute),mode,closefd=False)
        self.stream=io.BufferedReader(raw) if mode=='r' else io.BufferedWriter(raw)
    def read(self,size):return self.stream.read(size)
    def write(self,data):return self.stream.write(data)
    def close(self):
        try:
            try:self.stream.close()
            except OSError:pass  # A killed child's input may be broken during flush.
        finally:self.owner._close_fd(self.attribute)

class GuardedProcess:
    """Private pipe-process adapter, owned before native creation can write PI.

    JOB_LIST attaches memory/kill-on-close policy inside CreateProcessW, so a
    parent dying before the call returns cannot leave an unassigned child.
    Only the three explicitly listed stdio handles are inherited; never the job.
    """
    def __init__(self):
        self._info=PROCESS_INFORMATION();self.job=None;self.returncode=None
        self.stdin=None;self.stdout=None;self._attributes=None;self._attributes_initialized=False
        self._stdin_read=self._stdin_write=self._stdout_read=self._stdout_write=self._stderr=None
    @property
    def pid(self):return self._info.dwProcessId
    def start(self,command):
        try:self._create(command)
        except BaseException:
            self.close()
            raise
    def _create(self,command):
        # All Python/native setup precedes worker creation, with this object
        # already owning every field and the preallocated output PI structure.
        command_line=c.create_unicode_buffer(subprocess.list2cmdline(command))
        self._stdin_read,self._stdin_write=os.pipe()
        self._stdout_read,self._stdout_write=os.pipe()
        self._stderr=os.open(os.devnull,os.O_WRONLY)
        self.stdin=_Pipe(self,'_stdin_write','w');self.stdout=_Pipe(self,'_stdout_read','r')
        self.job=create_job()
        inherited=[]
        for attribute in ('_stdin_read','_stdout_write','_stderr'):
            fd=getattr(self,attribute);os.set_inheritable(fd,True)
            inherited.append(msvcrt.get_osfhandle(fd))
        handles=(w.HANDLE*3)(*inherited);jobs=(w.HANDLE*1)(self.job)
        size=c.c_size_t()
        k.InitializeProcThreadAttributeList(None,2,0,c.byref(size))
        if not size.value:raise OSError(c.get_last_error(),'pdf_resource_guard_failed')
        self._attributes=c.create_string_buffer(size.value)
        if not k.InitializeProcThreadAttributeList(self._attributes,2,0,c.byref(size)):
            raise OSError(c.get_last_error(),'pdf_resource_guard_failed')
        self._attributes_initialized=True
        for key,values in ((0x20002,handles),(0x2000D,jobs)):
            if not k.UpdateProcThreadAttribute(self._attributes,0,key,values,c.sizeof(values),None,None):
                raise OSError(c.get_last_error(),'pdf_resource_guard_failed')
        startup=STARTUPINFOEX();startup.StartupInfo.cb=c.sizeof(startup)
        startup.StartupInfo.dwFlags=0x100
        startup.StartupInfo.hStdInput,startup.StartupInfo.hStdOutput,startup.StartupInfo.hStdError=inherited
        startup.lpAttributeList=c.cast(self._attributes,c.c_void_p)
        flags=0x80000|subprocess.CREATE_NO_WINDOW|CREATE_SUSPENDED
        if not k.CreateProcessW(command[0],command_line,None,None,True,flags,None,None,c.byref(startup),c.byref(self._info)):
            raise OSError(c.get_last_error(),'pdf_resource_guard_failed')
        # PI belongs to self even if the native call was interrupted on return.
        for attribute in ('_stdin_read','_stdout_write','_stderr'):self._close_fd(attribute)
    def poll(self):
        if self.returncode is not None:return self.returncode
        if not self._info.hProcess:return None
        state=k.WaitForSingleObject(self._info.hProcess,0)
        if state==258:return None
        if state!=0:raise OSError(c.get_last_error(),'pdf_worker_failed')
        code=w.DWORD()
        if not k.GetExitCodeProcess(self._info.hProcess,c.byref(code)):raise OSError(c.get_last_error(),'pdf_worker_failed')
        self.returncode=code.value;return self.returncode
    def wait(self,timeout=None):
        if self.returncode is not None:return self.returncode
        if not self._info.hProcess:return None
        milliseconds=0xFFFFFFFF if timeout is None else min(0xFFFFFFFE,max(0,int(timeout*1000)))
        state=k.WaitForSingleObject(self._info.hProcess,milliseconds)
        if state==258:raise subprocess.TimeoutExpired('pdf_worker',timeout)
        if state!=0:raise OSError(c.get_last_error(),'pdf_worker_failed')
        return self.poll()
    def _close_fd(self,attribute):
        fd=getattr(self,attribute);setattr(self,attribute,None)
        if fd is not None:os.close(fd)
    def close(self):
        job,self.job=self.job,None
        if job:close(job)
        try:
            if self._info.hProcess:
                self.wait()
        finally:
            for attribute in ('hThread','hProcess'):
                handle=getattr(self._info,attribute);setattr(self._info,attribute,None)
                if handle:close(handle)
            if self._attributes_initialized:
                self._attributes_initialized=False;k.DeleteProcThreadAttributeList(self._attributes)
            self._attributes=None
            streams=(self.stdin,self.stdout)
            self.stdin=self.stdout=None
            for stream in streams:
                if stream is not None:stream.close()
            for attribute in ('_stdin_read','_stdin_write','_stdout_read','_stdout_write','_stderr'):self._close_fd(attribute)
