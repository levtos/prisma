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

from .extension_actions import CLIENT_ACTIONS, mcp_tools, refusal

# The service, this client and MCP share one table; only you hold the remaining actions.
ACTIONS = CLIENT_ACTIONS


class Refused(ValueError):
    """The service said no. Carries its code and sentence, never input or credentials."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def refused(status: int, raw: bytes) -> Refused:
    code = "unauthorized" if status == 401 else "rejected"
    message = f"Prüfe deinen Zugang und die Eingaben ({status})."
    try:
        found = json.loads(raw)["error"]
    except ValueError, KeyError, TypeError:
        found = None
    # Only a short code and our own sentence are printed. Any other reply stays unprinted.
    if isinstance(found, str) and (issue := refusal(ValueError(found)))["code"] == found:
        code, message = found, issue["message"]
    return Refused(status, code, message)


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
    timeout = 600 if action == "equivalence" else 30  # It reads a whole day of stored answers.
    connection: http.client.HTTPConnection
    if endpoint.scheme == "https":
        connection = http.client.HTTPSConnection(host, endpoint.port, timeout=timeout)
    elif host == "localhost" and endpoint.scheme == "http":
        connection = http.client.HTTPConnection(host, endpoint.port, timeout=timeout)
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
            raise refused(response.status, response.read(65536))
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
        result = {"tools": mcp_tools()}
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
        except Refused as no:
            text = json.dumps({"error": no.code, "message": no.message}, ensure_ascii=False)
            result = {"isError": True, "content": [{"type": "text", "text": text}]}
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
    parser.add_argument("--target", help="Kennung@Fassung, tool:Kennung@Fassung oder Vertrag")
    parser.add_argument("--receipt", help="Auftragsnummer des Wechsels, der zurück soll")
    parser.add_argument("--reason", help="Kurze Begründung für das Protokoll")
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
        for name in ("target", "receipt", "reason"):
            if value := getattr(args, name):
                body[name] = value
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
    except Refused as no:
        parser.exit(1, f"{no.message} [{no.code}]\n")
    except ValueError, KeyError, OSError, http.client.HTTPException, TypeError:
        parser.exit(1, "Prüfe deinen Zugang, die Datei und die Eingaben.\n")
