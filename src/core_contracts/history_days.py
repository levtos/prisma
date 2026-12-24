"""Daily values for the contract history that is older than a year.

Numbers keep their duration-weighted average and the lowest and highest value with their
time. Everything else keeps each change. Time without a value counts for nothing and stays
visible as a gap. A day is a calendar day where the installation stands, so it may last 23
or 25 hours.
"""

import json
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, date, datetime, time, timedelta
from math import fsum, isfinite
from typing import Any, Literal

import asyncpg
from pydantic import Field as Setting

from .clock import berlin_zone
from .history import CONTRACT_SQL
from .model import Model, canonical

FULL_DAYS = 365
LONGEST_RANGE = 400
SEQUENCE_SQL = "(payload->>'publication_seq')::bigint"

Field = tuple[str | None, Any]  # status and value; no status: nothing was recorded
Answer = tuple[datetime, str, dict[str, Field]]  # time, epoch and fields
Piece = tuple[datetime, datetime, str | None, Any]
Data = dict[str, Any]
NOTHING: Field = (None, None)


class DaysQuery(Model):
    contract_id: str = Setting(min_length=1, max_length=256)
    since: date | None = None
    until: date | None = None
    by: Literal["day", "month", "year"] = "day"


def day_start(day: date) -> datetime:
    return datetime.combine(day, time(), berlin_zone()).astimezone(UTC)


def local_day(at: datetime) -> date:
    return at.astimezone(berlin_zone()).date()


def cutoff(now: datetime) -> date:
    """The first day that is still kept in full."""
    return local_day(now) - timedelta(days=FULL_DAYS)


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def _pieces(
    name: str, answers: list[Answer], start: datetime, end: datetime, ends: Callable[[str], Any]
) -> list[Piece]:
    """The day without holes: what the field said, from when to when."""
    result: list[Piece] = []
    at = start
    for position, (since, epoch, fields) in enumerate(answers):
        begin = max(since, start)
        following = answers[position + 1][0] if position + 1 < len(answers) else end
        stop = max(begin, min(following, end, ends(epoch) or end))
        if begin > at:
            result.append((at, begin, *NOTHING))
        # A run that ended before this day says nothing about it.
        if stop > begin or since >= start:
            result.append((begin, stop, *fields.get(name, NOTHING)))
        at = max(at, stop)
    if at < end:
        result.append((at, end, *NOTHING))
    return result


def _numbers(pieces: list[Piece]) -> Data:
    known = [(a, b, value) for a, b, _, value in pieces if value is not None]
    gaps: list[list[datetime]] = []
    for begin, stop, _, value in pieces:
        if value is not None or begin == stop:
            continue
        if gaps and gaps[-1][1] == begin:
            gaps[-1][1] = stop
        else:
            gaps.append([begin, stop])
    result: Data = {
        "known_s": round(fsum((b - a).total_seconds() for a, b, _ in known), 3),
        "gaps": [[a.isoformat(), b.isoformat()] for a, b in gaps],
    }
    if known:
        lowest = min(known, key=lambda item: item[2])
        highest = max(known, key=lambda item: item[2])
        weighted = fsum((b - a).total_seconds() * value for a, b, value in known)
        result |= {
            "average": weighted / result["known_s"] if result["known_s"] else known[-1][2],
            "minimum": lowest[2],
            "minimum_at": lowest[0].isoformat(),
            "maximum": highest[2],
            "maximum_at": highest[0].isoformat(),
        }
    return result


def _changes(pieces: list[Piece], before: Field) -> list[Data]:
    result = []
    for begin, _, status, value in pieces:
        if canonical([status, value]) != canonical(list(before)):
            result.append({"at": begin.isoformat(), "status": status, "value": value})
            before = (status, value)
    return result


def condense_day(
    start: datetime,
    end: datetime,
    carry: Data | None,
    answers: Iterable[Answer],
    ends: Callable[[str], datetime | None],
) -> tuple[dict[str, Data], Data | None]:
    """The values of one day per field, and what the next day starts with.

    ``ends`` tells when a run of the app stopped, or None while it is still running.
    """
    rows = list(answers)
    if carry:
        fields = {name: (field[0], field[1]) for name, field in carry["fields"].items()}
        rows.insert(0, (start - timedelta(microseconds=1), carry["epoch"], fields))
    if not rows:
        return {}, None
    before: Data = carry["state"] if carry else {}
    numeric = set(carry["numeric"]) if carry else set()
    values: dict[str, Data] = {}
    state: Data = {}
    for name in sorted({name for _, _, fields in rows for name in fields} | before.keys()):
        pieces = _pieces(name, rows, start, end, ends)
        said = [value for _, _, _, value in pieces if value is not None]
        if said:
            numeric = numeric | {name} if all(map(_number, said)) else numeric - {name}
        if name in numeric:
            values[name] = _numbers(pieces)
        elif changes := _changes(pieces, tuple(before.get(name, NOTHING))):
            values[name] = {"changes": changes}
        state[name] = list(pieces[-1][2:])
    _, epoch, last = rows[-1]
    return values, {
        "epoch": epoch,
        "fields": {name: list(field) for name, field in last.items()},
        "state": state,
        "numeric": sorted(numeric),
    }


