-- The live application switches to this schema with the b38 cutover.
CREATE TABLE cc_object_state (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    registry_version bigint NOT NULL CHECK (registry_version >= 0)
);

DO $$
DECLARE
    kind text;
BEGIN
    FOREACH kind IN ARRAY ARRAY[
        'contract', 'source', 'binding', 'dependency', 'catalog', 'catalog_class',
        'sensor_kind', 'freshness_template', 'definition', 'context_producer', 'settings'
    ] LOOP
        EXECUTE format(
            'CREATE TABLE %I (
                key text PRIMARY KEY,
                row_version bigint NOT NULL CHECK (row_version >= 0),
                position integer NOT NULL DEFAULT 0 CHECK (position >= 0),
                payload jsonb NOT NULL
            )', 'cc_object_' || kind
        );
    END LOOP;
END
$$;

CREATE TABLE cc_object_catalog_state (
    key text PRIMARY KEY,
    payload jsonb NOT NULL
);

CREATE TABLE cc_object_catalog_entry (
    catalog_key text NOT NULL,
    key text NOT NULL,
    row_version bigint NOT NULL CHECK (row_version >= 0),
    payload jsonb NOT NULL,
    PRIMARY KEY (catalog_key, key)
);
CREATE INDEX cc_object_catalog_master
    ON cc_object_catalog_entry (catalog_key, (payload->>'master_identity'))
    WHERE payload->>'master_identity' IS NOT NULL;
-- Classes stay open-ended: entry values live in the JSON field class_values, and
-- searching or cascading a value uses this index instead of a schema change.
CREATE INDEX cc_object_catalog_class_values
    ON cc_object_catalog_entry USING gin ((payload->'class_values'));
CREATE INDEX cc_object_discovered_master
    ON catalog_sighting ((payload->>'catalog'), (payload->>'master_identity'))
    WHERE payload->>'master_key' IS NOT NULL;

DO $$
DECLARE
    search_collation text;
BEGIN
    SELECT collname INTO search_collation
    FROM pg_catalog.pg_collation
    WHERE collnamespace = 'pg_catalog'::regnamespace
      AND collname IN ('und-x-icu', 'pg_c_utf8', 'C.utf8', 'C.UTF-8')
      AND (collencoding = -1 OR collencoding = pg_char_to_encoding(getdatabaseencoding()))
    ORDER BY array_position(ARRAY['und-x-icu', 'pg_c_utf8', 'C.utf8', 'C.UTF-8'], collname::text)
    LIMIT 1;

    EXECUTE format($create$
        CREATE FUNCTION public.cc_b38_catalog_search(document jsonb) RETURNS text
            LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
        AS $body$
            SELECT btrim(regexp_replace(translate(lower(translate(concat_ws(' ',
                document->>'key', document->>'display_name',
                (SELECT string_agg(value, ' ' ORDER BY length(key), key)
                 FROM jsonb_each_text(CASE WHEN jsonb_typeof(document->'display_metadata') = 'object'
                                           THEN document->'display_metadata' ELSE '{}'::jsonb END))
            ), 'ÄÖÜẞ', 'äöüß') COLLATE pg_catalog.%I), '_-', '  '), '[[:space:]]+', ' ', 'g'))
        $body$
    $create$, coalesce(search_collation, 'default'));
END
$$;

CREATE FUNCTION public.cc_b38_catalog_grams(normalized text) RETURNS text[]
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
AS $$
    SELECT ARRAY(SELECT DISTINCT substr(normalized, pos, 3)
                 FROM generate_series(1, length(normalized) - 2) AS positions(pos))
$$;

CREATE INDEX cc_object_catalog_search_terms
    ON cc_object_catalog_entry USING gin (
        public.cc_b38_catalog_grams(public.cc_b38_catalog_search(payload))
    );
CREATE FUNCTION public.cc_b38_catalog_sighting_grams(document jsonb) RETURNS text[]
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
AS $$
    SELECT public.cc_b38_catalog_grams(public.cc_b38_catalog_search(document))
        || public.cc_b38_catalog_grams(public.cc_b38_catalog_search(document - 'display_name'))
$$;
CREATE INDEX cc_object_sighting_search_terms
    ON catalog_sighting USING gin (public.cc_b38_catalog_sighting_grams(payload));
CREATE INDEX cc_object_sighting_catalog_identity
    ON catalog_sighting ((payload->>'catalog'), (payload->>'identity'));

CREATE TABLE cc_object_change (
    registry_version bigint NOT NULL,
    kind text NOT NULL,
    scope text NOT NULL,
    key text NOT NULL,
    changed_at timestamptz NOT NULL,
    actor jsonb NOT NULL,
    before jsonb,
    after jsonb,
    PRIMARY KEY (registry_version, kind, scope, key)
);
CREATE INDEX cc_object_change_expiry ON cc_object_change (changed_at);
