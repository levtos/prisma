"""Passive host inventory. Never use a capability hint as an execution permit."""

import ctypes
import errno
import json
import os
import platform
import re
import subprocess
import sys
from functools import cache
from pathlib import Path
from threading import Lock

type Report = dict[str, str | int | bool | None]

_lock = Lock()


def _read(path: Path) -> str:
    try:
        with path.open(encoding="ascii", errors="replace") as stream:
            return stream.read(16384)
    except OSError:
        return ""


def _landlock(machine: str) -> int | None:
    if machine not in {"x86_64", "aarch64"} or ctypes.sizeof(ctypes.c_void_p) != 8:
        return None
    # landlock_create_ruleset(NULL, 0, LANDLOCK_CREATE_RULESET_VERSION).
    # Run only in a disposable interpreter: a host can kill a forbidden syscall.
    libc = ctypes.CDLL(None, use_errno=True)
    abi = int(libc.syscall(444, None, 0, 1))
    if abi > 0:
        return abi
    if ctypes.get_errno() in (errno.ENOSYS, errno.EOPNOTSUPP):
        return 0
    return None


def _linux(proc: Path, group: Path) -> Report:
    status = _read(proc / "status")
    mode = re.search(r"^Seccomp:\s*([012])$", status, re.M)
    label = _read(proc / "attr/apparmor/current") or _read(proc / "attr/current")
    enforcing = (
        True
        if "(enforce)" in label
        else (False if "(complain)" in label or label.strip() == "unconfined" else None)
    )
    # Only assess the visible mount, never create a subgroup or adjust limits.
    visible = _read(proc / "cgroup").splitlines()
    writable = None
    if "0::/" in visible and (group / "cgroup.controllers").is_file():
        writable = os.access(group, os.W_OK | os.X_OK)
    return {
        "apparmor_enforced": enforcing,
        "seccomp_mode": int(mode[1]) if mode else None,
        "cgroup_writable": writable,
    }


@cache
def _inventory() -> Report:
    machine = platform.machine().lower()
    kernel = re.match(r"[0-9]+(?:\.[0-9]+){0,3}", platform.release())
    result: Report = {
        "architecture": machine if machine in {"x86_64", "amd64", "arm64", "aarch64"} else None,
        "kernel": kernel[0] if kernel and sys.platform == "linux" else None,
        "apparmor_enforced": None,
        "seccomp_mode": None,
        "cgroup_writable": None,
        "landlock_abi": None,
        "python_enabled": False,
    }
    if sys.platform == "linux":
        result.update(_linux(Path("/proc/self"), Path("/sys/fs/cgroup")))
        try:
            completed = subprocess.run(
                [sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve())],
                timeout=2,
                check=True,
                env={},
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
            data = json.loads(completed.stdout)
            if type(data) is int and data >= 0:
                result["landlock_abi"] = data
        except OSError, ValueError, subprocess.SubprocessError:
            pass
    return result


def self_check() -> Report:
    """Cache per process, including unknowns. Keep concurrent readers single-flight."""
    with _lock:
        return _inventory().copy()


if __name__ == "__main__":
    print(json.dumps(_landlock(platform.machine().lower())))
