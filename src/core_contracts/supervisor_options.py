"""Remove options the app no longer knows from what the Supervisor keeps for it.

The Supervisor stores every option once set and warns at each start about one that has left
the schema. The app may read and set its own options; it takes out exactly those names and
leaves everything else as it is. Options hold passwords, so nothing here is ever logged.
"""

import logging
from typing import Any

import aiohttp

LOGGER = logging.getLogger(__name__)
SELF = "http://supervisor/addons/self"
# The way back to b37 ended with 2.0; the option had no effect since.
RETIRED = frozenset({"rollback_to_b37"})


def without_retired(options: dict[str, Any]) -> dict[str, Any] | None:
    """The options to store instead, or nothing when there is nothing to take out."""
    if not RETIRED & options.keys():
        return None
    return {key: value for key, value in options.items() if key not in RETIRED}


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
