"""Function descriptors and the existing, installation-bound reverse command path."""

import asyncio
from datetime import timedelta
from uuid import uuid4

import aiohttp
import pytest

from core_contracts.adapters.ha import BridgeAdapter
from core_contracts.ha_projection import ProjectionCache, command_buttons
from dev.fake_ha import FakeHA

from .test_beta_sleep import ready
from .test_ha_request_ids import until


async def test_functions_follow_allowed_arguments_without_enabling_other_commands(runtime, config):
    await ready(
        runtime,
        config,
        button_sources={"alpha": ["on_key", "off_key"], "other": ["up"]},
        gestures=["short"],
    )
    cache = ProjectionCache()
    legacy = cache.snapshot(runtime)
    assert "buttons" not in legacy
    current = cache.snapshot(runtime, domain="orbis", include_buttons=True)
    assert current["contracts"] == legacy["contracts"]
    assert current["type"] == "orbis/project_contracts"
    assert [b["available"] for b in current["buttons"]] == [True, True, False, False, False, False]
    assert [b["name"] for b in current["buttons"][:3]] == [
        "alpha · Licht an",
        "alpha · Licht aus",
        "alpha · Arbeitslicht",
    ]
    assert not command_buttons(None, runtime.types)
    flow = runtime.config.contracts[0]
    for contracts in [(flow, flow), (flow.model_copy(update={"enabled": False}),)]:
        assert not command_buttons(
            runtime.config.model_copy(update={"contracts": contracts}), runtime.types
        )
    runtime.confirmed = False
    assert cache.snapshot(runtime, domain="orbis", include_buttons=True)["buttons"] == []


@pytest.mark.parametrize(
    "domain,features,has_buttons",
    [
        ("traber", ["command_ingress_v1"], False),
        ("orbis", ["command_ingress_v1"], False),
        ("orbis", ["command_buttons_v1"], False),
        ("orbis", ["command_ingress_v1", "command_buttons_v1"], True),
        ("synthetic_bridge", ["command_ingress_v1", "command_buttons_v1"], True),
    ],
)
async def test_negotiated_projection_and_button_sequence(
    runtime, config, aiohttp_server, domain, features, has_buttons
):
    runtime.installation_id = str(uuid4())
    await ready(runtime, config, button_sources={"example": ["on_key", "off_key"]})
    fake = FakeHA(v2=True, projection=True, domain=domain, features=features)
    server = await aiohttp_server(fake.application())
    async with aiohttp.ClientSession() as session:
        adapter = BridgeAdapter(runtime, session, str(server.make_url("/websocket")), "synthetic")
        tasks = [
            asyncio.create_task(adapter.connect(runtime.config)),
            asyncio.create_task(adapter.projection_worker()),
        ]
        try:

            def requests(method):
                return [r for r in fake.requests if r["type"] == f"{domain}/{method}"]

            await until(lambda: requests("project_contracts"))
            snapshot = requests("project_contracts")[0]
            assert ("buttons" in snapshot) is has_buttons
            if not has_buttons:
                return
            descriptors = snapshot["buttons"]
            assert len(descriptors) == 3 and all(b["available"] for b in descriptors)
            cursor = runtime.read_buttons(None)["cursor"]
            socket = next(iter(fake.sockets))
            now = runtime.clock.now_utc()
            for index, row in enumerate(descriptors, 1):
                assert row["command"] == "button_gesture"
                assert row["contract_id"] == "fixture.sleep"
                request_id = str(uuid4())
                event = dict(
                    kind="command_request",
                    request_id=request_id,
                    installation_id=runtime.installation_id,
                    ha_epoch_id=adapter.contexts.epoch,
                    issued_at=now.isoformat(),
                    valid_until=(now + timedelta(seconds=30)).isoformat(),
                    contract_id=row["contract_id"],
                    command=row["command"],
                    arguments=row["arguments"],
                )
                await socket.send_json(
                    {"type": "event", "id": requests("command_subscribe")[0]["id"], "event": event}
                )
                await until(lambda: len(requests("command_result")) == index)
                reply = requests("command_result")[-1]
                assert reply["request_id"] == request_id and reply["result"]["status"] == "accepted"
                logged = await runtime.store.get("command_log", request_id)
                assert logged["command"]["origin"]["actor"] == domain
            rows = runtime.read_buttons(cursor)["events"]
            assert [(r["source"], r["button"], r["gesture"]) for r in rows] == [
                ("example", "on_key", "short"),
                ("example", "off_key", "short"),
                ("example", "on_key", "long"),
            ]
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
