"""Clean up the stored history beside the running app, and only when the owner says so.

Three separate decisions: remove rows that repeat the one before them, remove the copies
of the b37 tables, and condense what is older than a year. Each clean-up needs a preview
first. Repeated rows are not deleted in place, because PostgreSQL would keep their space:
the rows to keep are copied into a new table in small steps while a trigger mirrors new
ones, then both tables change places in one short step. Until then nothing is lost, so
stopping is always safe.
"""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from time import perf_counter
from typing import Any

import asyncpg

from .b38_backup import B37_TABLES, SNAPSHOT_PREFIX
from .clock import SystemClock
from .errors import failure_details
from .history_days import (
    condense_next_day,
    cutoff,
    day_start,
    epoch_ends,
    local_day,
    needed_rows,
)
from .history_upgrade import INDEXES, REST, RETRY_S, STATEMENT_TIMEOUT, ready_tables
from .model import canonical

LOGGER = logging.getLogger(__name__)

HISTORY_CARE_MIGRATION = 17
CARE_TABLES = ("contract_history_day", "contract_history_condensed", "cc_history_care")
CARE_FUNCTIONS = ("cc_history_meaning", "cc_mirror_history", "cc_keep_confirmed")
FULL, SHORT = "contract_state_history", "contract_confirmation"
NEW, OLD = "cc_new_", "cc_old_"
WORK_TABLES = tuple(prefix + table for prefix in (NEW, OLD) for table in (FULL, SHORT))
SEQUENCE = "(payload->>'publication_seq')::bigint"
RECENT_DAYS = 7  # never cleaned: replay and comparisons look here first
CHUNK = 500
COPY_BLOCKS = 256
CHECK_S = 3600.0
# Space for the new tables and the log written along the way.
RESERVE = 1.25
KINDS = ("duplicates", "copies")
# Logs the owner may shorten, each with the span Prisma suggests. Without a choice they stay.
LIMITS = {"publication": 365, "command_log": 365, "deadline": 90, "diagnostic_event": 90}
LIMIT_DAYS = (30, 3650)
COUNTED = 100_001  # enough to say "many"
# What the running app or a reader still refers to stays, however old it is.
STILL_NEEDED = {
    # The last publication of a run tells when it ended if the app crashed.
    "publication": "EXISTS (SELECT 1 FROM publication AS later WHERE later.seq>t.seq"
    " AND later.payload->>'epoch_id' IS NOT DISTINCT FROM t.payload->>'epoch_id'"
    " ORDER BY later.seq LIMIT 1)",
    "deadline": "NOT EXISTS (SELECT 1 FROM sm_instance AS s"
    " WHERE s.payload->'deadline'->>'deadline_id'=t.key)",
}
# Written once and never changed, so the copy and the stock must be equal.
PROVEN = (
    "contract_state_history",
    "source_observation_history",
    "sm_transition",
    "history_gap",
    "diagnostic_event",
    "manual_request",
    "registry_revision",
    "registry_activation",
    "activation_receipt",
    "registry_draft_version",
    "catalog_content_revision",
    "catalog_entry_revision",
)
# Written again while they are open; the stock then holds the newer state.
PRESENT = ("sm_episode", "deadline", "command_log", "runtime_epoch")

Data = dict[str, Any]
Connect = Callable[[], Awaitable[Any]]
Pause = Callable[[], Awaitable[None]]


class Stopped(Exception):
    pass


class CareError(Exception):
    """A result the owner should read, not a fault of the program."""


async def _briefly(connection: Any, pause: Pause, tables: Sequence[str], *statements: str) -> None:
    """Change the catalog without ever queueing in front of the writer."""
    while True:
        try:
            async with connection.transaction():
                # Autovacuum only gives way to someone who waits longer than a second. Writers
                # do not queue behind this lock, so it may wait; the strong one below may not.
                await connection.execute("SET LOCAL lock_timeout='5s'")
                await connection.execute(
                    f"LOCK TABLE {','.join(tables)} IN SHARE UPDATE EXCLUSIVE MODE"
                )
                await connection.execute("SET LOCAL lock_timeout='250ms'")
                for statement in statements:
                    await connection.execute(statement)
            return
        except asyncpg.LockNotAvailableError:
            await pause()


@dataclass
class Plan:
    """What stays in any case, and the stock as it was when the walk began."""

    contracts: dict[str, int]
    rows: int
    recent: datetime
    window: datetime
    protected: set[str]
    last: int
    found: int = 0
    kept: int = 0
    bytes: int = 0
    kept_bytes: int = 0
    kept_short: int = 0
    short_total: int = 0


