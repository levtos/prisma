"""Faults on one test household, each with and without a trial running beside it (design §7).

Correctness blocks: no wrong value, no half-done switch, no silent loss. Times are reported.
"""

import asyncio
from contextlib import suppress
from datetime import timedelta
from time import perf_counter

from core_contracts import slots
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.clock import FakeClock
from core_contracts.evidence import Observation
from core_contracts.rules.python_tool import check_reply
from core_contracts.testing.authoring import activate_draft

from .household import (
    FOLLOWERS,
    SIZES,
    START,
    answer,
    build,
    closed,
    commit,
    database,
    factor_tool,
    opened,
    progress,
    report_minutes,
)
from .proxy import through_proxy

BURST = 2000
LAST = f"load.follow{FOLLOWERS}"


def milliseconds(started: float) -> float:
    return round((perf_counter() - started) * 1000, 1)


class World:
    def __init__(self, dsn, direct_dsn, proxy, clock) -> None:
        self.dsn, self.direct_dsn, self.proxy, self.clock = dsn, direct_dsn, proxy, clock
        self.runtime = self.store = None
        self.sequence = 10

    async def open(self) -> None:
        self.runtime, self.store = await opened(self.dsn, self.clock)

    async def close(self) -> None:
        if self.runtime is not None:
            await closed(self.runtime, self.store)
            self.runtime = None

    async def report(self, value: float) -> None:
        self.sequence += 1
        self.clock.advance(1)
        await report_minutes(self.runtime, value, self.sequence)

    async def recover(self) -> None:
        """What the app's health task does once the database answers again."""
        await self.store.close()
        await self.store.open()
        await self.runtime.submit("recover")

    def follows(self, value: float, factor: int = 60) -> None:
        expected = value * factor
        found = answer(self.runtime, "load.consumer"), answer(self.runtime, LAST)
        assert found == (expected, expected), (found, expected)

    async def receipts(self) -> int:
        return len(await self.store.rows("extension_receipt", limit=1000))


async def cold_start(world: World) -> dict:
    world.follows(2)
    await world.close()
    started = perf_counter()
    await world.open()
    start_ms = milliseconds(started)
    for contract in ("load.consumer", LAST):
        # Before the source reports again: the last proven value or nothing, never another one.
        assert answer(world.runtime, contract) in (120, None)
    await world.report(3)
    world.follows(3)
    return {"start_ms": start_ms}


async def burst(world: World) -> dict:
    runtime = world.runtime
    now = world.clock.now_utc()
    started = perf_counter()
    for number in range(1, BURST + 1):
        runtime.ingest(
            Observation(
                source_id="source.minutes",
                binding_id="binding.minutes",
                adapter="ha_state",
                value_raw=number % 500 + 1,
                observation_kind="report",
                ha_last_reported=now,
                received_at=now + timedelta(microseconds=number),
                epoch_id=runtime.state.epoch_id,
                ingest_seq=world.sequence + number,
                registry_revision=runtime.state.active_revision,
                reference_version=2,
            )
        )
    depth = runtime.queue.qsize()
    await runtime.queue.join()
    drain_ms = milliseconds(started)
    world.sequence += BURST
    world.follows(BURST % 500 + 1)
    current = runtime.state.tables["source_observation_current"]["binding.minutes"]
    assert current["ingest_seq"] == world.sequence
    kept = await world.store.writer.fetchval(
        "SELECT count(*) FROM source_observation_history WHERE (payload->>'ingest_seq')::int > $1",
        world.sequence - BURST,
    )
    # A full queue may merge replaceable measurements, but only with a visible gap.
    gaps = [row["reason"] for row in await world.store.rows("history_gap", limit=1000)]
    merged = runtime.overflow_serial > 0
    assert kept == BURST or (merged and "ingest_overflow" in gaps), (kept, BURST, gaps)
    return {
        "reports": BURST,
        "queued_at_peak": depth,
        "drain_ms": drain_ms,
        "stored": kept,
        "overflows": runtime.overflow_serial,
        "gap_recorded": "ingest_overflow" in gaps,
    }


