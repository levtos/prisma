"""Cleaning the stored history: only on request, never a real change, always stoppable."""

import asyncio
import json
from datetime import datetime, timedelta

import asyncpg
import pytest

from core_contracts import history_care
from core_contracts.b38_backup import SNAPSHOT_PREFIX
from core_contracts.clock import FakeClock, SystemClock
from core_contracts.history import HistoryQuery
from core_contracts.history_care import FULL, NEW, OLD, SHORT, CareError
from core_contracts.history_days import (
    condense_day,
    condense_next_day,
    cutoff,
    day_start,
    epoch_ends,
    local_day,
)
from core_contracts.history_rows import confirms
from core_contracts.history_upgrade import RETRY_S
from core_contracts.model import canonical

from .load.household import MIGRATIONS, START, build, closed, opened, report_minutes
from .test_history_postgres import everything
from .test_postgres import database  # noqa: F401

pytestmark = pytest.mark.postgres
NOW = START + timedelta(days=30)
rest = SystemClock().sleep


async def nothing():
    pass


def ignore(_share):
    pass


@pytest.fixture
async def household(database):  # noqa: F811
    """A small home whose answers repeat a lot, plus old full rows that repeat as well."""
    clock = FakeClock(START)
    await build(database, clock, 20, 12)
    runtime, store = await opened(database, clock)
    for number in range(8):
        clock.advance(5)
        await report_minutes(runtime, 2 if number not in (3, 6) else 4, number + 2)
    # Before 2.0 every confirmation was a full row of its own.
    rows = await everything(store, FULL)
    async with store.writer.transaction():
        await store.writer.execute(f"DELETE FROM {SHORT} WHERE publication_seq%2=0")
        for row in rows:
            key = row.pop("id")
            await store.writer.execute(
                f"INSERT INTO {FULL}(key,payload) SELECT $1,$2::jsonb WHERE NOT EXISTS (SELECT 1"
                f" FROM {SHORT} WHERE publication_seq::text||':'||contract_id=$1)"
                " ON CONFLICT DO NOTHING",
                key,
                canonical(row),
            )
    helper = await asyncpg.connect(database, ssl=False)
    yield runtime, store, helper, clock
    await helper.close()
    await closed(runtime, store)


def runs(rows):
    """The first answer of every run with the same meaning, per contract."""
    first, last = {}, {}
    for row in sorted(rows, key=lambda row: row["publication_seq"]):
        body = {key: value for key, value in row.items() if key != "id"}
        owner = row["contract_id"]
        if owner not in last or not confirms(last[owner], body):
            first[row["id"]] = canonical(body)
        last[owner] = body
    return first


async def shape(connection):
    return [
        tuple(row)
        for table in (FULL, SHORT)
        for row in await connection.fetch(
            "SELECT 'column',attname::text,format_type(atttypid,atttypmod)||attnotnull FROM pg_attribute"
            " WHERE attrelid=to_regclass($1) AND attnum>0"
            " UNION ALL SELECT 'index',indexname,indexdef FROM pg_indexes WHERE tablename=$1"
            " UNION ALL SELECT 'check',contype::text,pg_get_constraintdef(oid) FROM pg_constraint"
            "  WHERE conrelid=to_regclass($1) AND contype IN ('c','p')"
            " UNION ALL SELECT 'trigger',tgname::text,pg_get_triggerdef(oid) FROM pg_trigger"
            "  WHERE tgrelid=to_regclass($1) ORDER BY 1,2,3",
            table,
        )
    ]


