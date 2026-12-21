"""Python guard in the finished image, started by the real entrypoint. No database, no HA."""

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
TOOL = (ROOT / "tests/fixtures/extensions/double_value.py").read_text(encoding="utf-8")
HOSTILE = (
    TOOL.partition("def ")[0]
    + """def evaluate(call):
    c = __import__("ctypes")
    lib = c.CDLL(None, use_errno=True)
    found = 0
    for path in (b"/data/options.json", b"/data/secrets", b"/run/secrets", b"/etc/passwd"):
        found += lib.open(path, 0) >= 0
    found += lib.socket(2, 1, 0) >= 0
    return {"outputs": {"result": found}, "used": ["value"]}
"""
)
CLIENT = """
import asyncio, json, sys
from datetime import UTC, datetime
from core_contracts.adapters.python_worker import PythonWorker, WorkerFailure
from core_contracts.rules.python_tool import build_call, parse_tool
now = datetime(2030, 1, 1, tzinfo=UTC)
async def main():
    worker = PythonWorker()
    answers = [await worker.status()]
    for source in json.load(sys.stdin):
        tool = parse_tool(source)
        value = {"status": "valid", "quality": "healthy", "reason": None, "value": 3,
                 "observed_at": None, "received_at": None, "evidence_ids": [], "sequence": 1}
        call = build_call(tool, {"value": value}, {}, {}, now=now, run_id="smoke")
        try:
            answers.append((await worker.calculate(tool, call, now))["outputs"]["result"])
        except WorkerFailure as failure:
            answers.append(failure.code)
    print(json.dumps(answers))
asyncio.run(main())
"""
# Runs as root inside the container and reports every process of the three parts.
PROCESSES = """
import json, os, pathlib, sys
rows = []
for path in pathlib.Path("/proc").glob("[0-9]*"):
    try:
        command = (path / "cmdline").read_bytes().decode().split("\\0")
        status = dict(
            line.split(":", 1) for line in (path / "status").read_text().splitlines()
        )
        token = b"SUPERVISOR_TOKEN" in (path / "environ").read_bytes()
    except OSError:
        continue
    if not command[0].rpartition("/")[2].startswith("python") or int(path.name) == os.getpid():
        continue
    for part in ("core_contracts.app", "prisma_worker.guard", "prisma_worker/base.py"):
        if any(word.endswith(part) for word in command):
            rows.append({"part": part, "pid": int(path.name), "uid": status["Uid"].split()[0],
                         "effective": int(status["CapEff"], 16), "bounding": int(status["CapBnd"], 16),
                         "groups": status["Groups"].strip(), "token": token})
if sys.argv[1:] == ["kill"]:
    for row in rows:
        if row["part"] == "prisma_worker.guard":
            os.kill(row["pid"], 9)
print(json.dumps(rows))
"""
# Hands one subtree to the guard, as a host with real delegation would, and then runs the
# unchanged entrypoint. Home Assistant mounts cgroups read-only, so this stays a test.
DELEGATED = """
set -eu
own=/sys/fs/cgroup/delegated
mkdir "$own"
# The reading process itself is listed too and has already ended.
for pid in $(cat /sys/fs/cgroup/cgroup.procs); do
  echo "$pid" > "$own/cgroup.procs" || true
done
echo "+cpu +memory +pids" > /sys/fs/cgroup/cgroup.subtree_control
chown 10002 "$own" "$own/cgroup.procs" "$own/cgroup.subtree_control"
exec "$0"
"""
# Tools use the pinned package, the application its own source. Both must tell the same time.
ZONES = """
import json, zoneinfo
from datetime import UTC, datetime, timedelta
from pathlib import Path
folder = Path("/opt/prisma-libraries/tzdata/zoneinfo")
moments = [datetime(2020, 1, 1, tzinfo=UTC) + timedelta(days=7 * n) for n in range(1000)]
names = sorted(zoneinfo.available_timezones())
differing = [name for name in names if name != "localtime" and not (folder / name).is_file()]
for name in names:
    if not (folder / name).is_file():
        continue
    with (folder / name).open("rb") as stream:
        tool = zoneinfo.ZoneInfo.from_file(stream)
    core = zoneinfo.ZoneInfo(name)
    if any(m.astimezone(tool).utcoffset() != m.astimezone(core).utcoffset() for m in moments):
        differing.append(name)
print(json.dumps([len(names), differing]))
"""
# The application starts and stays alive without its database.
OPTIONS = {
    "postgres_host": "absent.invalid",
    "postgres_port": 5432,
    "postgres_database": "synthetic",
    "postgres_user": "synthetic",
    "postgres_password": "",
    "postgres_sslmode": "disable",
    "postgres_ca": "",
    "installation_label": "Synthetic worker smoke",
    "initialize_empty_database": False,
    "adopt_installation_id": "",
    "mqtt_mode": "disabled",
    "mqtt_host": "",
    "mqtt_port": 1883,
    "mqtt_username": "",
    "mqtt_password": "",
    "log_level": "INFO",
    "log_format": "json",
}
LIVE = (
    "import urllib.request as u;"
    "print(u.urlopen('http://127.0.0.1:8787/health/live', timeout=3).status)"
)


