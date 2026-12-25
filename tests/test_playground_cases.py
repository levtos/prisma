"""The five acceptance cases of #346 in one process; CI plays the same on the finished image."""

import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from aiohttp import ClientSession
from aiohttp.test_utils import TestClient, TestServer

from core_contracts import tool_runs
from core_contracts.adapters.ha import BridgeAdapter
from core_contracts.api import API
from core_contracts.clock import FakeClock, SystemClock
from core_contracts.persistence import MemoryStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry
from dev.fake_ha import FakeHA
from dev.playground_cases import CASES, FILES, registry
from tests.conftest import activate
from tests.test_tool_runs import executor  # noqa: F401


class Process:
    """The real API, engine and Home Assistant adapter; only the clock is an invented one."""

    def __init__(self):
        self.clock = FakeClock(datetime(2030, 6, 21, 10, tzinfo=UTC))
        self.store, self.real = MemoryStore(), SystemClock()
        self.ha = FakeHA(v2=True)

    def now(self):
        return self.clock.now_utc()

    async def open(self):
        self.runtime = Runtime(self.store, self.clock, type_registry())
        await self.runtime.start()
        api = API(self.runtime, None, str(uuid4()), ingress_address="127.0.0.1")
        self.client = TestClient(TestServer(api.application(ingress=True)))
        await self.client.start_server()
        self.session = ClientSession()
        bridge = BridgeAdapter(
            self.runtime, self.session, str(self.server.make_url("/websocket")), "synthetic"
        )
        self.tasks = [
            asyncio.create_task(work())
            for work in (bridge.run, bridge.refresh_worker, bridge.service_worker)
        ]

    async def close(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        await self.client.close()
        await self.session.close()
        await self.runtime.stop()

    async def restart(self):
        await self.close()
        await self.open()

    async def __aenter__(self):
        self.server = TestServer(self.ha.application())
        await self.server.start_server()
        await self.open()
        return self

    async def __aexit__(self, *_):
        await self.close()
        await self.server.close()

    async def ask(self, path, body=None):
        headers = {"X-Authoring-Protocol": "2", "X-Prisma-Features": "extensions.v1"}
        method = "GET" if body is None else "POST"
        async with self.client.request(
            method, "/api/v1/" + path, json=body, headers=headers
        ) as reply:
            found = await reply.json()
            if reply.status != 200:
                raise AssertionError(path, found)
            return found

    async def report(self, entity, state, attributes):
        now, old = self.now().isoformat(), self.ha.states.get(entity)
        stamps = dict.fromkeys(("last_changed", "last_updated", "last_reported"), now)
        new = {"state": state, "attributes": attributes, **stamps}
        self.ha.states[entity] = new
        await self.ha.emit(
            {
                "kind": "changed",
                "entity_id": entity,
                "old_state": old,
                "new_state": new,
                "time_fired": now,
            }
        )
        await self.wait(1)

    async def appointments(self, entity, events):
        self.ha.calendars[entity] = events

    async def wait(self, seconds):
        self.clock.advance(seconds)
        await self.real.sleep(0.005)
        await self.runtime.submit("tick")
        if self.runtime.config:
            waiting = tool_runs.python_contracts(self.runtime.config)
            await tool_runs.run_pending(self.runtime, waiting)


@pytest.mark.parametrize("case", CASES)
async def test_case(case, executor):  # noqa: F811
    async with Process() as house:
        await activate(house.runtime, registry())
        await CASES[case](house)


def test_every_example_file_is_played():
    used = {path.name for path in FILES.rglob("*.*") if path.suffix in (".py", ".yaml")}
    text = (FILES.parents[1] / "dev/playground_cases.py").read_text(encoding="utf-8")
    stems = {name.partition(".")[0] for name in used}
    assert len(used) == 14 and all(stem in text for stem in stems)