async def test_repeated_rows_go_and_every_change_stays(household):
    runtime, store, helper, clock = household
    before = await everything(store, FULL)
    current = {
        f"{row['publication_seq']}:{key}"
        for key, row in runtime.state.tables["contract_state_current"].items()
    }
    shaped = await shape(helper)
    plan = await history_care.make_plan(helper, NOW, 1)
    for contract in plan.contracts:
        await history_care.walk(helper, plan, contract, nothing, copy=False)
    assert plan.found == plan.rows
    forecast = history_care._forecast(plan, await history_care.sizes(helper))
    assert forecast["remove"] > 20 and forecast["needed_bytes"] > 0

    late = asyncio.Event()

    async def writing():
        """The home keeps answering while the rows are copied."""
        if not late.is_set():
            late.set()
            clock.advance(5)
            await report_minutes(runtime, 3, 99)

    result = await history_care.replace_history(helper, NOW, 1, writing, ignore)
    after = await everything(store, FULL)
    written = [row for row in after if row["id"] not in {old["id"] for old in before}]
    assert written and result["removed"] >= forecast["remove"] > 0
    stored = {row.pop("id"): canonical(row) for row in map(dict, after)}
    # Every first answer of a run is still there, word for word, and so is what is in use.
    assert runs(before).items() <= stored.items()
    assert current <= stored.keys()
    assert len(before) + len(written) - len(after) == result["removed"]
    assert await shape(helper) == shaped
    assert not await helper.fetchval(
        "SELECT count(*) FROM pg_class WHERE relname LIKE 'cc_new_%' OR relname LIKE 'cc_old_%'"
    )
    # New answers still find the row they confirm, and the next clean-up has nothing to do.
    clock.advance(5)
    await report_minutes(runtime, 2, 120)
    assert len(await everything(store, FULL)) > len(after)
    for row in await everything(store, FULL, contract_id="load.consumer"):
        assert await store.get(FULL, row["id"]) == {k: v for k, v in row.items() if k != "id"}


async def dangling(connection):
    return await connection.fetchval(
        f"SELECT count(*) FROM {SHORT} AS c WHERE NOT EXISTS"
        f" (SELECT 1 FROM {FULL} WHERE key=c.base||':'||c.contract_id)"
    )


async def test_a_confirmation_written_meanwhile_keeps_its_full_row(household, monkeypatch):
    runtime, store, helper, clock = household

    async def answers(number):
        clock.advance(5)
        await report_minutes(runtime, 2, number)

    # Until the update has finished, answers that repeat are full rows. The writer then keeps
    # one of those in memory as the base of the confirmations that follow.
    store._history_bases.clear()
    await answers(200)
    bases = {f"{seq}:{key}" for key, (seq, _) in store._history_bases.items()}
    repeated = bases - runs(await everything(store, FULL)).keys()
    assert repeated
    plan_as_usual = history_care.make_plan

    async def plan_and_write(*args):
        """Once the plan stands, the writer confirms that base, changes and confirms again."""
        plan = await plan_as_usual(*args)
        for number, value in enumerate((2, 4, 4), 300):
            clock.advance(5)
            await report_minutes(runtime, value, number)
        return plan

    monkeypatch.setattr(history_care, "make_plan", plan_and_write)
    seen = await helper.fetchval(f"SELECT max(publication_seq) FROM {SHORT}")
    await history_care.replace_history(helper, NOW, 1, nothing, ignore)
    late = await helper.fetch(
        f"SELECT base,contract_id FROM {SHORT} WHERE publication_seq>$1", seen or 0
    )
    assert {f"{row['base']}:{row['contract_id']}" for row in late} & repeated
    assert await dangling(helper) == 0
    # What the writer holds in memory is still stored, so the next confirmation is safe too.
    for key, (seq, row) in store._history_bases.items():
        assert await store.get(FULL, f"{seq}:{key}") == row
    await answers(400)
    assert await dangling(helper) == 0


async def test_the_database_keeps_a_full_row_that_is_still_confirmed(household):
    _, store, helper, _ = household
    key = await helper.fetchval(f"SELECT base||':'||contract_id FROM {SHORT} LIMIT 1")
    for _ in range(2):
        with pytest.raises(asyncpg.RestrictViolationError, match="history_row_still_confirmed"):
            await helper.execute(f"DELETE FROM {FULL} WHERE key=$1", key)
        # The same holds for the table that a clean-up put in its place.
        await history_care.replace_history(helper, NOW, 40, nothing, ignore)
        key = await helper.fetchval(f"SELECT base||':'||contract_id FROM {SHORT} LIMIT 1")


