"""The changes of one contract in a window, with their cause, in one answer.

Most stored rows only repeat an answer. A reader gets the state at the left edge, every
change after it, the interruptions of the recording and what each change came from. Long
series of numbers are thinned without losing a highest or lowest value.
"""

import json
from bisect import bisect_left
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, NamedTuple

from pydantic import Field as Setting
from pydantic import field_validator, model_validator

from .history import CONTRACT_SQL, TIME_SQL, parse_time, timestamp
from .history_rows import Row, rebuild, unshare
from .history_upgrade import SOURCE_SQL
from .model import Model, canonical, utc

LONGEST = timedelta(days=32)
SEQUENCE_SQL = "(payload->>'publication_seq')::bigint"
# Enough for every pixel of a wide screen; each part keeps its first, last, lowest and highest.
BUCKETS = 300
MOST_NUMBERS = 4 * BUCKETS
MOST_CHANGES = 2000
MOST_CAUSES = 1500
MOST_GAPS = 2000
MOST_NAMED = 6
MOST_EVENTS = 1000
SONG = ("media_title", "media_artist")
# Without Home Assistant or MQTT Prisma goes on answering: whoever depends on them says
# "unknown" at once, and for everyone else nothing is missing.
STILL_ANSWERING = ("ha_disconnect", "mqtt_disconnect")


class ChangesQuery(Model):
    contract_id: str = Setting(min_length=1, max_length=256)
    since: datetime
    until: datetime

    @field_validator("since", "until")
    @classmethod
    def times(cls, value: datetime) -> datetime:
        return utc(value)

    @model_validator(mode="after")
    def ordered(self) -> ChangesQuery:
        if not self.since < self.until <= self.since + LONGEST:
            raise ValueError("invalid_history_interval")
        return self


class EventsQuery(Model):
    since: datetime
    until: datetime
    limit: int = Setting(default=MOST_EVENTS, ge=1, le=MOST_EVENTS)

    @field_validator("since", "until")
    @classmethod
    def times(cls, value: datetime) -> datetime:
        return utc(value)

    @model_validator(mode="after")
    def ordered(self) -> EventsQuery:
        if not self.since < self.until <= self.since + LONGEST:
            raise ValueError("invalid_history_interval")
        return self


class Origins(NamedTuple):
    """Which source a proof belongs to, and which proofs name a song."""

    sources: Mapping[str, str]
    song: Mapping[str, str]


@dataclass(slots=True)
class Point:
    """What one field said from this moment on; no status: the field did not exist."""

    at: datetime
    seq: int
    status: str | None
    value: Any = None
    quality: str | None = None
    reasons: tuple[str, ...] = ()
    cause: int | None = None

    @property
    def number(self) -> bool:
        return isinstance(self.value, (int, float)) and not isinstance(self.value, bool)

    def same(self, other: Point) -> bool:
        return (self.status, self.quality, self.reasons) == (
            other.status,
            other.quality,
            other.reasons,
        ) and canonical(self.value) == canonical(other.value)

    def document(self) -> Row:
        return {
            "at": self.at.isoformat(),
            "status": self.status,
            "value": self.value,
            "quality": self.quality,
            "reasons": list(self.reasons),
            **({"cause": self.cause} if self.cause is not None else {}),
        }


class Gap(NamedTuple):
    """An interruption, and when this contract was heard again."""

    at: datetime
    reason: str
    until: datetime | None


@dataclass(slots=True)
class Said:
    """The proofs of one publication and of the one directly before it."""

    evidence: dict[str, list[str]] = field(default_factory=dict)
    silent: dict[str, list[str]] = field(default_factory=dict)
    before: dict[str, list[str]] = field(default_factory=dict)
    restarted: bool = False
    reconfigured: bool = False


def _codes(reasons: Iterable[Any]) -> tuple[str, ...]:
    return tuple(str(code) for code in reasons)


