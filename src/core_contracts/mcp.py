"""Stateless, JSON-only Streamable HTTP for the dedicated, authenticated MCP application."""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from ipaddress import ip_address, ip_network
from typing import Any

from aiohttp import web

# Keep transport semantics aligned with Levtos/kaleido #20 (727feb7).
from . import __version__
from .mcp_tools import TOOLS, HistoryReader, diagnose
from .runtime import Runtime
from .security import RateLimiter, Tokens

MODERN = "2026-07-28"
SERVER = {"name": "prisma", "version": __version__}
PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26")
NO_CACHE = {"Cache-Control": "no-store"}


def _response(
    identifier: int | str | None, content: dict[str, Any], status: int = 200
) -> web.Response:
    return web.json_response(
        {"jsonrpc": "2.0", "id": identifier, **content}, headers=NO_CACHE, status=status
    )


def _error(
    identifier: int | str | None, code: int, message: str, status: int = 200
) -> web.Response:
    return _response(identifier, {"error": {"code": code, "message": message}}, status)


def _catalog() -> dict[str, Any]:
    return {
        "tools": [
            {
                "name": name,
                "description": description,
                "inputSchema": model.model_json_schema(),
                "annotations": {"readOnlyHint": True, "openWorldHint": False},
            }
            for name, (model, description) in TOOLS.items()
        ]
    }


def _metadata_matches(request: web.Request, method: str, params: dict[str, Any]) -> bool:
    meta = params.get("_meta")
    return (
        isinstance(meta, dict)
        and meta.get("io.modelcontextprotocol/protocolVersion") == MODERN
        and isinstance(meta.get("io.modelcontextprotocol/clientCapabilities"), dict)
        and request.headers.getall("Mcp-Method", []) == [method]
        and request.headers.getall("Mcp-Name", [])
        == ([params.get("name")] if method == "tools/call" else [])
    )


def install_mcp(
    app: web.Application, runtime: Runtime, keys: Tokens, history: HistoryReader | None
) -> None:
    history_limit = RateLimiter(runtime.clock, limit=12)

    async def transport(request: web.Request) -> web.Response:
        if request.method != "POST":
            raise web.HTTPMethodNotAllowed(request.method, ["POST"])
        if request.content_type != "application/json" or "Content-Encoding" in request.headers:
            raise web.HTTPUnsupportedMediaType()
        accept = {
            value.split(";", 1)[0].strip().lower()
            for header in request.headers.getall("Accept", [])
            for value in header.split(",")
        }
        if not {"application/json", "text/event-stream"} <= accept:
            raise web.HTTPNotAcceptable()
        try:
            body = json.loads((await request.read()).decode("utf-8"))
        except ValueError, RecursionError:
            return _error(None, -32700, "Parse error", 400)
        if not isinstance(body, dict) or body.get("jsonrpc") != "2.0":
            return _error(None, -32600, "Invalid Request", 400)
        method = body.get("method")
        identifier = body.get("id")
        params = body.get("params", {})
        if "id" in body and (
            type(identifier) not in (int, str)
            or (isinstance(identifier, str) and not keys.public_mcp_text(identifier))
        ):
            return _error(None, -32600, "Invalid Request", 400)
        if not isinstance(params, dict):
            return _error(identifier, -32602, "Invalid params")
        versions = request.headers.getall("MCP-Protocol-Version", [PROTOCOLS[-1]])
        version = versions[0]
        if len(versions) != 1 or not keys.public_mcp_text(version):
            return _error(identifier, -32020, "Header mismatch", 400)
        modern = version == MODERN
        if not modern and version not in PROTOCOLS:
            return _response(
                identifier,
                {
                    "error": {
                        "code": -32022,
                        "message": "Unsupported protocol version",
                        "data": {
                            "supported": [MODERN, *PROTOCOLS],
                        },
                    }
                },
                400,
            )
        meta = params.get("_meta")
        if modern and (
            not isinstance(method, str) or not _metadata_matches(request, method, params)
        ):
            return _error(identifier, -32020, "Header mismatch", 400)
        if (
            not modern
            and isinstance(meta, dict)
            and "io.modelcontextprotocol/protocolVersion" in meta
        ):
            return _error(identifier, -32020, "Header mismatch", 400)
        if "id" not in body and isinstance(method, str) and method.startswith("notifications/"):
            return web.Response(status=202)
        if identifier is None:
            return _error(None, -32600, "Invalid Request", 400)
        if not modern and method is None and (("result" in body) != ("error" in body)):
            return web.Response(status=202)
        if not isinstance(method, str):
            return _error(identifier, -32600, "Invalid Request", 400)
        result: dict[str, Any]
        if method in {"ping", "initialize", "tools/list", "tools/call", "server/discover"}:
            request["mcp_operation"] = method
        if modern and method == "server/discover":
            result = {
                "supportedVersions": [MODERN, *PROTOCOLS],
                "capabilities": {"tools": {}},
            }
        elif not modern and method == "initialize":
            offered = params.get("protocolVersion")
            if (
                not isinstance(offered, str)
                or not isinstance(params.get("clientInfo"), dict)
                or not isinstance(params.get("capabilities"), dict)
            ):
                return _error(identifier, -32602, "Invalid params")
            result = {
                "protocolVersion": offered if offered in PROTOCOLS else PROTOCOLS[0],
                "serverInfo": SERVER,
                "capabilities": {"tools": {"listChanged": False}},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = _catalog()
        elif method == "tools/call":
            name, arguments = params.get("name"), params.get("arguments", {})
            if not isinstance(name, str) or name not in TOOLS or not isinstance(arguments, dict):
                return _error(identifier, -32602, "Invalid tool or arguments")
            request["mcp_operation"] = name
            try:
                if not keys.public_mcp_text(json.dumps(arguments)):
                    raise ValueError("Protected input")
                if name == "verlauf" and not history_limit.allow("history"):
                    raise RuntimeError("History busy")
                data = await diagnose(runtime, name, arguments, history)
                if not keys.accepts_mcp(request.headers["Authorization"]):
                    raise RuntimeError("Key changed")
                if not keys.public_mcp_text(json.dumps(data)):
                    raise RuntimeError("Protected output")
                result = {
                    "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                    "isError": False,
                }
                if modern or version in PROTOCOLS[:2]:
                    result["structuredContent"] = data
            except ValueError:
                return _error(identifier, -32602, "Invalid tool arguments")
            except Exception:
                # Never echo storage exceptions, request parameters or host settings.
                result = {
                    "content": [{"type": "text", "text": "Diagnosis unavailable"}],
                    "isError": True,
                }
        else:
            return _error(identifier, -32601, "Method not found", 404 if modern else 200)
        if modern:
            result["resultType"] = "complete"
            result["_meta"] = {"io.modelcontextprotocol/serverInfo": SERVER}
            if method in {"tools/list", "server/discover"}:
                result.update(ttlMs=0, cacheScope="private")
        return _response(identifier, {"result": result})

    app.router.add_post("/mcp", transport)
    app.router.add_get("/mcp", transport)


LOGGER = logging.getLogger(__name__)
PORT = 8797
NETWORKS = tuple(
    ip_network(value)
    for value in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::1/128",
        "fc00::/7",
    )
)