async def make_plan(connection: Any, now: datetime, replay_days: int) -> Plan:
    window = now - timedelta(days=replay_days)
    async with connection.transaction(isolation="repeatable_read", readonly=True):
        newest = await connection.fetch(
            f"""WITH RECURSIVE owners AS (
                    (SELECT payload->>'contract_id' AS id FROM {FULL}
                     WHERE payload->>'contract_id' IS NOT NULL ORDER BY 1 LIMIT 1)
                    UNION ALL
                    SELECT (SELECT payload->>'contract_id' FROM {FULL}
                            WHERE payload->>'contract_id'>owners.id ORDER BY 1 LIMIT 1)
                    FROM owners WHERE owners.id IS NOT NULL)
                SELECT id,seq,payload ? 'evaluation' AS evaluated,
                       ARRAY(SELECT jsonb_path_query(payload,'$.evaluation.inputs.*.parent')
                             #>> '{{}}') AS parents
                FROM owners CROSS JOIN LATERAL (
                    SELECT {SEQUENCE} AS seq,payload FROM {FULL}
                    WHERE payload->>'contract_id'=id AND {SEQUENCE} IS NOT NULL
                    ORDER BY {SEQUENCE} DESC LIMIT 1) AS latest""",
            timeout=STATEMENT_TIMEOUT,
        )
        rows = await connection.fetchval(f"SELECT count(*) FROM {FULL}", timeout=STATEMENT_TIMEOUT)
        short = await connection.fetchval(
            f"SELECT count(*) FROM {SHORT}", timeout=STATEMENT_TIMEOUT
        )
        last = await connection.fetchval(
            f"SELECT max(publication_seq) FROM {SHORT}", timeout=STATEMENT_TIMEOUT
        )
        replayed = await connection.fetch(
            "SELECT DISTINCT payload->>'contract_id' AS id,"
            f" jsonb_path_query(payload,'$.evaluation.inputs.*.parent') #>> '{{}}' AS parent"
            f" FROM {FULL} WHERE at>=$1 AND payload ? 'evaluation'"
            f" UNION SELECT DISTINCT payload->>'contract_id',NULL FROM {FULL}"
            " WHERE at>=$1 AND payload ? 'evaluation'",
            window,
            timeout=STATEMENT_TIMEOUT,
        )
    protected = {row["id"] for row in newest if row["evaluated"]} | {r["id"] for r in replayed}
    parents = [key for row in newest for key in row["parents"]]
    parents += [row["parent"] for row in replayed if row["parent"]]
    protected |= {key.partition(":")[2] for key in parents}
    return Plan(
        contracts={row["id"]: row["seq"] for row in newest},
        rows=rows,
        recent=now - timedelta(days=RECENT_DAYS),
        window=window,
        protected=protected,
        last=last or 0,
        short_total=short,
    )


async def _anchors(connection: Any, contract_id: str, plan: Plan) -> list[int]:
    """Rows somebody still refers to, whatever they say."""
    needed = await needed_rows(connection, contract_id)
    if contract_id in plan.protected:
        # The answer a replay finds in force when its window opens.
        for table, owner, sequence in (
            (FULL, "payload->>'contract_id'", SEQUENCE),
            (SHORT, "contract_id", "publication_seq"),
        ):
            before = await connection.fetchval(
                f"SELECT {sequence} FROM {table} WHERE {owner}=$1 AND at<$2"
                f" ORDER BY {sequence} DESC LIMIT 1",
                contract_id,
                plan.window,
                timeout=STATEMENT_TIMEOUT,
            )
            needed += [before] if before is not None else []
    return needed