def reduce_points(rows: Iterable[tuple[datetime, int, Row]]) -> dict[str, list[Point]]:
    """Full rows in order, as the changes of each field."""
    result: dict[str, list[Point]] = {}
    for at, seq, fields in rows:
        for name in fields.keys() | result.keys():
            said = fields.get(name)
            point = (
                Point(at, seq, None)
                if said is None
                else Point(
                    at,
                    seq,
                    said["status"],
                    said.get("value"),
                    said.get("quality"),
                    _codes(reason["code"] for reason in said.get("reasons", ())),
                )
            )
            series = result.setdefault(name, [])
            if (series or said is not None) and not (series and series[-1].same(point)):
                series.append(point)
    return result


def thin(points: list[Point], since: datetime, until: datetime) -> list[Point]:
    """Drop numbers between the first, last, lowest and highest of each part of the window."""
    parts: defaultdict[int, list[Point]] = defaultdict(list)
    kept = []
    width = (until - since) / BUCKETS
    for point in points:
        if point.number and point.status in {"valid", "held"} and point.at >= since:
            parts[int((point.at - since) / width)].append(point)
        else:
            kept.append(point)
    for part in parts.values():
        extremes = (min(part, key=lambda p: p.value), max(part, key=lambda p: p.value))
        kept += {id(point): point for point in (part[0], *extremes, part[-1])}.values()
    return sorted(kept, key=lambda point: (point.at, point.seq))


def _numeric(points: list[Point]) -> bool:
    said = [point for point in points if point.value is not None]
    return bool(said) and all(point.number for point in said)


def _binding(reference: str) -> str | None:
    """The binding an observation reference names; other proofs name none."""
    if reference.startswith("v2:"):
        parts = reference.split(":", 5)
        return parts[5] if len(parts) == 6 else None
    if reference.startswith(("catalog:", "catalog-entry:")):
        return None
    parts = reference.split(":", 2)
    return parts[2] if len(parts) == 3 and parts[1].isdecimal() else None


def _by_binding(references: Iterable[str]) -> dict[str, str]:
    return {name: item for item in references if (name := _binding(item)) is not None}


def _meaning(row: Row | None) -> str | None:
    if row is None:
        return None
    value = row.get("value_normalized") if row.get("normalized") else row.get("value_raw")
    return canonical([value, row.get("availability", "available"), row.get("transform_error")])


class Causes:
    """Names what differs between an answer and the one before it."""

    def __init__(self, origins: Origins, observations: Mapping[str, Row]) -> None:
        self.sources, self.song = origins
        self.known = set(self.sources.values())
        self.observations = observations
        self.table: list[list[Row]] = []
        self.index: dict[str, int] = {}

    def of(self, name: str, said: Said) -> int | None:
        now, before = said.evidence.get(name, []), said.before.get(name, [])
        current, previous = _by_binding(now), _by_binding(before)
        reported = [key for key, item in current.items() if previous.get(key) != item]
        different = [
            key
            for key in reported
            if (new := _meaning(self.observations.get(current[key]))) is None
            or new != _meaning(self.observations.get(previous.get(key, "")))
        ]
        others = {item for item in now if _binding(item) is None}
        silent = [item for item in said.silent.get(name, []) if item in self.known]
        found: list[Row]
        if different:
            found = self._named(different, current)
        elif said.restarted:
            found = [{"kind": "restart"}]
        elif said.reconfigured:
            found = [{"kind": "settings"}]
        elif silent:
            found = [{"kind": "silent", "source_id": item} for item in dict.fromkeys(silent)]
        elif others and others != {item for item in before if _binding(item) is None}:
            found = [{"kind": "assignment"}]
        elif gone := [key for key in previous if key not in current]:
            found = self._named(gone, previous)
        elif now or before:
            # The same proofs lead to another answer: a time was reached.
            found = [{"kind": "time"}]
        else:
            return None
        found = found[:MOST_NAMED]
        key = canonical(found)
        if key not in self.index:
            self.index[key] = len(self.table)
            self.table.append(found)
        return self.index[key]

    def _named(self, bindings: list[str], references: dict[str, str]) -> list[Row]:
        result: list[Row] = []
        if any(key in self.song for key in bindings):
            values: dict[str, str] = {}
            for key, attribute in self.song.items():
                row = self.observations.get(references.get(key, ""))
                value = (row or {}).get("value_normalized") or (row or {}).get("value_raw")
                if isinstance(value, str) and value:
                    values.setdefault(attribute, value)
            if values:
                result.append(
                    {
                        "kind": "song",
                        "title": values.get("media_title"),
                        "artist": values.get("media_artist"),
                    }
                )
        for key in bindings:
            source = self.sources.get(key)
            if source is None or result and key in self.song:
                continue
            row = {"kind": "source", "source_id": source}
            if row not in result:
                result.append(row)
        return result or [{"kind": "removed"}]


