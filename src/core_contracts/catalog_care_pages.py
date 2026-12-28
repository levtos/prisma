"""The catalog care list keeps selection, family grouping and facets in PostgreSQL."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import asyncpg

from .model import canonical


@dataclass(frozen=True)
class CarePageQuery:
    catalogs: list[dict[str, Any]]
    filters: dict[str, str]
    search: str
    view: str
    order: str
    variants_first: bool
    grouped: bool
    offset: int
    limit: int
    version_pattern: str
    master: str = ""
    queue: bool = False


async def read_care_page(
    reader: asyncpg.Connection[Any] | asyncpg.Pool[Any], request: CarePageQuery
) -> dict[str, Any]:
    # The catalog definitions are a bounded input, one record per requested catalog version.
    result = await reader.fetchval(
        r"""
        WITH definitions AS (
            SELECT * FROM jsonb_to_recordset($1::jsonb) AS d(
                scope text, catalog_id text, version integer, defaults jsonb, light_looks jsonb,
                dimension text, audio boolean, legacy jsonb, unassigned text
            )
        ), identities AS (
            SELECT e.catalog_key AS scope, e.key FROM cc_object_catalog_entry e
                JOIN definitions d ON d.scope=e.catalog_key
            UNION
            SELECT s.payload->>'catalog', s.payload->>'identity' FROM catalog_sighting s
                JOIN definitions d ON d.scope=s.payload->>'catalog'
        ), visible AS (
            SELECT ids.scope, ids.key, d.catalog_id, d.version, d.defaults, d.light_looks,
                   d.dimension, d.audio, d.legacy, d.unassigned,
                   COALESCE(e.payload, '{}'::jsonb) AS stored,
                   COALESCE(s.payload, '{}'::jsonb) AS sighting,
                   CASE WHEN e.payload->>'tombstone' IS DISTINCT FROM 'true'
                        THEN CASE WHEN e.payload ? 'master_key' THEN e.payload->>'master_identity'
                                  ELSE s.payload->>'master_identity' END
                   END AS master,
                   h.payload->'scope_defaults'->COALESCE(e.payload->>'scope',s.payload->>'scope')
                       AS scope_defaults,
                   COALESCE(e.payload->>'hidden_at','') AS hidden_at,
                   COALESCE(e.payload->>'reviewed_at','') AS reviewed_at,
                   COALESCE((h.payload->>'revision')::int,0) AS revision,
                   COALESCE(NULLIF(e.payload->>'display_name',''), NULLIF(s.payload->>'display_name',''),
                            e.payload#>>'{tc_metadata,app_name}', '') AS display_name
            FROM identities ids
            JOIN definitions d USING (scope)
            LEFT JOIN cc_object_catalog_entry e ON e.catalog_key=ids.scope AND e.key=ids.key
            LEFT JOIN catalog_sighting s ON s.key=ids.scope || ':' || ids.key
            LEFT JOIN cc_object_catalog_state h ON h.key=ids.scope
            WHERE (e.payload->>'tombstone' IS DISTINCT FROM 'true'
                    OR s.payload->>'after_removal'='true')
              AND e.payload->>'deleted' IS DISTINCT FROM 'true'
              AND e.payload#>>'{tc_metadata,is_alias}' IS DISTINCT FROM 'true'
        ), labeled AS (
            SELECT r.*, r.defaults || picked.device || picked.app || picked.parent || picked.own
                       AS effective_values,
                   picked.own AS own_values, picked.parent AS parent_values,
                   picked.app AS app_values, picked.device AS device_values,
                   CASE WHEN r.hidden_at<>'' THEN 'hidden'
                        WHEN r.reviewed_at<>'' OR m.reviewed_at<>'' OR m.hidden_at<>''
                          THEN 'reviewed'
                        ELSE 'open' END AS review_status,
                   CASE WHEN r.defaults<>'{}'::jsonb THEN
                        (picked.device || picked.app || picked.parent || picked.own)
                        ?& ARRAY(SELECT jsonb_object_keys(r.defaults))
                        ELSE picked.entry->>'classification' IS NOT NULL END AS complete,
                   COALESCE(r.sighting->'catalog_metadata', r.stored->'catalog_metadata') AS reported,
                   NULLIF(COALESCE(r.sighting->'catalog_metadata', r.stored->'catalog_metadata', '{}')
                       || jsonb_strip_nulls(jsonb_build_object(
                              'media_season', r.stored->'season_override',
                              'media_episode', r.stored->'episode_override')), '{}') AS metadata,
                   m.display_name AS parent_name,
                   COALESCE(r.stored->>'media_kind_override', m.stored->>'media_kind_override',
                            r.sighting#>>'{catalog_metadata,media_kind}',
                            r.stored#>>'{catalog_metadata,media_kind}',
                            m.sighting#>>'{catalog_metadata,media_kind}',
                            m.stored#>>'{catalog_metadata,media_kind}',
                            r.evident,
                            CASE WHEN COALESCE(r.stored->>'signal_type',r.sighting->>'signal_type')='title'
                                    AND COALESCE(r.stored->>'media_type',r.sighting->>'media_type')
                                            IN ('music','music_video','radio','game')
                                 THEN COALESCE(r.stored->>'media_type',r.sighting->>'media_type')
                            END,'unknown') AS media_kind,
                   CASE WHEN r.stored ? 'media_kind_override' THEN 'explicit'
                        WHEN m.stored ? 'media_kind_override' THEN 'inherited'
                        WHEN COALESCE(r.sighting#>>'{catalog_metadata,media_kind}',
                                      r.stored#>>'{catalog_metadata,media_kind}') IS NOT NULL THEN 'source'
                        WHEN COALESCE(m.sighting#>>'{catalog_metadata,media_kind}',
                                      m.stored#>>'{catalog_metadata,media_kind}') IS NOT NULL THEN 'inherited'
                        WHEN r.evident IS NOT NULL THEN 'source'
                        WHEN COALESCE(r.stored->>'signal_type',r.sighting->>'signal_type')='title'
                             AND COALESCE(r.stored->>'media_type',r.sighting->>'media_type')
                                     IN ('music','music_video','radio','game') THEN 'source'
                        ELSE 'unknown' END AS media_kind_origin,
                   COALESCE(r.sighting->>'last_seen', r.stored#>>'{tc_metadata,telemetry,last_seen}') AS last_seen,
                   COALESCE(r.sighting->>'first_seen', r.stored#>>'{tc_metadata,telemetry,first_seen}') AS first_seen,
                   COALESCE((r.sighting->>'seen_count')::bigint,
                            (r.stored#>>'{tc_metadata,telemetry,seen_count}')::bigint,0) AS seen_count,
                   COALESCE(r.stored->>'key', r.sighting->>'key') AS raw_key
            FROM (SELECT r.*, CASE WHEN COALESCE(r.stored->>'signal_type',r.sighting->>'signal_type')<>'title' THEN NULL
                                 WHEN COALESCE(r.sighting#>>'{catalog_metadata,live_tv}',
                                               r.stored#>>'{catalog_metadata,live_tv}')='true' THEN 'live_tv'
                                 WHEN COALESCE(r.sighting#>>'{catalog_metadata,app_id}',
                                               r.stored#>>'{catalog_metadata,app_id}')
                                      IN ('com.google.ios.youtube','com.google.android.youtube.tv',
                                          'youtube.leanback.v4') THEN 'youtube_video'
                                 WHEN COALESCE(r.sighting#>>'{catalog_metadata,media_season}',
                                               r.stored#>>'{catalog_metadata,media_season}') IS NOT NULL
                                      AND COALESCE(r.sighting#>>'{catalog_metadata,media_episode}',
                                               r.stored#>>'{catalog_metadata,media_episode}') IS NOT NULL
                                      OR COALESCE(r.sighting#>>'{catalog_metadata,media_series_title}',
                                               r.stored#>>'{catalog_metadata,media_series_title}','')<>''
                                   THEN 'series'
                            END AS evident
                  FROM visible r) r
            LEFT JOIN visible m ON m.scope=r.scope AND m.key=r.master
            CROSS JOIN LATERAL (
                SELECT COALESCE(r.stored->'class_values','{}'::jsonb) AS own,
                       COALESCE(m.stored->'class_values','{}'::jsonb) AS parent,
                       COALESCE(r.scope_defaults->'device','{}'::jsonb) AS device,
                       COALESCE(r.scope_defaults->'apps'->COALESCE(
                           r.sighting#>>'{catalog_metadata,app_id}',
                           r.stored#>>'{catalog_metadata,app_id}',
                           m.sighting#>>'{catalog_metadata,app_id}',
                           m.stored#>>'{catalog_metadata,app_id}',
                           CASE WHEN COALESCE(r.stored->>'signal_type',r.sighting->>'signal_type')='app'
                                THEN COALESCE(r.stored->>'key',r.sighting->>'key') END
                       ),'{}'::jsonb) AS app
            ) raw
            CROSS JOIN LATERAL (
                SELECT CASE WHEN r.master IS NULL THEN r.stored ELSE m.stored END AS entry,
                       CASE WHEN r.light_looks ? (raw.own->>'light_look') THEN raw.own
                            ELSE raw.own-'light_look' END AS own,
                       CASE WHEN r.light_looks ? (raw.parent->>'light_look') THEN raw.parent
                            ELSE raw.parent-'light_look' END AS parent,
                       CASE WHEN r.light_looks ? (raw.device->>'light_look') THEN raw.device
                            ELSE raw.device-'light_look' END AS device,
                       CASE WHEN r.light_looks ? (raw.app->>'light_look') THEN raw.app
                            ELSE raw.app-'light_look' END AS app
            ) picked
        ), rows AS (
            SELECT r.*,
                   COALESCE(r.stored#>>'{app_override,app_id}', r.reported->>'app_id', CASE
                       WHEN COALESCE(r.stored->>'signal_type',r.sighting->>'signal_type')='title'
                            AND r.media_kind IN ('music','radio')
                       THEN CASE WHEN r.sighting->>'played_via'='airplay' THEN 'airplay'
                                 ELSE 'music_assistant' END END) AS shown_app_id,
                   COALESCE(r.stored#>>'{app_override,app_name}', r.reported->>'app_name', CASE
                       WHEN COALESCE(r.stored->>'signal_type',r.sighting->>'signal_type')='title'
                            AND r.media_kind IN ('music','radio')
                       THEN CASE WHEN r.sighting->>'played_via'='airplay' THEN 'AirPlay'
                                 ELSE 'Music Assistant' END END) AS shown_app_name,
                   CASE WHEN r.dimension<>'' THEN
                            COALESCE(r.legacy->>(r.effective_values->>r.dimension),r.unassigned)
                        WHEN r.audio THEN COALESCE(r.legacy->>(CASE
                            WHEN (r.effective_values->>'damped')::boolean THEN 'mute'
                            WHEN (r.effective_values->>'volume_offset')::int>0 THEN 'boost'
                            WHEN (r.effective_values->>'volume_offset')::int<0 THEN 'quieter'
                            ELSE 'normal' END),r.unassigned)
                        ELSE COALESCE(picked.entry->>'classification',r.unassigned)
                   END AS classification,
                   CASE WHEN r.master IS NULL AND r.review_status<>'hidden' THEN
                        jsonb_build_array(
                            COALESCE(r.stored->>'scope',r.sighting->>'scope'),
                            COALESCE(r.stored->>'media_type',r.sighting->>'media_type'),
                            COALESCE(r.stored->>'signal_type',r.sighting->>'signal_type'),
                            public.cc_b38_catalog_search(jsonb_build_object('key',
                                regexp_replace(COALESCE(r.stored#>>'{tc_metadata,artist}',
                                    r.stored#>>'{display_metadata,artist}',r.sighting#>>'{display_metadata,artist}',
                                    CASE WHEN strpos(r.raw_key,' - ')>0 THEN split_part(r.raw_key,' - ',1) END,''),
                                    '\s+(?:feat\.?|ft\.?|featuring)\s+.*$','','i'))),
                            public.cc_b38_catalog_search(jsonb_build_object('key',
                                regexp_replace(COALESCE(r.stored#>>'{tc_metadata,title}',
                                    r.stored#>>'{display_metadata,title}',r.sighting#>>'{display_metadata,title}',
                                    CASE WHEN strpos(r.raw_key,' - ')>0
                                        THEN substr(r.raw_key,strpos(r.raw_key,' - ')+3) END,r.raw_key),
                                    $10,' ','gi')))
                        ) END AS cluster
            FROM labeled r
            LEFT JOIN visible m ON m.scope=r.scope AND m.key=r.master
            CROSS JOIN LATERAL (
                SELECT CASE WHEN r.master IS NULL THEN r.stored ELSE m.stored END AS entry
            ) picked
        ), families AS (
            SELECT scope, COALESCE(master,key) AS root, count(master) AS variants,
                   sum(seen_count) FILTER (WHERE counted) AS family_seen,
                   max(last_seen::timestamptz) FILTER (WHERE counted) AS family_latest
            FROM (SELECT *, master IS NULL OR media_kind NOT IN ('trailer','bonus') AS counted
                  FROM rows) rows
            GROUP BY scope, COALESCE(master,key)
        ), decorated AS (
            SELECT rows.*, COALESCE(f.variants,0) AS variants, f.family_seen, f.family_latest,
                   CASE WHEN cluster IS NOT NULL THEN
                        count(*) OVER (PARTITION BY rows.scope, rows.cluster)>1 ELSE false END AS candidate,
                   COALESCE(stored->>'scope',sighting->>'scope') AS entry_scope,
                   COALESCE(stored->>'media_type',sighting->>'media_type') AS media_type,
                   COALESCE(stored->>'signal_type',sighting->>'signal_type') AS signal_type
            FROM rows LEFT JOIN families f ON f.scope=rows.scope AND f.root=rows.key
        ), matches AS (
            SELECT d.*
            FROM decorated d
            CROSS JOIN (SELECT $2::jsonb AS f) filter
            WHERE ($3='' OR strpos(public.cc_b38_catalog_search(d.stored || d.sighting ||
                       jsonb_build_object('key',d.raw_key,'display_name',d.display_name)), $3)>0
                       OR strpos(public.cc_b38_catalog_search(jsonb_build_object('display_name',
                           COALESCE(d.metadata->>'media_series_title',d.parent_name,''))), $3)>0)
                AND ($4 NOT IN ('open','reviewed','hidden') OR review_status=$4)
                AND ($4<>'unassigned' OR NOT complete)
                AND ($4<>'masters' OR master IS NOT NULL OR variants>0)
                AND ($11='' OR master=$11)
                AND (COALESCE(f->>'scope','')='' OR entry_scope=f->>'scope')
                AND (COALESCE(f->>'media_type','')='' OR media_type=f->>'media_type')
                AND (COALESCE(f->>'media_kind','')='' OR media_kind=ANY(string_to_array(f->>'media_kind',',')))
                AND (f->>'library' IS DISTINCT FROM 'true' OR review_status<>'hidden')
                AND (COALESCE(f->>'signal_type','')='' OR signal_type=f->>'signal_type')
                AND (COALESCE(f->>'app','')='' OR shown_app_id=f->>'app')
                AND (COALESCE(f->>'sender','')='' OR metadata->>'sender'=f->>'sender')
                AND (COALESCE(f->>'live_tv','')='' OR COALESCE(metadata->>'live_tv','false')=f->>'live_tv')
                AND (COALESCE(f->>'context','')='' OR EXISTS (
                    SELECT FROM jsonb_array_elements(COALESCE(stored#>'{tc_metadata,contexts}','[]')) AS c
                    WHERE c->>'context'=f->>'context'
                       OR jsonb_build_array(c->>'context',COALESCE(c->>'source_app',''))=
                          CASE WHEN f->>'context' LIKE '[%' THEN (f->>'context')::jsonb END))
                AND (f->>'structure' IS DISTINCT FROM 'variants' OR master IS NOT NULL)
                AND (f->>'structure' IS DISTINCT FROM 'masters' OR variants>0)
                AND (COALESCE(f->>'classification','')='' OR
                     (f->>'classification'='__unassigned__' AND NOT complete) OR
                     f->>'classification'=classification)
                AND (COALESCE(f->>'class_key','')='' OR COALESCE(f->>'class_value','')=''
                     OR effective_values->(f->>'class_key')=NULLIF(f->>'class_value','')::jsonb)
        ), ranked AS (
            SELECT m.*, row_number() OVER (ORDER BY
                ($6::bool AND candidate) DESC,
                CASE WHEN $5='newest' THEN COALESCE(family_latest,last_seen::timestamptz) END DESC NULLS LAST,
                CASE WHEN $5='oldest' THEN COALESCE(family_latest,last_seen::timestamptz) END ASC NULLS FIRST,
                CASE WHEN $5='title' THEN public.cc_b38_catalog_search(
                     jsonb_build_object('key',COALESCE(NULLIF(display_name,''),raw_key))) END COLLATE "C",
                CASE WHEN $5='classification' THEN classification END COLLATE "C",
                CASE WHEN $5='series' AND jsonb_typeof(metadata->'media_season')='number'
                     THEN (metadata->>'media_season')::numeric END NULLS LAST,
                CASE WHEN $5='series' AND jsonb_typeof(metadata->'media_episode')='number'
                     THEN (metadata->>'media_episode')::numeric END NULLS LAST,
                CASE WHEN $5 LIKE 'class:%' THEN effective_values->substr($5,7) END NULLS LAST,
                catalog_id COLLATE "C",version,key COLLATE "C"
            ) AS position
            FROM matches m
        ), groups AS (
            SELECT scope, CASE WHEN $7 THEN COALESCE(master,key) ELSE key END AS key,
                   min(position) AS position, count(master) AS matching_variants,
                   bool_or(master IS NULL) AS root_matches
            FROM ranked GROUP BY scope, CASE WHEN $7 THEN COALESCE(master,key) ELSE key END
        ), page AS (
            SELECT * FROM groups ORDER BY position OFFSET $8 LIMIT $9
        ), queue_groups AS (
            SELECT scope, cluster, count(*) AS size FROM matches
            WHERE $12 AND candidate AND cluster IS NOT NULL
            GROUP BY scope,cluster HAVING count(*) BETWEEN 2 AND 128
            ORDER BY size DESC,scope,cluster LIMIT 25
        ), returned AS (
            SELECT scope,key,position,root_matches,matching_variants FROM page WHERE NOT $12
            UNION ALL
            SELECT scope,key,NULL,true,0 FROM decorated
            WHERE $11<>'' AND (key=$11 OR key IN (SELECT master FROM decorated WHERE key=$11))
            UNION ALL
            SELECT m.scope,m.key,NULL,true,0 FROM matches m
                JOIN queue_groups g ON g.scope=m.scope AND g.cluster=m.cluster
        ), payloads AS (
            SELECT returned.position,d.scope,d.cluster,d.variants,d.seen_count,d.first_seen,d.key,
                d.sighting || d.stored || jsonb_build_object(
                'identity',d.key,'key',d.raw_key,'catalog_id',d.catalog_id,'definition_version',d.version,
                'content_revision',d.revision,'display_name',d.display_name,
                'note',COALESCE(d.stored->>'note',''),'master_identity',d.master,
                'master_key',COALESCE(d.stored->>'master_key',d.sighting->>'master_key'),
                'first_seen',d.first_seen,'last_seen',d.last_seen,'seen_count',d.seen_count,
                'local_sightings',NULLIF(jsonb_strip_nulls(jsonb_build_object(
                    'first_seen',d.sighting->>'first_seen','last_seen',d.sighting->>'last_seen',
                    'seen_count',d.sighting->'seen_count')),'{}'::jsonb),
                'catalog_metadata',d.metadata,
                'shown_app_id',d.shown_app_id,'shown_app_name',d.shown_app_name,
                'media_kind',d.media_kind,'media_kind_origin',d.media_kind_origin,
                'display_metadata',COALESCE(d.stored->'display_metadata',d.sighting->'display_metadata'),
                'effective_classification',d.classification,'complete',d.complete,
                'effective_class_values',d.effective_values,
                'class_origins',COALESCE((SELECT jsonb_object_agg(name,CASE
                    WHEN d.own_values ? name THEN 'explicit' WHEN d.parent_values ? name THEN 'inherited'
                    WHEN d.app_values ? name THEN 'app' WHEN d.device_values ? name THEN 'device'
                    ELSE 'default' END)
                    FROM jsonb_object_keys(d.defaults) AS class(name)),'{}'::jsonb),
                'unavailable_class_values',CASE WHEN d.stored->'class_values' ? 'light_look'
                    AND NOT d.own_values ? 'light_look' THEN jsonb_build_object(
                        'light_look',d.stored#>'{class_values,light_look}') ELSE '{}'::jsonb END,
                'candidate',d.candidate,'cluster_key',d.cluster,'review_status',d.review_status,
                'variant_count',d.variants,'family_seen_count',d.family_seen,'family_last_seen',d.family_latest,
                'matches_filter',returned.root_matches,'matching_variant_count',returned.matching_variants
            ) AS item
            FROM returned JOIN decorated d USING (scope,key)
        ), queue_payloads AS (
            SELECT jsonb_agg(item ORDER BY (variants>0) DESC, seen_count DESC, first_seen, key) AS members
            FROM payloads WHERE $12 GROUP BY scope,cluster
            ORDER BY count(*) DESC,scope,cluster
        )
        SELECT jsonb_build_object(
            'items',COALESCE((SELECT jsonb_agg(item ORDER BY position) FROM payloads WHERE position IS NOT NULL),'[]'),
            'related',COALESCE((SELECT jsonb_object_agg(key,item) FROM payloads WHERE position IS NULL AND NOT $12),'{}'),
            'groups',COALESCE((SELECT jsonb_agg(jsonb_build_object('members',members,'master',members->0->>'identity'))
                              FROM queue_payloads),'[]'),
            'total',(SELECT count(*) FROM groups),
            'matching_entries',(SELECT count(*) FROM matches),
            'title_counts',COALESCE((SELECT jsonb_object_agg(media_kind,n)
                FROM (SELECT media_kind,count(*) AS n FROM decorated
                      WHERE $2::jsonb->>'library'='true' AND signal_type='title' AND review_status<>'hidden' GROUP BY media_kind) counts),'{}'),
            'title_scopes',COALESCE((SELECT jsonb_agg(jsonb_build_object(
                    'catalog_id',catalog_id,'definition_version',version,'scope',entry_scope,
                    'app',app,'app_name',app_name,'count',n))
                FROM (SELECT catalog_id,version,entry_scope,metadata->>'app_id' AS app,
                             max(metadata->>'app_name') AS app_name,count(*) AS n
                      FROM decorated WHERE $2::jsonb->>'library'='true' AND signal_type='title' AND review_status<>'hidden'
                      GROUP BY catalog_id,version,entry_scope,metadata->>'app_id') scopes),'[]'),
            'catalog_counts',COALESCE((SELECT jsonb_object_agg(scope,n)
                FROM (SELECT scope,count(*) AS n FROM visible GROUP BY scope) counts),'{}'),
            'content_revision',COALESCE((SELECT max(revision) FROM visible),0),
            'filter_values',jsonb_build_object(
                'scope',COALESCE((SELECT jsonb_agg(DISTINCT entry_scope) FROM decorated),'[]'),
                'media_type',COALESCE((SELECT jsonb_agg(DISTINCT media_type) FROM decorated),'[]'),
                'signal_type',COALESCE((SELECT jsonb_agg(DISTINCT signal_type) FROM decorated),'[]'),
                'app',COALESCE((SELECT jsonb_agg(DISTINCT shown_app_id) FROM decorated
                                WHERE shown_app_id IS NOT NULL),'[]'),
                'sender',COALESCE((SELECT jsonb_agg(DISTINCT metadata->>'sender') FROM decorated
                                   WHERE metadata->>'sender' IS NOT NULL),'[]')
            ),
            'app_labels',COALESCE((SELECT jsonb_object_agg(shown_app_id,shown_app_name)
                FROM decorated WHERE shown_app_id IS NOT NULL),'{}'),
            'contexts',COALESCE((SELECT jsonb_agg(DISTINCT jsonb_build_array(
                c->>'context',COALESCE(c->>'source_app','')))
                FROM decorated, jsonb_array_elements(COALESCE(stored#>'{tc_metadata,contexts}','[]')) AS c),'[]')
        )
        """,
        canonical(request.catalogs),
        canonical(request.filters),
        request.search,
        request.view,
        request.order,
        request.variants_first,
        request.grouped,
        request.offset,
        request.limit,
        request.version_pattern,
        request.master,
        request.queue,
    )
    page: dict[str, Any] = json.loads(result)
    return page
