"""CLI and MCP stdio clients for the same protected, local management endpoint."""

import argparse
import getpass
import http.client
import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

ACTIONS = (
    "list",
    "show",
    "uses",
    "explain",
    "view",
    "suggest",
    "create",
    "edit",
    "import",
    "export",
    "check",
    "test",
    "simulate",
    "replay",
    "preview",
    "stage",
    "activate",
    "rollback",
    "receipt",
    "withdraw",
)


def request(action: str, body: dict[str, Any], credential: str) -> dict[str, Any]:
    if action not in ACTIONS:
        raise ValueError("Unbekannter Befehl.")
    endpoint = urlsplit(os.environ.get("PRISMA_URL", "http://localhost:8787"))
    host = endpoint.hostname
    if (
        not host
        or endpoint.username
        or endpoint.query
        or endpoint.fragment
        or endpoint.path not in ("", "/")
    ):
        raise ValueError("Prüfe die lokale Adresse.")
    connection: http.client.HTTPConnection
    if endpoint.scheme == "https":
        connection = http.client.HTTPSConnection(host, endpoint.port, timeout=30)
    elif host == "localhost" and endpoint.scheme == "http":
        connection = http.client.HTTPConnection(host, endpoint.port, timeout=30)
    else:
        raise ValueError("Nutze eine geschützte Verbindung.")
    try:
        connection.request(
            "POST",
            "/api/v1/management/extensions/v1/" + action,
            body=json.dumps(body).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + credential,
                "X-Authoring-Protocol": "2",
                "X-Prisma-Features": "extensions.v1",
            },
        )
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"Prüfe deinen Zugang und die Eingaben ({response.status}).")
        result: dict[str, Any] = json.load(response)
        return result
    finally:
        connection.close()


def rpc(message: dict[str, Any], credential: str) -> dict[str, Any] | None:
    method = message.get("method")
    if "id" not in message:
        return None
    envelope = {"jsonrpc": "2.0", "id": message["id"]}
    result: dict[str, Any]
    if method == "initialize":
        result = {
            "protocolVersion": "2025-11-25",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "prisma-extensions", "version": "1"},
        }
    elif method == "tools/list":
        result = {
            "tools": [
                {
                    "name": "extension_" + name,
                    "inputSchema": {"type": "object", "additionalProperties": True},
                }
                for name in ACTIONS
            ]
        }
    elif method == "tools/call":
        try:
            params = message["params"]
            name = params["name"]
            if not isinstance(name, str) or not name.startswith("extension_"):
                raise ValueError
            value = request(
                name.removeprefix("extension_"), params.get("arguments", {}), credential
            )
            result = {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}]}
        except KeyError, ValueError, TypeError, OSError, http.client.HTTPException:
            result = {
                "isError": True,
                "content": [
                    {"type": "text", "text": "Prüfe deinen Zugang, den Plan und die Eingaben."}
                ],
            }
    elif method == "ping":
        result = {}
    else:
        return {**envelope, "error": {"code": -32601, "message": "Unbekannter Befehl."}}
    return {**envelope, "result": result}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("group", choices=["extension"])
    parser.add_argument("action", choices=[*ACTIONS, "mcp"])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--file", type=Path)
    parser.add_argument("--request", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "mcp":
            with os.fdopen(int(os.environ["PRISMA_MCP_FD"])) as stream:
                credential = stream.readline(256).strip()
            for line in sys.stdin:
                try:
                    msg = json.loads(line)
                    if isinstance(msg, dict) and (reply := rpc(msg, credential)) is not None:
                        print(json.dumps(reply), flush=True)
                except ValueError:
                    print(
                        json.dumps(
                            {
                                "jsonrpc": "2.0",
                                "id": None,
                                "error": {"code": -32700, "message": "Ungültige Eingabe."},
                            }
                        ),
                        flush=True,
                    )
            return
        body = json.loads(args.request.read_text(encoding="utf8")) if args.request else {}
        if args.file:
            body["source"] = args.file.read_bytes().decode("utf8")
        if args.dry_run:
            body["dry_run"] = True
        if args.action in ("activate", "rollback"):
            body.setdefault("request_id", str(uuid4()))
            print("Quittungsnummer", body["request_id"], file=sys.stderr)
        print(
            json.dumps(
                request(args.action, body, getpass.getpass("Dein Schlüssel: ")), ensure_ascii=False
            )
        )
    except ValueError, KeyError, OSError, http.client.HTTPException, TypeError:
        parser.exit(1, "Prüfe deinen Zugang, die Datei und die Eingaben.\n")
