"""Versioned configuration rows and transactional writes for ADR 0035."""

from __future__ import annotations

import asyncio
import base64
import json
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from itertools import batched
from typing import Any, Literal

import asyncpg
from asyncpg.pool import PoolConnectionProxy

from .model import canonical

DEFAULT_CHANGE_RETENTION_DAYS = 30


class ObjectKind(StrEnum):
    CONTRACT = "contract"
    SOURCE = "source"
    BINDING = "binding"
    DEPENDENCY = "dependency"
    CATALOG = "catalog"
    CATALOG_CLASS = "catalog_class"
    CATALOG_ENTRY = "catalog_entry"
    SENSOR_KIND = "sensor_kind"
    FRESHNESS_TEMPLATE = "freshness_template"
    DEFINITION = "definition"
    CONTEXT_PRODUCER = "context_producer"
    SETTINGS = "settings"

    @property
    def table(self) -> str:
        return f"cc_object_{self.value}"


OBJECT_TABLES = (
    "cc_object_state",
    "cc_object_catalog_state",
    "cc_object_change",
    *(kind.table for kind in ObjectKind),
)

COLLECTIONS: tuple[tuple[str, ObjectKind, tuple[str, ...]], ...] = (
    ("dependencies", ObjectKind.DEPENDENCY, ("dependency_id",)),
    ("sources", ObjectKind.SOURCE, ("source_id",)),
    ("bindings", ObjectKind.BINDING, ("binding_id",)),
    ("contracts", ObjectKind.CONTRACT, ("contract_id",)),
    ("catalogs", ObjectKind.CATALOG, ("catalog_id", "version")),
    ("catalog_classes", ObjectKind.CATALOG_CLASS, ("class_key",)),
    ("definitions", ObjectKind.DEFINITION, ("type_id", "type_version")),
    ("sensor_kinds", ObjectKind.SENSOR_KIND, ("sensor_kind",)),
    ("freshness_templates", ObjectKind.FRESHNESS_TEMPLATE, ("template_id",)),
    ("context_producers", ObjectKind.CONTEXT_PRODUCER, ("producer_id",)),
)


@dataclass(frozen=True, order=True)
class ObjectKey:
    kind: ObjectKind
    key: str
    scope: str = ""

    def __post_init__(self) -> None:
        if (self.kind == ObjectKind.CATALOG_ENTRY) != bool(self.scope):
            raise ValueError("invalid_object_scope")


@dataclass(frozen=True)
class ObjectRow:
    version: int
    payload: Any


async def list_objects(
    reader: asyncpg.Connection[Any] | asyncpg.Pool[Any],
    kind: ObjectKind,
    *,
    limit: int,
    query: str,
    sort: Literal["key", "name"],
    cursor: str,
    enabled: str,
    object_type: str,
) -> dict[str, Any]:
    type_field = {
        ObjectKind.CONTRACT: ["type_id"],
        ObjectKind.SOURCE: ["source_type"],
        ObjectKind.BINDING: ["adapter", "kind"],
    }.get(kind)
    if (
        kind == ObjectKind.CATALOG_ENTRY
        or not 1 <= limit <= 100
        or len(query) > 250
        or len(cursor) > 4096
        or len(object_type) > 128
        or object_type
        and not type_field
        or enabled not in {"", "true", "false"}
        or enabled
        and kind != ObjectKind.CONTRACT
    ):
        raise ValueError("object_page_invalid")
    after = None
    if cursor:
        try:
            marker = json.loads(base64.b64decode(cursor, altchars=b"-_", validate=True))
            if (
                not isinstance(marker, list)
                or len(marker) != 3
                or marker[0] != sort
                or not all(isinstance(part, str) for part in marker)
            ):
                raise ValueError()
            after = marker[1:]
        except ValueError:
            raise ValueError("object_page_invalid") from None
    sort_key = (
        "lower(COALESCE(NULLIF(payload->>'display_name',''),key))" if sort == "name" else "key"
    )
    page = await reader.fetchrow(
        f"""WITH matches AS NOT MATERIALIZED (
            SELECT key COLLATE "C" AS key, {sort_key} COLLATE "C" AS sort_key, row_version, payload
            FROM {kind.table}
            WHERE ($1='' OR strpos(lower(key),lower($1))>0
                        OR strpos(lower(payload->>'display_name'),lower($1))>0)
              AND ($2='' OR payload->>'enabled'=$2)
              AND ($3='' OR payload #>> $4::text[]=$3)
        ), page AS (
            SELECT key,sort_key,row_version,payload FROM matches
            WHERE $5::text IS NULL OR (sort_key,key)>($5,$6::text)
            ORDER BY sort_key,key LIMIT $7::int + 1
        )
        SELECT (SELECT count(*) FROM matches) AS total,
               (SELECT count(*) FROM page)>$7 AS has_more,
               COALESCE((
                   SELECT jsonb_agg(to_jsonb(visible) ORDER BY sort_key,key)
                   FROM (SELECT * FROM page ORDER BY sort_key,key LIMIT $7) AS visible
               ), '[]'::jsonb) AS items""",
        query,
        enabled,
        object_type,
        type_field,
        after[0] if after else None,
        after[1] if after else None,
        limit,
    )
    assert page is not None
    items = json.loads(page["items"])
    next_cursor = None
    if page["has_more"]:
        marker = canonical([sort, items[-1]["sort_key"], items[-1]["key"]])
        next_cursor = base64.urlsafe_b64encode(marker.encode()).decode()
    for item in items:
        del item["sort_key"]
    return {"items": items, "total": page["total"], "next_cursor": next_cursor}


