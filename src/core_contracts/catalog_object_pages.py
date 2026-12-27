"""One PostgreSQL statement for a managed catalog page and its match count."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import asyncpg


@dataclass(frozen=True)
class CatalogPageQuery:
    catalog: str
    query: str
    view: str
    after: str
    limit: int
    filters: dict[str, str]
    complete_classes: tuple[str, ...]


async def read_catalog_page(
    reader: asyncpg.Connection[Any] | asyncpg.Pool[Any], request: CatalogPageQuery
) -> dict[str, Any]:
    # Two constant query variants keep the expression indexes usable with cached plans.
    search_filter = (
        "AND public.cc_b38_catalog_grams(public.cc_b38_catalog_search(payload))"
        " @> public.cc_b38_catalog_grams($2)"
        if len(request.query) >= 3
        else ""
    )
    sighting_filter = (
        "AND public.cc_b38_catalog_sighting_grams(payload) @> public.cc_b38_catalog_grams($2)"
        if search_filter
        else ""
    )
    result = await reader.fetchrow(
        f"""WITH candidates AS (
            SELECT key FROM cc_object_catalog_entry WHERE catalog_key=$1 {search_filter}
            UNION
            SELECT payload->>'identity' FROM catalog_sighting
            WHERE payload->>'catalog'=$1 {sighting_filter}
        ), matched AS (
            SELECT c.key, visible.row, projected.entry, s.payload AS sighting, master.payload AS master_entry,
                   master_sighting.payload AS master_sighting, projected.master
            FROM candidates c
            LEFT JOIN cc_object_catalog_entry e ON e.catalog_key=$1 AND e.key=c.key
            LEFT JOIN catalog_sighting s ON s.key=$1 || ':' || c.key
            LEFT JOIN cc_object_catalog_state h ON h.key=$1
            CROSS JOIN LATERAL (
                SELECT CASE WHEN e.payload IS NOT NULL THEN e.payload
                    WHEN s.payload IS NOT NULL AND (
                        nullif(s.payload->>'master_key','') IS NOT NULL
                        OR s.payload->>'hierarchy_master'='true'
                        OR EXISTS (
                            SELECT FROM catalog_sighting child
                            WHERE child.payload->>'catalog'=$1
                              AND child.payload->>'master_key' IS NOT NULL
                              AND child.payload->>'master_identity'=c.key
                        )
                    ) THEN s.payload || jsonb_build_object(
                        'classification',NULL,'master_key',s.payload->>'master_key',
                        'master_identity',s.payload->>'master_identity','note','','tombstone',false
                    )
                END AS entry
            ) discovered
            CROSS JOIN LATERAL (
                SELECT discovered.entry,
                       CASE WHEN discovered.entry->>'tombstone'='false'
                            THEN discovered.entry->>'master_identity' END AS master
            ) projected
            LEFT JOIN cc_object_catalog_entry master ON master.catalog_key=$1 AND master.key=projected.master
            LEFT JOIN catalog_sighting master_sighting ON master_sighting.key=$1 || ':' || projected.master
            CROSS JOIN LATERAL (
                SELECT COALESCE(
                    CASE WHEN projected.entry->>'tombstone'='false'
                        THEN jsonb_build_object('identity',c.key) || projected.entry END,
                    s.payload || jsonb_build_object('classification',NULL,'master_key',NULL,
                                                    'display_name','','note','')
                ) || CASE WHEN s.payload IS NULL THEN '{{}}'::jsonb ELSE jsonb_build_object(
                    'first_seen',s.payload->'first_seen','last_seen',s.payload->'last_seen',
                    'seen_count',s.payload->'seen_count'
                ) END AS row
            ) visible
            CROSS JOIN LATERAL (
                SELECT CASE WHEN projected.entry->>'tombstone'='false'
                    THEN CASE WHEN projected.master IS NULL THEN projected.entry ELSE master.payload END
                END AS classification,
                h.payload->'scope_defaults'->(visible.row->>'scope') AS scoped,
                COALESCE(s.payload#>>'{{catalog_metadata,app_id}}',
                         projected.entry#>>'{{catalog_metadata,app_id}}',
                         master_sighting.payload#>>'{{catalog_metadata,app_id}}',
                         master.payload#>>'{{catalog_metadata,app_id}}',
                         CASE WHEN visible.row->>'signal_type'='app' THEN visible.row->>'key' END) AS app
            ) effective
            WHERE visible.row IS NOT NULL
              AND ($2='' OR strpos(public.cc_b38_catalog_search(visible.row),$2)>0)
              AND ($3='' OR visible.row->>'scope'=$3)
              AND ($4='' OR visible.row->>'media_type'=$4)
              AND ($5='' OR visible.row->>'signal_type'=$5)
              AND ($6<>'masters' OR projected.master IS NULL)
              AND ($6<>'unassigned' OR NOT COALESCE(
                   CASE WHEN cardinality($7::text[])>0
                        THEN (
                            COALESCE(effective.scoped->'device','{{}}'::jsonb)
                            || COALESCE(effective.scoped->'apps'->effective.app,'{{}}'::jsonb)
                            || COALESCE(master.payload->'class_values','{{}}'::jsonb)
                            || COALESCE(projected.entry->'class_values','{{}}'::jsonb)
                        ) ?& $7
                        ELSE effective.classification->>'classification' IS NOT NULL
                   END, false))
        ), page AS (
            SELECT * FROM matched WHERE key COLLATE "C" > $8 ORDER BY key COLLATE "C"
            LIMIT $9::int + 1
        )
        SELECT (SELECT count(*) FROM matched) AS total,
               (SELECT count(*) FROM page)>$9 AS has_more,
               COALESCE((SELECT jsonb_agg(to_jsonb(visible) ORDER BY key COLLATE "C")
                         FROM (SELECT * FROM page ORDER BY key COLLATE "C" LIMIT $9) visible),
                        '[]'::jsonb) AS items,
               COALESCE((SELECT (payload->>'revision')::bigint
                         FROM cc_object_catalog_state WHERE key=$1),0) AS content_revision,
               COALESCE((SELECT payload->'scope_defaults'
                         FROM cc_object_catalog_state WHERE key=$1),'{{}}'::jsonb) AS scope_defaults""",
        request.catalog,
        request.query,
        request.filters.get("scope", ""),
        request.filters.get("media_type", ""),
        request.filters.get("signal_type", ""),
        request.view,
        request.complete_classes,
        request.after,
        request.limit,
    )
    assert result is not None
    rows = json.loads(result["items"])
    return {
        "items": rows,
        "total": result["total"],
        "content_revision": result["content_revision"],
        "scope_defaults": json.loads(result["scope_defaults"]),
        "next_cursor": rows[-1]["key"] if result["has_more"] else None,
    }
