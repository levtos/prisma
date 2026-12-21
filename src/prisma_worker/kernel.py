"""no_new_privs, Landlock and seccomp through the raw kernel interface.

The boundary is the kernel, never Python: a tool may reach ctypes and issue any system
call it likes, the filters below still decide. Only x86_64 is a released target. Other
machines report no mechanism, which keeps Python locked there.
"""

import ctypes
import os
import platform
import struct
import sys
from collections.abc import Iterable, Sequence

READ_FILE, READ_DIR = 1 << 2, 1 << 3
LANDLOCK_MINIMUM_ABI = 3  # Truncate is only covered from ABI 3.

_ALLOW, _DENY, _KILL = 0x7FFF0000, 0x00050001, 0x80000000  # deny = ERRNO(EPERM)
_LOAD, _EQUAL, _GREATER, _ANY_BIT, _RETURN = 0x20, 0x15, 0x35, 0x45, 0x06
_X86_64 = 0xC000003E

type Condition = tuple[str, int, tuple[int, ...]]

# Memory, signals, synchronisation, clocks, reading and leaving. Nothing here starts a
# process or thread, reaches another process, opens a socket or changes a file.
_ALWAYS = {
    0: "read", 3: "close", 5: "fstat", 8: "lseek", 11: "munmap", 12: "brk",
    13: "rt_sigaction", 14: "rt_sigprocmask", 15: "rt_sigreturn", 17: "pread64", 19: "readv",
    24: "sched_yield", 25: "mremap", 28: "madvise", 35: "nanosleep", 39: "getpid", 60: "exit",
    63: "uname", 79: "getcwd", 96: "gettimeofday", 98: "getrusage", 99: "sysinfo", 100: "times",
    102: "getuid", 104: "getgid", 107: "geteuid", 108: "getegid", 110: "getppid",
    131: "sigaltstack", 186: "gettid", 202: "futex", 204: "sched_getaffinity",
    217: "getdents64", 219: "restart_syscall", 228: "clock_gettime", 229: "clock_getres",
    230: "clock_nanosleep", 231: "exit_group", 318: "getrandom", 324: "membarrier", 334: "rseq",
}  # fmt: skip
# Path based reading exists only while Landlock decides which paths are readable.
_PATHS = {
    4: "stat", 6: "lstat", 21: "access", 89: "readlink", 262: "newfstatat", 267: "readlinkat",
    269: "faccessat", 332: "statx", 439: "faccessat2",
}  # fmt: skip
_WRITE_FLAGS = (
    0o3 | 0o100 | 0o1000 | 0o2000 | 0o20000000
)  # access mode, creat, trunc, append, tmpfile
_CONDITIONAL: dict[int, tuple[Condition, ...]] = {
    1: (("in", 0, (1,)),),  # write: only the reply pipe
    # mmap: no PROT_EXEC; shared only for reading a file that is readable anyway
    9: (("clear", 2, (4,)), ("file_view", 3, (2,))),
    10: (("clear", 2, (4,)),),  # mprotect: no PROT_EXEC
    72: (("in", 1, (1, 2, 3, 1030)),),  # fcntl: descriptor flags and a duplicate, no locks
    302: (("zero", 2, ()),),  # prlimit64: read limits, never set them
}
_OPEN: dict[int, tuple[Condition, ...]] = {257: (("clear", 2, (_WRITE_FLAGS,)),)}
# The base still forks, maps native libraries and installs filters. It never needs these.
_BASE_DENIED = (
    41, 42, 43, 49, 50, 53, 59, 62, 101, 155, 161, 165, 166, 167, 169, 175, 200, 234, 246, 248,
    249, 250, 272, 288, 298, 304, 308, 310, 311, 313, 320, 321, 322, 323, 424, 425, 426, 427,
    428, 429, 430, 431, 432, 433, 434, 438, 442,
)  # fmt: skip


class KernelError(OSError):
    pass


def _libc() -> ctypes.CDLL:
    return ctypes.CDLL(None, use_errno=True)


def _call(name: str, *arguments: int) -> int:
    function = getattr(_libc(), name)
    # prctl returns an int: read as a long, its -1 would look like a success.
    function.restype = ctypes.c_long if name == "syscall" else ctypes.c_int
    result = int(function(*(ctypes.c_ulong(argument) for argument in arguments)))
    if result < 0:
        code = ctypes.get_errno()
        raise KernelError(code, os.strerror(code))
    return result


def supported() -> bool:
    return (
        sys.platform == "linux"
        and platform.machine() == "x86_64"
        and ctypes.sizeof(ctypes.c_void_p) == 8
    )


def seccomp_supported() -> bool:
    """A null program answers EFAULT when filters exist and EINVAL when they do not."""
    if not supported():
        return False
    try:
        _call("prctl", 22, 2, 0, 0, 0)
    except KernelError as error:
        return error.errno == 14
    return False


def no_new_privileges() -> None:
    _call("prctl", 38, 1, 0, 0, 0)


