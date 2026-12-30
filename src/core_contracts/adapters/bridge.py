"""Find a bridge using only read operations before binding a WebSocket session."""

import re
from collections.abc import Awaitable, Callable
from typing import Any

type Reply = dict[str, Any]
type Ask = Callable[[Reply], Awaitable[Reply]]
DOMAIN = r"^[a-z][a-z0-9_]{0,127}$"


class DiscoveryError(ConnectionError):
    pass


async def discover(ask: Ask, configured: str) -> tuple[str, Reply]:
    """The service catalogue narrows the probe to bridge providers.

    Never send an installation identifier or a command while choosing between
    candidates. An explicit domain is authoritative even when unavailable.
    """
    if configured:
        if not re.fullmatch(DOMAIN, configured):
            raise DiscoveryError("incompatible")
        candidates = [configured]
    else:
        response = await ask({"type": "get_services"})
        services = response.get("result")
        if not response.get("success") or not isinstance(services, dict):
            raise DiscoveryError("unavailable")
        candidates = sorted(
            domain
            for domain, actions in services.items()
            if isinstance(domain, str)
            and re.fullmatch(DOMAIN, domain)
            and isinstance(actions, dict)
            and "register_context" in actions
        )
    matches = []
    incompatible = False
    for domain in candidates:
        result = await ask({"type": f"{domain}/info"})
        if not result.get("success"):
            if result.get("error", {}).get("code") != "unknown_command":
                raise DiscoveryError("unavailable")
            continue
        info = result.get("result")
        if (
            not isinstance(info, dict)
            or info.get("protocol_version") != 1
            or not isinstance(info.get("bridge_version"), str)
            or not info["bridge_version"]
        ):
            incompatible = True
            continue
        matches.append((domain, info))
    if len(matches) > 1:
        raise DiscoveryError("ambiguous")
    if not matches:
        raise DiscoveryError("incompatible" if incompatible else "missing_or_restart_pending")
    return matches[0]


async def negotiate(ask: Ask, domain: str, installation_id: str | None = None) -> Reply:
    request: Reply = {"type": f"{domain}/negotiate", "supported_versions": [2, 1]}
    if installation_id:
        request["installation_id"] = installation_id
    response = await ask(request)
    if not response.get("success"):
        if response.get("error", {}).get("code") == "unknown_command":
            return {"protocol_selected": 1, "features": []}
        raise DiscoveryError("incompatible")
    result = response.get("result")
    if (
        not isinstance(result, dict)
        or type(result.get("protocol_selected")) is not int
        or result["protocol_selected"] not in (1, 2)
    ):
        raise DiscoveryError("incompatible")
    features = result.get("features", [])
    if not isinstance(features, list) or not all(isinstance(s, str) for s in features):
        raise DiscoveryError("incompatible")
    return result