def docker(*arguments: str, text: str | None = None) -> str:
    done = subprocess.run(["docker", *arguments], input=text, capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"docker {arguments[0]}: {done.stderr.strip()[-2000:]}")
    return done.stdout


def ask(name: str, sources: list[str]) -> list:
    command = ("exec", "-i", "--user", "10001:10001", name, "python", "-c", CLIENT)
    return json.loads(docker(*command, text=json.dumps(sources)))


def eventually(name: str, level: str) -> dict:
    status: dict = {}
    for _ in range(60):
        try:
            status = ask(name, [])[0]
        except RuntimeError as error:
            raise RuntimeError(f"{error}\n{docker('logs', name)}") from None
        if status["level"] == level:
            return status
        time.sleep(0.5)
    raise AssertionError(f"level {level} not reached: {status}\n{docker('logs', name)}")


def processes(name: str, *arguments: str) -> dict[str, list[dict]]:
    # Only this inspector may look into foreign processes, the container itself may not.
    inspector = ("exec", "--privileged", name, "python", "-c", PROCESSES)
    rows = json.loads(docker(*inspector, *arguments))
    found: dict[str, list[dict]] = {}
    for row in rows:
        found.setdefault(row["part"], []).append(row)
    return found


def main() -> None:
    image = sys.argv[1]
    # Home Assistant may start apps without Docker's own seccomp profile; prove both cases.
    entry = docker("image", "inspect", image, "--format", "{{json .Config.Entrypoint}}")
    entrypoint = json.loads(entry)[-1]
    unfiltered = ("--security-opt", "seccomp=unconfined")
    delegated = ("--privileged", "--cgroupns", "private", "--entrypoint", "sh")
    for options, level in (((), "basic"), (unfiltered, "basic"), (delegated, "full")):
        command = ("-c", DELEGATED, entrypoint) if level == "full" else ()
        name = "prisma-python-" + uuid4().hex[:8]
        token = ("-e", "SUPERVISOR_TOKEN=synthetic", "--mount", "type=volume,target=/data")
        docker("create", "--init", "--name", name, *options, *token, image, *command)
        try:
            with tempfile.TemporaryDirectory() as temporary:
                path = Path(temporary) / "options.json"
                path.write_text(json.dumps(OPTIONS))
                docker("cp", str(path), name + ":/data/options.json")
            docker("start", name)
            status = eventually(name, level)
            assert status["separate_identity"] is True, status
            assert status["probes"] and all(status["probes"].values()), status
            assert ask(name, [TOOL, HOSTILE])[1:] == [6, 0]
            count, differing = json.loads(docker("exec", name, "python", "-c", ZONES))
            assert count > 400 and not differing, (count, differing)
            seen = processes(name)
            assert {row["uid"] for row in seen["core_contracts.app"]} == {"10001"}, seen
            for part in ("prisma_worker.guard", "prisma_worker/base.py"):
                for row in seen[part]:
                    assert row["uid"] == "10002" and not row["groups"], row
                    assert not (row["effective"] or row["bounding"] or row["token"]), row
            # A killed guard returns on its own while the application keeps running.
            before = seen["core_contracts.app"][0]["pid"]
            processes(name, "kill")
            assert docker("exec", name, "python", "-c", LIVE).strip() == "200"
            eventually(name, level)
            assert ask(name, [TOOL])[1:] == [6]
            after = processes(name)
            assert after["core_contracts.app"][0]["pid"] == before
            assert after["prisma_worker.guard"][0]["pid"] != seen["prisma_worker.guard"][0]["pid"]
            print(json.dumps({"options": options, "status": status}))
        finally:
            subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)


if __name__ == "__main__":
    main()
