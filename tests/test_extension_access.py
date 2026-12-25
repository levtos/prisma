"""Rights, emergency stop, limit, rotation, waiting cards and undoing (design §4)."""

import asyncio
import json
import os
import socket
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest

from core_contracts import blueprint_changes, library
from core_contracts.api import API
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.extension_actions import ACTIONS, CLIENT_ACTIONS, MODES, allowed, mcp_tools
from core_contracts.extension_cli import Refused, request, rpc
from core_contracts.extension_documents import head_of, outline, render
from core_contracts.model import canonical, checksum
from core_contracts.security import Tokens, extension_actor
from tests.conftest import activate
from tests.test_toolbox_matrix import (
    ROOM,
    bumped,
    commit,
    contract,
    install,
    observe,
    switch,
    wire_sources,
)

SOURCE = (Path(__file__).parent / "fixtures/extensions/day_cycle_24.yaml").read_text("utf8")
BASE = "/api/v1/management/extensions/v1/"
HEADERS = {"X-Authoring-Protocol": "2", "X-Prisma-Features": "extensions.v1"}


async def grant(runtime, name="cli", mode="switch", **extra):
    issued = await execute(
        runtime, "access", {"name": name, "mode": mode, "rotate": True, **extra}, HUMAN
    )
    return issued["token"], f"{name}:{checksum(checksum(issued['token']))}"


def click(card):
    return {**{k: card[k] for k in ("pending_id", "display_revision")}, "request_id": str(uuid4())}


async def test_the_first_list_after_a_start_reads_no_file_again(runtime, config):
    await activate(runtime, config)
    await switch(runtime, {"source": SOURCE})
    described = blueprint_changes.described
    described.cache_clear()
    await blueprint_changes.read_library(runtime)
    read = described.cache_info().misses
    assert read > len(library.tools())
    await execute(runtime, "list", {}, HUMAN)
    assert described.cache_info().misses == read


async def waiting(runtime):
    return (await execute(runtime, "list", {}, HUMAN))["pending"]


async def put(runtime, actor, body, action="activate"):
    plan = await execute(runtime, "preview", body, actor)
    return await execute(runtime, action, commit(plan), actor)


async def test_rights_follow_the_mode_and_never_reach_your_actions(runtime, config):
    await activate(runtime, config)
    for mode in ("read", "prepare", "switch"):
        _, actor = await grant(runtime, mode=mode)
        for action, (needed, _) in ACTIONS.items():
            may = needed is not None and MODES.index(mode) >= MODES.index(needed)
            assert allowed(mode, action) is may
            if not may:
                with pytest.raises(ValueError, match="access_denied"):
                    await execute(runtime, action, {}, actor)
        assert (await execute(runtime, "list", {}, actor))["revision"] == 1
        rows = (await execute(runtime, "usable", {}, actor))["rows"]
        assert rows and not any({"value", "at"} & row.keys() for row in rows)
    assert all("value" in r for r in (await execute(runtime, "usable", {}, HUMAN))["rows"])
    # A trial of a switch only needs the right to prepare.
    _, actor = await grant(runtime, mode="prepare")
    dry = await execute(runtime, "activate", {"source": SOURCE, "dry_run": True}, actor)
    assert dry["verdict"] == "green" and runtime.state.active_revision == 1


