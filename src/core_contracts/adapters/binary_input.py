"""Process-local, single-use image handoff for authorized adapter sources."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from io import BytesIO
from uuid import UUID, uuid4

from PIL import Image, UnidentifiedImageError

MAX_COMPRESSED = 2 * 1024 * 1024
MAX_UNPACKED = 16 * 1024 * 1024
MAX_BUFFER_BYTES = 16 * 1024 * 1024
MAX_BUFFERS = 16
MAX_AGE = timedelta(seconds=10)
FORMATS = {"image/jpeg": "JPEG", "image/webp": "WEBP"}


@dataclass(frozen=True, slots=True)
class Observation:
    source: str
    sequence: int
    observed_at: datetime
    media_type: str
    size: int
    expires_at: datetime


@dataclass(frozen=True, slots=True, repr=False)
class _Buffer:
    observation: Observation
    recipient: str
    data: bytes
    expiration: asyncio.TimerHandle


class BinaryInput:
    """Use on the adapter event loop, outside the persistence and evaluation paths.

    Grants are supplied by the local adapter, using authenticated principal and
    recipient identities. Observation metadata alone never grants access.
    """

    def __init__(
        self,
        grants: Mapping[str, tuple[str, str]],
        *,
        clock: Callable[[], datetime],
    ) -> None:
        self._grants = dict(grants)
        self._clock = clock
        self._opened_at = clock()
        self._sequences: dict[str, int] = {}
        self._buffers: dict[UUID, _Buffer] = {}
        self._decoder: asyncio.Task[None] | None = None

    def revoke(self, source: str) -> None:
        self._grants.pop(source, None)
        self._sequences.pop(source, None)
        for handle, buffer in tuple(self._buffers.items()):
            if buffer.observation.source == source:
                self._drop(handle)

    def _drop(self, handle: UUID) -> None:
        if buffer := self._buffers.pop(handle, None):
            buffer.expiration.cancel()

    def _expire(self, now: datetime) -> None:
        for handle, buffer in tuple(self._buffers.items()):
            if buffer.observation.expires_at <= now:
                self._drop(handle)

    def _decoded(self, task: asyncio.Task[None]) -> None:
        self._decoder = None
        # A caller can disconnect while a bounded decode is finishing. Keep
        # capacity reserved until it actually returns and consume any error.
        if not task.cancelled():
            task.exception()

    async def accept(self, principal: str, observation: Observation, data: bytes) -> UUID:
        grant = self._grants.get(observation.source)
        if grant is None or grant[0] != principal:
            raise ValueError("binary_source_unauthorized")
        if type(observation.sequence) is not int or observation.sequence <= self._sequences.get(
            observation.source, 0
        ):
            raise ValueError("binary_sequence_rejected")
        now = self._clock()
        if (
            observation.observed_at.utcoffset() is None
            or observation.expires_at.utcoffset() is None
            or observation.observed_at < self._opened_at
            or not now - MAX_AGE < observation.observed_at <= now < observation.expires_at
            or observation.expires_at > observation.observed_at + MAX_AGE
        ):
            raise ValueError("binary_observation_expired")
        if type(data) is not bytes or not 0 < len(data) == observation.size <= MAX_COMPRESSED:
            raise ValueError("binary_size_rejected")
        self._expire(now)
        if (
            self._decoder is not None
            or len(self._buffers) >= MAX_BUFFERS
            or sum(len(buffer.data) for buffer in self._buffers.values()) + len(data)
            > MAX_BUFFER_BYTES
        ):
            raise ValueError("binary_capacity_exceeded")
        loop = asyncio.get_running_loop()
        deadline = loop.time() + (observation.expires_at - now).total_seconds()
        decoder = asyncio.create_task(
            asyncio.to_thread(_validate_image, observation.media_type, data)
        )
        self._decoder = decoder
        try:
            await asyncio.shield(decoder)
        finally:
            if decoder.done():
                self._decoded(decoder)
            else:
                decoder.add_done_callback(self._decoded)
        if self._grants.get(observation.source) != grant:
            raise ValueError("binary_source_unauthorized")
        if observation.expires_at <= self._clock() or deadline <= loop.time():
            raise ValueError("binary_observation_expired")
        handle = uuid4()
        expiration = loop.call_at(deadline, self._drop, handle)
        self._buffers[handle] = _Buffer(observation, grant[1], data, expiration)
        self._sequences[observation.source] = observation.sequence
        return handle

    def take(self, recipient: str, handle: UUID) -> tuple[Observation, bytes]:
        self._expire(self._clock())
        buffer = self._buffers.get(handle)
        if buffer is None or buffer.recipient != recipient:
            raise ValueError("binary_buffer_unavailable")
        self._drop(handle)
        return buffer.observation, buffer.data


def _validate_image(media_type: str, data: bytes) -> None:
    format_name = FORMATS.get(media_type)
    if format_name is None:
        raise ValueError("binary_format_rejected")
    try:
        with Image.open(BytesIO(data), formats=[format_name]) as image:
            if image.width * image.height * 4 > MAX_UNPACKED:
                raise ValueError("binary_size_rejected")
            if getattr(image, "is_animated", False):
                raise ValueError("binary_format_rejected")
            image.load()
    except Image.DecompressionBombError:
        raise ValueError("binary_size_rejected") from None
    except UnidentifiedImageError, OSError, SyntaxError:
        raise ValueError("binary_image_invalid") from None
