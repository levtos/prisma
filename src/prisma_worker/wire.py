"""Four byte network order length, then exactly one UTF-8 JSON object."""

import json
import os
import struct
from typing import Any

CALL_LIMIT = 2 * 1024 * 1024
REPLY_LIMIT = 256 * 1024
# Source and call travel together inside one order from guard to child.
ORDER_LIMIT = CALL_LIMIT + 2 * 1024 * 1024


class WireError(ValueError):
    """The peer sent something other than one bounded JSON object."""


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise WireError("duplicate_key")
    return result


def _constant(_: str) -> Any:
    raise WireError("not_finite")


def _finite(text: str) -> float:
    value = float(text)
    if value in (float("inf"), float("-inf")):
        raise WireError("not_finite")
    return value


def size(header: bytes, limit: int) -> int:
    """Check the declared length before anything is allocated for it."""
    length: int = struct.unpack("!I", header)[0]
    if length > limit:
        raise WireError("frame_too_large")
    return length


def decode(body: bytes) -> dict[str, Any]:
    try:
        value = json.loads(
            body.decode("utf-8"),
            object_pairs_hook=_unique,
            parse_constant=_constant,
            parse_float=_finite,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        raise WireError("invalid_json") from error
    if not isinstance(value, dict):
        raise WireError("not_an_object")
    return value


def encode(value: dict[str, Any], limit: int) -> bytes:
    body = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if len(body) > limit:
        raise WireError("frame_too_large")
    return struct.pack("!I", len(body)) + body


def _exact(fd: int, count: int) -> bytes:
    parts = []
    while count:
        part = os.read(fd, min(count, 65536))
        if not part:
            raise WireError("closed")
        parts.append(part)
        count -= len(part)
    return b"".join(parts)


def receive(fd: int, limit: int) -> dict[str, Any]:
    return decode(_exact(fd, size(_exact(fd, 4), limit)))


def send(fd: int, value: dict[str, Any], limit: int) -> None:
    data = memoryview(encode(value, limit))
    while data:
        data = data[os.write(fd, data) :]