@pytest.mark.parametrize("name", ["cli", "mcp"])
async def test_same_refusal_through_cli_and_mcp(
    runtime, config, aiohttp_client, tmp_path, monkeypatch, name
):
    resolve = socket.getaddrinfo
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, *a, **k: resolve("127.0.0.1" if host == "localhost" else host, *a, **k),
    )
    await activate(runtime, config)
    client = await aiohttp_client(API(runtime, Tokens(tmp_path), "synthetic").application())
    key, _ = await grant(runtime, name, "read")

    async def refusal(action, body):
        if name == "cli":
            with pytest.raises(Refused) as no:
                await asyncio.to_thread(request, action, body, key)
            assert key not in str(no.value)
            return no.value.code, no.value.message
        call = {
            "id": 1,
            "method": "tools/call",
            "params": {"name": "extension_" + action, "arguments": body},
        }
        reply = (await asyncio.to_thread(rpc, call, key))["result"]
        assert reply["isError"] and key not in json.dumps(reply)
        found = json.loads(reply["content"][0]["text"])
        return found["error"], found["message"]

    with patch.dict(os.environ, PRISMA_URL="http://localhost:" + str(client.server.port)):
        code, message = await refusal("create", {"source": SOURCE})
        assert code == "access_denied" and "–" in message
        await execute(runtime, "access", {"name": name, "mode": "switch"}, HUMAN)
        assert (await refusal("show", {"target": "nothing@1"}))[0] == "not_found"
        # The document never travels back in a refusal.
        assert "private_text" not in " ".join(await refusal("check", {"source": "private_text"}))
        await execute(runtime, "access", {"name": name, "mode": "off"}, HUMAN)
        assert (await refusal("list", {}))[0] == "unauthorized"


async def test_app_cli_and_mcp_see_the_same_effects_and_meet_the_same_limit(
    runtime, config, aiohttp_client, tmp_path, monkeypatch
):
    resolve = socket.getaddrinfo
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, *a, **k: resolve("127.0.0.1" if host == "localhost" else host, *a, **k),
    )
    await activate(runtime, config)
    client = await aiohttp_client(API(runtime, Tokens(tmp_path), "synthetic").application())
    cli_key, _ = await grant(runtime, "cli")
    mcp_key, _ = await grant(runtime, "mcp")

    def mcp(action, body):
        call = {
            "id": 1,
            "method": "tools/call",
            "params": {"name": "extension_" + action, "arguments": body},
        }
        return json.loads(rpc(call, mcp_key)["result"]["content"][0]["text"])

    async def both(action, body):
        return (
            await asyncio.to_thread(request, action, body, cli_key),
            await asyncio.to_thread(mcp, action, body),
        )

    app = await execute(runtime, "preview", {"source": SOURCE}, HUMAN)
    with patch.dict(os.environ, PRISMA_URL="http://localhost:" + str(client.server.port)):
        by_cli, by_mcp = await both("preview", {"source": SOURCE})
        for plan in (by_cli, by_mcp):
            assert (plan["verdict"], plan["effects"]) == (app["verdict"], app["effects"])
        await execute(runtime, "policy", {"limit": 1}, HUMAN)
        assert (await asyncio.to_thread(request, "activate", commit(by_cli), cli_key))["ai"]
        # The one place of this hour is taken: the other way meets the same full hour.
        again = await asyncio.to_thread(mcp, "preview", {"target": "day_cycle_24@1"})
        held = await asyncio.to_thread(mcp, "activate", commit(again))
        assert held["retry_at"] and "ai" not in held
        cli_view, mcp_view = await both("list", {})
    listed = await execute(runtime, "list", {}, HUMAN)
    assert listed["budget"] == cli_view["budget"] == mcp_view["budget"]
    assert listed["budget"]["used"] == 1
    assert [card["origin"] for card in listed["pending"]] == ["mcp"]


async def test_activity_names_old_and_new_values_from_the_two_stored_versions(runtime, config):
    await install(runtime, config, "contract_blueprint")

    async def last():
        return (await execute(runtime, "activity", {}, HUMAN))["items"][0]["contracts"][0]

    # The first use has nothing to compare with.
    assert (await last())["difference"] is None
    head = head_of(bumped(ROOM, 2))
    head["settings"]["limit"]["default"] = 18
    await switch(runtime, {"source": json.dumps(head)})
    limit = {"label": "Schwülegrenze", "unit": "°C", "before": 16, "after": 18}
    assert (await last())["difference"] == {"values": [limit], "parts": []}
    # A later switch keeps what the earlier one led to.
    await switch(runtime, {"target": "room_comfort@1"})
    items = (await execute(runtime, "activity", {}, HUMAN))["items"]
    assert items[1]["contracts"][0]["difference"] == {"values": [limit], "parts": []}
    back = {"label": "Schwülegrenze", "unit": "°C", "before": 18, "after": 16}
    assert (await last())["difference"] == {"values": [back], "parts": []}
    # A version that is no longer stored is said so, never guessed.
    gone = blueprint_changes.difference(
        runtime.state, runtime.config, {"target": "room_comfort@9"}, {"target": "room_comfort@1"}
    )
    assert gone == {"missing": True}


