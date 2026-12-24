"""The live connection sends only what changed; older readers still get everything."""

import asyncio
import json
from contextlib import aclosing
from uuid import uuid4

import pytest
from aiohttp import WSMsgType, web
from core_contracts_client import CoreContractsClient

from core_contracts.api import API
from core_contracts.security import Tokens
from tests.conftest import activate
from tests.test_runtime import obs


@pytest.fixture
async def service(runtime, config, tmp_path, aiohttp_server):
    """Two contracts with a source each."""
    for group in ("sources", "bindings", "contracts"):
        row = json.dumps(config[group][0])
        for old, new in (
            ("source.a", "source.b"),
            ("binding.a", "binding.b"),
            ("physical.a", "physical.b"),
            ("example_1", "example_2"),
            ("fixture.echo", "fixture.other"),
        ):
            row = row.replace(old, new)
        config[group].append(json.loads(row))
    await activate(runtime, config)
    tokens = Tokens(tmp_path)
    identity = str(uuid4())
    server = await aiohttp_server(API(runtime, tokens, identity).application())
    return server, tokens.values["consumer"], identity


async def connect(client, token, protocol, contracts=None):
    socket = await client.ws_connect("/api/v1/ws", headers={"Authorization": f"Bearer {token}"})
    await socket.send_json({"type": "hello", "protocol_version": protocol})
    assert (await socket.receive_json())["protocol_version"] == protocol
    assert (await socket.receive_json())["type"] == "service_state"
    await socket.send_json({"type": "subscribe", "contracts": contracts})
    return socket, await socket.receive_json()


async def change(runtime, value, sequence, name="a"):
    runtime.clock.advance(1)
    event = obs(runtime, value).model_copy(
        update={
            "source_id": f"source.{name}",
            "binding_id": f"binding.{name}",
            "ingest_seq": sequence,
        }
    )
    await runtime.submit("observation", event)


async def test_both_protocols_describe_the_same_state(runtime, service, aiohttp_client):
    server, token, _ = service
    client = await aiohttp_client(server)
    old, before = await connect(client, token, 1)
    new, _ = await connect(client, token, 2)
    only, _ = await connect(client, token, 2, ["fixture.other"])
    await change(runtime, True, 100)
    full, short, nothing = [await socket.receive_json() for socket in (old, new, only)]
    assert full.keys() == before.keys() - {"publication_confirmed", "id"} | {"prev_seq"}
    assert set(full["contracts"]) == {"fixture.echo", "fixture.other"}
    assert short["contracts"] == {"fixture.echo": full["contracts"]["fixture.echo"]}
    assert short["removed"] == nothing["removed"] == [] and nothing["contracts"] == {}
    for event in (full, short, nothing):
        assert event["prev_seq"] == before["publication_seq"]
        assert event["publication_seq"] == full["publication_seq"]
    merged = {**before["contracts"], **short["contracts"]}
    assert merged == full["contracts"]


async def test_a_disabled_contract_is_named_as_removed(runtime, config, service, aiohttp_client):
    server, token, _ = service
    client = await aiohttp_client(server)
    old, before = await connect(client, token, 1)
    new, _ = await connect(client, token, 2)
    await activate(runtime, {**config, "contracts": config["contracts"][:1]})
    state = dict(before["contracts"])
    async with asyncio.timeout(5):
        while True:
            full, short = await old.receive_json(), await new.receive_json()
            assert full["type"] == short["type"]
            if full["type"] != "delta":
                continue
            state = {k: v for k, v in state.items() if k not in short["removed"]}
            state |= short["contracts"]
            assert state == full["contracts"]
            if "fixture.other" not in full["contracts"]:
                break
    assert short["removed"] == ["fixture.other"]


async def test_a_change_without_its_own_delta_is_in_the_next_one(runtime, service, aiohttp_client):
    server, token, _ = service
    socket, _ = await connect(await aiohttp_client(server), token, 2)
    state = runtime.state.clone()
    state.tables["contract_state_current"]["fixture.other"]["display_name"] = "changed"
    await runtime._commit(state)
    await change(runtime, True, 100)
    event = await socket.receive_json()
    assert set(event["contracts"]) == {"fixture.echo", "fixture.other"}


async def test_an_unknown_protocol_is_refused(service, aiohttp_client):
    server, token, _ = service
    client = await aiohttp_client(server)
    socket = await client.ws_connect("/api/v1/ws", headers={"Authorization": f"Bearer {token}"})
    await socket.send_json({"type": "hello", "protocol_version": 3})
    assert (await socket.receive()).type == WSMsgType.CLOSE
    assert socket.close_code == 1002


async def test_the_client_always_hands_over_the_whole_state(runtime, service):
    server, token, identity = service
    async with (
        CoreContractsClient(str(server.make_url("")), token, identity) as client,
        aclosing(client.subscribe()) as events,
        asyncio.timeout(5),
    ):
        async for event in events:
            if event["type"] == "snapshot":
                break
        for number, source in enumerate(("a", "b", "a")):
            await change(runtime, number != 2, 100 + number, source)
            event = await anext(events)
            assert event["type"] == "delta" and "removed" not in event
            assert event["contracts"] == json.loads(
                json.dumps(runtime.snapshot()["contracts"], default=str)
            )


async def test_the_client_falls_back_for_an_older_server(aiohttp_server):
    identity = str(uuid4())
    asked = []

    async def info(request):
        return web.json_response({"installation_id": identity})

    async def websocket(request):
        socket = web.WebSocketResponse()
        await socket.prepare(request)
        asked.append((await socket.receive_json())["protocol_version"])
        if asked[-1] != 1:
            await socket.close(code=1002)
            return socket
        await socket.send_json({"type": "welcome", "installation_id": identity})
        await socket.receive_json()
        state = {"epoch_id": "e", "contracts": {"a": 1, "b": 2}}
        await socket.send_json({"type": "snapshot", "publication_seq": 1, **state})
        state["contracts"] = {"a": 3}
        await socket.send_json({"type": "delta", "prev_seq": 1, "publication_seq": 2, **state})
        await socket.receive()
        return socket

    app = web.Application()
    app.router.add_get("/api/v1/info", info)
    app.router.add_get("/api/v1/ws", websocket)
    server = await aiohttp_server(app)
    async with (
        CoreContractsClient(str(server.make_url("")), "test", identity) as client,
        aclosing(client.subscribe()) as events,
        asyncio.timeout(0.9),  # without the usual pause before a new attempt
    ):
        assert (await anext(events))["contracts"] == {"a": 1, "b": 2}
        assert (await anext(events))["contracts"] == {"a": 3}
    assert asked == [2, 1]