def answer(
    query: ChangesQuery,
    series: dict[str, list[Point]],
    gaps: list[Gap],
    sequence: int,
) -> tuple[Row, dict[int, list[tuple[str, Point]]]]:
    """The document without causes, and the newest changes that still need one."""
    fields: Row = {}
    kept: dict[str, list[Point]] = {}
    for name, points in sorted(series.items()):
        numbers = _numeric(points)
        thinned = numbers and len(points) > MOST_NUMBERS
        shown = thin(points, query.since, query.until) if thinned else points
        complete_from = None
        if not numbers and len(shown) > MOST_CHANGES:
            shown = shown[-MOST_CHANGES:]
            complete_from = shown[0].at.isoformat()
        kept[name] = shown
        fields[name] = {
            "thinned": thinned,
            **({"complete_from": complete_from} if complete_from else {}),
        }
    wanted: defaultdict[int, list[tuple[str, Point]]] = defaultdict(list)
    for name, points in kept.items():
        for point in points[0 if points and points[0].at >= query.since else 1 :]:
            wanted[point.seq].append((name, point))
    newest = dict(sorted(wanted.items(), reverse=True)[:MOST_CAUSES])
    return {
        "contract_id": query.contract_id,
        "since": query.since.isoformat(),
        "until": query.until.isoformat(),
        # The last publication this answer knows; whatever comes later is new to its reader.
        "sequence": sequence,
        "fields": {name: {**fields[name], "points": kept[name]} for name in fields},
        "gaps": [
            {
                "at": gap.at.isoformat(),
                "reason": gap.reason,
                "until": gap.until.isoformat() if gap.until else None,
            }
            for gap in gaps[-MOST_GAPS:]
            if gap.at >= query.since or gap.until is None or gap.until > query.since
        ],
    }, newest


def explain(
    document: Row,
    wanted: dict[int, list[tuple[str, Point]]],
    said: Mapping[int, Said],
    observations: Mapping[str, Row],
    origins: Origins,
) -> Row:
    causes = Causes(origins, observations)
    for seq, points in wanted.items():
        if seq in said:
            for name, point in points:
                point.cause = causes.of(name, said[seq])
    return {
        **document,
        "fields": {
            name: {**item, "points": [point.document() for point in item["points"]]}
            for name, item in document["fields"].items()
        },
        "causes": causes.table,
    }


def references(said: Mapping[int, Said]) -> list[str]:
    """Every proof whose content can tell a repeated report from a new one."""
    return sorted(
        {
            item
            for entry in said.values()
            for side in (entry.evidence, entry.before)
            for items in side.values()
            for item in items
            if _binding(item) is not None
        }
    )


# --- PostgreSQL -----------------------------------------------------------------------------