async def walk(connection: Any, plan: Plan, contract_id: str, pause: Pause, *, copy: bool) -> None:
    """Go through one contract in the order of its answers and count or copy what stays."""
    last = plan.contracts[contract_id]
    anchors = await _anchors(connection, contract_id, plan)
    since = min(plan.recent, plan.window) if contract_id in plan.protected else plan.recent
    cursor, meaning = -1, b""
    while True:
        rows = await connection.fetch(
            f"SELECT key,{SEQUENCE} AS seq,at,public.cc_history_meaning(payload) AS meaning,"
            f" pg_column_size(payload) AS size FROM {FULL} WHERE payload->>'contract_id'=$1"
            f" AND {SEQUENCE}>$2 AND {SEQUENCE}<=$3 ORDER BY {SEQUENCE} LIMIT {CHUNK}",
            contract_id,
            cursor,
            last,
            timeout=STATEMENT_TIMEOUT,
        )
        kept = []
        for row in rows:
            if row["meaning"] != meaning or row["at"] >= since or row["seq"] in anchors:
                kept.append(row["key"])
                plan.kept_bytes += row["size"]
            meaning = row["meaning"]
            plan.bytes += row["size"]
        plan.found += len(rows)
        plan.kept += len(kept)
        if copy and kept:
            await connection.execute(
                f"INSERT INTO {NEW}{FULL} SELECT * FROM {FULL} WHERE key=ANY($1::text[])"
                " ON CONFLICT DO NOTHING",
                kept,
                timeout=STATEMENT_TIMEOUT,
            )
        await pause()
        if len(rows) < CHUNK:
            break
        cursor = rows[-1]["seq"]
    # A confirmation always repeats the full row before it.
    selected = (
        f"FROM {SHORT} WHERE contract_id=$1 AND (at>=$2 OR publication_seq=ANY($3::bigint[]))"
        " AND publication_seq<=$4"
    )
    if not copy:
        plan.kept_short += await connection.fetchval(
            f"SELECT count(*) {selected}",
            contract_id,
            since,
            anchors,
            plan.last,
            timeout=STATEMENT_TIMEOUT,
        )
        await pause()
        return
    cursor = -1
    while True:
        found = await connection.fetch(
            f"INSERT INTO {NEW}{SHORT} SELECT * FROM (SELECT * {selected}"
            f" AND publication_seq>$5 ORDER BY publication_seq LIMIT {CHUNK * 4}) AS page"
            " ON CONFLICT (contract_id,publication_seq) DO UPDATE SET base=EXCLUDED.base"
            " RETURNING publication_seq,base",
            contract_id,
            since,
            anchors,
            plan.last,
            cursor,
            timeout=STATEMENT_TIMEOUT,
        )
        if found:
            cursor = max(row["publication_seq"] for row in found)
            plan.kept_short += len(found)
            status = await connection.execute(
                f"INSERT INTO {NEW}{FULL} SELECT * FROM {FULL} WHERE key=ANY($1::text[])"
                " ON CONFLICT DO NOTHING",
                sorted({f"{row['base']}:{contract_id}" for row in found}),
                timeout=STATEMENT_TIMEOUT,
            )
            plan.kept += int(status.rsplit(" ", 1)[-1])
        await pause()
        if len(found) < CHUNK * 4:
            return


async def sizes(connection: Any) -> dict[str, Data]:
    """Every table with its indexes; the number of rows is PostgreSQL's own estimate."""
    rows = await connection.fetch(
        "SELECT c.relname AS name,greatest(c.reltuples,0)::bigint AS rows,"
        " pg_table_size(c.oid) AS table_bytes,pg_indexes_size(c.oid) AS index_bytes"
        " FROM pg_class c WHERE c.relnamespace='public'::regnamespace AND c.relkind='r'"
        " ORDER BY pg_total_relation_size(c.oid) DESC,c.relname"
    )
    return {row["name"]: {key: row[key] for key in row.keys() if key != "name"} for row in rows}


def _total(tables: dict[str, Data], *names: str) -> int:
    return sum(
        tables[name]["table_bytes"] + tables[name]["index_bytes"]
        for name in names
        if name in tables
    )


def _forecast(plan: Plan, tables: dict[str, Data]) -> Data:
    def part(share: float, name: str, kind: str) -> float:
        return share * float(tables.get(name, {}).get(kind, 0))

    by_rows = plan.kept / max(plan.found, 1)
    by_short = plan.kept_short / max(plan.short_total, 1)
    after = round(
        part(plan.kept_bytes / max(plan.bytes, 1), FULL, "table_bytes")
        + part(by_rows, FULL, "index_bytes")
        + part(by_short, SHORT, "table_bytes")
        + part(by_short, SHORT, "index_bytes")
    )
    before = _total(tables, FULL, SHORT)
    return {
        "rows": plan.found + plan.short_total,
        "remove": plan.found - plan.kept + plan.short_total - plan.kept_short,
        "bytes": before,
        "gain_bytes": max(0, before - after),
        "needed_bytes": round(after * RESERVE),
    }


async def _indexes(connection: Any, table: str) -> list[Any]:
    return list(
        await connection.fetch(
            "SELECT i.relname AS name,x.indisprimary AS main,pg_get_indexdef(i.oid) AS sql"
            " FROM pg_index x JOIN pg_class i ON i.oid=x.indexrelid"
            " WHERE x.indrelid=to_regclass($1) AND x.indisvalid ORDER BY i.relname",
            table,
        )
    )


async def leftovers(connection: Any, pause: Pause) -> bool:
    """Remove what an interrupted clean-up left behind. True if it had already changed places."""
    found = {
        name: await connection.fetchval("SELECT to_regclass($1) IS NOT NULL", name)
        for name in WORK_TABLES
    }
    if not any(found.values()):
        return False
    await _briefly(
        connection,
        pause,
        (FULL, SHORT),
        *(f"DROP TRIGGER IF EXISTS cc_mirror ON {table}" for table in (FULL, SHORT)),
    )
    for name in (name for name in WORK_TABLES if found[name]):
        await _briefly(connection, pause, (name,), f"DROP TABLE {name}")
    return any(found[OLD + table] for table in (FULL, SHORT))


