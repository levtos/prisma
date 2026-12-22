"""Optional cgroup v2 delegation. Any missing piece raises OSError: no full protection."""

import os
import select
import time
from pathlib import Path

MOUNT = Path("/sys/fs/cgroup")
CONTROLLERS = ("cpu", "memory", "pids")
GUARD, WORK = "prisma-guard", "prisma-work"


def _write(path: Path, value: str) -> None:
    # Never create: a missing control file means a missing controller.
    handle = os.open(path, os.O_WRONLY | os.O_CLOEXEC)
    try:
        os.write(handle, value.encode())
    finally:
        os.close(handle)


def _own() -> Path:
    lines = Path("/proc/self/cgroup").read_text().splitlines()
    unified = [line[3:] for line in lines if line.startswith("0::/")]
    if len(lines) != 1 or not unified or not (MOUNT / "cgroup.controllers").is_file():
        raise OSError("cgroup_v2_only")
    return MOUNT / unified[0].lstrip("/")


class Group:
    """One bounded group. Every limit is read back before it counts."""

    def __init__(self, path: Path, *, memory: int, pids: int) -> None:
        self.path = path
        path.mkdir()
        wanted = {
            "memory.max": str(memory - memory % os.sysconf("SC_PAGE_SIZE")),
            "memory.swap.max": "0",
            "memory.oom.group": "1",
            "pids.max": str(pids),
            "cpu.max": "100000 100000",
        }
        try:
            for name, value in wanted.items():
                _write(path / name, value)
                if (path / name).read_text().strip() != value:
                    raise OSError("cgroup_limit_not_applied")
            if not (path / "cgroup.kill").exists():
                raise OSError("cgroup_kill_missing")
        except OSError:
            path.rmdir()
            raise

    def add(self, pid: int) -> None:
        _write(self.path / "cgroup.procs", str(pid))
        relative = "/" + str(self.path.relative_to(MOUNT))
        if Path(f"/proc/{pid}/cgroup").read_text().strip() != "0::" + relative:
            raise OSError("cgroup_membership")

    def _fields(self, name: str) -> dict[str, int]:
        lines = (self.path / name).read_text().splitlines()
        return {key: int(value) for key, value in (line.split() for line in lines)}

    @property
    def out_of_memory(self) -> bool:
        return self._fields("memory.events").get("oom_kill", 0) > 0

    def usage(self) -> dict[str, int]:
        result = {"group_cpu_us": self._fields("cpu.stat")["usage_usec"]}
        peak = self.path / "memory.peak"
        if peak.exists():
            result["group_memory_peak"] = int(peak.read_text())
        return result

    def close(self, timeout: float = 2.0) -> bool:
        """Kill everything inside, wait for ``populated 0`` and remove the group."""
        try:
            _write(self.path / "cgroup.kill", "1")
        except FileNotFoundError:
            return not self.path.exists()  # only an empty group can be removed
        deadline = time.monotonic() + timeout
        with (self.path / "cgroup.events").open() as events:
            poller = select.poll()
            poller.register(events, select.POLLPRI)
            while True:
                events.seek(0)
                if "populated 0" in events.read():
                    break
                left = deadline - time.monotonic()
                if left <= 0:
                    return False
                poller.poll(min(left, 0.05) * 1000)
        self.path.rmdir()
        return True


class Delegation:
    """Own subtree with the guard in one leaf and all work below a second one."""

    def __init__(self, total: int) -> None:
        own = _own()
        self.root = own.parent if own.name == GUARD else own
        offered = (self.root / "cgroup.controllers").read_text().split()
        if not set(CONTROLLERS) <= set(offered):
            raise OSError("cgroup_controllers")
        guard = self.root / GUARD
        guard.mkdir(exist_ok=True)
        # A group with members cannot hand controllers down. Foreign members stay where
        # they are; the kernel then refuses below and the basic level applies.
        for pid in (self.root / "cgroup.procs").read_text().split():
            _write(guard / "cgroup.procs", pid)
        enable = " ".join("+" + name for name in CONTROLLERS)
        _write(self.root / "cgroup.subtree_control", enable)
        self._discard(self.root / WORK)
        self.work = Group(self.root / WORK, memory=total, pids=16)
        _write(self.work.path / "cgroup.subtree_control", enable)
        self._next = 0

    @staticmethod
    def _discard(path: Path) -> None:
        if not path.is_dir():
            return
        _write(path / "cgroup.kill", "1")
        for _ in range(100):
            if "populated 0" in (path / "cgroup.events").read_text():
                break
            time.sleep(0.02)
        for child in path.iterdir():
            if child.is_dir():
                child.rmdir()
        path.rmdir()

    def group(self, name: str, *, memory: int, pids: int) -> Group:
        self._next += 1
        return Group(self.work.path / f"{name}-{self._next}", memory=memory, pids=pids)

    def close(self) -> None:
        self._discard(self.work.path)
