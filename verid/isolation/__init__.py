"""One-way restrictions for Verid's *trusted*, single-threaded workers.

Call lockdown in an isolated subprocess, after imports and before reading stdin.
These controls are for fixed code handling data. Never execute supplied programs.
"""

import os
import sys

CPU_SECONDS = 5
MEMORY_BYTES = 256 * 1024 * 1024


class IsolationError(RuntimeError):
    """The worker did not establish the required execution boundary."""


def child_environment() -> dict[str, str]:
    """Start with a replacement environment. Windows requires SystemRoot."""
    if sys.platform == "win32":
        return {"SYSTEMROOT": os.environ["SYSTEMROOT"]}
    return {"LC_ALL": "C"}


def _linux(machine: str) -> None:
    """Set hard limits, then install a fail-closed seccomp syscall filter."""
    import ctypes as C
    import errno
    import resource

    # Linux userspace ABI numbers for native 64-bit little-endian processes.
    # The separate mmap branch checks the requested mapping permissions.
    # Order: read, write, close, fstat, lseek, munmap, brk, rt_sigaction,
    # rt_sigprocmask, rt_sigreturn, mremap, madvise, exit, futex,
    # clock_gettime, exit_group.
    abi = {
        "x86_64": (0xC000003E, 9, (0, 1, 3, 5, 8, 11, 12, 13, 14, 15,
                                  25, 28, 60, 202, 228, 231)),
        "aarch64": (0xC00000B7, 222, (63, 64, 57, 80, 62, 215, 214, 134,
                                      135, 139, 216, 233, 93, 98, 113, 94)),
    }
    if machine not in abi or sys.byteorder != "little" or C.sizeof(C.c_void_p) != 8:
        raise IsolationError("Unsupported Linux ABI")
    arch, mmap, permitted = abi[machine]
    for kind, limit in (
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_FSIZE, 0),
        (resource.RLIMIT_AS, MEMORY_BYTES),
        (resource.RLIMIT_CPU, CPU_SECONDS),
        (resource.RLIMIT_NOFILE, 3),
    ):
        _, hard = resource.getrlimit(kind)
        cap = limit if hard == resource.RLIM_INFINITY else min(limit, hard)
        resource.setrlimit(kind, (cap, cap))

    class Instruction(C.Structure):
        _fields_ = [("code", C.c_uint16), ("yes", C.c_uint8),
                    ("no", C.c_uint8), ("value", C.c_uint32)]

    class Program(C.Structure):
        _fields_ = [("length", C.c_uint16), ("instructions", C.POINTER(Instruction))]

    load, eq, bits, ret = 0x20, 0x15, 0x45, 0x06
    allow, deny, terminate = 0x7FFF0000, 0x00050000 | errno.EPERM, 0x80000000
    # Classic BPF reads struct seccomp_data.arch at offset 4, nr at 0.
    ops = [
        (load, 0, 0, 4), (eq, 1, 0, arch), (ret, 0, 0, terminate),
        (load, 0, 0, 0), (eq, 0, 4, mmap),
        (load, 0, 0, 32),            # mmap argument 2, prot
        (bits, 0, 1, 4),             # reject PROT_EXEC
        (ret, 0, 0, deny), (ret, 0, 0, allow),
    ]
    for nr in permitted:
        ops.extend([(eq, 0, 1, nr), (ret, 0, 0, allow)])
    ops.append((ret, 0, 0, deny))
    instructions = (Instruction * len(ops))(*(Instruction(*op) for op in ops))
    program = Program(len(ops), instructions)
    prctl = C.CDLL(None, use_errno=True).prctl
    prctl.argtypes = (C.c_int, C.c_ulong, C.c_ulong, C.c_ulong, C.c_ulong)
    prctl.restype = C.c_int
    if prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS
        raise IsolationError("Cannot set no_new_privs")
    if prctl(22, 2, C.addressof(program), 0, 0) != 0:  # PR_SET_SECCOMP, FILTER
        raise IsolationError("Cannot apply seccomp")