def private_process() -> None:
    """Die with the base and stay closed for inspection by processes of the same user."""
    _call("prctl", 1, 9, 0, 0, 0)
    _call("prctl", 4, 0, 0, 0, 0)


def landlock(abi: int, paths: Iterable[str]) -> None:
    """Handle every right this kernel knows, then allow reading below ``paths`` only."""
    if abi < LANDLOCK_MINIMUM_ABI:
        raise KernelError(95, "landlock_abi")
    files = (1 << 15) - 1 if abi < 5 else (1 << 16) - 1
    layout = [files]
    if abi >= 4:
        layout.append(0b11)  # TCP bind and connect
    if abi >= 6:
        layout.append(0b11)  # abstract sockets and signals outside the domain
    attribute = ctypes.create_string_buffer(struct.pack(f"={len(layout)}Q", *layout))
    ruleset = _call("syscall", 444, ctypes.addressof(attribute), 8 * len(layout), 0)
    try:
        for path in paths:
            try:
                handle = os.open(path, os.O_PATH | os.O_CLOEXEC)
            except FileNotFoundError:
                continue
            try:
                rights = READ_FILE | (READ_DIR if os.path.isdir(path) else 0)
                rule = ctypes.create_string_buffer(struct.pack("=Qi", rights, handle), 12)
                _call("syscall", 445, ruleset, 1, ctypes.addressof(rule), 0)
            finally:
                os.close(handle)
        _call("syscall", 446, ruleset, 0)
    finally:
        os.close(ruleset)


def _check(condition: Condition) -> list[tuple[int, int | str, int | str, int]]:
    kind, argument, values = condition
    low = 16 + 8 * argument
    if kind == "in":
        checks: list[tuple[int, int | str, int | str, int]] = [(_LOAD, 0, 0, low)]
        for index, value in enumerate(values):
            left = len(values) - index - 1
            checks.append((_EQUAL, left, "deny" if not left else 0, value))
        return checks
    if kind == "clear":
        return [(_LOAD, 0, 0, low), (_ANY_BIT, "deny", 0, values[0])]
    if kind == "file_view":
        # Private passes. Shared must be neither anonymous nor writable.
        protection = 16 + 8 * values[0]
        return [
            (_LOAD, 0, 0, low),
            (_ANY_BIT, 0, 3, 0x01),
            (_ANY_BIT, "deny", 0, 0x20),
            (_LOAD, 0, 0, protection),
            (_ANY_BIT, "deny", 0, 0x02),
        ]
    # A pointer has to be zero in both halves.
    return [
        (_LOAD, 0, 0, low),
        (_EQUAL, 0, "deny", 0),
        (_LOAD, 0, 0, low + 4),
        (_EQUAL, 0, "deny", 0),
    ]


def _block(number: int, conditions: Sequence[Condition]) -> list[tuple[int, int, int, int]]:
    body: list[tuple[int, int | str, int | str, int]] = []
    for condition in conditions:
        body.extend(_check(condition))
    deny = len(body) + 1
    resolved = [
        (
            code,
            deny - index - 1 if yes == "deny" else int(yes),
            deny - index - 1 if no == "deny" else int(no),
            value,
        )
        for index, (code, yes, no, value) in enumerate(body)
    ]
    resolved += [(_RETURN, 0, 0, _ALLOW), (_RETURN, 0, 0, _DENY)]
    return [(_EQUAL, 0, len(resolved), number), *resolved]


def child_program(*, paths: bool) -> list[tuple[int, int, int, int]]:
    """Refuse by default. ``paths`` is true only when Landlock guards path access."""
    program = _prologue()
    allowed = _ALWAYS | (_PATHS if paths else {})
    for number in sorted(allowed):
        program += [(_EQUAL, 0, 1, number), (_RETURN, 0, 0, _ALLOW)]
    for number, conditions in (_CONDITIONAL | (_OPEN if paths else {})).items():
        program += _block(number, conditions)
    return [*program, (_RETURN, 0, 0, _DENY)]


def base_program() -> list[tuple[int, int, int, int]]:
    program = _prologue()
    for number in _BASE_DENIED:
        program += [(_EQUAL, 0, 1, number), (_RETURN, 0, 0, _DENY)]
    return [*program, (_RETURN, 0, 0, _ALLOW)]


def _prologue() -> list[tuple[int, int, int, int]]:
    return [
        (_LOAD, 0, 0, 4),
        (_EQUAL, 1, 0, _X86_64),
        (_RETURN, 0, 0, _KILL),
        (_LOAD, 0, 0, 0),
        (_GREATER, 0, 1, 0x40000000),  # x32 numbers on the same architecture value
        (_RETURN, 0, 0, _KILL),
    ]


def seccomp(program: Sequence[tuple[int, int, int, int]]) -> None:
    code = ctypes.create_string_buffer(
        b"".join(struct.pack("=HBBI", *instruction) for instruction in program)
    )
    header = ctypes.create_string_buffer(
        struct.pack("@HP", len(program), ctypes.addressof(code)), 16
    )
    _call("prctl", 22, 2, ctypes.addressof(header), 0, 0)