def _said_sql(time: str) -> str:
    owner = f"{CONTRACT_SQL}=$1"
    columns = f"{time} AS at,{SEQUENCE_SQL} AS seq,payload->'fields' AS fields"
    return (
        "WITH kept AS MATERIALIZED ("
        f"(SELECT {columns} FROM contract_state_history WHERE {owner} AND {time}<$2"
        f" ORDER BY {time} DESC,{SEQUENCE_SQL} DESC LIMIT 1) UNION ALL"
        f" (SELECT {columns} FROM contract_state_history WHERE {owner} AND {time}>=$2"
        f" AND {time}<=$3)), said AS ("
        "SELECT name,at,seq,field->>'status' AS status,field->'value' AS value,"
        " field->>'quality' AS quality,"
        " jsonb_path_query_array(field->'reasons','$[*].code') AS reasons"
        " FROM kept,jsonb_each(fields) AS entry(name,field)"
        # Which fields an answer has can change with its rule.
        " UNION ALL SELECT NULL,at,seq,NULL,(SELECT jsonb_agg(name ORDER BY name)"
        " FROM jsonb_object_keys(fields) AS name),NULL,NULL FROM kept"
        "), marked AS (SELECT *,row_number() OVER w=1"
        " OR lag(status) OVER w IS DISTINCT FROM status"
        " OR lag(value) OVER w IS DISTINCT FROM value"
        " OR lag(quality) OVER w IS DISTINCT FROM quality"
        " OR lag(reasons) OVER w IS DISTINCT FROM reasons AS changed"
        " FROM said WINDOW w AS (PARTITION BY name ORDER BY at,seq))"
        " SELECT name,at,seq,status,value,quality,reasons FROM marked WHERE changed"
        " ORDER BY at,seq"
    )


def _points(rows: Iterable[Mapping[str, Any]]) -> dict[str, list[Point]]:
    result: dict[str, list[Point]] = {}
    names: list[tuple[datetime, int, set[str]]] = []
    for row in rows:
        value = json.loads(row["value"]) if row["value"] is not None else None
        if row["name"] is None:
            names.append((row["at"], row["seq"], set(value or ())))
            continue
        result.setdefault(row["name"], []).append(
            Point(
                row["at"],
                row["seq"],
                row["status"],
                value,
                row["quality"],
                _codes(json.loads(row["reasons"] or "[]")),
            )
        )
    for name, points in result.items():
        missing = False
        for at, seq, present in names:
            if name in present:
                missing = False
                continue
            place = bisect_left([(point.at, point.seq) for point in points], (at, seq))
            if place and not missing:
                points.insert(place, Point(at, seq, None))
            missing = True
    return result


_EVIDENCE = (
    "(SELECT jsonb_object_agg(name,field->'evidence')"
    " FROM jsonb_each({0}.payload->'fields') AS entry(name,field))"
)
_SILENT = (
    "(SELECT jsonb_object_agg(name,jsonb_path_query_array(field->'reasons',"
    "'$[*].source_id')||jsonb_path_query_array(field->'reasons','$[*].input'))"
    " FROM jsonb_each(h.payload->'fields') AS entry(name,field))"
)


