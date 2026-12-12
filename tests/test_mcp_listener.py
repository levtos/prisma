"""Exercise the dedicated read-only listener, never a production endpoint."""

import json
import logging
from pathlib import Path
from unittest.mock import patch

import yaml
from aiohttp import web

from core_contracts import mcp
from core_contracts.app import diagnostic_options
from core_contracts.security import Tokens


def headers(key):
    return {
        "Authorization": f"Bearer {key}",
        "Accept": "text/event-stream, application/json",
        "MCP-Protocol-Version": "2025-11-25",
    }


def rpc(method, **params):
    return {"jsonrpc": "2.0", "id": 11, "method": method, "params": params}


async def test_default_and_occupied_port_are_closed(runtime, tmp_path, monkeypatch):
    cfg = yaml.safe_load((Path(__file__).parents[1] / "wuschel/config.yaml").read_text())
    assert cfg["options"]["mcp_enabled"] is diagnostic_options().mcp_enabled is False
    assert cfg["ports"][f"{mcp.PORT}/tcp"] is None
    keys = Tokens(tmp_path)
    assert await mcp.start_listener(False, runtime, keys) is None
    assert not keys.mcp_enabled

    async def unavailable(*args):
        raise OSError("synthetic busy port")

    monkeypatch.setattr(web.TCPSite, "start", unavailable)
    assert await mcp.start_listener(True, runtime, keys) is None
    assert not keys.mcp_enabled


async def test_real_listener_opt_in_and_explicit_key_rotation(runtime, tmp_path, monkeypatch):
    keys = Tokens(tmp_path)
    factory = web.TCPSite
    monkeypatch.setattr(web, "TCPSite", lambda runner, host, port: factory(runner, "127.0.0.1", 0))
    runner = await mcp.start_listener(True, runtime, keys)
    assert runner is not None
    try:
        assert keys.mcp_enabled and not (tmp_path / "mcp_read_token").exists()
        assert {route.resource.canonical for route in runner.app.router.routes()} == {"/mcp"}
    finally:
        await runner.cleanup()


async def test_mcp_isolated_transport_and_safe_logging(runtime, tmp_path, aiohttp_client, caplog):
    keys = Tokens(tmp_path)
    keys.enable_mcp()
    key = keys.rotate("mcp_read")
    client = await aiohttp_client(mcp.application(runtime, keys))
    caplog.set_level(logging.INFO, logger=mcp.__name__)

    async def call(body, **extra):
        return await client.post("/mcp", headers=headers(key) | extra, json=body)

    ping = rpc("ping")
    for secret in ("", *keys.values.values()):
        assert (await call(ping, Authorization="Bearer " + secret)).status == 401
    assert (await call(ping, Origin="https://example.invalid")).status == 403
    assert (await client.get("/api/v1/tokens", headers=headers(key))).status == 404
    assert (await client.get("/mcp", headers=headers(key))).status == 405
    assert (await call(ping, Accept="text/html")).status == 406
    assert (await call(ping, **{"MCP-Protocol-Version": "bad"})).status == 400
    assert (await call(rpc("ping", data="x" * 9000))).status == 413
    init = await call(
        rpc(
            "initialize",
            protocolVersion="2025-11-25",
            clientInfo={"name": "probe", "version": "1"},
            capabilities={},
        )
    )
    assert (await init.json())["result"]["serverInfo"]["name"] == "prisma"
    assert (await call({"jsonrpc": "2.0", "method": "notifications/initialized"})).status == 202
    tools = (await (await call(rpc("tools/list"))).json())["result"]["tools"]
    assert {t["name"] for t in tools} == {
        "zustand",
        "vertrag",
        "vertraege",
        "herkunft",
        "regel_erklaerung",
        "luecken",
        "verlauf",
    }
    assert all(t["annotations"]["readOnlyHint"] for t in tools)
    assert (await (await call(rpc("tools/call", name="zustand"))).json())["result"][
        "isError"
    ] is False
    for name, args in [
        ("tokens/rotate", {}),
        ("vertraege", {"limit": 50}),
        ("vertrag", {"id": "../x"}),
        ("zustand", {"write": True}),
    ]:
        body = await (await call(rpc("tools/call", name=name, arguments=args))).json()
        assert body["error"]["code"] == -32602
    assert (await call(ping | {"id": key})).status == 400
    keys.rotate("mcp_read")
    assert (await call(ping)).status == 401
    assert any(r.msg == "mcp_access" and r.operation == "zustand" for r in caplog.records)
    assert key not in str([r.__dict__ for r in caplog.records])