@dataclass(frozen=True)
class CatalogEditorRows:
    active_revision: int
    content_revision: int
    entry_version: int | None
    entries: dict[str, Any]
    sightings: dict[str, Any]


@dataclass(frozen=True)
class ObjectChange:
    target: ObjectKey
    expected_version: int | None
    payload: Any = None
    delete: bool = False


@dataclass(frozen=True)
class ObjectWrite:
    changes: tuple[ObjectChange, ...]
    actor: dict[str, Any]
    at: datetime
    # Catalog head state rows (key, payload without entries) written with entry rows.
    catalog_states: tuple[tuple[str, dict[str, Any]], ...] = ()
    # Map catalogs keep their entries as rows without a head state.
    map_scopes: tuple[str, ...] = ()
    # An activation without row changes still takes the next configuration version.
    advance: bool = False


class ObjectConflict(ValueError):
    def __init__(
        self, target: ObjectKey, expected_version: int | None, actual_version: int | None
    ) -> None:
        super().__init__("object_version_conflict")
        self.target = target
        self.expected_version = expected_version
        self.actual_version = actual_version


class ConfigurationConflict(ValueError):
    def __init__(self, expected_version: int, actual_version: int) -> None:
        super().__init__("configuration_version_conflict")
        self.expected_version = expected_version
        self.actual_version = actual_version


async def read_object(
    connection: asyncpg.Connection[Any] | asyncpg.Pool[Any] | PoolConnectionProxy[Any],
    target: ObjectKey,
) -> ObjectRow | None:
    arguments = (target.scope, target.key) if target.scope else (target.key,)
    predicate = "catalog_key=$1 AND key=$2" if target.scope else "key=$1"
    row = await connection.fetchrow(
        f"SELECT row_version,payload FROM {target.kind.table} WHERE {predicate}", *arguments
    )
    return None if row is None else ObjectRow(row["row_version"], json.loads(row["payload"]))


async def read_objects(
    connection: asyncpg.Connection[Any] | PoolConnectionProxy[Any], targets: Iterable[ObjectKey]
) -> dict[ObjectKey, ObjectRow]:
    """Read exactly the supplied keys, with one query per touched table."""
    groups: defaultdict[ObjectKind, list[ObjectKey]] = defaultdict(list)
    for target in dict.fromkeys(targets):
        groups[target.kind].append(target)
    found = {}
    for kind, keys in groups.items():
        if kind == ObjectKind.CATALOG_ENTRY:
            rows = await connection.fetch(
                "SELECT e.catalog_key,e.key,e.row_version,e.payload"
                " FROM unnest($1::text[],$2::text[]) AS k(catalog_key,key)"
                " JOIN cc_object_catalog_entry AS e USING(catalog_key,key)",
                [key.scope for key in keys],
                [key.key for key in keys],
            )
        else:
            rows = await connection.fetch(
                f"SELECT key,row_version,payload,'' AS catalog_key FROM {kind.table}"
                " WHERE key=ANY($1::text[])",
                [key.key for key in keys],
            )
        for row in rows:
            found[ObjectKey(kind, row["key"], row["catalog_key"])] = ObjectRow(
                row["row_version"], json.loads(row["payload"])
            )
    return found


