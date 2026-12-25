"""Options of earlier versions leave the Supervisor without touching any other."""

import logging

import aiohttp
import pytest
from aiohttp import web

from core_contracts import supervisor_options
from core_contracts.supervisor_options import forget_retired_options

STORED = {"log_level": "INFO", "postgres_password": "synthetic", "nested": {"user": ""}}


@pytest.fixture
async def supervisor(aiohttp_server, monkeypatch):
    seen = {"options": {**STORED, "rollback_to_b37": False}, "posts": [], "status": 200}

    async def info(request):
        assert request.headers["Authorization"] == "Bearer synthetic-token"
        return web.json_response({"result": "ok", "data": {"options": seen["options"]}})

    async def options(request):
        seen["posts"].append(await request.json())
        return web.json_response({"result": "ok"}, status=seen["status"])

    app = web.Application()
    app.router.add_get("/info", info)
    app.router.add_post("/options", options)
    server = await aiohttp_server(app)
    monkeypatch.setattr(supervisor_options, "SELF", str(server.make_url("")).rstrip("/"))
    return seen


async def test_only_the_retired_option_goes(supervisor, caplog):
    caplog.set_level(logging.DEBUG)
    async with aiohttp.ClientSession() as session:
        assert await forget_retired_options(session, "synthetic-token") is True
        assert supervisor["posts"] == [{"options": STORED}]
        supervisor["options"] = STORED
        assert await forget_retired_options(session, "synthetic-token") is False
        assert await forget_retired_options(session, "") is False
    assert len(supervisor["posts"]) == 1
    assert "synthetic" not in " ".join(
        r.getMessage() for r in caplog.records if r.name != "asyncio"
    )


@pytest.mark.parametrize("problem", ["refused", "no options", "unreachable"])
async def test_a_problem_never_stops_the_start(supervisor, monkeypatch, problem):
    if problem == "refused":
        supervisor["status"] = 400
    elif problem == "no options":
        supervisor["options"] = None
    else:
        monkeypatch.setattr(supervisor_options, "SELF", "http://127.0.0.1:1")
    async with aiohttp.ClientSession() as session:
        assert await forget_retired_options(session, "synthetic-token") is False