async def _proofs(
    connection: Any, contract_id: str, wanted: list[int], confirmations: bool
) -> dict[int, Said]:
    short = (
        " LEFT JOIN LATERAL (SELECT publication_seq,payload FROM contract_confirmation"
        " WHERE contract_id=$1 AND publication_seq<w.seq ORDER BY publication_seq DESC LIMIT 1)"
        " AS c ON true"
        if confirmations
        else " CROSS JOIN (SELECT NULL::bigint AS publication_seq,NULL::json AS payload) AS c"
    )
    rows = await connection.fetch(
        f"SELECT w.seq,{_EVIDENCE.format('h')} AS now,{_SILENT} AS silent,"
        f" {_EVIDENCE.format('p')} AS before,(p.payload->>'publication_seq')::bigint AS base,"
        " c.publication_seq AS confirmed,c.payload AS patch,"
        " h.payload->>'epoch_id' IS DISTINCT FROM p.payload->>'epoch_id' AS restarted,"
        " h.payload->>'registry_revision' IS DISTINCT FROM p.payload->>'registry_revision'"
        "  AS reconfigured"
        " FROM unnest($2::bigint[]) AS w(seq)"
        " JOIN contract_state_history AS h ON h.key=w.seq||':'||$1"
        " LEFT JOIN LATERAL (SELECT payload FROM contract_state_history"
        f"  WHERE payload->>'contract_id'=$1 AND {SEQUENCE_SQL}<w.seq"
        f"  ORDER BY {SEQUENCE_SQL} DESC LIMIT 1) AS p ON true{short}",
        contract_id,
        wanted,
    )
    result = {}
    for row in rows:
        before = json.loads(row["before"] or "{}")
        if row["confirmed"] is not None and row["base"] and row["confirmed"] > row["base"]:
            # The last word before the change was a confirmation: it may name newer proofs.
            base = {"fields": {name: {"evidence": items} for name, items in before.items()}}
            patched = rebuild(base, unshare(json.loads(row["patch"])))
            before = {
                name: item.get("evidence", []) for name, item in patched.get("fields", {}).items()
            }
        result[row["seq"]] = Said(
            evidence=json.loads(row["now"] or "{}"),
            silent=json.loads(row["silent"] or "{}"),
            before=before,
            restarted=row["base"] is not None and row["restarted"],
            reconfigured=row["base"] is not None and row["reconfigured"],
        )
    return result


async def read_changes(
    connection: Any,
    query: ChangesQuery,
    origins: Origins,
    *,
    timed: set[str],
    confirmations: bool,
) -> Row:
    time = "at" if "contract_state_history" in timed else TIME_SQL
    series = _points(
        await connection.fetch(_said_sql(time), query.contract_id, query.since, query.until)
    )
    gap_time = "at" if "history_gap" in timed else TIME_SQL
    heard = (
        f"SELECT min({time}) FROM contract_state_history WHERE {CONTRACT_SQL}=$3 AND {time}>=g.at"
    )
    if confirmations:
        heard = (
            f"SELECT LEAST(({heard}),"
            "(SELECT min(at) FROM contract_confirmation WHERE contract_id=$3 AND at>=g.at))"
        )
    gaps = await connection.fetch(
        "WITH g AS MATERIALIZED ("
        f"(SELECT {gap_time} AS at,payload->>'reason' AS reason FROM history_gap"
        f" WHERE {gap_time}<$1 AND payload->>'reason'<>ALL($4::text[])"
        f" ORDER BY {gap_time} DESC LIMIT 1) UNION ALL"
        f" (SELECT {gap_time},payload->>'reason' FROM history_gap"
        f" WHERE {gap_time}>=$1 AND {gap_time}<=$2 AND payload->>'reason'<>ALL($4::text[])"
        f" ORDER BY {gap_time} DESC LIMIT {MOST_GAPS}))"
        f" SELECT g.at,g.reason,({heard}) AS until FROM g ORDER BY g.at,g.reason",
        query.since,
        query.until,
        query.contract_id,
        list(STILL_ANSWERING),
    )
    last = (
        f"(SELECT {SEQUENCE_SQL} FROM contract_state_history"
        f" WHERE {CONTRACT_SQL}=$1 AND {time}<=$2 ORDER BY {time} DESC,{SEQUENCE_SQL} DESC LIMIT 1)"
    )
    if confirmations:
        last = (
            f"GREATEST({last},(SELECT publication_seq FROM contract_confirmation"
            " WHERE contract_id=$1 AND at<=$2 ORDER BY at DESC,publication_seq DESC LIMIT 1))"
        )
    sequence = await connection.fetchval(f"SELECT {last}", query.contract_id, query.until)
    document, wanted = answer(query, series, [Gap(*row) for row in gaps], sequence or 0)
    said = await _proofs(connection, query.contract_id, list(wanted), confirmations)
    found = await connection.fetch(
        "SELECT key,payload->'value_normalized' AS value_normalized,"
        " payload->'value_raw' AS value_raw,(payload->>'normalized')::boolean AS normalized,"
        " payload->>'availability' AS availability,payload->>'transform_error' AS transform_error"
        " FROM source_observation_history WHERE key=ANY($1::text[])",
        references(said),
    )
    observations = {
        row["key"]: {
            **dict(row),
            "value_normalized": json.loads(row["value_normalized"] or "null"),
            "value_raw": json.loads(row["value_raw"] or "null"),
        }
        for row in found
    }
    return explain(document, wanted, said, observations, origins)