async def replace_history(
    connection: Any,
    now: datetime,
    replay_days: int,
    pause: Pause,
    report: Callable[[float], None],
) -> Data:
    """Copy what stays, prove that nothing was overlooked, change places, free the space."""
    before = await sizes(connection)
    await leftovers(connection, pause)
    indexes = {table: await _indexes(connection, table) for table in (FULL, SHORT)}
    for table in (FULL, SHORT):
        await connection.execute(
            f"CREATE TABLE {NEW}{table} (LIKE {table} INCLUDING DEFAULTS INCLUDING CONSTRAINTS"
            " INCLUDING GENERATED INCLUDING STORAGE)"
        )
        for index in indexes[table]:
            name = index["name"]
            sql = index["sql"].replace(f" INDEX {name} ON ", f" INDEX {NEW}{name} ON ", 1)
            await connection.execute(sql.replace(f".{table} ", f".{NEW}{table} ", 1))
            if index["main"]:
                await connection.execute(
                    f"ALTER TABLE {NEW}{table} ADD CONSTRAINT {NEW}{name}"
                    f" PRIMARY KEY USING INDEX {NEW}{name}"
                )
    await _briefly(
        connection,
        pause,
        (FULL, SHORT),
        *(
            f"CREATE TRIGGER cc_mirror AFTER INSERT ON {table}"
            " FOR EACH ROW EXECUTE FUNCTION public.cc_mirror_history()"
            for table in (FULL, SHORT)
        ),
    )
    # From here on every new row is in both tables, so the walk needs only the rows of now.
    plan = await make_plan(connection, now, replay_days)
    for contract_id in plan.contracts:
        await walk(connection, plan, contract_id, pause, copy=True)
        report(plan.found / max(plan.rows, 1))
    unnamed = 0
    for test in ("payload->>'contract_id' IS NULL", f"{SEQUENCE} IS NULL"):
        # Rows outside the order of answers are not judged, only taken along.
        unnamed += await connection.fetchval(
            f"WITH taken AS (INSERT INTO {NEW}{FULL} SELECT * FROM {FULL} WHERE {test}"
            " ON CONFLICT DO NOTHING RETURNING 1) SELECT count(*) FROM taken",
            timeout=STATEMENT_TIMEOUT,
        )
    if plan.found + unnamed != plan.rows:
        raise CareError("history_not_fully_read")
    for table in (FULL, SHORT):
        await connection.execute(f"ANALYZE {NEW}{table}", timeout=STATEMENT_TIMEOUT)
        missing = await connection.fetchval(
            f"SELECT count(*) FROM {table} AS old WHERE at>=$1 AND NOT EXISTS"
            f" (SELECT 1 FROM {NEW}{table} AS new WHERE "
            + (
                "new.key=old.key)"
                if table == FULL
                else "new.contract_id=old.contract_id AND new.publication_seq=old.publication_seq)"
            ),
            plan.recent,
            timeout=STATEMENT_TIMEOUT,
        )
        if missing:
            raise CareError("history_not_fully_read")
    # New confirmations bring their full row along, so this answer stays true until the end.
    if await connection.fetchval(
        f"SELECT EXISTS(SELECT 1 FROM {NEW}{SHORT} AS c WHERE NOT EXISTS"
        f" (SELECT 1 FROM {NEW}{FULL} AS h WHERE h.key=c.base||':'||c.contract_id))",
        timeout=STATEMENT_TIMEOUT,
    ):
        raise CareError("history_not_fully_read")
    await pause()
    triggers = await connection.fetch(
        "SELECT pg_get_triggerdef(oid) AS sql FROM pg_trigger WHERE NOT tgisinternal"
        " AND tgname<>'cc_mirror' AND tgrelid IN (to_regclass($1),to_regclass($2))",
        FULL,
        SHORT,
    )
    change = [f"LOCK TABLE {FULL},{SHORT} IN ACCESS EXCLUSIVE MODE"]
    for table in (FULL, SHORT):
        change.append(f"DROP TRIGGER cc_mirror ON {table}")
        change.append(f"ALTER TABLE {table} RENAME TO {OLD}{table}")
        change += [f"ALTER INDEX {i['name']} RENAME TO {OLD}{i['name']}" for i in indexes[table]]
        change.append(f"ALTER TABLE {NEW}{table} RENAME TO {table}")
        change += [f"ALTER INDEX {NEW}{i['name']} RENAME TO {i['name']}" for i in indexes[table]]
    change += [trigger["sql"] for trigger in triggers]
    await _briefly(connection, pause, (FULL, SHORT), *change)
    report(1.0)
    for table in (FULL, SHORT):
        await _briefly(connection, _wait, (OLD + table,), f"DROP TABLE {OLD}{table}")
    after = await sizes(connection)
    return {
        "removed": plan.rows + plan.short_total - plan.kept - unnamed - plan.kept_short,
        "freed_bytes": max(0, _total(before, FULL, SHORT) - _total(after, FULL, SHORT)),
    }


