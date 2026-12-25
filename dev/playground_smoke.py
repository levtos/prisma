"""The five acceptance cases of #346 on one finished image, with files only.

    uv run python dev/playground_smoke.py core-contracts:smoke

No case changes the image or its code: what is new comes from ``docs/playground`` through
the interface of the page. Creates and removes only uniquely named test resources.
"""

import asyncio
import json
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

try:
    from dev.playground_cases import CASES, registry
except ModuleNotFoundError:  # started as a script
    from playground_cases import CASES, registry

from core_contracts.clock import SystemClock

HERE = Path(__file__).resolve().parent
# The page is only answered from the address Home Assistant gives its supervisor.
SUBNET, SUPERVISOR = "172.30.32.0/23", "172.30.32.2"
OTHERS = "172.30.33.0/24"  # so that no other container takes that address first
OPTIONS = {
    "postgres_host": "postgres",
    "postgres_port": 5432,
    "postgres_database": "core_contracts_test",
    "postgres_user": "postgres",
    "postgres_password": "",
    "postgres_sslmode": "disable",
    "postgres_ca": "",
    "installation_label": "Synthetic playground",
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


def docker(*arguments: str, check: bool = True) -> str:
    done = subprocess.run(["docker", *arguments], capture_output=True, text=True)
    if check and done.returncode:
        raise RuntimeError(f"docker {arguments[0]}: {done.stderr.strip()[-2000:]}")
    return done.stdout.strip()


class Image:
    """The house of ``playground_cases``, built from containers of one image."""

    def __init__(self, image: str) -> None:
        self.image, self.clock = image, SystemClock()
        prefix = "prisma-play-" + uuid4().hex[:8]
        self.network, self.db, self.app, self.volume, self.ha = (
            f"{prefix}-{part}" for part in ("net", "db", "app", "data", "ha")
        )
        self.person: subprocess.Popen[str] | None = None

    def now(self) -> datetime:
        return self.clock.now_utc()

    async def wait(self, seconds: float) -> None:
        await self.clock.sleep(seconds)

    async def open(self) -> None:
        docker("network", "create", "--subnet", SUBNET, "--ip-range", OTHERS, self.network)
        docker("volume", "create", self.volume)
        docker(
            *("run", "-d", "--name", self.db, "--network", self.network),
            *("--network-alias", "postgres", "-e", "POSTGRES_HOST_AUTH_METHOD=trust"),
            *("-e", "POSTGRES_DB=core_contracts_test", "postgres:17-bookworm"),
        )
        docker(
            *("create", "-i", "--init", "--name", self.ha, "--network", self.network),
            *("--ip", SUPERVISOR, "--network-alias", "supervisor", "--entrypoint", "python"),
            *(self.image, "-u", "/house/playground_house.py", self.app),
        )
        docker(
            *("create", "--init", "--name", self.app, "--network", self.network),
            *("-e", "SUPERVISOR_TOKEN=synthetic"),
            *("--mount", f"type=volume,source={self.volume},target=/data", self.image),
        )
        with tempfile.TemporaryDirectory() as temporary:
            house = Path(temporary) / "house"
            house.mkdir()
            for name in ("fake_ha.py", "playground_house.py"):
                (house / name).write_bytes((HERE / name).read_bytes())
            docker("cp", str(house), f"{self.ha}:/house")
            options = Path(temporary) / "options.json"
            options.write_text(json.dumps(OPTIONS))
            docker("cp", str(options), f"{self.app}:/data/options.json")
        self.person = subprocess.Popen(
            ["docker", "start", "-ai", self.ha],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        docker("start", self.app)
        await self.ready(connected=False)  # without sources nothing is asked yet

    def close(self) -> None:
        if self.person:
            self.person.kill()
        docker("rm", "-f", "-v", self.app, self.ha, self.db, check=False)
        docker("volume", "rm", self.volume, check=False)
        docker("network", "rm", self.network, check=False)

    def tell(self, **order: Any) -> Any:
        assert self.person and self.person.stdin and self.person.stdout
        self.person.stdin.write(json.dumps(order) + "\n")
        self.person.stdin.flush()
        line = self.person.stdout.readline()
        if not line:
            raise RuntimeError(docker("logs", "--tail", "50", self.ha, check=False))
        return json.loads(line)

    async def ready(self, connected: bool = True) -> None:
        """Up again means: the page answers and Home Assistant is connected."""
        found: Any = None
        for _ in range(180):
            found = self.tell(do="ask", path="diagnostics", body=None)
            if found["status"] == 200 and (
                not connected or found["body"]["bridge_protocol_selected"] == 2
            ):
                return
            await self.wait(0.5)
        raise AssertionError(f"not ready: {found}")

    async def ask(self, path: str, body: dict[str, Any] | None = None) -> Any:
        found = self.tell(do="ask", path=path, body=body)
        while found["status"] == 429:  # as patient as the page
            await self.wait(2)
            found = self.tell(do="ask", path=path, body=body)
        if found["status"] != 200:
            raise AssertionError(path, found)
        return found["body"]

    async def report(self, entity: str, state: str, attributes: dict[str, Any]) -> None:
        self.tell(do="report", entity=entity, state=state, attributes=attributes)

    async def appointments(self, entity: str, events: list[dict[str, Any]] | None) -> None:
        self.tell(do="appointments", entity=entity, events=events)

    async def restart(self) -> None:
        docker("restart", "--time", "30", self.app)
        await self.ready()

    async def sources(self) -> None:
        """The sources exist, as after setting them up on the page. The rules do not."""
        plan = await self.ask(
            "registry/batch/preview", {"expected_active_revision": 0, "config": registry()}
        )
        done = {"preview_id": plan["preview_id"], "request_id": uuid4().hex}
        await self.ask("registry/batch/save", {**done, "confirm_retention": True})
        await self.ready()


async def main() -> None:
    house = Image(sys.argv[1])
    digest = docker("image", "inspect", "-f", "{{.Id}}", house.image)
    try:
        await house.open()
        await house.sources()
        for name, case in CASES.items():
            started = house.clock.monotonic()
            await case(house)
            print(f"PASS {name}: {(case.__doc__ or '').strip()} "
                  f"({house.clock.monotonic() - started:.0f} s)", flush=True)  # fmt: skip
        assert docker("inspect", "-f", "{{.Image}}", house.app) == digest
        print("PASS: explanation, restart, lost source and way back on one unchanged image")
    except BaseException:
        print(docker("logs", "--tail", "60", house.app, check=False), file=sys.stderr)
        raise
    finally:
        house.close()


if __name__ == "__main__":
    asyncio.run(main())