async def read_catalog_editor_rows(
    connection: PoolConnectionProxy[Any], catalog: str, key: str
) -> CatalogEditorRows:
    versions = await connection.fetchrow(
        "SELECT registry_version,"
        " COALESCE((SELECT (payload->>'revision')::bigint"
        " FROM cc_object_catalog_state WHERE key=$1),0) AS catalog_revision"
        " FROM cc_object_state WHERE singleton",
        catalog,
    )
    if versions is None:
        raise RuntimeError("object_storage_not_initialized")

    async def candidate(identity: str) -> tuple[ObjectRow | None, dict[str, Any] | None]:
        row = await read_object(connection, ObjectKey(ObjectKind.CATALOG_ENTRY, identity, catalog))
        if row is not None:
            return row, None
        sighting = await connection.fetchval(
            """SELECT s.payload FROM catalog_sighting AS s
               WHERE s.key=$1 || ':' || $2 AND s.payload->>'catalog'=$1
               AND (s.payload->>'master_key' IS NOT NULL
                   OR s.payload->>'hierarchy_master'='true'
                   OR EXISTS (
                       SELECT FROM catalog_sighting AS child
                       WHERE child.payload->>'catalog'=$1
                       AND child.payload->>'master_key' IS NOT NULL
                       AND child.payload->>'master_identity'=$2
                   ))""",
            catalog,
            identity,
        )
        return None, json.loads(sighting) if sighting is not None else None

    entry, sighting = await candidate(key)
    entries = {key: entry.payload} if entry is not None else {}
    sightings = {key: sighting} if sighting is not None else {}
    selected = entries.get(key) or sightings.get(key)
    if selected and not selected.get("tombstone") and (master := selected.get("master_identity")):
        if master != key:
            master_entry, master_sighting = await candidate(master)
            if master_entry is not None:
                entries[master] = master_entry.payload
            elif master_sighting is not None:
                sightings[master] = master_sighting
    return CatalogEditorRows(
        versions["registry_version"],
        versions["catalog_revision"],
        entry.version if entry is not None else None,
        entries,
        sightings,
    )


async def load_registry_document(connection: asyncpg.Connection[Any]) -> dict[str, Any]:
    """Assemble a startup/export document from a consistent database snapshot."""
    settings = await read_object(connection, ObjectKey(ObjectKind.SETTINGS, "settings"))
    if settings is None:
        raise ValueError("object_storage_settings_missing")
    document: dict[str, Any] = dict(settings.payload["values"])
    fields = set(settings.payload["collections"])
    map_entries = await connection.fetch(
        "SELECT e.catalog_key,e.key,e.payload FROM cc_object_catalog_entry AS e"
        " JOIN cc_object_catalog AS c ON c.key=e.catalog_key WHERE c.payload->>'kind'='map'"
    )
    entries = await asyncio.to_thread(_group_entries, map_entries)
    query = " UNION ALL ".join(
        f"SELECT '{field}' AS collection,key,payload,position FROM {kind.table}"
        for field, kind, _ in COLLECTIONS
    )
    rows = await connection.fetch(query + " ORDER BY collection,position,key")
    for field in fields:
        document[field] = []
    for row in rows:
        field = row["collection"]
        payload = json.loads(row["payload"])
        if field == "catalogs" and payload["kind"] == "map":
            payload["entries"] = entries.get(row["key"], {})
        document.setdefault(field, []).append(payload)
    return document


def _group_entries(rows: list[asyncpg.Record]) -> dict[str, dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}
    for row in rows:
        entries.setdefault(row["catalog_key"], {})[row["key"]] = json.loads(row["payload"])
    return entries