@pytest.mark.parametrize("removed", [False, True])
@pytest.mark.parametrize("cleaned", [False, True])
async def test_confirmations_count_like_the_full_rows_they_stand_for(household, removed, cleaned):
    runtime, store, helper, clock = household
    contract = "load.consumer"
    for number, value in enumerate((2, 2, 4, 4, 4), 400):
        clock.advance(20 * 3600)
        await report_minutes(runtime, value, number)
    rows = sorted(
        await everything(store, FULL, contract_id=contract), key=lambda row: row["publication_seq"]
    )
    newest = await helper.fetchval(
        f"SELECT max(at) FROM {FULL} WHERE payload->>'contract_id'=$1", contract
    )
    sign = datetime.fromisoformat(rows[-1]["published_at"])
    assert local_day(sign) > local_day(newest)  # the last days hold confirmations only
    if removed:
        await helper.execute("DELETE FROM contract_state_current WHERE key=$1", contract)
    if cleaned:
        # As with a template that is no blueprint: no replay protects its last confirmation.
        await helper.execute(f"UPDATE {FULL} SET payload=payload-'evaluation'")
        await history_care.replace_history(helper, NOW, 1, nothing, ignore)
    now = clock.now_utc() + timedelta(days=370)
    until, ends = cutoff(now), await epoch_ends(helper)
    while await condense_next_day(helper, contract, until, ends, None) is not None:
        pass
    assert await dangling(helper) == 0

    answers = [
        (
            datetime.fromisoformat(row["published_at"]),
            row["epoch_id"],
            {name: (field["status"], field["value"]) for name, field in row["fields"].items()},
        )
        for row in rows
    ]
    if removed:  # the app itself keeps running
        ends = dict.fromkeys(ends, sign)
    day, carry, expected = local_day(answers[0][0]), None, {}
    while day < (local_day(sign) + timedelta(days=1) if removed else until):
        start, end = day_start(day), day_start(day + timedelta(days=1))
        today = [answer for answer in answers if start <= answer[0] < end]
        values, carry = condense_day(start, end, carry, today, ends.get)
        expected |= {(name, day): value for name, value in values.items()}
        day += timedelta(days=1)
    stored = await helper.fetch(
        "SELECT field,day,payload FROM contract_history_day WHERE contract_id=$1", contract
    )
    assert {(row["field"], row["day"]): json.loads(row["payload"]) for row in stored} == expected
    if removed:
        left = await everything(store, FULL, contract_id=contract)
        assert len(left) <= 2  # its last answer and the last sign of life


async def test_recent_answers_and_what_a_replay_reads_stay(household):
    runtime, store, helper, clock = household
    total = await helper.fetchval(f"SELECT count(*) FROM {FULL}")
    plan = await history_care.make_plan(helper, clock.now_utc(), 1)
    for contract in plan.contracts:
        await history_care.walk(helper, plan, contract, nothing, copy=False)
    assert (plan.kept, plan.kept_short) == (total, plan.short_total)

    # A blueprint and its input are protected for as long as raw readings are kept.
    child, parent = "load.consumer", next(k for k in plan.contracts if k != "load.consumer")
    await helper.execute(
        f"UPDATE {FULL} SET payload=payload||jsonb_build_object('evaluation',jsonb_build_object("
        "'inputs',jsonb_build_object('a',jsonb_build_object('parent','1:'||$2::text))))"
        " WHERE payload->>'contract_id'=$1",
        child,
        parent,
    )
    for days, safe in ((40, True), (10, False)):
        plan = await history_care.make_plan(helper, NOW, days)
        assert {child, parent} <= plan.protected
        for contract in (child, parent):
            plan.found = plan.kept = 0
            await history_care.walk(helper, plan, contract, nothing, copy=False)
            assert (plan.kept == plan.found) is safe


