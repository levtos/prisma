"""Synthetic contract publications, a read-only worker and the MCP HTTP boundary."""

import json
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from core_contracts import mcp, work_worker
from core_contracts.mcp_tools import history_projection
from core_contracts.security import Tokens
from core_contracts.work_client import WorkClient

WINDOW = {
    "id": "fixture.echo",
    "field": "count",
    "since": "2026-01-01T10:00:00+01:00",
    "until": "2026-01-01T10:00:00Z",
    "limit": 2,
}


def publication(hour, value):
    return {
        "contract_id": "fixture.echo",
        "published_at": f"2026-01-01T{hour:02}:00:00Z",
        "publication_seq": hour,
        "fields": {
            "count": {"value": value, "evidence": ["private-fixture"], "status": "valid"},
            "private": {"value": 9999, "status": "valid"},
        },
        "epoch_id": "private-fixture",
    }


async def test_history_http_window_and_revocation(runtime, tmp_path, aiohttp_client):
    keys = Tokens(tmp_path)
    keys.enable_mcp()
    key = keys.rotate("mcp_read")
    rotate = False

    async def history(query):
        if rotate:
            keys.rotate("mcp_read")
        return await history_projection(runtime.store, query)

    reader = AsyncMock(side_effect=history)
    client = await aiohttp_client(mcp.application(runtime, keys, reader))
    runtime.state.tables["contract_state_current"]["fixture.echo"] = publication(11, 42)
    rows = runtime.store.state.tables["contract_state_history"]
    for hour in (8, 9, 10, 11):
        rows[str(hour)] = publication(hour, 0 if hour == 9 else "private-fixture")
    rows["other"] = publication(10, 9999) | {"contract_id": "fixture.other"}
    epochs = [str(uuid4()), str(uuid4())]
    rows["9"]["epoch_id"], rows["10"]["epoch_id"] = epochs
    runtime.store.state.tables["history_gap"]["gap"] = {
        "reason": "restart",
        "at": "2026-01-01T09:30:00Z",
        "epoch_id": epochs[1],
    }

    async def read(**overrides):
        response = await client.post(
            "/mcp",
            headers={
                "Authorization": "Bearer " + key,
                "Accept": "text/event-stream, application/json",
                "MCP-Protocol-Version": "2025-11-25",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "verlauf", "arguments": WINDOW | overrides},
            },
        )
        body = await response.json()
        assert "private-fixture" not in json.dumps(body) and "9999" not in json.dumps(body)
        return body

    with patch.object(type(runtime), "ready", property(lambda self: True)):
        runtime.confirmed = False
        assert (await read())["result"]["isError"]
        runtime.confirmed = True
        for invalid in (
            {"since": "2026-01-01T09:00:00"},
            {"since": "2026-01-01T11:00:00Z"},
            {"since": "2025-12-31T09:59:59Z"},
            {"field": "api_token"},
            {"limit": 21},
            {"path": "history/query/commands"},
        ):
            assert (await read(**invalid))["error"]["code"] == -32602
        reader.assert_not_awaited()
        result = (await read())["result"]["structuredContent"]
        assert not result["truncated"]
        assert [row["publication_seq"] for row in result["items"]] == [10, 9]
        assert result["items"][0]["field"]["value_redacted"]
        assert result["items"][1]["field"]["value"] == 0
        assert result["items"][0]["epoch_ref"] != result["items"][1]["epoch_ref"]
        assert result["gaps"] == [
            {
                "at": "2026-01-01T09:30:00+00:00",
                "epoch_ref": result["items"][0]["epoch_ref"],
                "reason": "restart",
            }
        ]
        assert not result["gaps_truncated"]
        assert all(epoch not in json.dumps(result) for epoch in epochs)
        assert (await read(limit=1))["result"]["structuredContent"]["truncated"]
        rotate = True
        assert (await read())["result"]["isError"]


async def test_worker_projects_before_writing_result(tmp_path, monkeypatch):
    metadata = {
        "job_id": str(uuid4()),
        "method": "GET",
        "path": "history/query/contracts",
        "actor": {"kind": "mcp", "role": "read"},
        "query": WINDOW,
    }
    configuration = {
        "connection": {
            "host": "synthetic.invalid",
            "database": "fixture",
            "user": "test",
            "password": "",
        },
        "operations": {},
        "installation_id": "synthetic",
    }
    conn = MagicMock()
    conn.close = AsyncMock()
    conn.fetch = AsyncMock(
        # The page and the gaps, each after the question whether its time column is complete.
        side_effect=[
            [],
            [{"key": "x", "base": None, "payload": json.dumps(publication(10, False))}],
            [],
            [],
        ]
    )
    conn.fetchval = AsyncMock(return_value=False)  # no shortened rows
    connect = AsyncMock(return_value=conn)
    monkeypatch.setattr(work_worker.asyncpg, "connect", connect)
    frames = []
    monkeypatch.setattr(work_worker, "write_frame", lambda output, frame: frames.append(frame))
    for override in (
        {"path": "history/query/commands"},
        {"actor": {"kind": "mcp", "role": "admin"}},
    ):
        with pytest.raises(ValueError, match="work_route_invalid"):
            await work_worker.run(metadata | override, BytesIO(), configuration, tmp_path)
    connect.assert_not_awaited()
    await work_worker.run(metadata, BytesIO(), configuration, tmp_path)
    conn.transaction.assert_called_once_with(isolation="repeatable_read", readonly=True)
    conn.close.assert_awaited_once()
    assert len(frames) == 3 and frames[-1] == b""
    assert b"private-fixture" not in frames[1] and b"9999" not in frames[1]
    assert json.loads(frames[1])["items"][0]["field"]["value"] is False


async def test_history_transport_uses_fixed_owner_and_cancels_on_disconnect(runtime):
    work = WorkClient(runtime.clock)
    work.ready.set()
    session = MagicMock()
    work.session = session
    session.post.return_value.__aenter__.return_value.status = 202
    result = session.get.return_value.__aenter__.return_value
    result.status = 200
    result.json = AsyncMock(return_value={"items": []})
    assert await work.mcp_history(WINDOW) == {"items": []}
    headers = session.post.call_args.kwargs["headers"]
    assert headers["X-Work-Owner"] == "mcp:read"
    assert json.loads(headers["X-Work-Request"]) == {
        "method": "GET",
        "path": "history/query/contracts",
        "actor": {"kind": "mcp", "role": "read"},
        "visible": False,
        "query": WINDOW,
    }
    session.delete.assert_not_called()
    session.get.return_value.__aenter__.side_effect = TimeoutError
    with pytest.raises(TimeoutError):
        await work.mcp_history(WINDOW)
    job = session.post.call_args.kwargs["headers"]["X-Work-Id"]
    session.delete.assert_called_once_with(
        "http://localhost/jobs/" + job, headers={"X-Work-Owner": "mcp:read"}
    )


async def test_history_rejects_work_when_unready_or_under_pressure(runtime):
    work = WorkClient(runtime.clock)
    with pytest.raises(RuntimeError, match="History busy"):
        await work.mcp_history(WINDOW)
    work.ready.set()
    work.set_pressure("angespannt")
    with pytest.raises(RuntimeError, match="History busy"):
        await work.mcp_history(WINDOW)