async def copies(connection: Any) -> list[str]:
    """Copies of the b37 tables that still exist."""
    names = [SNAPSHOT_PREFIX + table for table in B37_TABLES]
    rows = await connection.fetch(
        "SELECT name FROM unnest($1::text[]) AS name WHERE to_regclass(name) IS NOT NULL", names
    )
    return [row["name"].removeprefix(SNAPSHOT_PREFIX) for row in rows]


def _shortened(table: str) -> str:
    """Up to when the owner had this log shortened."""
    return (
        f"coalesce((SELECT (payload->'{table}'->>'before')::timestamptz"
        " FROM cc_history_care WHERE key='limits'),'-infinity')"
    )


def _unproven(table: str) -> str:
    """Rows of the copy that neither the stock holds nor a rule replaced."""
    missing = "t.key IS NULL"
    if table in LIMITS:
        missing += f" AND NOT public.cc_history_time(c.payload)<{_shortened(table)}"
    if table in PRESENT:
        return missing
    if table == "source_observation_history":
        # Raw readings leave only through the retention the owner configured.
        missing += (
            " AND NOT public.cc_history_time(c.payload)"
            "<coalesce((SELECT max(retained_after) FROM cc_evidence_watermark),'-infinity')"
        )
    if table == FULL:
        missing += (
            " AND NOT EXISTS (SELECT 1 FROM contract_history_condensed AS d WHERE"
            " d.contract_id=c.payload->>'contract_id' AND public.cc_history_time(c.payload)<d.through)"
            " AND public.cc_history_meaning(c.payload) IS DISTINCT FROM (SELECT"
            f" public.cc_history_meaning(p.payload) FROM {FULL} AS p WHERE"
            " p.payload->>'contract_id'=c.payload->>'contract_id' AND"
            " (p.payload->>'publication_seq')::bigint<(c.payload->>'publication_seq')::bigint"
            " ORDER BY (p.payload->>'publication_seq')::bigint DESC LIMIT 1)"
        )
    return f"({missing}) OR (t.key IS NOT NULL AND t.payload IS DISTINCT FROM c.payload)"


async def prove_copies(connection: Any, pause: Pause, report: Callable[[float], None]) -> Data:
    """Compare every historical row of the copies with the stock."""
    present = await copies(connection)
    tables = await sizes(connection)
    blocks = {
        name: await connection.fetchval(
            "SELECT pg_relation_size(to_regclass($1))/current_setting('block_size')::bigint",
            SNAPSHOT_PREFIX + name,
        )
        for name in present
        if name in (*PROVEN, *PRESENT)
    }
    done, total = 0, max(1, sum(blocks.values()))
    rows = 0
    open_rows: dict[str, int] = {}
    for name, length in blocks.items():
        for start in range(0, length, COPY_BLOCKS):
            found = await connection.fetchrow(
                f"SELECT count(*) AS rows,count(*) FILTER (WHERE {_unproven(name)}) AS open"
                f" FROM {SNAPSHOT_PREFIX}{name} AS c LEFT JOIN {name} AS t ON t.key=c.key"
                f" WHERE c.ctid>='({start},0)'::tid AND c.ctid<'({start + COPY_BLOCKS},0)'::tid",
                timeout=STATEMENT_TIMEOUT,
            )
            rows += found["rows"]
            if found["open"]:
                open_rows[name] = open_rows.get(name, 0) + found["open"]
            done += min(COPY_BLOCKS, length - start)
            report(done / total)
            await pause()
    if "publication" in present:
        found = await connection.fetchrow(
            "SELECT count(*) AS rows,count(*) FILTER (WHERE"
            f" (t.seq IS NULL AND NOT c.created_at<{_shortened('publication')}) OR"
            " t.seq IS NOT NULL AND t.payload IS DISTINCT FROM c.payload) AS open"
            f" FROM {SNAPSHOT_PREFIX}publication AS c LEFT JOIN publication AS t USING (seq)",
            timeout=STATEMENT_TIMEOUT,
        )
        rows += found["rows"]
        if found["open"]:
            open_rows["publication"] = found["open"]
    names = [SNAPSHOT_PREFIX + name for name in present]
    directory = await _directory(connection)
    return {
        "tables": len(present) + bool(directory),
        "rows": rows,
        "open": open_rows,
        "bytes": _total(tables, *names, *directory),
        "gain_bytes": _total(tables, *names, *directory),
    }


