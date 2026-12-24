"""Installation-scoped tokens, constant-time comparisons and bounded rate limits."""

import re
import secrets
from collections import OrderedDict
from collections.abc import Mapping
from datetime import datetime
from math import ceil
from pathlib import Path
from typing import Any

from .clock import Clock
from .extension_actions import KEYS, live_fingerprints
from .identity import write_private
from .model import checksum

# May ask where one lamp or cover leads, and nothing else (#330).
TARGET_ROLE = "target_read"
ROLES = ("consumer", "admin", TARGET_ROLE)


class Tokens:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.values: dict[str, str] = {}
        # Keep the optional key outside the REST role lookup, even when enabled.
        self._mcp_read: str | None = None
        self.mcp_enabled = False
        for role in ROLES:
            path = directory / f"{role}_token"
            if path.exists():
                token = path.read_text(encoding="utf-8").strip()
                if len(token) < 43:
                    raise ValueError("token_entropy_insufficient")
                self.values[role] = token
            else:
                self.rotate(role)

    @property
    def rotation_roles(self) -> tuple[str, ...]:
        return (*ROLES, "mcp_read") if self.mcp_enabled else ROLES

    def enable_mcp(self) -> None:
        """Load a previously issued read key. First issuance requires explicit rotation."""
        path = self.directory / "mcp_read_token"
        if path.exists():
            token = path.read_text(encoding="utf-8").strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token) or token in self.values.values():
                raise ValueError("invalid_mcp_key")
            self._mcp_read = token
        self.mcp_enabled = True

    def public_mcp_text(self, text: str) -> bool:
        return all(not key or key not in text for key in (*self.values.values(), self._mcp_read))

    def accepts_mcp(self, header: str) -> bool:
        return bool(
            self.mcp_enabled
            and self._mcp_read
            and secrets.compare_digest(header.encode(), ("Bearer " + self._mcp_read).encode())
        )

    def rotate(self, role: str) -> str:
        if role not in self.rotation_roles:
            raise ValueError("unknown role")
        token = secrets.token_urlsafe(32)
        write_private(self.directory / f"{role}_token", token)
        if role == "mcp_read":
            self._mcp_read = token
        else:
            self.values[role] = token
        return token

    def role(self, header: str) -> str | None:
        candidate = header.removeprefix("Bearer ") if header.startswith("Bearer ") else ""
        role = None
        for key, token in self.values.items():
            if secrets.compare_digest(candidate.encode(), token.encode()):
                role = key
        return role


def extension_actor(policy: Mapping[str, Any], header: str, now: datetime) -> str | None:
    """The tool access behind a key: its name plus a stamp of exactly this key.

    Only check values are stored. A locked access and an ended rotation match nothing.
    """
    if not header.startswith("Bearer ") or len(header) != 50:
        return None
    offered = checksum(header[7:])
    actor = None
    for name in KEYS:
        for known in live_fingerprints(policy.get(name), now):
            if secrets.compare_digest(known, offered):
                actor = f"{name}:{checksum(known)}"
    return actor


class RateLimiter:
    def __init__(self, clock: Clock, limit: int = 120, seconds: float = 60) -> None:
        self.clock, self.limit, self.seconds = clock, limit, seconds
        self.entries: OrderedDict[str, tuple[float, int]] = OrderedDict()

    def allow(self, key: str) -> bool:
        now = self.clock.monotonic()
        start, count = self.entries.get(key, (now, 0))
        if now - start >= self.seconds:
            start, count = now, 0
        self.entries[key] = (start, count + 1)
        self.entries.move_to_end(key)
        while len(self.entries) > 1024:
            self.entries.popitem(last=False)
        return count < self.limit

    def retry_after(self, key: str) -> int:
        """Whole seconds until this key's window ends; asking does not extend it."""
        now = self.clock.monotonic()
        start, _ = self.entries.get(key, (now, 0))
        return max(1, ceil(start + self.seconds - now))
