"""Runs with whichever core_contracts is on PYTHONPATH, so only long-standing APIs.

Input: one job as JSON. Output: the current answers, or why this release refuses.
"""

import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from core_contracts import wiring  # noqa: F401
from core_contracts.clock import FakeClock
from core_contracts.evidence import Observation
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.authoring import activate_draft
from core_contracts.testing.contract_types import type_registry


async def session(job: dict, object_storage: bool) -> dict:
    store = PostgresStore(
        job["dsn"], Path(job["migrations"]), tls=False, object_storage=object_storage
    )
    try:
        await store.open()
    except ValueError as error:
        await store.close()
        return {"refused": str(error)}
    clock = FakeClock(datetime.fromisoformat(job["now"]).astimezone(UTC))
    runtime = Runtime(store, clock, type_registry())
    try:
        await runtime.start()
        if "config" in job:
            draft = await runtime.submit("draft_create", {"config": job["config"]})
            await activate_draft(runtime, draft, expected_active_revision=0)
        if "value" in job:
            now = runtime.clock.now_utc()
            await runtime.submit(
                "observation",
                Observation(
                    source_id="source.a",
                    binding_id="binding.a",
                    adapter="ha_state",
                    value_raw=job["value"],
                    observation_kind="report",
                    ha_last_reported=now,
                    received_at=now,
                    epoch_id=runtime.state.epoch_id,
                    ingest_seq=job["sequence"],
                    registry_revision=runtime.state.active_revision,
                    reference_version=2,
                ),
            )
        contracts = runtime.snapshot()["contracts"]
        return {
            "revision": runtime.state.active_revision,
            "answers": {
                key: {name: field["value"] for name, field in row["fields"].items()}
                for key, row in contracts.items()
            },
        }
    finally:
        await runtime.stop()
        await store.close()


async def main(job: dict) -> dict:
    if "config" in job:
        # First install: rows are written the old way, then moved, as the app does.
        await session({k: v for k, v in job.items() if k != "value"}, object_storage=False)
        return await session({k: v for k, v in job.items() if k != "config"}, object_storage=True)
    return await session(job, object_storage=True)


if __name__ == "__main__":
    print(json.dumps(asyncio.run(main(json.load(sys.stdin)))))