async def load_catalog_snapshot(
    connection: asyncpg.Connection[Any],
) -> dict[str, dict[str, Any]]:
    """Populate the truth path's managed catalog cache once at startup."""
    rows = await connection.fetch(
        """SELECT h.key,h.payload,e.key AS entry,e.payload AS content
           FROM cc_object_catalog_state AS h
           LEFT JOIN cc_object_catalog_entry AS e ON e.catalog_key=h.key"""
    )
    return await asyncio.to_thread(_decode_catalog_snapshot, rows)


def _decode_catalog_snapshot(rows: list[asyncpg.Record]) -> dict[str, dict[str, Any]]:
    """One entry at a time: a single large document would hold up every other thread."""
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        head = result.get(row["key"])
        if head is None:
            head = result[row["key"]] = {**json.loads(row["payload"]), "entries": {}}
        if row["entry"] is not None:
            head["entries"][row["entry"]] = json.loads(row["content"])
    return result


async def _write_objects(
    connection: asyncpg.Connection[Any],
    version: int,
    writes: list[tuple[ObjectKey, str | None, bool]],
) -> None:
    insertions: defaultdict[ObjectKind, list[tuple[Any, ...]]] = defaultdict(list)
    updates: defaultdict[ObjectKind, list[tuple[Any, ...]]] = defaultdict(list)
    deletions: defaultdict[ObjectKind, list[tuple[Any, ...]]] = defaultdict(list)
    for target, payload, existing in writes:
        key = (target.scope, target.key) if target.scope else (target.key,)
        if payload is None:
            deletions[target.kind].append(key)
        elif existing and target.kind != ObjectKind.CATALOG_ENTRY:
            updates[target.kind].append((version, payload, *key))
        else:
            insertions[target.kind].append((*key, version, payload))
    for kind, rows in updates.items():
        await connection.executemany(
            f"UPDATE {kind.table} SET row_version=$1,payload=$2 WHERE key=$3", rows
        )
    for kind, rows in deletions.items():
        predicate = "catalog_key=$1 AND key=$2" if kind == ObjectKind.CATALOG_ENTRY else "key=$1"
        await connection.executemany(f"DELETE FROM {kind.table} WHERE {predicate}", rows)
    for kind, rows in insertions.items():
        if kind == ObjectKind.CATALOG_ENTRY:
            if len(rows) >= 512:
                for batch in batched(rows, 2048):
                    catalogs, keys, versions, payloads = zip(*batch, strict=True)
                    await connection.execute(
                        "INSERT INTO cc_object_catalog_entry (catalog_key,key,row_version,payload) "
                        "SELECT c,k,v,p::jsonb FROM unnest($1::text[],$2::text[],$3::bigint[],$4::text[]) "
                        "AS input(c,k,v,p) ON CONFLICT (catalog_key,key) DO UPDATE "
                        "SET row_version=EXCLUDED.row_version,payload=EXCLUDED.payload",
                        catalogs,
                        keys,
                        versions,
                        payloads,
                    )
                continue
            statement = (
                f"INSERT INTO {kind.table} (catalog_key,key,row_version,payload)"
                " VALUES ($1,$2,$3,$4) ON CONFLICT (catalog_key,key) DO UPDATE"
            )
        else:
            # Only a new row needs a position: it follows every existing row.
            statement = (
                f"INSERT INTO {kind.table} (key,row_version,payload,position)"
                f" VALUES ($1,$2,$3,(SELECT COALESCE(max(position)+1,0) FROM {kind.table}))"
                " ON CONFLICT (key) DO UPDATE"
            )
        await connection.executemany(
            statement + " SET row_version=EXCLUDED.row_version,payload=EXCLUDED.payload", rows
        )


