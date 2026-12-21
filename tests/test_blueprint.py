from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.rules.blueprint import compile_blueprint, instant, parse_blueprint
from core_contracts.rules.blueprint_expression import parse
from tests.conftest import activate

SOURCE = (Path(__file__).parent / "fixtures/extensions/day_cycle_24.yaml").read_text(
    encoding="utf8"
)


def test_boundary_examples_and_non_integral_microseconds():
    p = compile_blueprint(SOURCE)
    assert len(p.tested) == 7
    inputs = p.spec.tests.defaults
    start = instant(inputs["start"])
    assert p.evaluate(inputs, {}, start - timedelta(seconds=1))["next_due"] == inputs["start"]
    assert (
        p.evaluate({**inputs, "end": start + timedelta(microseconds=25)}, {}, start)["next_change"]
        == "2030-01-01T00:00:00.000002Z"
    )
    assert (
        p.evaluate(inputs, {"digits": 2}, start + timedelta(hours=12, minutes=30))["progress"]
        == 52.08
    )


@pytest.mark.parametrize(
    "bad",
    [
        "k: x\nk: y",
        "x: &x [*x]",
        "!!map {}",
        "---\nx: 1\n---\nx: 2",
        "x: 001",
        "x: " + "[" * 40 + "]" * 40,
    ],
)
def test_bad_files(bad):
    with pytest.raises(ValueError):
        parse_blueprint(bad)


@pytest.mark.parametrize("bad", ["a.b", "a[0]", "x()", "1<2<3", "2**5", "x +"])
def test_restricted_grammar(bad):
    with pytest.raises(ValueError):
        parse(bad)


@pytest.mark.parametrize(
    ("old", "bad"),
    [
        ("phase: 13", "phase: 17"),
        ("fraction * 24", "phase * 24"),
        ("fraction * 24", "missing * 24"),
        ("help:", "unsupported:"),
    ],
)
def test_invalid_blueprint(old, bad):
    with pytest.raises(ValueError):
        compile_blueprint(SOURCE.replace(old, bad))


def commit(plan):
    return {
        "request_id": str(uuid4()),
        "plan_id": plan["plan_id"],
        "plan_digest": plan["plan_digest"],
    }


async def test_blueprint_lifecycle(runtime, config):
    await activate(runtime, config)
    draft = await execute(runtime, "create", {"source": SOURCE}, HUMAN)
    assert runtime.state.active_revision == 1
    plan = await execute(runtime, "preview", draft, HUMAN)
    assert plan["effects"]["affected"] == []
    request = commit(plan)
    saved = await execute(runtime, "activate", request, HUMAN)
    assert saved["revision"] == 2
    assert await execute(runtime, "activate", request, HUMAN) == saved
    assert runtime.state.active_revision == 2
    bundle = await execute(runtime, "export", {"target": plan["target"]}, HUMAN)
    imported = await execute(runtime, "import", {"bundle": bundle}, HUMAN)
    assert imported["edit_no"] == 1
    with pytest.raises(ValueError, match="version_conflict"):
        await execute(runtime, "preview", {"source": SOURCE + "\n"}, HUMAN)


def install_inputs(config):
    for name in ("start", "end"):
        config["sources"].append(
            {
                **config["sources"][0],
                "source_id": "source." + name,
                "source_type": "state",
                "physical_source_key": "physical." + name,
                "value_schema": {"type": "timestamp", "required": True, "physical_state": False},
            }
        )
        config["bindings"].append(
            {
                "binding_id": "binding." + name,
                "source_id": "source." + name,
                "adapter": {"kind": "ha_state", "ha_entity_id": "sensor.synthetic_" + name},
            }
        )
    config.update(config_schema_version=3, fingerprint_version=3)
    return {"contract_id": "demo.phases", "inputs": {"start": "source.start", "end": "source.end"}}


