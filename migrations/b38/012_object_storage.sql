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
CREATE INDEX cc_object_discovered_master
    ON catalog_sighting ((payload->>'catalog'), (payload->>'master_identity'))
    WHERE payload->>'master_key' IS NOT NULL;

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