async def apply_object_changes(
    connection: asyncpg.Connection[Any],
    changes: list[ObjectChange],
    *,
    actor: dict[str, Any],
    now: datetime,
    read_versions: Mapping[ObjectKey, int | None] | None = None,
    expected_registry_version: int | None = None,
    catalog_states: tuple[tuple[str, dict[str, Any]], ...] = (),
    advance: bool = False,
) -> int:
    """Apply the sealed plan's row effects, leaving the outer commit to the writer."""
    if not connection.is_in_transaction():
        raise RuntimeError("object_changes_require_writer_transaction")
    write_versions = {change.target: change.expected_version for change in changes}
    if len(write_versions) != len(changes):
        raise ValueError("duplicate_object_change")
    expected = dict(read_versions or {})
    for target, version in write_versions.items():
        if expected.setdefault(target, version) != version:
            raise ValueError("inconsistent_object_plan_version")

    # The savepoint keeps the batch atomic if the caller converts a conflict to a receipt.
    async with connection.transaction():
        current = await connection.fetchval(
            "SELECT registry_version FROM cc_object_state WHERE singleton FOR UPDATE"
        )
        if not isinstance(current, int):
            raise RuntimeError("object_storage_not_initialized")
        if expected_registry_version is not None and expected_registry_version != current:
            raise ConfigurationConflict(expected_registry_version, current)
        rows = await require_object_versions(connection, expected)
        version = current + 1
        log = []
        writes = []
        actor_json = canonical(actor)
        for change in changes:
            target = change.target
            row = rows.get(target)
            before = None if row is None else canonical(row.payload)
            after = None if change.delete else canonical(change.payload)
            if before != after:
                writes.append((target, after, row is not None))
                log.append(
                    (
                        version,
                        target.kind.value,
                        target.scope,
                        target.key,
                        now,
                        actor_json,
                        before,
                        after,
                    )
                )
        if not log:
            if advance:
                await connection.execute(
                    "UPDATE cc_object_state SET registry_version=$1 WHERE singleton", version
                )
                return version
            return current
        await _write_objects(connection, version, writes)
        if catalog_states:
            await connection.executemany(
                "INSERT INTO cc_object_catalog_state (key,payload) VALUES ($1,$2)"
                " ON CONFLICT (key) DO UPDATE SET payload=EXCLUDED.payload",
                [(key, canonical(payload)) for key, payload in catalog_states],
            )
        if len(log) >= 512:
            for batch in batched(log, 2048):
                versions, kinds, scopes, keys, dates, actors, old, new = zip(*batch, strict=True)
                await connection.execute(
                    "INSERT INTO cc_object_change "
                    "(registry_version,kind,scope,key,changed_at,actor,before,after) "
                    "SELECT v,k,s,i,t,a::jsonb,b::jsonb,n::jsonb "
                    "FROM unnest($1::bigint[],$2::text[],$3::text[],$4::text[],"
                    "$5::timestamptz[],$6::text[],$7::text[],$8::text[]) AS input(v,k,s,i,t,a,b,n)",
                    versions,
                    kinds,
                    scopes,
                    keys,
                    dates,
                    actors,
                    old,
                    new,
                )
        else:
            await connection.executemany(
                "INSERT INTO cc_object_change"
                " (registry_version,kind,scope,key,changed_at,actor,before,after)"
                " VALUES ($1,$2,$3,$4,$5,$6,$7,$8)",
                log,
            )
        await connection.execute(
            "UPDATE cc_object_state SET registry_version=$1 WHERE singleton", version
        )
        return version


# A household saves a few objects at a time; only an imported title list writes thousands of
# rows at once. Those are counted, not listed, so every version keeps its place in the answer.
MOST_LISTED_ENTRIES = 500


async def read_adopted(connection: Any) -> dict[str, Any]:
    """Every configuration version since row storage, newest first, with what it changed.

    A reader gets an older configuration by undoing these changes one after another.
    """
    activations = await connection.fetch(
        "SELECT payload FROM registry_activation WHERE key::bigint > COALESCE("
        "(SELECT max(key::bigint) FROM registry_revision),0)"
    )
    rows = await connection.fetch(
        "SELECT registry_version,kind,scope,key,changed_at,actor,before,after,entries FROM ("
        " SELECT *,count(*) FILTER (WHERE kind='catalog_entry') OVER versions AS entries,"
        " row_number() OVER (PARTITION BY registry_version,kind ORDER BY scope,key) AS place"
        " FROM cc_object_change WINDOW versions AS (PARTITION BY registry_version)"
        ") AS changes WHERE kind<>'catalog_entry' OR entries<=$1 OR place=1"
        " ORDER BY registry_version,kind,scope,key",
        MOST_LISTED_ENTRIES,
    )
    catalogs = await connection.fetch(
        "SELECT key,payload->>'catalog_id' AS catalog_id,(payload->>'version')::int AS version"
        " FROM cc_object_catalog"
    )
    return await asyncio.to_thread(_adopted, rows, activations, catalogs)