async def read_events(connection: Any, query: EventsQuery, *, timed: set[str]) -> Row:
    """What happened to all contracts and sources, newest first, repetitions left out.

    ``edge`` holds what each of them said before the window, so nothing old looks new.
    """
    time = "at" if "contract_state_history" in timed else TIME_SQL
    codes = "jsonb_path_query_array(payload->'fields','$.*.reasons[*].code')"
    columns = (
        f"key,{CONTRACT_SQL} AS owner,{time} AS at,{SEQUENCE_SQL} AS seq,"
        " payload->>'contract_health' AS health,payload->'fields'->'value'->'status' AS status,"
        " payload->'fields'->'value'->'value' AS value,"
        # A number that moves is no event; hundreds of them would push out what is one.
        " CASE jsonb_typeof(payload->'fields'->'value'->'value') WHEN 'number'"
        " THEN 'true' ELSE payload->'fields'->'value'->'value' END AS word,"
        f" payload->'fields'->'value'->>'since_at' AS since_at,{codes} AS codes,"
        " jsonb_path_query_array(payload->'fields','$.*.reasons[*]') AS reasons"
    )
    changed = " OR ".join(
        f"lag({name}) OVER w IS DISTINCT FROM {name}"
        for name in ("health", "status", "word", "codes")
    )
    contracts = await connection.fetch(
        f"WITH inside AS MATERIALIZED (SELECT {columns} FROM contract_state_history"
        f" WHERE {time}>=$1 AND {time}<=$2),"
        " kept AS (SELECT *,false AS edge FROM inside UNION ALL"
        " SELECT earlier.*,true FROM (SELECT DISTINCT owner AS name FROM inside) AS owners"
        f" CROSS JOIN LATERAL (SELECT {columns} FROM contract_state_history"
        f" WHERE {CONTRACT_SQL}=owners.name AND {time}<$1"
        f" ORDER BY {time} DESC,{SEQUENCE_SQL} DESC LIMIT 1) AS earlier),"
        f" marked AS (SELECT *,row_number() OVER w=1 OR {changed} AS changed"
        " FROM kept WINDOW w AS (PARTITION BY owner ORDER BY at,seq))"
        " SELECT * FROM marked WHERE changed"
        ' ORDER BY edge DESC,at DESC,seq DESC,owner COLLATE "C" DESC',
        query.since,
        query.until,
    )
    observed = "at" if "source_observation_history" in timed else TIME_SQL
    columns = (
        f"key,{SOURCE_SQL} AS owner,payload->>'binding_id' AS binding_id,{observed} AS at,"
        "(COALESCE(payload->>'availability','available')<>'available'"
        " OR payload->>'transform_error' IS NOT NULL"
        " OR COALESCE((payload->>'invalid_timestamp')::boolean,false)) AS trouble"
    )
    sources = await connection.fetch(
        f"WITH inside AS MATERIALIZED (SELECT {columns} FROM source_observation_history"
        f" WHERE {observed}>=$1 AND {observed}<=$2),"
        " kept AS (SELECT *,false AS edge FROM inside UNION ALL"
        " SELECT earlier.*,true FROM"
        " (SELECT DISTINCT owner AS name,binding_id AS part FROM inside) AS owners"
        f" CROSS JOIN LATERAL (SELECT {columns} FROM source_observation_history"
        f" WHERE {SOURCE_SQL}=owners.name AND payload->>'binding_id'=owners.part"
        f" AND {observed}<$1 ORDER BY {observed} DESC,key DESC LIMIT 1) AS earlier),"
        " marked AS (SELECT *,lag(trouble) OVER w AS previous FROM kept"
        "  WINDOW w AS (PARTITION BY binding_id ORDER BY at,key))"
        " SELECT * FROM marked WHERE trouble IS DISTINCT FROM COALESCE(previous,false)"
        ' ORDER BY edge DESC,at DESC,key COLLATE "C" DESC',
        query.since,
        query.until,
    )
    return _events(
        query,
        [
            (
                row["edge"],
                event_row(
                    row["key"],
                    row["owner"],
                    row["at"],
                    row["health"],
                    json.loads(row["status"] or "null"),
                    json.loads(row["value"] or "null"),
                    row["since_at"],
                    json.loads(row["reasons"]),
                ),
            )
            for row in contracts
        ],
        [
            (
                row["edge"],
                source_row(row["key"], row["owner"], row["binding_id"], row["at"], row["trouble"]),
            )
            for row in sources
        ],
        await connection.fetchval(
            f"SELECT EXISTS(SELECT 1 FROM contract_state_history WHERE {time}<$1)", query.since
        ),
    )