def test_clients_offer_exactly_the_shared_actions():
    tools = {tool["name"]: tool for tool in mcp_tools()}
    assert set(tools) == {"extension_" + name for name in CLIENT_ACTIONS}
    assert not {"extension_" + n for n in ("accept", "access", "policy", "readers")} & set(tools)
    assert all(t["description"] and t["inputSchema"]["type"] == "object" for t in tools.values())


async def test_rotation_overlap_ends_on_time_and_locking_ends_everything(runtime, config):
    await activate(runtime, config)
    old, old_actor = await grant(runtime)

    def who(key):
        policy = runtime.state.tables["extension_policy"]
        return extension_actor(policy, "Bearer " + key, runtime.clock.now_utc())

    plan = await execute(runtime, "preview", {"source": SOURCE}, old_actor)
    new, new_actor = await grant(runtime, overlap_minutes=5)
    assert (who(old), who(new)) == (old_actor, new_actor)
    # The plan stays with exactly the key that made it.
    with pytest.raises(ValueError, match="plan_conflict"):
        await execute(runtime, "activate", commit(plan), new_actor)
    runtime.clock.advance(299)
    assert (await execute(runtime, "activate", commit(plan), old_actor))["ai"]
    runtime.clock.advance(1)
    assert who(old) is None
    with pytest.raises(ValueError, match="access_denied"):
        await execute(runtime, "list", {}, old_actor)
    # Without an overlap the old key and its open plans end at once.
    await execute(runtime, "preview", {"target": "day_cycle_24@1"}, new_actor)
    newest, newest_actor = await grant(runtime)
    assert who(new) is None and not runtime.state.tables["extension_probe"]
    last, _ = await grant(runtime, overlap_minutes=15)
    await execute(runtime, "access", {"name": "cli", "mode": "off"}, HUMAN)
    assert who(newest) is None and who(last) is None
    with pytest.raises(ValueError, match="key_required"):
        await execute(runtime, "access", {"name": "cli", "mode": "read"}, HUMAN)
    with pytest.raises(ValueError, match="invalid_access"):
        await grant(runtime, overlap_minutes=16)


async def test_a_key_is_shown_once_and_stored_nowhere(runtime, config, caplog):
    await activate(runtime, config)
    key, actor = await grant(runtime)
    await put(runtime, actor, {"source": SOURCE, "reason": "Neue Phasen"})
    shown = [
        await execute(runtime, "list", {}, HUMAN),
        await execute(runtime, "activity", {}, HUMAN),
    ]
    stored = {name: dict(table) for name, table in runtime.state.tables.items()}
    stamp = checksum(key)
    assert key not in canonical(shown) + canonical(stored) + caplog.text
    assert stamp not in canonical(shown) and shown[0]["access"][0]["issued"]


async def test_only_prepare_stops_an_open_order(runtime, config):
    await activate(runtime, config)
    _, actor = await grant(runtime)
    plan = await execute(runtime, "preview", {"source": SOURCE}, actor)
    await execute(runtime, "access", {"name": "cli", "mode": "prepare"}, HUMAN)
    with pytest.raises(ValueError, match="access_denied"):
        await execute(runtime, "activate", commit(plan), actor)
    assert runtime.state.active_revision == 1
    assert (await execute(runtime, "stage", {"source": SOURCE}, actor))["pending_id"]