def _windows() -> None:
    """Cap the process in a job and restrict its one computation thread."""
    import ctypes as C
    from ctypes import wintypes as W

    class Limits(C.Structure):
        _fields_ = [
            ("process_time", C.c_int64), ("job_time", C.c_int64),
            ("flags", W.DWORD), ("min_ws", C.c_size_t), ("max_ws", C.c_size_t),
            ("processes", W.DWORD), ("affinity", C.c_size_t),
            ("priority", W.DWORD), ("scheduling", W.DWORD),
        ]

    class Extended(C.Structure):
        _fields_ = [
            ("basic", Limits), ("io", C.c_uint64 * 6),
            ("process_memory", C.c_size_t), ("job_memory", C.c_size_t),
            ("peak_process", C.c_size_t), ("peak_job", C.c_size_t),
        ]

    class Sid(C.Structure):
        _fields_ = [("sid", W.LPVOID), ("attributes", W.DWORD)]

    kernel = C.WinDLL("kernel32", use_last_error=True)
    security = C.WinDLL("advapi32", use_last_error=True)

    def check(result):
        if not result:
            raise IsolationError("Worker restriction failed")
        return result

    kernel.GetCurrentProcess.restype = W.HANDLE
    kernel.CreateJobObjectW.argtypes = (W.LPVOID, W.LPCWSTR)
    kernel.CreateJobObjectW.restype = W.HANDLE
    kernel.SetInformationJobObject.argtypes = (W.HANDLE, C.c_int, W.LPVOID, W.DWORD)
    kernel.AssignProcessToJobObject.argtypes = (W.HANDLE, W.HANDLE)
    kernel.CloseHandle.argtypes = (W.HANDLE,)
    security.OpenProcessToken.argtypes = (W.HANDLE, W.DWORD, C.POINTER(W.HANDLE))
    security.CreateWellKnownSid.argtypes = (C.c_int, W.LPVOID, W.LPVOID, C.POINTER(W.DWORD))
    security.CreateRestrictedToken.argtypes = (
        W.HANDLE, W.DWORD, W.DWORD, W.LPVOID, W.DWORD, W.LPVOID,
        W.DWORD, C.POINTER(Sid), C.POINTER(W.HANDLE),
    )
    security.ImpersonateLoggedOnUser.argtypes = (W.HANDLE,)

    process = kernel.GetCurrentProcess()
    job = check(kernel.CreateJobObjectW(None, None))
    caps = Extended()
    caps.basic.flags = 0x2 | 0x8 | 0x100  # process time, active count, memory
    caps.basic.process_time = CPU_SECONDS * 10_000_000
    caps.basic.processes = 1
    caps.process_memory = MEMORY_BYTES
    check(kernel.SetInformationJobObject(job, 9, C.byref(caps), C.sizeof(caps)))
    check(kernel.AssignProcessToJobObject(job, process))
    # The unnamed job's handle lives until this short-lived worker exits.

    original, restricted = W.HANDLE(), W.HANDLE()
    check(security.OpenProcessToken(process, 0x000A, C.byref(original)))
    sid_buf = C.create_string_buffer(68)
    size = W.DWORD(C.sizeof(sid_buf))
    check(security.CreateWellKnownSid(0, None, sid_buf, C.byref(size)))  # WinNullSid
    sid = Sid(C.cast(sid_buf, W.LPVOID), 0)
    # DISABLE_MAX_PRIVILEGE and a restricting SID for the second access check.
    check(security.CreateRestrictedToken(original, 1, 0, None, 0, None, 1,
                                         C.byref(sid), C.byref(restricted)))
    check(kernel.CloseHandle(original))
    check(security.ImpersonateLoggedOnUser(restricted))
    check(kernel.CloseHandle(restricted))


def _audit(event, args):
    if event in {
        "open", "import", "compile", "exec", "code.__new__", "builtins.input",
        "builtins.breakpoint", "sys.addaudithook", "sys.settrace", "sys.setprofile",
        "verid.guard_test",
    } or event.startswith((
        "socket.", "subprocess.", "ctypes.", "os.", "winreg.", "shutil.",
        "resource.", "pickle.", "marshal.", "_thread.", "urllib.", "http.",
    )):
        raise PermissionError("Worker operation denied")


def _probe(socket, source: str) -> None:
    """Verify OS denials before enabling the separate Python audit hook."""
    for family in (socket.AF_INET, socket.AF_INET6):
        for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
            try:
                probe = socket.socket(family, kind)
            except OSError as error:
                # WSAEPROVIDERFAILEDINIT and WSAEACCES or Linux EPERM.
                if sys.platform == "win32" and error.winerror in (10013, 10106):
                    continue
                if sys.platform == "linux" and error.errno == 1:
                    continue
                raise IsolationError("Unexpected socket result") from None
            probe.close()
            raise IsolationError("Socket creation was possible")
    try:
        fd = os.open(source, os.O_RDONLY)
    except PermissionError:
        return
    os.close(fd)
    raise IsolationError("Source file remained readable")


def worker_facts() -> dict:
    """Expected non-identifying metadata. Only lockdown attests successful probes."""
    if sys.platform == "linux":
        machine = os.uname().machine
        mode = "linux-seccomp"
    elif sys.platform == "win32" and sys.maxsize > 2**32:
        version = sys.version.upper()
        if "ARM64" in version or "AARCH64" in version:
            machine = "arm64"
        elif "AMD64" in version or "X86_64" in version:
            machine = "x86_64"
        else:
            raise IsolationError("Unsupported Windows ABI")
        mode = "windows-job-restricted-thread"
    else:
        raise IsolationError("Unsupported worker platform")
    return {
        "python": ".".join(map(str, sys.version_info[:3])),
        "implementation": "CPython",
        "platform": sys.platform,
        "machine": machine,
        "isolation": mode,
        "network": "socket-probes-denied",
        "source_read": "denied",
        "audit_guard": "enabled",
        "cpu_seconds": CPU_SECONDS,
        "memory_bytes": MEMORY_BYTES,
        "environment_variables": 0,
    }


def lockdown() -> dict:
    """Constrain a fresh worker, fail closed, and report non-identifying facts."""
    import socket
    import stat
    import threading

    if (sys.implementation.name != "cpython" or not sys.flags.isolated
            or not sys.flags.no_site or not sys.flags.dont_write_bytecode
            or not sys.flags.utf8_mode or threading.active_count() != 1):
        raise IsolationError("A clean, isolated CPython worker is required")
    if dict(os.environ) != child_environment():
        raise IsolationError("Unexpected worker environment")
    if not all(stat.S_ISFIFO(os.fstat(i).st_mode) for i in (0, 1, 2)):
        raise IsolationError("Worker requires private pipes")
    source = getattr(__loader__, "archive", __file__)
    if not os.path.isfile(source):
        raise IsolationError("Worker installation unavailable")
    facts = worker_facts()
    os.environ.clear()
    if sys.platform == "linux":
        _linux(facts["machine"])
    else:
        _windows()
    _probe(socket, source)
    sys.addaudithook(_audit)
    try:
        sys.audit("verid.guard_test")
    except PermissionError:
        pass
    else:
        raise IsolationError("Audit guard unavailable")
    return facts