def _events(
    query: EventsQuery,
    contracts: list[tuple[bool, Row]],
    sources: list[tuple[bool, Row]],
    earlier: bool,
) -> Row:
    inside = [[row for edge, row in rows if not edge] for rows in (contracts, sources)]
    # Too many for one answer: it covers less time, but that time completely.
    since = max(
        (timestamp(rows[query.limit - 1]) for rows in inside if len(rows) > query.limit),
        default=query.since,
    )
    inside = [[row for row in rows if timestamp(row) >= since] for rows in inside]
    return {
        "since": since.isoformat(),
        "until": query.until.isoformat(),
        "edge": {
            "contracts": [row for edge, row in contracts if edge],
            "sources": [row for edge, row in sources if edge],
        },
        "contracts": inside[0],
        "sources": inside[1],
        "earlier": earlier or since > query.since,
    }


def event_row(
    key: str,
    contract_id: str,
    at: datetime,
    health: str,
    status: Any,
    value: Any,
    since_at: Any,
    reasons: list[Row],
) -> Row:
    """The part of a history row a reader of events needs."""
    said = [
        {"code": reason["code"], "since": reason.get("since")}
        for reason in {(r["code"], r.get("since")): r for r in reasons}.values()
    ]
    return {
        "id": key,
        "contract_id": contract_id,
        "published_at": at.isoformat(),
        "contract_health": health,
        "fields": {
            "value": {"status": status, "value": value, "since_at": since_at, "reasons": said}
        },
    }


def source_row(key: str, source_id: str, binding_id: str, at: datetime, trouble: bool) -> Row:
    return {
        "id": key,
        "source_id": source_id,
        "binding_id": binding_id,
        "received_at": at.isoformat(),
        "availability": "unavailable" if trouble else "available",
    }


# --- In memory ------------------------------------------------------------------------------


def _publications(tables: Mapping[str, Mapping[str, Row]], contract_id: str | None) -> list[Row]:
    return sorted(
        (
            row
            for row in tables["contract_state_history"].values()
            if contract_id is None or row.get("contract_id") == contract_id
        ),
        key=lambda row: (timestamp(row), row["publication_seq"], row["contract_id"]),
    )