@pytest.mark.parametrize("action", ["check", "test", "activate"])
async def test_a_key_locked_during_a_running_check_gets_nothing(runtime, config, action):
    await activate(runtime, config)
    _, actor = await grant(runtime)
    real = blueprint_changes.preview

    async def locked_meanwhile(*args):
        result = await real(*args)
        await execute(runtime, "access", {"name": "cli", "mode": "off"}, HUMAN)
        return result

    body = {"source": SOURCE, **({"dry_run": True} if action == "activate" else {})}
    with (
        patch.object(blueprint_changes, "preview", locked_meanwhile),
        pytest.raises(ValueError, match="access_denied"),
    ):
        await execute(runtime, action, body, actor)
    assert runtime.state.active_revision == 1


async def test_limit_is_shared_and_survives_rotation(runtime, config):
    await activate(runtime, config)
    await execute(runtime, "policy", {"limit": 2}, HUMAN)
    _, cli = await grant(runtime, "cli")
    _, mcp = await grant(runtime, "mcp")
    assert (await put(runtime, cli, {"source": SOURCE}))["ai"]
    assert (await put(runtime, mcp, {"target": "day_cycle_24@1"}, "rollback"))["ai"]
    _, cli = await grant(runtime, "cli")
    third = await put(runtime, cli, {"target": "day_cycle_24@1"})
    assert third["retry_at"] == "2026-01-01T13:00:00Z"
    assert (await execute(runtime, "check", {"target": "day_cycle_24@1"}, cli))["verdict"] == (
        "green"
    )
    # Your own click neither waits nor counts.
    assert (await switch(runtime, {"target": "day_cycle_24@1"}))["verdict"] == "green"
    runtime.clock.advance(3600)
    listed = await execute(runtime, "list", {}, HUMAN)
    assert listed["budget"] == {"limit": 2, "used": 0, "next_at": None}
    assert len(listed["pending"]) == 1


async def test_unused_version_reports_no_contract_and_one_command_switches(runtime, config):
    await activate(runtime, config)
    _, actor = await grant(runtime)
    body = {"source": SOURCE, "request_id": "one-command"}
    done = await execute(runtime, "activate", body, actor)
    assert done["effects"]["affected"] == [] and done["revision"] == 2
    assert await execute(runtime, "activate", body, actor) == done
    listed = await execute(runtime, "list", {}, HUMAN)
    assert listed["versions"][0]["uses"] == 0 and listed["versions"][0]["description"]
    assert any(row["example"] == "Dunkel: Nein." for row in listed["library"]["recipes"])
    # You never skip the preview.
    with pytest.raises(ValueError, match="plan_conflict"):
        await execute(runtime, "activate", {"source": SOURCE, "request_id": "mine"}, HUMAN)


async def staged(runtime, config):
    roles, _ = await install(runtime, config, "contract_blueprint")
    await observe(runtime, roles, {"temperature": 20, "humidity": 60})
    _, actor = await grant(runtime)
    body = {"source": bumped(ROOM, 2), "reason": "Bessere Hilfe"}
    return roles, actor, await execute(runtime, "stage", body, actor)


async def test_expired_card_needs_one_click_when_nothing_changed(runtime, config):
    _, actor, _ = await staged(runtime, config)
    runtime.clock.advance(86400)
    # A new preview cleans up expired probes. The card does not depend on them.
    await execute(runtime, "preview", {"source": SOURCE, "bindings": []}, HUMAN)
    (card,) = await waiting(runtime)
    assert (card["origin"], card["reason"], card["locked"]) == ("cli", "Bessere Hilfe", False)
    done = await execute(runtime, "accept", click(card), HUMAN)
    assert done["revision"] and not done["ai"]
    assert contract(runtime, "demo.first").type_version == 2 and not await waiting(runtime)
    (last, *_) = (await execute(runtime, "activity", {}, HUMAN))["items"]
    assert (last["by"], last["prepared_by"], last["reason"]) == ("ingress", "cli", "Bessere Hilfe")
    assert last["contracts"][0]["before"] == 1 and last["contracts"][0]["after"] == 2