def local_peer(request: web.Request) -> bool:
    peer = request.transport.get_extra_info("peername") if request.transport else None
    if not peer:
        return False
    try:
        address = ip_address(peer[0])
    except ValueError:
        return False
    return any(address in network for network in NETWORKS)


def application(
    runtime: Runtime, keys: Tokens, history: HistoryReader | None = None
) -> web.Application:
    slots = asyncio.Semaphore(2)
    limiter = RateLimiter(runtime.clock, limit=120)

    @web.middleware
    async def authorize(
        request: web.Request,
        handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
    ) -> web.StreamResponse:
        status = 503
        try:
            if not local_peer(request) or "Origin" in request.headers:
                raise web.HTTPForbidden()
            if not limiter.allow(request.remote or "unknown"):
                raise web.HTTPTooManyRequests()
            credentials = request.headers.getall("Authorization", [])
            if len(credentials) != 1 or not keys.accepts_mcp(credentials[0]):
                raise web.HTTPUnauthorized(headers={"WWW-Authenticate": 'Bearer realm="prisma"'})
            if request.query_string:
                raise web.HTTPBadRequest()
            if slots.locked():
                raise web.HTTPTooManyRequests()
            async with slots, asyncio.timeout(5):
                response = await handler(request)
                status = response.status
                return response
        except web.HTTPException as error:
            status = error.status
            raise
        except Exception:
            raise web.HTTPServiceUnavailable(text="Diagnosis unavailable") from None
        finally:
            # Operation is taken exclusively from constants or the tool catalogue.
            LOGGER.info(
                "mcp_access",
                extra={"operation": request.get("mcp_operation", "request"), "status": status},
            )

    app = web.Application(middlewares=[authorize], client_max_size=8192)
    install_mcp(app, runtime, keys, history)
    return app


async def start_listener(
    enabled: bool, runtime: Runtime, keys: Tokens, history: HistoryReader | None = None
) -> web.AppRunner | None:
    if not enabled:
        return None
    runner = web.AppRunner(
        application(runtime, keys, history),
        access_log=None,
        auto_decompress=False,
        shutdown_timeout=2,
    )
    try:
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", PORT).start()
        keys.enable_mcp()
    except OSError, ValueError:
        await runner.cleanup()
        LOGGER.warning("mcp_unavailable")
        return None
    LOGGER.info("mcp_listening")
    return runner