async def epoch_ends(connection: Any) -> dict[str, datetime | None]:
    """When each run of the app stopped; after a crash, its last publication."""
    rows = await connection.fetch(
        "SELECT key,(payload->>'started_at')::timestamptz AS started,"
        " (payload->>'ended_at')::timestamptz AS ended,last FROM runtime_epoch"
        " LEFT JOIN (SELECT payload->>'epoch_id' AS epoch,max(created_at) AS last"
        "  FROM publication GROUP BY 1) AS published ON epoch=key ORDER BY started",
        timeout=3600,
    )
    ends = {row["key"]: row["ended"] or row["last"] or row["started"] for row in rows}
    if rows:
        ends[rows[-1]["key"]] = None
    return ends


async def needed_rows(connection: Any, contract_id: str) -> list[int]:
    """Rows the running app refers to: the current answer, the last full row, which new
    confirmations build on, and the last confirmation, the last sign of life."""
    return [
        row["seq"]
        for row in await connection.fetch(
            f"SELECT {SEQUENCE_SQL} AS seq FROM contract_state_current WHERE key=$1"
            f" UNION (SELECT {SEQUENCE_SQL} FROM contract_state_history"
            f" WHERE payload->>'contract_id'=$1 ORDER BY {SEQUENCE_SQL} DESC LIMIT 1)"
            " UNION SELECT max(publication_seq) FROM contract_confirmation WHERE contract_id=$1",
            contract_id,
        )
        if row["seq"] is not None
    ]


async def condense_next_day(
    connection: Any,
    contract_id: str,
    until: date,
    ends: Mapping[str, datetime | None],
    keep_since: datetime | None,
) -> int | None:
    """Condense the next open day of one contract and remove its rows, both or neither.

    A confirmation says that the full row before it still holds, so it never changes a value;
    it does say how long a contract that is gone today was still answering.

    Returns the number of removed rows, or None when no day before ``until`` is open.
    ``keep_since`` protects rows that a replay may still read.
    """
    async with connection.transaction():
        owner = f"{CONTRACT_SQL}=$1"
        done = await connection.fetchrow(
            "SELECT through,payload FROM contract_history_condensed WHERE contract_id=$1 FOR UPDATE",
            contract_id,
        )
        since = done["through"] if done else datetime(1970, 1, 1, tzinfo=UTC)
        following = await connection.fetchval(
            f"SELECT at FROM contract_state_history WHERE {owner} AND at>=$2 ORDER BY at LIMIT 1",
            contract_id,
            since,
        )
        present = await connection.fetchval(
            "SELECT EXISTS(SELECT 1 FROM contract_state_current WHERE key=$1)", contract_id
        )
        sign = await connection.fetchval(
            "SELECT max(at) FROM contract_confirmation WHERE contract_id=$1", contract_id
        )
        if following is None and (done is None or not (present or sign and sign >= since)):
            return None  # a removed contract has no days after its last sign of life
        day = local_day(since if done else following)
        if day >= until:
            return None
        start, end = day_start(day), day_start(day + timedelta(days=1))
        rows = await connection.fetch(
            "SELECT at,payload->>'epoch_id' AS epoch,(SELECT jsonb_object_agg(name,"
            " jsonb_build_array(field->'status',field->'value'))"
            " FROM jsonb_each(payload->'fields') AS entries(name,field)) AS fields"
            f" FROM contract_state_history WHERE {owner} AND at>=$2 AND at<$3"
            f" ORDER BY at,{SEQUENCE_SQL}",
            contract_id,
            since if done else start,
            end,
        )
        carry = json.loads(done["payload"]) if done else None
        stops = dict(ends)
        last = rows[-1] if rows else None
        if not present and (last or carry):
            # Removed for good after its last row: it counts until its last sign of life.
            epoch = last["epoch"] if last else (carry or {})["epoch"]
            later = await connection.fetchval(
                f"SELECT EXISTS(SELECT 1 FROM contract_state_history WHERE {owner} AND at>=$2)",
                contract_id,
                end,
            )
            if not later:
                times = [at for at in (sign, last["at"] if last else start) if at]
                stops[epoch] = min(filter(None, (stops.get(epoch), max(times))))
        values, carry = condense_day(
            start,
            end,
            carry,
            [(row["at"], row["epoch"], json.loads(row["fields"] or "{}")) for row in rows],
            stops.get,
        )
        await connection.executemany(
            "INSERT INTO contract_history_day VALUES ($1,$2,$3,$4::jsonb)"
            " ON CONFLICT (contract_id,field,day) DO UPDATE SET payload=EXCLUDED.payload",
            [(contract_id, name, day, canonical(value)) for name, value in values.items()],
        )
        await connection.execute(
            "INSERT INTO contract_history_condensed VALUES ($1,$2,$3::jsonb)"
            " ON CONFLICT (contract_id) DO UPDATE"
            " SET through=EXCLUDED.through,payload=EXCLUDED.payload",
            contract_id,
            end,
            canonical(carry),
        )
        needed = await needed_rows(connection, contract_id)
        before = min(end, keep_since) if keep_since else end
        short = await connection.execute(
            "DELETE FROM contract_confirmation WHERE contract_id=$1 AND at<$2"
            " AND publication_seq<>ALL($3::bigint[])",
            contract_id,
            before,
            needed,
        )
        # Confirmations follow their full row, so the first one left names it if any does.
        full = await connection.execute(
            f"DELETE FROM contract_state_history AS h WHERE {owner} AND at<$2"
            f" AND {SEQUENCE_SQL}<>ALL($3::bigint[]) AND {SEQUENCE_SQL} IS DISTINCT FROM"
            " (SELECT base FROM contract_confirmation AS c WHERE c.contract_id=$1 AND"
            " c.publication_seq>(h.payload->>'publication_seq')::bigint"
            " ORDER BY c.publication_seq LIMIT 1)",
            contract_id,
            before,
            needed,
        )
        return sum(int(status.rsplit(" ", 1)[-1]) for status in (short, full))


