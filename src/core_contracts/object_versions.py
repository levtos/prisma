"""Every saved version of a source, sensor profile, template or catalog, found by its key.

Rules on immutable versions ask for older ones. Before, each question unpacked every whole
configuration from the time before row storage, and missed what row storage saved and removed
since. The versions are collected once, beside the running app; the old documents stay.
"""

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

LOGGER = logging.getLogger(__name__)

OBJECT_VERSION_MIGRATION = 18
VERSION_TABLES = ("cc_object_version", "cc_object_version_progress")
VERSION_FUNCTION = "cc_keep_version"
SMALL_BYTES = 4 << 20


def _rows(field: str) -> str:
    return f"CASE WHEN jsonb_typeof(c->'{field}')='array' THEN c->'{field}' ELSE '[]' END"


_ENTRIES = f"""
    SELECT 'source' AS kind, s->>'source_id' AS key, revision, s AS payload
    FROM config, jsonb_array_elements({_rows("sources")}) AS s
    UNION ALL
    SELECT 'sensor_profile', concat(s->'sensor_profile'->>'id', ':',
                                    s->'sensor_profile'->>'version'), revision, s->'sensor_profile'
    FROM config, jsonb_array_elements({_rows("sources")}) AS s
    WHERE jsonb_typeof(s->'sensor_profile') = 'object'
    UNION ALL
    SELECT 'definition', concat(d->>'type_id', ':', d->>'type_version'), revision, d
    FROM config, jsonb_array_elements({_rows("definitions")}) AS d
    UNION ALL
    SELECT 'catalog', concat(d->>'catalog_id', ':', d->>'version'), revision, d
    FROM config, jsonb_array_elements({_rows("catalogs")}) AS d"""
_KEEP = f"""
INSERT INTO cc_object_version (kind, key, digest, revision, payload)
SELECT DISTINCT ON (kind, key, digest) kind, key, digest, revision, payload
FROM (SELECT *, md5(payload::text) AS digest FROM ({_ENTRIES}) AS entries WHERE key IS NOT NULL) AS found
ORDER BY kind, key, digest, revision DESC
ON CONFLICT DO NOTHING"""
# What row storage holds, and what its journal still knows of removed rows.
_ROWS = f"""
WITH saved AS (
    SELECT 'source' AS kind, row_version AS revision, payload FROM cc_object_source
    UNION ALL SELECT 'definition', row_version, payload FROM cc_object_definition
    UNION ALL
    SELECT kind, registry_version - (side = 1)::int, document
    FROM cc_object_change, LATERAL (VALUES (1, before), (2, after)) AS sides(side, document)
    WHERE kind IN ('source', 'definition') AND document IS NOT NULL
), config AS (
    SELECT revision, jsonb_build_object(kind || 's', jsonb_build_array(payload)) AS c FROM saved
){_KEEP}"""
_DOCUMENT = f"""
WITH config AS MATERIALIZED (
    SELECT $1::bigint AS revision, payload->'config' AS c FROM registry_revision
    WHERE key = $1::bigint::text
){_KEEP}"""


async def versions_complete(connection: Any) -> bool | None:
    """Whether every version is collected; None without the table."""
    if not await connection.fetchval("SELECT to_regclass('cc_object_version') IS NOT NULL"):
        return None
    return bool(await connection.fetchval("SELECT complete FROM cc_object_version_progress"))


async def collect_versions(
    connection: Any, pause: Callable[[], Awaitable[None]] | None = None
) -> None:
    """One document per step and transaction, so an interruption costs one document."""
    count = 0
    while True:
        async with connection.transaction():
            progress = await connection.fetchrow(
                "SELECT before,complete FROM cc_object_version_progress FOR UPDATE"
            )
            if progress["complete"]:
                return
            if progress["before"] is None:
                await connection.execute(_ROWS)
            revision = await connection.fetchval(
                "SELECT max(key::bigint) FROM registry_revision WHERE $1::bigint IS NULL"
                " OR key::bigint<$1",
                progress["before"],
            )
            if revision is not None:
                await connection.execute(_DOCUMENT, revision)
                count += 1
            await connection.execute(
                "UPDATE cc_object_version_progress SET before=$1,complete=$1::bigint IS NULL",
                revision,
            )
        if revision is None:
            LOGGER.info("object_versions_completed", extra={"rows": count})
            return
        if pause is not None:
            await pause()


async def collect_small(connection: Any) -> None:
    """New and small databases are complete before the first question."""
    if (
        await versions_complete(connection) is False
        and await connection.fetchval("SELECT pg_total_relation_size('registry_revision')")
        <= SMALL_BYTES
    ):
        await collect_versions(connection)


async def known_versions(connection: Any, kind: str, key: str) -> list[tuple[int, dict[str, Any]]]:
    """All known versions with the last revision that held them, oldest first."""
    rows = await connection.fetch(
        "SELECT revision,payload FROM cc_object_version WHERE kind=$1 AND key=$2"
        " ORDER BY revision,digest",
        kind,
        key,
    )
    return [(row["revision"], json.loads(row["payload"])) for row in rows]