def changes_in_memory(
    tables: Mapping[str, Mapping[str, Row]], query: ChangesQuery, origins: Origins
) -> Row:
    rows = _publications(tables, query.contract_id)
    earlier = [row for row in rows if timestamp(row) < query.since]
    inside = [row for row in rows if query.since <= timestamp(row) <= query.until]
    series = reduce_points(
        (timestamp(row), row["publication_seq"], row["fields"]) for row in (*earlier[-1:], *inside)
    )
    marks = sorted(
        (parse_time(row["at"]), row["reason"])
        for row in tables["history_gap"].values()
        if row["reason"] not in STILL_ANSWERING
    )
    first = max(bisect_left(marks, (query.since, "")) - 1, 0)
    heard = [timestamp(row) for row in rows]
    gaps = []
    for at, reason in marks[first:]:
        if at <= query.until:
            place = bisect_left(heard, at)
            gaps.append(Gap(at, reason, heard[place] if place < len(heard) else None))
    document, wanted = answer(
        query, series, gaps, (inside or earlier)[-1]["publication_seq"] if inside or earlier else 0
    )
    said = {}
    for index, row in enumerate(rows):
        if (seq := row["publication_seq"]) not in wanted:
            continue
        prior = rows[index - 1] if index else None
        said[seq] = Said(
            evidence={name: list(item["evidence"]) for name, item in row["fields"].items()},
            silent={
                name: [
                    reason[part]
                    for part in ("source_id", "input")
                    for reason in item["reasons"]
                    if reason.get(part)
                ]
                for name, item in row["fields"].items()
            },
            before={
                name: list(item["evidence"])
                for name, item in (prior or {"fields": {}})["fields"].items()
            },
            restarted=prior is not None and prior["epoch_id"] != row["epoch_id"],
            reconfigured=prior is not None
            and prior["registry_revision"] != row["registry_revision"],
        )
    return explain(document, wanted, said, tables["source_observation_history"], origins)


def events_in_memory(tables: Mapping[str, Mapping[str, Row]], query: EventsQuery) -> Row:
    contracts: list[tuple[bool, Row]] = []
    before: dict[str, Any] = {}
    # The last answer before the window stands for all earlier ones.
    edges: dict[str, Row] = {}
    for row in _publications(tables, None):
        at = timestamp(row)
        if at > query.until:
            continue
        value = row["fields"].get("value", {})
        reasons = [reason for item in row["fields"].values() for reason in item["reasons"]]
        word = value.get("value")
        said = canonical(
            [
                row["contract_health"],
                value.get("status"),
                True if type(word) in {int, float} else word,
                [reason["code"] for reason in reasons],
            ]
        )
        owner = row["contract_id"]
        document = event_row(
            f"{row['publication_seq']}:{owner}",
            owner,
            at,
            row["contract_health"],
            value.get("status"),
            value.get("value"),
            value.get("since_at"),
            reasons,
        )
        if at < query.since:
            if before.get(owner) != said:
                edges[owner] = document
        else:
            if edge := edges.pop(owner, None):
                contracts.append((True, edge))
            if before.get(owner) != said:
                contracts.append((False, document))
        before[owner] = said
    sources: list[tuple[bool, Row]] = []
    disturbed: dict[str, bool] = {}
    troubled: dict[str, Row] = {}
    for key, row in sorted(
        tables["source_observation_history"].items(), key=lambda item: (timestamp(item[1]), item[0])
    ):
        at = timestamp(row)
        if at > query.until:
            continue
        trouble = bool(
            row.get("availability", "available") != "available"
            or row.get("transform_error")
            or row.get("invalid_timestamp")
        )
        owner = row["binding_id"]
        document = source_row(key, row["source_id"], owner, at, trouble)
        if at < query.since:
            troubled.pop(owner, None)
            if trouble:
                troubled[owner] = document
        else:
            if edge := troubled.pop(owner, None):
                sources.append((True, edge))
            if trouble != disturbed.get(owner, False):
                sources.append((False, document))
        disturbed[owner] = trouble
    earlier = any(timestamp(row) < query.since for row in tables["contract_state_history"].values())
    return _events(query, contracts[::-1], sources[::-1], earlier)