async def read_days(
    pool: asyncpg.Pool[Any] | asyncpg.Connection[Any],
    contract_id: str,
    since: date | None,
    until: date | None,
    by: Literal["day", "month", "year"],
) -> Data:
    """Stored days, or months and years calculated from them."""
    through = await pool.fetchval(
        "SELECT through FROM contract_history_condensed WHERE contract_id=$1", contract_id
    )
    until = until or (local_day(through) if through else date.max)
    if by == "day":
        since = since or (until - timedelta(days=FULL_DAYS) if through else date.min)
        if through and (until - since).days > LONGEST_RANGE:
            raise ValueError("invalid_history_interval")
        rows = await pool.fetch(
            "SELECT field,day AS period,payload FROM contract_history_day"
            " WHERE contract_id=$1 AND day>=$2 AND day<=$3 ORDER BY day DESC,field",
            contract_id,
            since,
            until,
        )
        items = [
            {
                "field": row["field"],
                "period": row["period"].isoformat(),
                **json.loads(row["payload"]),
            }
            for row in rows
        ]
    else:
        rows = await pool.fetch(
            "SELECT field,date_trunc($4,day)::date AS period,"
            " sum((payload->>'known_s')::float8) AS known_s,"
            " sum((payload->>'average')::float8*(payload->>'known_s')::float8)"
            "  /nullif(sum((payload->>'known_s')::float8) FILTER (WHERE payload ? 'average'),0)"
            "  AS average,"
            " min((payload->>'minimum')::float8) AS minimum,"
            " (array_agg(payload->>'minimum_at' ORDER BY (payload->>'minimum')::float8,day)"
            "  FILTER (WHERE payload ? 'minimum'))[1] AS minimum_at,"
            " max((payload->>'maximum')::float8) AS maximum,"
            " (array_agg(payload->>'maximum_at' ORDER BY (payload->>'maximum')::float8 DESC,day)"
            "  FILTER (WHERE payload ? 'maximum'))[1] AS maximum_at,"
            " sum(jsonb_array_length(payload->'changes')) AS change_count"
            " FROM contract_history_day WHERE contract_id=$1 AND day>=$2 AND day<=$3"
            " GROUP BY 1,2 ORDER BY 2 DESC,1",
            contract_id,
            since or date.min,
            until,
            by,
        )
        items = [
            {
                **{key: value for key, value in dict(row).items() if value is not None},
                "period": row["period"].isoformat(),
            }
            for row in rows
        ]
    return {
        "by": by,
        "items": items,
        "condensed_until": through.isoformat() if through else None,
    }