async def slow_database(world: World) -> dict:
    world.proxy.delay = 0.05
    try:
        started = perf_counter()
        await world.report(4)
        report_ms = milliseconds(started)
        world.follows(4)
        plan = await execute(world.runtime, "preview", {"source": factor_tool(2, 30)}, HUMAN)
        started = perf_counter()
        await execute(world.runtime, "activate", commit(plan), HUMAN)
        switch_ms = milliseconds(started)
        world.follows(4, 30)
        assert world.runtime.persistence
    finally:
        world.proxy.delay = 0.0
    return {"delay_ms_per_packet": 50, "report_ms": report_ms, "switch_ms": switch_ms}


async def failing_writes(world: World, break_it, repair_it) -> dict:
    """A switch and reports meet a database that cannot store: nothing half, then recovery."""
    plan = await execute(world.runtime, "preview", {"source": factor_tool(2, 30)}, HUMAN)
    revision, receipts = world.runtime.state.active_revision, await world.receipts()
    await break_it()
    refused = 0
    for value in (5, 6):
        try:
            await world.report(value)
        except Exception:
            refused += 1
    try:
        await execute(world.runtime, "activate", commit(plan), HUMAN)
    except Exception as error:
        switch_refusal = type(error).__name__
    else:
        raise AssertionError("a switch reported success without a database")
    assert not world.runtime.persistence
    await world.report(7)  # held back until the database is back
    await repair_it()
    started = perf_counter()
    await world.recover()
    recover_ms = milliseconds(started)
    assert world.runtime.persistence
    assert world.runtime.state.active_revision == revision
    assert await world.receipts() == receipts
    world.follows(7)
    await world.report(8)
    world.follows(8)
    return {"refused_reports": refused, "switch": switch_refusal, "recover_ms": recover_ms}


async def connection_loss(world: World) -> dict:
    async def cut() -> None:
        world.proxy.cut()

    async def restore() -> None:
        world.proxy.down = False

    return await failing_writes(world, cut, restore)


async def full_disk(world: World) -> dict:
    """The database answers but refuses every write, as PostgreSQL does without space."""

    async def fill() -> None:
        await world.store.writer.execute(
            "CREATE FUNCTION load_disk_full() RETURNS trigger LANGUAGE plpgsql AS"
            " $$ BEGIN RAISE EXCEPTION 'could not extend file' USING ERRCODE='53100'; END $$"
        )
        await world.store.writer.execute(
            "CREATE TRIGGER load_disk_full BEFORE INSERT OR UPDATE ON cc_meta"
            " FOR EACH ROW EXECUTE FUNCTION load_disk_full()"
        )

    async def free() -> None:
        import asyncpg

        connection = await asyncpg.connect(world.direct_dsn, ssl=False)
        try:
            await connection.execute("DROP TRIGGER load_disk_full ON cc_meta")
            await connection.execute("DROP FUNCTION load_disk_full()")
        finally:
            await connection.close()

    return await failing_writes(world, fill, free)


async def expired_approval(world: World) -> dict:
    plan = await execute(world.runtime, "preview", {"source": factor_tool(2, 30)}, HUMAN)
    revision = world.runtime.state.active_revision
    world.clock.advance(901)
    await world.runtime.submit("tick")
    try:
        await execute(world.runtime, "activate", commit(plan), HUMAN)
    except ValueError as error:
        refusal = str(error)
    else:
        raise AssertionError("an expired approval switched")
    assert world.runtime.state.active_revision == revision
    await world.report(9)
    world.follows(9)
    return {"refusal": refusal}


class StuckPython:
    """The separate Python process, hanging until its own time limit ends the run."""

    def __init__(self, hang_s: float) -> None:
        self.hang_s, self.stuck, self.calls = hang_s, False, 0

    async def calculate(self, tool, call, now):
        self.calls += 1
        if self.stuck:
            await asyncio.sleep(self.hang_s)
            raise TimeoutError
        namespace: dict = {}
        exec(compile(tool.source, "tool", "exec"), namespace)  # the shipped, reviewed tool
        return check_reply(tool, namespace[tool.header.compute.entry](call), now)