async def test_stopping_anywhere_leaves_the_history_as_it_was(household, monkeypatch):
    runtime, store, helper, clock = household
    before, shaped = await everything(store, FULL), await shape(helper)

    def stopping(after):
        count = 0

        async def pause():
            nonlocal count
            count += 1
            if count == after:
                raise history_care.Stopped

        return pause

    for after in (1, 2, 9):
        with pytest.raises(history_care.Stopped):
            await history_care.replace_history(helper, NOW, 1, stopping(after), ignore)
        assert not await history_care.leftovers(helper, nothing)
        assert await everything(store, FULL) == before and await shape(helper) == shaped

    # A row that the walk does not find stops the exchange.
    original = history_care.make_plan

    async def blind(*args):
        plan = await original(*args)
        plan.contracts.popitem()
        return plan

    monkeypatch.setattr(history_care, "make_plan", blind)
    with pytest.raises(CareError):
        await history_care.replace_history(helper, NOW, 1, nothing, ignore)
    await history_care.leftovers(helper, nothing)
    assert await everything(store, FULL) == before


async def copy_of(helper, *tables):
    for table in await history_care.copies(helper):  # empty ones of the new database
        await helper.execute(f"DROP TABLE {SNAPSHOT_PREFIX}{table}")
    for table in tables:
        columns = "seq,created_at,payload" if table == "publication" else "key,payload"
        await helper.execute(
            f"CREATE TABLE {SNAPSHOT_PREFIX}{table} AS SELECT {columns} FROM {table}"
        )


async def test_copies_go_only_when_every_row_is_accounted_for(household):
    runtime, store, helper, clock = household
    await copy_of(helper, FULL, "source_observation_history", "publication", "node_state")
    proof = await history_care.prove_copies(helper, nothing, ignore)
    assert proof["open"] == {} and proof["rows"] > 100 and proof["gain_bytes"] > 0
    # Rows that the first clean-up removed are represented by the row before them.
    await history_care.replace_history(helper, NOW, 1, nothing, ignore)
    assert (await history_care.prove_copies(helper, nothing, ignore))["open"] == {}

    key, payload = await helper.fetchrow(
        f"DELETE FROM {FULL} WHERE key=(SELECT min(key) FROM {FULL} WHERE payload->>'contract_id'"
        "='load.consumer') RETURNING key,payload"
    )
    assert (await history_care.prove_copies(helper, nothing, ignore))["open"] == {FULL: 1}
    with pytest.raises(CareError):
        await history_care.remove_copies(helper, nothing, ignore)
    assert len(await history_care.copies(helper)) == 4
    changed = {**json.loads(payload), "published_at": "2026-01-01T00:00:00Z"}
    await helper.execute(
        f"INSERT INTO {FULL}(key,payload) VALUES ($1,$2::jsonb)", key, canonical(changed)
    )
    assert (await history_care.prove_copies(helper, nothing, ignore))["open"] == {FULL: 1}
    await helper.execute(f"UPDATE {FULL} SET payload=$2::jsonb WHERE key=$1", key, payload)
    result = await history_care.remove_copies(helper, nothing, ignore)
    assert result["removed"] > 100 and result["freed_bytes"] > 0
    assert await history_care.copies(helper) == []


async def test_a_year_old_becomes_daily_values_and_the_rest_stays(household):
    runtime, store, helper, clock = household
    rows = await everything(store, FULL)
    contract = "load.consumer"
    mine = [row for row in rows if row["contract_id"] == contract]
    now = clock.now_utc() + timedelta(days=367)
    until, ends = cutoff(now), await epoch_ends(helper)
    assert list(ends.values())[-1] is None

    broken = "ALTER TABLE contract_history_condensed ADD CONSTRAINT broken CHECK (false)"
    await helper.execute(broken)
    with pytest.raises(asyncpg.CheckViolationError):
        await condense_next_day(helper, contract, until, ends, None)
    # Condensing and removing happen together or not at all.
    assert await everything(store, FULL) == rows
    assert not await helper.fetchval("SELECT count(*) FROM contract_history_day")
    await helper.execute("ALTER TABLE contract_history_condensed DROP CONSTRAINT broken")

    removed = days = 0
    while (count := await condense_next_day(helper, contract, until, ends, None)) is not None:
        removed, days = removed + count, days + 1
    assert days == 2 and removed > 0
    left = await everything(store, FULL, contract_id=contract)
    assert len(left) == len(mine) - removed >= 1
    current = runtime.state.tables["contract_state_current"][contract]
    assert await store.get(FULL, f"{current['publication_seq']}:{contract}") is not None
    assert [r for r in await everything(store, FULL) if r["contract_id"] != contract] == [
        row for row in rows if row["contract_id"] != contract
    ]
    answer = await store.history_days(contract)
    assert answer["condensed_until"] == day_start(until).isoformat()
    first = [item for item in answer["items"] if item["period"] == START.date().isoformat()]
    oldest = min(mine, key=lambda row: row["publication_seq"])
    assert {item["field"] for item in first} == oldest["fields"].keys()
    months = await store.history_days(contract, by="month")
    assert {item["field"] for item in months["items"]} == oldest["fields"].keys()
    with pytest.raises(ValueError, match="invalid_history_interval"):
        await store.history_days(contract, since=START.date() - timedelta(days=900))