async def test_changed_effects_show_the_difference_and_ask_again(runtime, config):
    await staged(runtime, config)
    (card,) = await waiting(runtime)
    await execute(runtime, "policy", {"ids": ["demo.first"]}, HUMAN)
    revision = runtime.state.active_revision
    again = await execute(runtime, "accept", click(card), HUMAN)
    assert runtime.state.active_revision == revision and "revision" in again
    assert {row["key"] for row in again["changes"]} >= {"protected", "protection"}
    (shown,) = await waiting(runtime)
    assert shown["display_revision"] == 2 and shown["changes"] == again["changes"]
    # The click belongs to exactly one view.
    with pytest.raises(ValueError, match="pending_conflict"):
        await execute(runtime, "accept", click(card), HUMAN)
    assert (await execute(runtime, "accept", click(shown), HUMAN))["request_id"]
    assert contract(runtime, "demo.first").type_version == 2


async def test_revoked_origin_keeps_the_card_but_blocks_it(runtime, config):
    _, actor, _ = await staged(runtime, config)
    (card,) = await waiting(runtime)
    await execute(runtime, "access", {"name": "cli", "mode": "off"}, HUMAN)
    with pytest.raises(ValueError, match="origin_locked"):
        await execute(runtime, "accept", click(card), HUMAN)
    assert (await waiting(runtime))[0]["locked"]
    # A new key of the same access frees it again; the old key stays dead.
    _, fresh = await grant(runtime)
    with pytest.raises(ValueError, match="access_denied"):
        await execute(runtime, "withdraw", click(card), actor)
    assert (await execute(runtime, "withdraw", click(card), fresh))["closed"]


async def test_failed_card_blocks_everyone_until_it_is_checked_again(runtime, config, monkeypatch):
    await staged(runtime, config)
    (card,) = await waiting(runtime)
    from core_contracts import blueprint_changes

    async def broken(*args):
        raise ValueError("incompatible_reader")

    with monkeypatch.context() as patched:
        patched.setattr(blueprint_changes, "compare", broken)
        failed = await execute(runtime, "accept", click(card), HUMAN)
    assert failed["failure"]["code"] == "incompatible_reader" and failed["failure"]["message"]
    with pytest.raises(ValueError, match="pending_failed"):
        await execute(runtime, "accept", click(failed), HUMAN)
    checked = await execute(runtime, "recheck", click(failed), HUMAN)
    assert not checked["failure"] and contract(runtime, "demo.first").type_version == 1
    assert (await execute(runtime, "accept", click(checked), HUMAN))["request_id"]


async def test_failed_stage_waits_with_its_error(runtime, config):
    await activate(runtime, config)
    _, actor = await grant(runtime, mode="prepare")
    head = head_of(ROOM)
    head["tests"]["cases"][0]["expect"]["status"] = "unresolved"
    body = {"source": json.dumps(head)}
    first = await execute(runtime, "stage", body, actor)
    second = await execute(runtime, "stage", body, actor)
    assert first["verdict"] == "failed" and first["pending_id"] == second["pending_id"]
    (card,) = await waiting(runtime)
    assert card["failure"]["code"] == "example_mismatch" and card["display_revision"] == 2
    with pytest.raises(ValueError, match="pending_failed"):
        await execute(runtime, "accept", click(card), HUMAN)
    assert (await execute(runtime, "reject", click(card), HUMAN))["closed"]