async def _directory(connection: Any) -> list[str]:
    """The second list of all readings, unused since readings carry their own time."""
    name = "cc_observation_index"
    if await connection.fetchval(f"SELECT EXISTS(SELECT 1 FROM {name})"):
        return [name]
    return []


async def remove_copies(connection: Any, pause: Pause, report: Callable[[float], None]) -> Data:
    proof = await prove_copies(connection, pause, report)
    if proof["open"]:
        raise CareError("copies_not_proven")
    for name in await copies(connection):
        await _briefly(
            connection, pause, (SNAPSHOT_PREFIX + name,), f"DROP TABLE {SNAPSHOT_PREFIX}{name}"
        )
        await pause()
    for name in await _directory(connection):
        await _briefly(connection, pause, (name,), f"TRUNCATE {name}")
    return {"removed": proof["rows"], "freed_bytes": proof["bytes"]}


@dataclass
class HistoryCare:
    """The state of all three decisions; the work happens in one background task."""

    pool: Callable[[], Any]
    now: Callable[[], datetime] | None = None
    replay_days: Callable[[], int] = lambda: 1
    entries: dict[str, Data] = field(default_factory=dict)
    progress: Data | None = None
    active: bool = False
    # Why nothing can start yet: "versions" and "history" are prepared first, "database" is retried.
    waiting_for: str = "versions"
    asked: asyncio.Event = field(default_factory=asyncio.Event)
    stopping: bool = False
    condensed_on: Any = None
    shortened_on: Any = None

    async def _save(self, key: str, entry: Data) -> None:
        self.entries[key] = entry
        await self.pool().execute(
            "INSERT INTO cc_history_care VALUES ($1,$2::jsonb)"
            " ON CONFLICT (key) DO UPDATE SET payload=EXCLUDED.payload",
            key,
            canonical(entry),
        )

    def _time(self) -> datetime:
        assert self.now is not None
        return self.now()

    def status(self) -> Data:
        idle: Data = {"state": "none"}
        return {
            "available": self.active,
            **({} if self.active else {"waiting_for": self.waiting_for}),
            "progress": self.progress,
            "condense": {"enabled": False, **self.entries.get("condense", {})},
            "limits": {
                table: {
                    "days": None,
                    "suggested": days,
                    **self.entries.get("limits", {}).get(table, {}),
                }
                for table, days in LIMITS.items()
            },
            **{kind: self.entries.get(kind, idle) for kind in KINDS},
        }

    async def _limit(self, action: str, body: Data) -> Data | None:
        table, days = body.get("table"), body.get("days")
        if table not in LIMITS or not (
            days is None
            or isinstance(days, int)
            and not isinstance(days, bool)
            and LIMIT_DAYS[0] <= days <= LIMIT_DAYS[1]
        ):
            raise ValueError("invalid_history_limit")
        if action == "preview":
            older = 0
            if days is not None:
                before = self._time() - timedelta(days=days)
                older = await count_older(self.pool(), table, before)
            return {"table": table, "days": days, "rows": older}
        limits = self.entries.get("limits", {})
        known = limits.get(table, {})
        old = known.get("days")
        if (
            days is not None
            and (old is None or days < old)
            and body.get("backup_confirmed") is not True
        ):
            raise ValueError("history_care_confirmation_required")
        await self._save("limits", {**limits, table: {**known, "days": days}})
        self.shortened_on = None
        return None

    async def request(self, kind: str, action: str, body: Data) -> Data:
        """Accept a decision. Everything that takes time follows in the background."""
        if not self.active:
            raise ValueError("history_care_not_ready")
        if kind == "condense" and action in {"on", "off"}:
            if action == "on" and body.get("backup_confirmed") is not True:
                raise ValueError("history_care_confirmation_required")
            entry = self.entries.get("condense", {})
            await self._save("condense", {**entry, "enabled": action == "on"})
            self.condensed_on = None
        elif kind == "limits" and action in {"preview", "set"}:
            if (older := await self._limit(action, body)) is not None:
                return older
        elif kind not in KINDS or action not in {"preview", "start", "stop"}:
            raise ValueError("invalid_history_care")
        elif action == "stop":
            self.stopping = self.progress is not None and self.progress["kind"] == kind
        else:
            if any(e.get("state") in {"checking", "running"} for e in self.entries.values()):
                raise ValueError("history_care_busy")
            entry = self.entries.get(kind, {})
            if action == "preview":
                entry = {"state": "checking"}
            else:
                preview: Data = entry.get("preview") or {}
                if entry.get("state") != "ready" or preview.get("at") != body.get("preview_at"):
                    raise ValueError("history_care_preview_required")
                if body.get("backup_confirmed") is not True or (
                    kind == "duplicates" and body.get("space_confirmed") is not True
                ):
                    raise ValueError("history_care_confirmation_required")
                if preview.get("open"):
                    raise ValueError("copies_not_proven")
                entry = {"state": "running", "preview": preview}
            self.stopping = False
            await self._save(kind, entry)
        self.asked.set()
        return self.status()

    async def _work(self, connection: Any, kind: str, pause: Pause) -> None:
        entry = self.entries[kind]
        report = self._report(kind)
        LOGGER.info("history_care_started", extra={"kind": kind, "step": entry["state"]})
        try:
            if entry["state"] == "checking":
                if kind == "duplicates":
                    plan = await make_plan(connection, self._time(), self.replay_days())
                    for contract_id in plan.contracts:
                        await walk(connection, plan, contract_id, pause, copy=False)
                        report(plan.found / max(plan.rows, 1))
                    preview = _forecast(plan, await sizes(connection))
                else:
                    preview = await prove_copies(connection, pause, report)
                preview["at"] = self._time().isoformat()
                entry = {"state": "ready", "preview": preview}
            else:
                result = (
                    await replace_history(
                        connection, self._time(), self.replay_days(), pause, report
                    )
                    if kind == "duplicates"
                    else await remove_copies(connection, pause, report)
                )
                entry = {"state": "done", "result": {**result, "at": self._time().isoformat()}}
        except Stopped:
            entry = {"state": "stopped"}
        except CareError as error:
            entry = {"state": "failed", "error": str(error)}
        except asyncpg.DiskFullError:
            entry = {"state": "failed", "error": "disk_full"}
        except asyncpg.PostgresConnectionError, asyncpg.InterfaceError, OSError:
            raise
        except asyncpg.PostgresError as error:
            LOGGER.warning("history_care_failed", extra=failure_details(error))
            entry = {"state": "failed", "error": "database_error"}
        if entry["state"] in {"stopped", "failed"} and kind == "duplicates":
            await leftovers(connection, _wait)
        self.progress = None
        await self._save(kind, entry)
        LOGGER.info("history_care_finished", extra={"kind": kind, "step": entry["state"]})

    def _report(self, kind: str) -> Callable[[float], None]:
        self.progress = {"kind": kind, "percent": 0}

        def report(share: float) -> None:
            self.progress = {"kind": kind, "percent": min(100, round(share * 100))}

        return report

    async def _condense(self, connection: Any, pause: Pause) -> None:
        now = self._time()
        until = cutoff(now)
        if not self.entries.get("condense", {}).get("enabled") or self.condensed_on == until:
            return
        plan = await make_plan(connection, now, self.replay_days())
        ends = await epoch_ends(connection)
        removed = 0
        for contract_id in plan.contracts:
            keep = plan.window if contract_id in plan.protected else None
            while self.entries["condense"]["enabled"]:
                count = await condense_next_day(connection, contract_id, until, ends, keep)
                await pause()
                if count is None:
                    break
                removed += count
        if self.entries["condense"]["enabled"]:
            self.condensed_on = until
            await self._save(
                "condense",
                {**self.entries["condense"], "until": until.isoformat(), "at": now.isoformat()},
            )
            LOGGER.info("history_condensed", extra={"rows": removed})

    async def _shorten(self, connection: Any, pause: Pause) -> None:
        """Once a day, and only the logs the owner gave a span."""
        now = self._time()
        if self.shortened_on == now.date():
            return
        self.shortened_on = now.date()
        for table in LIMITS:
            limits = self.entries.get("limits", {})
            entry = limits.get(table, {})
            if entry.get("days") is None:
                continue
            before = now - timedelta(days=entry["days"])
            # Said before it happens: a comparison with older copies must not miss these rows.
            known = entry.get("before")
            latest = before if known is None else max(before, datetime.fromisoformat(known))
            await self._save("limits", {**limits, table: {**entry, "before": latest.isoformat()}})
            removed = await remove_older(connection, table, before, pause)
            LOGGER.info("history_log_shortened", extra={"table": table, "rows": removed})

    async def run(
        self,
        connect: Connect,
        sleep: Callable[[float], Awaitable[None]],
        busy: Callable[[], bool],
    ) -> None:
        while True:
            connection = None
            try:
                connection = await connect()
                if set(INDEXES) - await ready_tables(connection):
                    self.waiting_for = "history"  # the time column comes first
                    await sleep(RETRY_S)
                    continue
                rows = await connection.fetch("SELECT key,payload FROM cc_history_care")
                self.entries = {row["key"]: json.loads(row["payload"]) for row in rows}
                swapped = await leftovers(connection, _wait)
                for kind in KINDS:
                    if self.entries.get(kind, {}).get("state") in {"checking", "running"}:
                        # The app ended in between. Nothing was lost; the owner decides again.
                        state = "done" if swapped and kind == "duplicates" else "stopped"
                        await self._save(kind, {"state": state})
                self.active = True
                while True:
                    self.asked.clear()
                    worked = perf_counter()

                    async def pause() -> None:
                        nonlocal worked
                        if self.stopping:
                            self.stopping = False
                            raise Stopped
                        await sleep(max(0.01, (perf_counter() - worked) * REST))
                        while busy():
                            await sleep(5)
                        worked = perf_counter()

                    for kind in KINDS:
                        if self.entries.get(kind, {}).get("state") in {"checking", "running"}:
                            await self._work(connection, kind, pause)
                    await self._condense(connection, pause)
                    await self._shorten(connection, pause)
                    if not self.asked.is_set():
                        waiting = asyncio.ensure_future(sleep(CHECK_S))
                        asked = asyncio.ensure_future(self.asked.wait())
                        try:
                            await asyncio.wait(
                                {waiting, asked}, return_when=asyncio.FIRST_COMPLETED
                            )
                        finally:
                            waiting.cancel()
                            asked.cancel()
                    if connection.is_closed():
                        raise OSError
            except (TimeoutError, asyncpg.PostgresError, asyncpg.InterfaceError, OSError) as error:
                LOGGER.warning("history_care_retry", extra=failure_details(error))
                self.progress = None
                self.active = False
                self.waiting_for = "database"
                await sleep(RETRY_S)
            finally:
                self.active = False
                if connection is not None:
                    connection.terminate()