async def trial(world: World, stop: asyncio.Event, counts: dict) -> None:
    """A trial beside the fault: it may fail while the database does, but never changes."""
    while not stop.is_set():
        try:
            await execute(world.runtime, "preview", {"source": factor_tool(1, 60)}, HUMAN)
            counts["ok"] += 1
        except Exception:
            counts["refused"] += 1
        # An open trial is kept 15 minutes and only 128 at once.
        with suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), 0.2)


SCENARIOS = (cold_start, burst, slow_database, connection_loss, full_disk, expired_approval)


async def one(scenario, size: str, with_trial: bool) -> dict:
    versions, contracts = SIZES[size]
    clock = FakeClock(START)
    async with database() as dsn:
        await build(dsn, clock, versions, contracts)
        async with through_proxy(dsn) as (proxied, proxy):
            world = World(proxied, dsn, proxy, clock)
            await world.open()
            stop, counts, beside = asyncio.Event(), {"ok": 0, "refused": 0}, None
            try:
                clock.advance(1)
                await world.report(2)
                if with_trial and scenario is not cold_start:
                    beside = asyncio.create_task(trial(world, stop, counts))
                    await asyncio.sleep(0)
                row = await scenario(world)
            finally:
                stop.set()
                if beside:
                    await beside
                proxy.down, proxy.delay = False, 0.0
                await world.close()
    return {**row, "trials": counts} if with_trial else row


async def stuck_tool(hang_s: float = 3.0) -> dict:
    """A Python step hangs: everything else keeps answering, its value stays unknown."""
    from core_contracts import tool_runs
    from tests.test_tool_runs import host
    from tests.test_toolbox_matrix import answer as python_answer
    from tests.test_toolbox_matrix import observe, switch, wire_sources

    from .household import base_config

    executor = StuckPython(hang_s)
    previous = slots.EXECUTORS.get("python")
    slots.EXECUTORS["python"] = executor
    clock = FakeClock(START)
    try:
        async with database() as dsn:
            source, config = host(), base_config()
            roles = wire_sources(config, source)
            # First start: the legacy store takes the configuration, then rows take over.
            runtime, store = await opened(dsn, clock, object_storage=False)
            try:
                draft = await runtime.submit("draft_create", {"config": config})
                await activate_draft(runtime, draft, expected_active_revision=0)
            finally:
                await closed(runtime, store)
            runtime, store = await opened(dsn, clock)
            try:
                binding = {"contract_id": "demo.first", "inputs": roles, "settings": {}}
                await switch(runtime, {"source": source, "bindings": [binding]})
                contracts = tool_runs.python_contracts(runtime.config)
                await observe(runtime, roles, {"temperature": 20, "humidity": 50})
                await tool_runs.run_pending(runtime, contracts)
                assert python_answer(runtime) == 9.3
                executor.stuck = True
                await observe(runtime, roles, {"humidity": 60})
                running = asyncio.create_task(tool_runs.run_pending(runtime, contracts))
                await asyncio.sleep(0.2)
                waits = []
                for value in range(1, 11):
                    started = perf_counter()
                    await observe(runtime, roles, {"humidity": 60 + value})
                    waits.append(milliseconds(started))
                    assert python_answer(runtime) is None  # never the old value as current
                assert not running.done()
                await running
                executor.stuck = False
                clock.advance(60)
                await runtime.submit("tick")
                await tool_runs.run_pending(runtime, contracts)
                assert python_answer(runtime) is not None
            finally:
                await closed(runtime, store)
    finally:
        if previous is None:
            slots.EXECUTORS.pop("python", None)
        else:
            slots.EXECUTORS["python"] = previous
    return {"hang_s": hang_s, "writer_max_ms_while_hanging": max(waits)}


async def run(size: str, results: dict) -> None:
    for scenario in SCENARIOS:
        for with_trial in (False, True):
            name = scenario.__name__ + ("+trial" if with_trial else "")
            progress(f"faults: {name}")
            results[name] = await one(scenario, size, with_trial)
    progress("faults: stuck_tool")
    results["stuck_tool"] = await stuck_tool()