async def test_real_clock_due(runtime, config):
    from tests.test_runtime import obs

    binding = install_inputs(config)
    await activate(runtime, config)
    await runtime.submit("observation", obs(runtime))
    for seq, (name, value) in enumerate(
        [("start", "2026-01-01T00:00:00Z"), ("end", "2026-01-02T00:00:00Z")], 2
    ):
        event = obs(runtime, value).model_copy(
            update={
                "binding_id": "binding." + name,
                "source_id": "source." + name,
                "ingest_seq": seq,
            }
        )
        await runtime.submit("observation", event)
    runtime.clock.advance(1800)
    plan = await execute(runtime, "preview", {"source": SOURCE, "bindings": [binding]}, HUMAN)
    assert plan["comparison"]["demo.phases"]["after"]["phase"] == 13
    await execute(runtime, "activate", commit(plan), HUMAN)
    assert runtime.state.peek("extension_dependency", "demo.phases") == {
        "owner": "demo.phases",
        "target": "day_cycle_24@1",
        "inputs": binding["inputs"],
        "state_ref": "demo.phases",
    }
    assert await execute(runtime, "uses", {"target": "day_cycle_24@1"}, HUMAN) == {
        "contracts": ["demo.phases"]
    }

    def answer():
        contracts = runtime.snapshot()["contracts"]
        assert contracts["fixture.echo"]["fields"]["value"]["value"] is True
        return contracts["demo.phases"]["fields"]["phase"]["value"]

    assert answer() == 13
    runtime.clock.advance(1800)
    await runtime.submit("tick")
    assert answer() == 14
    for v in (2, 3, 1, 2):
        source = SOURCE.replace("version: 1", f"version: {v}")
        plan = await execute(runtime, "preview", {"source": source}, HUMAN)
        assert plan["effects"]["selected"] == ["demo.phases"]
        if v == 2 and runtime.state.active_revision == 2:
            history = plan["comparison"]["demo.phases"]["history"]
            assert history["compared"] == 2
            assert history["changed"] == 0
        await execute(runtime, "rollback" if v == 1 else "activate", commit(plan), HUMAN)
        assert answer() == 14


@pytest.mark.parametrize("kind", ["cli", "mcp"])
async def test_extension_transport(runtime, config, aiohttp_client, tmp_path, kind):
    import asyncio
    import json
    import os
    from unittest.mock import patch

    from core_contracts.api import API
    from core_contracts.extension_cli import request, rpc
    from core_contracts.security import Tokens

    await activate(runtime, config)
    api = API(runtime, Tokens(tmp_path), "synthetic")
    client = await aiohttp_client(api.application())
    base = "/api/v1/management/extensions/v1/"
    path = base + "list"
    headers = {"X-Authoring-Protocol": "2", "X-Prisma-Features": "extensions.v1"}
    assert (await client.post(path, json={}, headers=headers)).status == 401
    issued = await execute(
        runtime, "access", {"name": kind, "mode": "switch", "rotate": True}, HUMAN
    )
    key = issued["token"]
    headers["Authorization"] = "Bearer " + key
    assert (await client.post(base + "access", json={}, headers=headers)).status == 403
    assert (await client.get("/api/v1/system/state", headers=headers)).status == 401
    with patch.dict(os.environ, PRISMA_URL="http://localhost:" + str(client.server.port)):

        async def send(action, body):
            if kind == "cli":
                return await asyncio.to_thread(request, action, body, key)
            result = await asyncio.to_thread(
                rpc,
                {
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "extension_" + action, "arguments": body},
                },
                key,
            )
            assert not result["result"].get("isError")
            return json.loads(result["result"]["content"][0]["text"])

        draft = await send("create", {"source": SOURCE})
        edited = await send("edit", {**draft, "source": SOURCE})
        assert (await send("show", edited))["source"] == SOURCE
        assert (await send("check", edited))["verdict"] == "green"
        plan = await send("preview", edited)
        result = await send("activate", commit(plan))
        assert result["ai"] and result["revision"] == 2
        assert (await send("list", {}))["versions"][0]["version"] == 1
        await execute(runtime, "policy", {"ids": [], "limit": 1}, HUMAN)
        plan = await send("preview", {"target": plan["target"]})
        card = await send("rollback", commit(plan))
        assert card["retry_at"]
        runtime.clock.advance(901)
        await execute(runtime, "accept", {**card, "request_id": str(uuid4())}, HUMAN)
        assert runtime.state.active_revision == 3
        await execute(runtime, "access", {"name": kind, "mode": "off"}, HUMAN)
        assert (await client.post(path, json={}, headers=headers)).status == 401


async def test_plan_conflicts_and_no_effects(runtime, config):
    await activate(runtime, config)
    dry = await execute(runtime, "activate", {"source": SOURCE, "dry_run": True}, HUMAN)
    assert dry["verdict"] == "green" and not runtime.state.tables["extension_probe"]
    p = await execute(runtime, "preview", {"source": SOURCE}, HUMAN)
    runtime.clock.advance(900)
    with pytest.raises(ValueError, match="plan_expired"):
        await execute(runtime, "activate", commit(p), HUMAN)
    assert runtime.state.active_revision == 1