async def test_months_are_calculated_from_days(household):
    _, store, helper, _ = household
    days = [
        ("2026-01-30", {"known_s": 100, "average": 1.0, "minimum": 0, "maximum": 3}),
        ("2026-01-31", {"known_s": 300, "average": 5.0, "minimum": -2, "maximum": 9}),
        ("2026-02-01", {"known_s": 0, "gaps": [["a", "b"]]}),
    ]
    for day, value in days:
        times = {
            f"{k}_at": f"{day}T0{n}" for n, k in enumerate(("minimum", "maximum")) if k in value
        }
        await helper.execute(
            "INSERT INTO contract_history_day VALUES ('c','v',$1::text::date,$2::jsonb)",
            day,
            canonical({**value, **times}),
        )
    february, january = (await store.history_days("c", by="month"))["items"]
    assert january["average"] == 4 and january["known_s"] == 400
    assert (january["minimum"], january["minimum_at"]) == (-2, "2026-01-31T00")
    assert (january["maximum"], january["maximum_at"]) == (9, "2026-01-31T01")
    assert february == {"field": "v", "period": "2026-02-01", "known_s": 0}
    (year,) = (await store.history_days("c", by="year"))["items"]
    assert year["average"] == 4


async def test_nothing_starts_without_the_owner(household, database):  # noqa: F811
    runtime, store, helper, clock = household
    care = store.care
    care.now = lambda: NOW
    await copy_of(helper, FULL)
    rows = await everything(store, FULL)

    async def settled(kind, *states):
        async with asyncio.timeout(60):
            while care.status()[kind]["state"] not in states:
                await rest(0.02)
        return care.status()[kind]

    async def quick(seconds):
        await rest(min(seconds, 0.05) if seconds < 100 else 3600)

    with pytest.raises(ValueError, match="history_care_not_ready"):
        await care.request("duplicates", "preview", {})
    task = asyncio.create_task(store.complete_history(quick, lambda: False))
    try:
        async with asyncio.timeout(30):
            while not care.active:
                await rest(0.02)
        await rest(0.2)
        status = (await store.storage())["care"]
        assert status["condense"] == {"enabled": False}
        assert {status[kind]["state"] for kind in history_care.KINDS} == {"none"}
        assert await everything(store, FULL) == rows

        await care.request("duplicates", "preview", {})
        ready = await settled("duplicates", "ready")
        assert await everything(store, FULL) == rows
        at = ready["preview"]["at"]
        for body, code in (
            ({"preview_at": "other"}, "preview_required"),
            ({"preview_at": at, "backup_confirmed": True}, "confirmation_required"),
            ({"preview_at": at, "space_confirmed": True}, "confirmation_required"),
        ):
            with pytest.raises(ValueError, match=code):
                await care.request("duplicates", "start", body)
        yes = {"backup_confirmed": True, "space_confirmed": True}
        await care.request("duplicates", "start", {"preview_at": at, **yes})
        done = await settled("duplicates", "done", "failed")
        assert done["result"]["removed"] == ready["preview"]["remove"], done
        assert len(await everything(store, FULL)) == len(rows) - done["result"]["removed"]

        await care.request("copies", "preview", {})
        ready = await settled("copies", "ready")
        await care.request("copies", "start", {"preview_at": ready["preview"]["at"], **yes})
        await settled("copies", "done")
        assert await history_care.copies(helper) == []

        care.now = lambda: NOW + timedelta(days=400)
        await care.request("condense", "on", yes)
        async with asyncio.timeout(60):
            while "until" not in care.status()["condense"]:
                await rest(0.02)
        assert await helper.fetchval("SELECT count(*) FROM contract_history_day") > 0
        assert (await store.storage())["care"]["condense"]["enabled"] is True
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def test_logs_go_only_after_the_owner_gave_them_a_span(household):
    runtime, store, helper, clock = household
    care = store.care
    care.now = lambda: NOW
    old, new = NOW - timedelta(days=200), NOW - timedelta(days=20)
    first = await helper.fetchval("SELECT min(seq) FROM publication")
    await helper.execute(
        "INSERT INTO publication SELECT $1-n,$2::timestamptz-n*interval '1 minute',"
        " jsonb_build_object('epoch_id',CASE WHEN n>600 THEN 'crashed' ELSE 'other' END)"
        " FROM generate_series(1,1200) AS n",
        first,
        old,
    )
    for table in ("command_log", "deadline", "diagnostic_event"):
        for name, at in (("old", old), ("new", new), ("open", old)):
            await helper.execute(
                f"INSERT INTO {table}(key,payload) VALUES ($1,$2::jsonb)",
                f"{table}-{name}",
                canonical({"at": at.isoformat(), "contract_id": "c"}),
            )
    await helper.execute(
        "INSERT INTO sm_instance VALUES ('waiting',$1::jsonb)",
        canonical({"deadline": {"deadline_id": "deadline-open"}}),
    )
    await copy_of(helper, "publication", "command_log", "deadline", "diagnostic_event")

    async def keys(table):
        rows = await helper.fetch(f"SELECT key FROM {table} WHERE key LIKE '{table}-%'")
        return {row["key"].removeprefix(table + "-") for row in rows}

    async def publications():
        return await helper.fetchval("SELECT count(*) FROM publication WHERE seq<$1", first)

    # Without a choice nothing goes, however old it is.
    await care._shorten(helper, nothing)
    assert await publications() == 1200 and await keys("command_log") == {"old", "new", "open"}
    care.active = True
    for body in ({"table": "history_gap", "days": 90}, {"table": "deadline", "days": 29}):
        with pytest.raises(ValueError, match="invalid_history_limit"):
            await care.request("limits", "set", body)
    with pytest.raises(ValueError, match="history_care_confirmation_required"):
        await care.request("limits", "set", {"table": "publication", "days": 90})
    told = await care.request("limits", "preview", {"table": "publication", "days": 90})
    assert told["rows"] == 1198 and await publications() == 1200
    for table in history_care.LIMITS:
        choice = {"table": table, "days": 90, "backup_confirmed": True}
        await care.request("limits", "set", choice)
    await care._shorten(helper, nothing)
    # The end of a crashed run and a deadline somebody waits for stay.
    assert await publications() == 2
    assert await keys("command_log") == await keys("diagnostic_event") == {"new"}
    assert await keys("deadline") == {"new", "open"}
    assert care.status()["limits"]["deadline"]["days"] == 90
    # What the owner let go is no missing row of the older copies.
    assert (await history_care.prove_copies(helper, nothing, ignore))["open"] == {}
    await care.request("limits", "set", {"table": "publication", "days": None})
    assert care.status()["limits"]["publication"]["days"] is None
    await runtime.submit("tick")