async def test_undo_a_version_switch_and_the_first_use(runtime, config):
    await install(runtime, config, "contract_blueprint")
    _, actor = await grant(runtime)
    created = (await execute(runtime, "activity", {}, HUMAN))["items"][0]
    assert created["undo"] == "possible" and created["contracts"][0]["before"] is None
    # The shipped recipe is yours to change, so this one waits for your click.
    assert (await put(runtime, actor, {"source": bumped(ROOM, 2)}))["pending_id"]
    (card,) = await waiting(runtime)
    done = await execute(runtime, "accept", click(card), HUMAN)
    items = (await execute(runtime, "activity", {}, HUMAN))["items"]
    assert [i["undo"] for i in items[:2]] == ["possible", "newer"]
    with pytest.raises(ValueError, match="rollback_conflict"):
        await execute(runtime, "preview", {"receipt": created["request_id"]}, HUMAN)
    # A key undoes only what it switched itself.
    with pytest.raises(ValueError, match="access_denied"):
        await execute(
            runtime, "rollback", {"receipt": done["request_id"], "request_id": "undo"}, actor
        )
    plan = await execute(runtime, "preview", {"receipt": done["request_id"]}, HUMAN)
    back = await execute(runtime, "rollback", {**commit(plan), "request_id": "undo"}, HUMAN)
    assert back["undoes"] == done["request_id"]
    assert contract(runtime, "demo.first").type_version == 1
    assert (await execute(runtime, "activity", {}, HUMAN))["items"][1]["undo"] == "done"
    # Undo the undo, then take the contract away again. That part is always yours.
    plan = await execute(runtime, "preview", {"receipt": "undo"}, HUMAN)
    await execute(runtime, "rollback", commit(plan), HUMAN)
    assert contract(runtime, "demo.first").type_version == 2


async def test_undoing_the_first_use_removes_only_that_contract(runtime, config):
    await install(runtime, config, "contract_blueprint")
    others = [c.contract_id for c in runtime.config.contracts if c.contract_id != "demo.first"]
    _, actor = await grant(runtime, mode="prepare")
    created = (await execute(runtime, "activity", {}, HUMAN))["items"][0]["request_id"]
    plan = await execute(runtime, "preview", {"receipt": created}, HUMAN)
    assert plan["effects"]["protection"] == [{"code": "removal", "contract": "demo.first"}]
    assert plan["comparison"]["demo.first"]["after"] is None
    done = await execute(runtime, "rollback", commit(plan), HUMAN)
    assert [c.contract_id for c in runtime.config.contracts] == others
    assert not runtime.state.tables["extension_binding"]
    # Back again with the same name, sources and settings.
    plan = await execute(runtime, "preview", {"receipt": done["request_id"]}, HUMAN)
    await execute(runtime, "rollback", commit(plan), HUMAN)
    assert contract(runtime, "demo.first").inputs


async def test_undo_a_tool_switch(runtime, config):
    roles, _ = await install(runtime, config, "lookup")
    source = library.tools()["heating_curve@1"]
    before = contract(runtime, "demo.first")
    plan = await switch(runtime, {"source": bumped(source, 2)})
    # Another content under a shipped id changes the shipped tool: always your decision.
    assert {"code": "shipped", "contract": None} in plan["effects"]["protection"]
    last = (await execute(runtime, "activity", {}, HUMAN))["items"][0]
    assert (last["contracts"][0]["before"], last["contracts"][0]["after"]) == (1, 2)
    undo = await execute(runtime, "preview", {"receipt": last["request_id"]}, HUMAN)
    await execute(runtime, "rollback", commit(undo), HUMAN)
    assert contract(runtime, "demo.first") == before


async def test_your_mark_protects_all_versions(runtime, config):
    await activate(runtime, config)
    _, actor = await grant(runtime)
    plan = await execute(runtime, "preview", {"source": SOURCE}, actor)
    await execute(runtime, "policy", {"ids": ["blueprint:day_cycle_24"]}, HUMAN)
    # Set after the preview, it still counts at the switch.
    assert (await execute(runtime, "activate", commit(plan), actor))["pending_id"]
    assert runtime.state.active_revision == 1


