import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from core_contracts import isolation_probe as probe


@pytest.mark.parametrize(
    ("label", "mode", "writable", "expected"),
    [
        ("synthetic (enforce)", 2, True, True),
        ("unconfined", 0, False, False),
        ("synthetic (complain)", 1, True, False),
        ("", None, False, None),
    ],
)
def test_passive_profile(
    tmp_path: Path, label: str, mode: int | None, writable: bool, expected: bool | None
) -> None:
    (tmp_path / "attr/apparmor").mkdir(parents=True)
    (tmp_path / "attr/apparmor/current").write_text(label)
    (tmp_path / "status").write_text(f"Seccomp:\t{mode}\n")
    (tmp_path / "cgroup").write_text("0::/\n")
    (tmp_path / "cgroup.controllers").touch()
    with patch.object(probe.os, "access", return_value=writable):
        data = probe._linux(tmp_path, tmp_path)
    assert data == {
        "apparmor_enforced": expected,
        "seccomp_mode": mode,
        "cgroup_writable": writable,
    }
    assert "synthetic" not in json.dumps(data)


def test_no_assumption_about_unknown_mount(tmp_path: Path) -> None:
    assert all(value is None for value in probe._linux(tmp_path, tmp_path).values())
    assert probe._landlock("unsupported") is None


@pytest.mark.parametrize(
    ("reply", "abi"), [(b"6", 6), (b"0", 0), (b"bad", None), (b"true", None), (None, None)]
)
def test_child_cannot_grant_access(reply: bytes | None, abi: int | None) -> None:
    probe._inventory.cache_clear()
    try:
        with (
            patch.object(probe.sys, "platform", "linux"),
            patch.object(
                probe.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 0, stdout=reply),
                side_effect=subprocess.TimeoutExpired([], 2) if reply is None else None,
            ) as run,
        ):
            report = probe.self_check()
            assert report["landlock_abi"] == abi
            report["python_enabled"] = True
            assert probe.self_check()["python_enabled"] is False
            run.assert_called_once()
            assert run.call_args.kwargs["env"] == {}
    finally:
        probe._inventory.cache_clear()


def test_platform_smoke() -> None:
    report = probe.self_check()
    assert report["python_enabled"] is False
    assert set(report) == {
        "kernel",
        "architecture",
        "apparmor_enforced",
        "landlock_abi",
        "seccomp_mode",
        "cgroup_writable",
        "python_enabled",
    }