async def test_a_restart_in_between_cleans_up_and_asks_again(household):
    runtime, store, helper, clock = household
    rows = await everything(store, FULL)
    await helper.execute(f"CREATE TABLE {NEW}{FULL} (LIKE {FULL})")
    await helper.execute(f"CREATE TABLE {NEW}{SHORT} (LIKE {SHORT})")
    await helper.execute(
        "INSERT INTO cc_history_care VALUES ('duplicates','{\"state\":\"running\"}')"
    )
    store.care.now = clock.now_utc

    async def asleep(_seconds):
        await rest(3600)

    task = asyncio.create_task(store.complete_history(asleep, lambda: False))
    try:
        async with asyncio.timeout(30):
            while not store.care.active:
                await rest(0.02)
        assert store.care.status()["duplicates"] == {"state": "stopped"}
        assert await helper.fetchval("SELECT to_regclass($1)", NEW + FULL) is None
        assert await everything(store, FULL) == rows
        await helper.execute(f"CREATE TABLE {OLD}{FULL} (LIKE {FULL})")
        assert await history_care.leftovers(helper, nothing) is True
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def test_background_work_never_meets_a_running_commit(household):
    """Its first look at the writer lock waits until the writer's connection is free."""
    _, store, _, _ = household

    async def sleep(_seconds):
        raise AssertionError("the background work had to try again")

    async with store._mutex:  # as a commit holds it
        task = asyncio.create_task(store.complete_history(sleep, lambda: False))
        await store.writer.execute("SELECT pg_sleep(0.2)")
    await asyncio.wait_for(task, 30)


