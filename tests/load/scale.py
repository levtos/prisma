"""Does one local change stay equally cheap as the household grows (design §7)?

Times are reported against the targets and never fail the run. A wrong answer does.
"""

import asyncio
import json
import tracemalloc
from contextlib import contextmanager
from time import perf_counter

from core_contracts.api import LIVE_PROTOCOLS, live_delta
from core_contracts.blueprint_changes import HUMAN, execute, read_library
from core_contracts.clock import FakeClock
from core_contracts.persistence import State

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
    value_blueprint,
)

TARGETS_MS = {"list": 2000, "save": 1000, "preview": 5000, "switch": 2000}
EXTRA_START_MS = 5000


def p95(values) -> float:
    return round(sorted(values)[min(len(values) - 1, int(len(values) * 0.95))], 1)


async def timed(awaitable, samples: list) -> object:
    started = perf_counter()
    result = await awaitable
    samples.append((perf_counter() - started) * 1000)
    return result


class Writer:
    """Every commit of the writer: how long it took and how often the state was copied."""

    def __init__(self, store) -> None:
        self.ms: list[float] = []
        self.forks = 0
        original = store.commit

        async def committed(state, **options):
            await timed(original(state, **options), self.ms)

        store.commit = committed

    @contextmanager
    def copies(self):
        original = State._fork

        def fork(state, *args, **options):
            self.forks += 1
            return original(state, *args, **options)

        State._fork = fork
        try:
            yield
        finally:
            State._fork = original


def live(events: asyncio.Queue) -> dict:
    """What one reader of all contracts costs per delta, by protocol."""
    deltas = []
    while not events.empty():
        if (event := events.get_nowait())["type"] == "delta":
            deltas.append(event)
    out = {}
    for protocol in LIVE_PROTOCOLS:
        sizes, ms = [], []
        for event in deltas:
            started = perf_counter()
            text = json.dumps(live_delta(event, protocol, None))
            ms.append((perf_counter() - started) * 1000)
            sizes.append(len(text))
        out[f"protocol_{protocol}"] = {"bytes_p95": round(p95(sizes)), "ms_p95": p95(ms)}
    return {"deltas": len(deltas), **out}


async def rows_touched(store) -> tuple[int, int]:
    await store.writer.execute("SELECT pg_stat_force_next_flush()")
    await asyncio.sleep(1.1)  # other sessions report their counters after a second
    row = await store.writer.fetchrow(
        "SELECT coalesce(sum(seq_tup_read+coalesce(idx_tup_fetch,0)),0) AS read,"
        " coalesce(sum(n_tup_ins+n_tup_upd+n_tup_del),0) AS written FROM pg_stat_user_tables"
    )
    return int(row["read"]), int(row["written"])


