from dataclasses import replace
from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest
from PIL import Image

from core_contracts.adapters import binary_input
from core_contracts.adapters.binary_input import BinaryInput, Observation


@pytest.fixture
def input_image():
    with BytesIO() as data:
        Image.new("RGB", (16, 16)).save(data, "JPEG")
        encoded = data.getvalue()
    now = datetime(2026, 1, 1, tzinfo=UTC)
    stamp = Observation("fixture", 1, now, "image/jpeg", len(encoded), now + timedelta(seconds=2))
    return stamp, encoded


async def test_handoff_is_single_use_recipient_bound_and_revocable(input_image):
    stamp, data = input_image
    now = stamp.observed_at
    grants = {"fixture": ("producer", "reader")}
    buffers = BinaryInput(grants, clock=lambda: now)
    with pytest.raises(ValueError, match="binary_source_unauthorized"):
        await buffers.accept("untrusted", stamp, data)
    handle = await buffers.accept("producer", stamp, data)
    with pytest.raises(ValueError, match="binary_buffer_unavailable"):
        buffers.take("other", handle)
    assert buffers.take("reader", handle) == (stamp, data)
    with pytest.raises(ValueError, match="binary_buffer_unavailable"):
        buffers.take("reader", handle)
    with pytest.raises(ValueError, match="binary_sequence_rejected"):
        await buffers.accept("producer", stamp, data)
    handle = await buffers.accept("producer", replace(stamp, sequence=2), data)
    restarted = BinaryInput(grants, clock=lambda: now)
    with pytest.raises(ValueError, match="binary_buffer_unavailable"):
        restarted.take("reader", handle)
    buffers.revoke("fixture")
    with pytest.raises(ValueError, match="binary_buffer_unavailable"):
        buffers.take("reader", handle)
    with pytest.raises(ValueError, match="binary_source_unauthorized"):
        await buffers.accept("producer", replace(stamp, sequence=3), data)


async def test_invalid_images_and_capacity_do_not_consume_sequence(input_image, monkeypatch):
    stamp, data = input_image
    buffers = BinaryInput({"fixture": ("producer", "reader")}, clock=lambda: stamp.observed_at)
    with pytest.raises(ValueError, match="binary_image_invalid"):
        await buffers.accept("producer", replace(stamp, size=1), b"x")
    with pytest.raises(ValueError, match="binary_format_rejected"):
        await buffers.accept("producer", replace(stamp, media_type="image/webp"), data)
    with pytest.raises(ValueError, match="binary_size_rejected"):
        await buffers.accept("producer", replace(stamp, size=1), data)
    with monkeypatch.context() as limits:
        limits.setattr(binary_input, "MAX_COMPRESSED", len(data) - 1)
        with pytest.raises(ValueError, match="binary_size_rejected"):
            await buffers.accept("producer", stamp, data)
    with monkeypatch.context() as limits:
        limits.setattr(binary_input, "MAX_UNPACKED", 16 * 16 * 4 - 1)
        with pytest.raises(ValueError, match="binary_size_rejected"):
            await buffers.accept("producer", stamp, data)
    monkeypatch.setattr(binary_input, "MAX_BUFFER_BYTES", len(data))
    handle = await buffers.accept("producer", stamp, data)
    next_stamp = replace(stamp, sequence=2)
    with pytest.raises(ValueError, match="binary_capacity_exceeded"):
        await buffers.accept("producer", next_stamp, data)
    buffers.take("reader", handle)
    await buffers.accept("producer", next_stamp, data)


async def test_expiry_invalidates_buffer_and_prevents_replay(input_image):
    stamp, data = input_image
    now = stamp.observed_at
    buffers = BinaryInput({"fixture": ("producer", "reader")}, clock=lambda: now)
    handle = await buffers.accept("producer", stamp, data)
    now = stamp.expires_at
    with pytest.raises(ValueError, match="binary_buffer_unavailable"):
        buffers.take("reader", handle)
    with pytest.raises(ValueError, match="binary_observation_expired"):
        await buffers.accept("producer", replace(stamp, sequence=2), data)