async def test_background_work_waits_out_a_lost_writer_and_then_finishes(household):
    """The writer is away at the first look (#345): the page must not say "preparing" for ever."""
    _, store, _, _ = household
    writer, store.writer = store.writer, None
    waits = []

    async def sleep(seconds):
        waits.append(seconds)
        store.writer = writer  # the health check brought the connection back

    try:
        await asyncio.wait_for(store.complete_history(sleep, lambda: False), 30)
    finally:
        store.writer = writer
    assert waits[0] == RETRY_S
    assert store.care.waiting_for == "history"


async def test_the_meaning_in_sql_is_the_meaning_in_python(household):
    _, store, helper, _ = household
    rows = await helper.fetch(
        f"SELECT payload,public.cc_history_meaning(payload) AS meaning FROM {FULL}"
        " ORDER BY payload->>'contract_id',(payload->>'publication_seq')::bigint"
    )
    documents = [(json.loads(row["payload"]), row["meaning"]) for row in rows]
    same = 0
    for (old, before), (new, after) in zip(documents, documents[1:], strict=False):
        assert confirms(old, new) == (before == after)
        same += before == after
    assert same > 20
    assert datetime.fromisoformat(documents[0][0]["published_at"])
    assert MIGRATIONS and HistoryQuery


async def test_only_an_administrator_reaches_the_storage_page(household, aiohttp_client, tmp_path):
    from .test_workbench_api import api_client

    runtime, store, helper, clock = household
    api, client, headers = await api_client(runtime, aiohttp_client, tmp_path)
    consumer = {"Authorization": "Bearer " + api.tokens.values["consumer"]}
    base = "/api/v1/history/"
    paths = ("storage", "days?contract_id=load.consumer")
    for path in paths:
        assert (await client.get(base + path, headers=consumer)).status == 403
        assert (await client.get(base + path, headers=headers)).status == 200
    start = base + "care/duplicates/start"
    assert (await client.post(start, headers=consumer, json={})).status == 403
    # Before the history is prepared, and without a preview, nothing can start.
    refused = await client.post(start, headers=headers, json={})
    assert refused.status in {400, 409}
    assert (await refused.json())["error"] == "history_care_not_ready"
    store.care.active = True
    refused = await client.post(start, headers=headers, json={"backup_confirmed": True})
    assert (await refused.json())["error"] == "history_care_preview_required"
    refused = await client.post(base + "care/condense/on", headers=headers, json={})
    assert (await refused.json())["error"] == "history_care_confirmation_required"
    refused = await client.post(base + "care/other/start", headers=headers, json={})
    assert (await refused.json())["error"] == "invalid_history_care"
    accepted = await client.post(base + "care/duplicates/preview", headers=headers, json={})
    assert (await accepted.json())["duplicates"] == {"state": "checking"}


async def test_without_a_database_there_is_nothing_to_clean(
    runtime, config, aiohttp_client, tmp_path
):
    from .test_workbench_api import api_client

    _, client, headers = await api_client(runtime, aiohttp_client, tmp_path)
    assert (await client.get("/api/v1/history/storage", headers=headers)).status == 404
    days = await client.get("/api/v1/history/days?contract_id=x", headers=headers)
    assert (await days.json()) == {"by": "day", "items": [], "condensed_until": None}