async def _border(connection: Any, before: datetime) -> int:
    """First publication that is not older; numbers follow the time, so halving is enough."""
    low, high = await connection.fetchrow(
        "SELECT coalesce(min(seq),0),coalesce(max(seq),0)+1 FROM publication"
    )
    while low < high:
        middle = (low + high) // 2
        found = await connection.fetchrow(
            "SELECT seq,created_at FROM publication WHERE seq>=$1 ORDER BY seq LIMIT 1", middle
        )
        if found is not None and found["created_at"] < before:
            low = found["seq"] + 1
        else:
            high = middle
    return int(low)


async def _older(connection: Any, table: str, before: datetime) -> tuple[str, str, Any]:
    """Key column, condition and value that select the rows older than ``before``."""
    needed = f" AND {STILL_NEEDED[table]}" if table in STILL_NEEDED else ""
    if table == "publication":
        return "seq", f"t.seq<$1{needed}", await _border(connection, before)
    return "key", f"t.at<$1{needed}", before


async def count_older(connection: Any, table: str, before: datetime) -> int:
    _, condition, value = await _older(connection, table, before)
    return int(
        await connection.fetchval(
            f"SELECT count(*) FROM (SELECT 1 FROM {table} AS t WHERE {condition}"
            f" LIMIT {COUNTED}) AS old",
            value,
            timeout=STATEMENT_TIMEOUT,
        )
    )