async def measure(size: str, changes: int) -> dict:
    versions, contracts = SIZES[size]
    clock = FakeClock(START)
    async with database() as dsn:
        await build(dsn, clock, versions, contracts)
        started = perf_counter()
        runtime, store = await opened(dsn, clock)
        start_ms = round((perf_counter() - started) * 1000, 1)
        try:
            clock.advance(1)
            await report_minutes(runtime, 2, 2)
            assert answer(runtime, "load.consumer") == 120
            writer = Writer(store)
            times: dict[str, list[float]] = {name: [] for name in TARGETS_MS}
            # The app reads every stored file once in the background, right after its start.
            reading: list[float] = []
            await timed(read_library(runtime), reading)
            first: list[float] = []
            listing = await timed(execute(runtime, "list", {}, HUMAN), first)
            assert len(listing["versions"]) == versions
            for _ in range(10):
                await timed(execute(runtime, "list", {}, HUMAN), times["list"])
            source = value_blueprint()
            draft = await execute(runtime, "create", {"source": source}, HUMAN)
            for _ in range(20):
                draft = await timed(
                    execute(runtime, "edit", {**draft, "source": source}, HUMAN), times["save"]
                )

            writer.ms.clear()
            events = runtime.subscribe(max_queue=10_000)
            direct, affected = set(), set()
            read_before, written_before = await rows_touched(store)
            with writer.copies():
                for number in range(1, changes + 1):
                    version, factor = (2, 30) if number % 2 else (1, 60)
                    body = {"source": factor_tool(version, factor)}
                    plan = await timed(execute(runtime, "preview", body, HUMAN), times["preview"])
                    await timed(execute(runtime, "activate", commit(plan), HUMAN), times["switch"])
                    direct.add(len(plan["effects"]["selected"]))
                    affected.add(len(plan["effects"]["affected"]))
                    # Correctness blocks: the consumer and everything behind it follow at once.
                    assert answer(runtime, "load.consumer") == 2 * factor, number
                    assert answer(runtime, f"load.follow{FOLLOWERS}") == 2 * factor, number
                    clock.advance(1)
                    if not number % 10 or number == changes:
                        progress(f"  {size}: change {number}/{changes}")
            read_after, written_after = await rows_touched(store)
            runtime.subscribers.discard(events)
            commit_ms, commits, forks = list(writer.ms), len(writer.ms), writer.forks

            tracemalloc.start()
            before, _ = tracemalloc.get_traced_memory()
            tracemalloc.reset_peak()
            body = {"source": factor_tool(2, 30)}
            plan = await execute(runtime, "preview", body, HUMAN)
            await execute(runtime, "activate", commit(plan), HUMAN)
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            progress(f"  {size}: switching every user")
            everyone: list[float] = []
            body = {"source": value_blueprint(2)}
            plan = await timed(execute(runtime, "preview", body, HUMAN), everyone)
            await timed(execute(runtime, "activate", commit(plan), HUMAN), everyone)
            assert len(plan["effects"]["selected"]) == contracts - 1
            assert answer(runtime, "load.c0") == 2
            assert answer(runtime, f"load.follow{FOLLOWERS}") == 60
        finally:
            await closed(runtime, store)
    return {
        "versions": versions,
        "contracts": contracts,
        "local_changes": changes,
        "start_ms": start_ms,
        "reading_library_after_start_ms": round(reading[0], 1),
        "first_list_after_start_ms": round(first[0], 1),
        "p95_ms": {name: p95(values) for name, values in times.items()},
        "writer_commit_p95_ms": p95(commit_ms),
        "per_change": {
            "direct_users": sorted(direct),
            "affected_contracts": sorted(affected),
            "commits": round(commits / changes, 2),
            "rows_read": round((read_after - read_before) / changes, 1),
            "rows_written": round((written_after - written_before) / changes, 1),
            "state_copies": round(forks / changes, 2),
            "peak_memory_kib": round((peak - before) / 1024),
        },
        "live": live(events),
        "all_users": {
            "switched": contracts - 1,
            "preview_ms": round(everyone[0], 1),
            "switch_ms": round(everyone[1], 1),
        },
    }


def verdicts(results: dict) -> dict:
    """Missed targets are findings for the report, not failures."""
    base = results.get("small", {}).get("start_ms")
    out = {}
    for size, row in results.items():
        missed = [n for n, limit in TARGETS_MS.items() if row["p95_ms"][n] >= limit]
        if base is not None and row["start_ms"] - base > EXTRA_START_MS:
            missed.append("extra_start")
        # The same targets for the first list after a start and for switching every user.
        for name, key, value in (
            ("first_list", "list", row["first_list_after_start_ms"]),
            ("all_users_preview", "preview", row["all_users"]["preview_ms"]),
            ("all_users_switch", "switch", row["all_users"]["switch_ms"]),
        ):
            if value >= TARGETS_MS[key]:
                missed.append(name)
        out[size] = missed
    return out


async def run(sizes: list[str], changes: int, results: dict) -> None:
    for size in sizes:
        progress(f"scale: {size}")
        results[size] = await measure(size, changes)
