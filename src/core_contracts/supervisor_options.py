"""Remove options the app no longer knows from what the Supervisor keeps for it.

The Supervisor stores every option once set and warns at each start about one that has left
the schema. The app may read and set its own options; it takes out exactly those names and
leaves everything else as it is. Options hold passwords, so nothing here is ever logged.
"""

import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

LOGGER = logging.getLogger(__name__)
SELF = "http://supervisor/addons/self"
INGRESS_ENTRY = re.compile(r"/api/hassio_ingress/[A-Za-z0-9_-]+/?")
INGRESS_RETRY_MAX_S = 300.0
# The way back to b37 ended with 2.0; the option had no effect since.
RETIRED = frozenset({"rollback_to_b37"})


def without_retired(options: dict[str, Any]) -> dict[str, Any] | None:
    """The options to store instead, or nothing when there is nothing to take out."""
    if not RETIRED & options.keys():
        return None
    return {key: value for key, value in options.items() if key not in RETIRED}


def ingress_path(entry: object) -> str | None:
    """Only a plain ingress path counts; anything else stays unknown."""
    if not isinstance(entry, str) or not INGRESS_ENTRY.fullmatch(entry):
        return None
    return entry.rstrip("/") + "/"


async def own_ingress_path(session: aiohttp.ClientSession, token: str) -> str | None:
    """Where the Supervisor serves this app's interface. The answer also carries the
    options, and the path opens the interface: neither is ever logged."""
    try:
        async with session.get(
            SELF + "/info", headers={"Authorization": "Bearer " + token}
        ) as response:
            response.raise_for_status()
            entry = (await response.json())["data"]["ingress_entry"]
    except TimeoutError, aiohttp.ClientError, KeyError, TypeError, ValueError:
        return None
    return ingress_path(entry)


async def learn_ingress_path(
    token: str,
    publish: Callable[[str], None],
    sleep: Callable[[float], Awaitable[object]],
    timeout_s: float,
) -> None:
    """Asks until the Supervisor answers. Without it the path simply stays unknown."""
    if not token:
        return
    delay = 1.0
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout_s)) as session:
        while (path := await own_ingress_path(session, token)) is None:
            await sleep(delay)
            delay = min(delay * 2, INGRESS_RETRY_MAX_S)
    publish(path)


async def forget_retired_options(session: aiohttp.ClientSession, token: str) -> bool:
    """A warning is never worth a failed start: any problem leaves the options untouched."""
    if not token:
        return False
    headers = {"Authorization": "Bearer " + token}
    try:
        async with session.get(SELF + "/info", headers=headers) as response:
            response.raise_for_status()
            stored = (await response.json())["data"]["options"]
        if not isinstance(stored, dict) or (options := without_retired(stored)) is None:
            return False
        async with session.post(
            SELF + "/options", headers=headers, json={"options": options}
        ) as response:
            response.raise_for_status()
    except (TimeoutError, aiohttp.ClientError, KeyError, TypeError, ValueError) as error:
        LOGGER.info("retired_options_kept", extra={"error_type": type(error).__name__})
        return False
    LOGGER.info("retired_options_removed")
    return True