async def test_changed_fields_become_the_next_version(runtime, config):
    await activate(runtime, config)
    target = "tool:dew_point_exact@1"
    shown = await execute(runtime, "show", {"target": target, "outline": True}, HUMAN)
    assert shown["python"] and "spec" not in shown["document"]
    document = shown["document"]
    document["text"]["name"] = "Mein Taupunkt"
    draft = await execute(runtime, "create", {"target": target, "document": document}, HUMAN)
    assert (draft["name"], draft["version"]) == ("Mein Taupunkt", 2)
    made = (await execute(runtime, "show", draft, HUMAN))["source"]
    end = "# --- end"
    assert made.split(end, 1)[1] == shown["source"].split(end, 1)[1]
    document["text"]["name"] = "Noch einmal"
    edited = await execute(runtime, "edit", {**draft, "document": document}, HUMAN)
    assert (edited["version"], edited["edit_no"]) == (2, 2)
    # Untouched fields keep the original bytes and therefore the same version.
    same = await execute(
        runtime,
        "create",
        {"target": "room_comfort@1", "document": outline(ROOM)["document"]},
        HUMAN,
    )
    assert (await execute(runtime, "show", same, HUMAN))["source"] == ROOM


@pytest.mark.parametrize("source", [*library.tools().values(), *library.recipes()])
def test_every_file_survives_the_round_trip_through_fields(source):
    document = outline(source)["document"]
    assert head_of(render(document, source)) == document


async def test_drafts_belong_to_the_access_not_to_one_key(runtime, config):
    await activate(runtime, config)
    _, old = await grant(runtime)
    draft = await execute(runtime, "create", {"source": SOURCE}, old)
    _, new = await grant(runtime)
    assert (await execute(runtime, "show", draft, new))["source"] == SOURCE
    _, other = await grant(runtime, "mcp")
    with pytest.raises(ValueError, match="access_denied"):
        await execute(runtime, "show", draft, other)


async def test_a_key_undoes_its_own_switch_with_one_command(runtime, config):
    own = ROOM.replace("id: room_comfort", "id: own_comfort", 1)
    roles = wire_sources(config, own)
    await activate(runtime, config)
    await switch(runtime, {"source": own, "bindings": [{"contract_id": "own", "inputs": roles}]})
    _, actor = await grant(runtime)
    done = await put(runtime, actor, {"source": bumped(own, 2)})
    assert done["ai"] and contract(runtime, "own").type_version == 2
    back = {"receipt": done["request_id"], "request_id": "undo"}
    undone = await execute(runtime, "rollback", back, actor)
    assert undone["ai"] and undone["undoes"] == done["request_id"]
    assert contract(runtime, "own").type_version == 1
    assert (await execute(runtime, "list", {}, HUMAN))["budget"]["used"] == 2


async def test_parallel_orders_cannot_pass_the_limit_or_accept_twice(runtime, config):
    await activate(runtime, config)
    await execute(runtime, "policy", {"limit": 20}, HUMAN)
    _, actor = await grant(runtime)
    for number in range(19):
        body = {"source": SOURCE, "request_id": f"r{number}"}
        assert (await execute(runtime, "activate", body, actor))["ai"]
    plans = [await execute(runtime, "preview", {"source": SOURCE}, actor) for _ in range(2)]
    results = await asyncio.gather(
        *(execute(runtime, "activate", commit(p), actor) for p in plans), return_exceptions=True
    )
    assert sum(isinstance(r, dict) and r.get("ai", False) for r in results) == 1
    assert (await put(runtime, actor, {"source": SOURCE}))["retry_at"]
    (card,) = await waiting(runtime)
    revision = runtime.state.active_revision
    both = await asyncio.gather(
        *(execute(runtime, "accept", click(card), HUMAN) for _ in range(2)), return_exceptions=True
    )
    assert sum(isinstance(r, dict) for r in both) == 1
    assert runtime.state.active_revision == revision + 1