def _adopted(
    rows: list[asyncpg.Record], activations: list[asyncpg.Record], catalogs: list[asyncpg.Record]
) -> dict[str, Any]:
    fields = {kind.value: name for name, kind, _ in COLLECTIONS}
    versions: dict[int, dict[str, Any]] = {}
    for record in activations:
        row = json.loads(record["payload"])
        versions[row["revision"]] = {
            "revision": row["revision"],
            "at": row["at"],
            "operation": row["operation"],
            **({"actor": row["actor"]} if "actor" in row else {}),
            **({"draft_id": row["draft_id"]} if "draft_id" in row else {}),
            "objects": [],
        }
    for row in rows:
        number = row["registry_version"]
        version = versions.setdefault(
            number, {"revision": number, "at": row["changed_at"].isoformat(), "objects": []}
        )
        version["actor"] = json.loads(row["actor"])
        if row["entries"]:
            version["entries"] = row["entries"]
        if row["kind"] == ObjectKind.CATALOG_ENTRY.value and row["entries"] > MOST_LISTED_ENTRIES:
            continue
        version["objects"].append(
            {
                "collection": fields.get(row["kind"], row["kind"]),
                "key": row["key"],
                **({"catalog": row["scope"]} if row["scope"] else {}),
                "before": None if row["before"] is None else json.loads(row["before"]),
                "after": None if row["after"] is None else json.loads(row["after"]),
            }
        )
    return {
        "collections": {name: list(key) for name, _, key in COLLECTIONS},
        "catalogs": {row["key"]: [row["catalog_id"], row["version"]] for row in catalogs},
        "versions": [versions[number] for number in sorted(versions, reverse=True)],
    }


async def adoption_of(connection: asyncpg.Connection[Any], version: int) -> dict[str, Any]:
    """When and by whom the active configuration was adopted; a restart must not forget it."""
    row = await connection.fetchrow(
        "SELECT changed_at,actor FROM cc_object_change WHERE registry_version=$1 LIMIT 1", version
    )
    if row is not None:
        return {"created_at": row["changed_at"].isoformat(), "actor": json.loads(row["actor"])}
    # A version that only changed tools has no rows of its own; its activation knows both.
    row = await connection.fetchrow(
        "SELECT COALESCE(a.payload->>'at', r.payload->>'created_at') AS at,"
        " a.payload->>'actor' AS actor FROM (SELECT $1::text AS key) AS wanted"
        " LEFT JOIN registry_activation a USING (key) LEFT JOIN registry_revision r USING (key)",
        str(version),
    )
    if row is None or not row["at"]:
        return {}
    return {
        "created_at": row["at"],
        **({"actor": json.loads(row["actor"])} if row["actor"] else {}),
    }


async def require_object_versions(
    connection: asyncpg.Connection[Any], expected: Mapping[ObjectKey, int | None]
) -> dict[ObjectKey, ObjectRow]:
    rows = await read_objects(connection, expected)
    for target, wanted in expected.items():
        row = rows.get(target)
        actual = row.version if row is not None else None
        if actual != wanted:
            raise ObjectConflict(target, wanted, actual)
    return rows


async def prune_object_changes(connection: asyncpg.Connection[Any], now: datetime) -> int:
    """Expire journal rows according to the configured retention period."""
    settings = await read_object(connection, ObjectKey(ObjectKind.SETTINGS, "settings"))
    if settings is None:
        raise ValueError("object_storage_settings_missing")
    days = settings.payload["change_retention_days"]
    if type(days) is not int or days < 0:
        raise ValueError("object_storage_retention_invalid")
    status = await connection.execute(
        "DELETE FROM cc_object_change WHERE changed_at < $1", now - timedelta(days=days)
    )
    return int(status.rsplit(" ", 1)[-1])