async def test_projection_filters_private_data_and_unconfirmed_publications(
    runtime, tmp_path, aiohttp_client
):
    keys = Tokens(tmp_path)
    keys.enable_mcp()
    key = keys.rotate("mcp_read")
    client = await aiohttp_client(mcp.application(runtime, keys))

    async def read(name, **args):
        result = await client.post(
            "/mcp", headers=headers(key), json=rpc("tools/call", name=name, arguments=args)
        )
        body = await result.json()
        assert "private-fixture" not in json.dumps(body)
        return body["result"]

    marker = "private-fixture"
    runtime.state.tables["contract_state_current"]["fixture.echo"] = {
        "available": True,
        "contract_health": "healthy",
        "fields": {
            "count": {
                "value": 0,
                "quality": "healthy",
                "status": "held",
                "evidence": [marker],
                "reasons": [{"code": "input_stale", "source_id": marker, "detail": marker}],
                "configuration": {
                    "complete": False,
                    "hints": [{"code": "catalog_assignment_missing", "message": marker}],
                },
            },
            "origin": {"value": "known_automatic", "status": "valid"},
            "name": {"value": marker, "status": "valid"},
            "api_token": {"value": 42, "status": "valid"},
        },
    }
    runtime.state.tables["history_gap"]["gap"] = {"reason": marker}
    with patch.object(type(runtime), "ready", property(lambda self: True)):
        runtime.confirmed = False
        assert (await read("vertrag", id="fixture.echo"))["isError"]
        runtime.confirmed = True
        assert (await read("vertraege"))["structuredContent"]["items"][0]["id"] == "fixture.echo"
        info = (await read("vertrag", id="fixture.echo"))["structuredContent"]["fields"]
        assert info["count"]["value"] == 0 and info["count"]["status"] == "held"
        assert info["count"]["evidence_count"] == 1
        assert "api_token" not in info and info["name"]["value_redacted"]
        assert (await read("herkunft", id="fixture.echo"))["structuredContent"]["origins"] == {
            "origin": "known_automatic"
        }
        detail = (await read("regel_erklaerung", id="fixture.echo", field="count"))[
            "structuredContent"
        ]
        assert list(detail["fields"]) == ["count"] and "value" not in detail["fields"]["count"]
        assert detail["fields"]["count"]["reasons"] == ["input_stale"]
        assert detail["fields"]["count"]["configuration"] == {
            "complete": False,
            "hints": ["catalog_assignment_missing"],
        }
        assert (await read("luecken"))["structuredContent"]["items"][-1]["reason"] == "other"


async def test_activation_and_netflix_stay_private(runtime, config, tmp_path, aiohttp_client):
    from tests.test_beta3_authoring import envelope
    from tests.test_netflix import RESOLVER, TITLE, send, setup

    keys = Tokens(tmp_path)
    assert await mcp.start_listener(False, runtime, keys) is None
    doc = await setup(runtime, config)
    await send(runtime)
    draft = await runtime.submit("draft_create", {"config": doc})
    command = await envelope(runtime, draft)
    title = "Synthetic restricted episode"
    await send(runtime, RESOLVER, media_title=title)
    revision = runtime.state.active_revision
    keys.enable_mcp()
    key = keys.rotate("mcp_read")
    client = await aiohttp_client(mcp.application(runtime, keys))
    with patch.object(type(runtime), "ready", property(lambda self: True)):
        runtime.confirmed = True
        for method, params in [
            ("vertraege", {}),
            ("vertrag", {"id": TITLE}),
            ("activate", command),
        ]:
            response = await client.post(
                "/mcp", headers=headers(key), json=rpc("tools/call", name=method, arguments=params)
            )
            body = await response.json()
            assert title not in json.dumps(body) and key not in json.dumps(body)
            if method == "vertraege":
                assert TITLE not in json.dumps(body["result"]["structuredContent"])
            else:
                # The media namespace is private even for targeted reads.
                assert body["error"]["code"] == -32602
    assert runtime.state.active_revision == revision
    assert (await runtime.submit("activate", command))["revision"] == revision + 1


async def test_mcp_no_key_no_access_and_separate_rate_limit(runtime, tmp_path, aiohttp_client):
    keys = Tokens(tmp_path)
    keys.enable_mcp()
    app = mcp.application(runtime, keys)
    client = await aiohttp_client(app)
    assert (
        await client.post("/mcp", headers=headers("never-issued"), json=rpc("ping"))
    ).status == 401
    auth = headers(keys.rotate("mcp_read"))
    with patch.object(mcp, "local_peer", return_value=False):
        assert (await client.post("/mcp", headers=auth, json=rpc("ping"))).status == 403
    with patch.object(mcp.RateLimiter, "allow", return_value=False):
        assert (await client.post("/mcp", headers=auth, json=rpc("ping"))).status == 429
    assert (await client.post("/mcp", headers=auth, json=rpc("ping"))).status == 200
