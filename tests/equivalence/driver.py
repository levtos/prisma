"""Runs one scenario in a process of its own and writes down every answer.

The same file drives the original of v1.3.0 and today's code. It therefore only uses what
both have: configuration, observations, clock, restart and the stored rows. Nothing is
rounded, sorted or left out here.
"""

import asyncio
import itertools
import json
import logging
import sys
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

calls: Counter[str] = Counter()


def repeatable() -> uuid.UUID:
    """Random ids by calling place, so one more call elsewhere does not shift the others."""
    frame = sys._getframe(1)
    place = f"{Path(frame.f_code.co_filename).stem}.{frame.f_code.co_name}"
    calls[place] += 1
    return uuid.uuid5(uuid.NAMESPACE_URL, f"{place}:{calls[place]}")


uuid.uuid4 = repeatable

from core_contracts import solar, wiring  # noqa: E402, F401
from core_contracts.clock import FakeClock  # noqa: E402
from core_contracts.evidence import Observation  # noqa: E402
from core_contracts.manual_source import ManualEvidence  # noqa: E402
from core_contracts.persistence import MemoryStore  # noqa: E402
from core_contracts.registry import fingerprints  # noqa: E402
from core_contracts.runtime import Runtime  # noqa: E402
from core_contracts.testing.contract_types import type_registry  # noqa: E402

START = datetime(2026, 1, 1, 12, tzinfo=UTC)
solar.SITE = (52.0, 10.0)  # A round invented place.


async def activate(runtime, config):
    draft = await runtime.submit("draft_create", {"config": config})
    preview = await runtime.submit("draft_preview", {"draft_id": draft["draft_id"]})
    await runtime.submit(
        "activate",
        {
            "draft_id": draft["draft_id"],
            "draft_version": draft["draft_version"],
            "request_id": str(uuid.uuid4()),
            "comparison_digest": preview["comparison_digest"],
            "activation_effects_version": preview["activation_effects_version"],
            "effects_digest": preview["effects_digest"],
            "confirmations": preview["required_confirmations"],
            "expected_active_revision": runtime.state.active_revision,
        },
    )


def record(runtime, watched):
    """What readers see, plus what the next answer depends on."""
    tables = runtime.state.tables
    history = [
        {k: v for k, v in row.items() if k != "evaluation"}
        for row in tables["contract_state_history"].values()
        if row["contract_id"] in watched
    ]
    return {
        "sequence": runtime.state.publication_seq,
        "current": {key: tables["contract_state_current"].get(key) for key in watched},
        "history": sorted(history, key=lambda row: (row["publication_seq"], row["contract_id"])),
        "deadlines": {
            key: (tables["node_state"].get(key) or {}).get("clock_due", []) for key in watched
        },
        "machine": {key: tables["sm_instance"].get(key) for key in watched},
    }


async def observe(runtime, step, number):
    now = runtime.clock.now_utc()
    source = "source." + step["source"]
    binding = next(row for row in runtime.config.bindings if row.source_id == source)
    row = {
        "adapter": binding.adapter.kind,
        "observation_kind": "live_change",
        "ha_time_fired": now,
        "ha_last_reported": now,
        "received_at": now,
        "epoch_id": runtime.state.epoch_id,
        "ingest_seq": number,
        "source_id": source,
        "binding_id": binding.binding_id,
        "value_raw": step["value"],
        **step.get("more", {}),
    }
    if binding.adapter.kind == "manual":
        row["registry_revision"] = runtime.state.active_revision
        row["reference_version"] = 2
        row["manual"] = ManualEvidence(
            request_id=str(uuid.uuid4()),
            source_fingerprint=fingerprints(runtime.config, runtime.types)[source],
            recorded_at=now,
            valid_from=now,
            actor={"kind": "synthetic"},
        )
    await runtime.submit("observation", Observation.model_validate(row))


async def command(runtime, step):
    now = runtime.clock.now_utc()
    await runtime.submit(
        "command",
        {
            "command_id": str(uuid.uuid4()),
            "contract_id": step["contract"],
            "command": step["command"],
            "args": step.get("args", {}),
            "issued_at": now.isoformat(),
            "valid_until": (now + timedelta(seconds=30)).isoformat(),
            "expected_registry_revision": runtime.state.active_revision,
            "origin": {"kind": "synthetic", "actor": "synthetic", "client_name": "synthetic"},
        },
    )


async def scenario(job):
    clock = FakeClock(datetime.fromisoformat(job["start"]) if "start" in job else START)
    runtime = Runtime(MemoryStore(), clock, type_registry())
    await runtime.start()
    trace, numbers = [], itertools.count(1)
    await activate(runtime, job["configs"][0])
    trace.append(record(runtime, job["watched"]))
    for step in job["steps"]:
        kind = step["do"]
        if kind == "observe":
            await observe(runtime, step, next(numbers))
        elif kind == "command":
            await command(runtime, step)
        elif kind == "advance":
            clock.advance(step["seconds"])
            await runtime.submit("tick")
        elif kind == "restart":
            await runtime.stop()
            runtime = Runtime(runtime.store, clock, runtime.types)
            await runtime.start()
        elif kind == "activate":
            await activate(runtime, job["configs"][step["config"]])
        trace.append(record(runtime, job["watched"]))
    await runtime.stop()
    return trace


async def main(jobs):
    return [await scenario(job) for job in jobs]


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    print(json.dumps(asyncio.run(main(json.load(sys.stdin))), default=str))