async def remove_older(connection: Any, table: str, before: datetime, pause: Pause) -> int:
    key, condition, value = await _older(connection, table, before)
    order = "t.seq" if key == "seq" else "t.at"
    removed = 0
    while True:
        status = await connection.execute(
            f"DELETE FROM {table} WHERE {key} IN (SELECT t.{key} FROM {table} AS t"
            f" WHERE {condition} ORDER BY {order} LIMIT {CHUNK})",
            value,
            timeout=STATEMENT_TIMEOUT,
        )
        count = int(status.rsplit(" ", 1)[-1])
        removed += count
        await pause()
        if count < CHUNK:
            return removed


async def _wait() -> None:
    await SystemClock().sleep(0.5)


async def storage(pool: Any, care: HistoryCare | None) -> Data:
    """What takes space, and the state of the clean-ups."""
    tables = await sizes(pool)
    old = care is not None and care.active
    border = None
    waiting = 0
    if old:
        assert care is not None
        border = day_start(cutoff(care._time()))
        waiting = sum(
            [
                await pool.fetchval(
                    f"SELECT count(*) FROM (SELECT 1 FROM {table} WHERE at<$1 LIMIT 100001) AS old",
                    border,
                )
                for table in (FULL, SHORT)
            ]
        )
    return {
        "database_bytes": await pool.fetchval("SELECT pg_database_size(current_database())"),
        "tables": [
            {
                "name": name,
                **row,
                "row_bytes": round(row["table_bytes"] / row["rows"]) if row["rows"] else None,
            }
            for name, row in tables.items()
        ],
        "care": {
            **(care.status() if care else {"available": False}),
            "full_since": local_day(border).isoformat() if border else None,
            "older_rows": waiting,
        },
    }
