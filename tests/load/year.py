"""An accelerated calendar year with gaps, restarts, outages and retention (design §7).

The clock is simulated, the database is real. Every hour the day cycle and a
heartbeat value are checked: never late, never stale, unknown where nothing is proven.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import perf_counter

import asyncpg

from core_contracts.clock import FakeClock
from core_contracts.testing.authoring import activate_draft

from .household import (
    ROOT_DIR,
    answer,
    base_config,
    closed,
    database,
    opened,
    progress,
    report,
    switch,
    value_blueprint,
)

DAY_CYCLE: Path = ROOT_DIR / "tests/fixtures/extensions/day_cycle_24.yaml"
FIRST_DAY = datetime(2027, 6, 1, tzinfo=UTC)  # the year contains a leap day
RESTART_EVERY = 10  # days
APP_OFF_EVERY = 45  # days; the app stays off for two days
SILENT_EVERY = 13  # days without the heartbeat source
OUTAGE_EVERY = 61  # days with a database that cannot store for a while
RETENTION = {"raw_days": 30, "rollup_days": 400, "batch_size": 10000, "interval_s": 86400}


def configuration() -> dict:
    config = base_config()
    first = config["sources"][0]
    for name, kind, schema, freshness in (
        ("start", "state", "timestamp", None),
        ("end", "state", "timestamp", None),
        ("pulse", "numeric", "number", {"mode": "report_heartbeat", "interval_s": 7200}),
    ):
        config["sources"].append(
            {
                **first,
                "source_id": f"source.{name}",
                "source_type": kind,
                "physical_source_key": f"physical.{name}",
                "value_schema": {"type": schema, "required": True, "physical_state": False},
                **({"freshness": {**freshness, "future_tolerance_s": 1}} if freshness else {}),
            }
        )
        binding = {
            "binding_id": f"binding.{name}",
            "source_id": f"source.{name}",
            "adapter": {"kind": "ha_state", "ha_entity_id": f"sensor.synthetic_{name}"},
        }
        if schema == "number":
            binding["transform"] = {"kind": "type_cast", "target": "number"}
        config["bindings"].append(binding)
    config["history_retention"] = RETENTION
    return config


async def build(dsn: str, clock: FakeClock) -> None:
    runtime, store = await opened(dsn, clock, object_storage=False)
    try:
        draft = await runtime.submit("draft_create", {"config": configuration()})
        await activate_draft(runtime, draft, expected_active_revision=0)
    finally:
        await closed(runtime, store)
    runtime, store = await opened(dsn, clock)
    try:
        clock.advance(1)
        cycle = {
            "contract_id": "year.cycle",
            "inputs": {"start": "source.start", "end": "source.end"},
        }
        await switch(
            runtime, {"source": DAY_CYCLE.read_text(encoding="utf-8"), "bindings": [cycle]}
        )
        pulse = {"contract_id": "year.pulse", "inputs": {"minutes": "source.pulse"}}
        await switch(runtime, {"source": value_blueprint(), "bindings": [pulse]})
    finally:
        await closed(runtime, store)


class Year:
    def __init__(self, dsn: str, clock: FakeClock) -> None:
        self.dsn, self.clock = dsn, clock
        self.runtime = self.store = None
        self.sequence = 0
        self.counts = dict.fromkeys(
            ("ticks", "checks", "restarts", "app_off", "outages", "silent_days"), 0
        )
        self.tick_ms = 0.0

    async def open(self) -> None:
        self.runtime, self.store = await opened(self.dsn, self.clock)

    async def close(self) -> None:
        if self.runtime is not None:
            await closed(self.runtime, self.store)
            self.runtime = None

    def to(self, moment: datetime) -> None:
        self.clock.advance((moment - self.clock.now_utc()).total_seconds())

    async def send(self, name: str, value) -> None:
        self.sequence += 1
        await report(self.runtime, name, value, self.sequence)

    async def interval(self, day: datetime) -> None:
        await self.send("start", day.isoformat())
        await self.send("end", (day + timedelta(days=1)).isoformat())

    async def tick(self) -> None:
        started = perf_counter()
        await self.runtime.submit("tick")
        self.tick_ms = max(self.tick_ms, (perf_counter() - started) * 1000)
        self.counts["ticks"] += 1

    def phase(self):
        return self.runtime.snapshot()["contracts"]["year.cycle"]["fields"]["phase"]["value"]

    def check(self, what: str, found, expected) -> None:
        self.counts["checks"] += 1
        assert found == expected, (what, self.clock.now_utc().isoformat(), found, expected)

    async def outage(self) -> None:
        """A database that cannot store for one hour: no half write, then recovery."""
        writer = self.store.writer
        await writer.execute(
            "CREATE FUNCTION load_disk_full() RETURNS trigger LANGUAGE plpgsql AS"
            " $$ BEGIN RAISE EXCEPTION 'could not extend file' USING ERRCODE='53100'; END $$"
        )
        await writer.execute(
            "CREATE TRIGGER load_disk_full BEFORE INSERT OR UPDATE ON cc_meta"
            " FOR EACH ROW EXECUTE FUNCTION load_disk_full()"
        )
        try:
            await self.send("pulse", 99)
        except asyncpg.PostgresError:
            pass
        else:
            raise AssertionError("a report was accepted without storage")
        assert not self.runtime.persistence
        other = await asyncpg.connect(self.dsn, ssl=False)
        try:
            await other.execute("DROP TRIGGER load_disk_full ON cc_meta")
            await other.execute("DROP FUNCTION load_disk_full()")
        finally:
            await other.close()
        await self.store.close()
        await self.store.open()
        await self.runtime.submit("recover")
        self.counts["outages"] += 1

    async def day(self, number: int, day: datetime) -> None:
        silent = number % SILENT_EVERY == 0
        self.counts["silent_days"] += silent
        for hour in range(24):
            self.to(day + timedelta(hours=hour, seconds=0 if hour else 1))
            await self.tick()
            if hour == 0:
                await self.interval(day)
            if hour == 12 and number % RESTART_EVERY == 0:
                await self.close()
                await self.open()
                self.counts["restarts"] += 1
                await self.tick()
                await self.interval(day)
            if hour == 3 and number % OUTAGE_EVERY == 0:
                await self.outage()
                await self.tick()
                # As after a restart, nothing restored counts until the source repeats it.
                self.check("phase after outage", self.phase(), None)
                await self.interval(day)
            self.check("phase", self.phase(), hour + 1)
            if not silent:
                await self.send("pulse", number * 100 + hour)
                self.check("pulse", answer(self.runtime, "year.pulse"), number * 100 + hour)
            elif hour >= 2:
                self.check("silent pulse", answer(self.runtime, "year.pulse"), None)

    async def switched_off(self, day: datetime) -> None:
        """Two days without the app: afterwards nothing old is offered as current."""
        await self.close()
        self.to(day + timedelta(days=2, hours=-1))
        await self.open()
        self.counts["app_off"] += 1
        await self.tick()
        self.check("phase after standstill", self.phase(), None)
        self.check("pulse after standstill", answer(self.runtime, "year.pulse"), None)

    async def storage(self) -> dict:
        row = await self.store.writer.fetchrow(
            "SELECT pg_database_size(current_database()) AS bytes,"
            " (SELECT count(*) FROM source_observation_history) AS observations,"
            " (SELECT count(*) FROM contract_state_history) AS states,"
            " (SELECT count(*) FROM history_gap) AS gaps"
        )
        return dict(row)


async def run(days: int, results: dict) -> None:
    clock = FakeClock(FIRST_DAY - timedelta(days=1))
    async with database() as dsn:
        await build(dsn, clock)
        year = Year(dsn, clock)
        await year.open()
        months: list[dict] = []
        results.update(days=days, months=months)
        number = 1
        try:
            while number <= days:
                day = FIRST_DAY + timedelta(days=number - 1)
                if number % APP_OFF_EVERY == 0 and number + 1 <= days:
                    await year.switched_off(day)
                    number += 2
                    continue
                await year.day(number, day)
                number += 1
                if day.day == 28 or number > days:
                    month = {
                        "until": day.date().isoformat(),
                        **year.counts,
                        "max_tick_ms": round(year.tick_ms, 1),
                        **await year.storage(),
                    }
                    months.append(month)
                    progress(f"year: day {number - 1}/{days}")
                    await asyncio.sleep(0)  # room for Ctrl+C
        finally:
            await year.close()
        results["final"] = months[-1] if months else {}
