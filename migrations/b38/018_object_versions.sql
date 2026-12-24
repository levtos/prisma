-- Additive and immediate whatever the stock: this file reads, changes and removes no row.
-- Every version of a source, sensor profile, template or catalog that was ever saved, once.
-- object_versions.py collects those of the documents from before row storage beside the
-- running app; the triggers keep each new one. ``revision`` is the last known to hold it.
CREATE TABLE cc_object_version (
    kind text NOT NULL,
    key text NOT NULL,
    digest text NOT NULL,
    revision bigint NOT NULL,
    payload jsonb NOT NULL,
    PRIMARY KEY (kind, key, digest)
);

-- Documents are read from the newest to the oldest; ``before`` is the next one's bound.
CREATE TABLE cc_object_version_progress (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    before bigint,
    complete boolean NOT NULL DEFAULT false
);
INSERT INTO cc_object_version_progress DEFAULT VALUES;

CREATE FUNCTION public.cc_keep_version() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO cc_object_version AS known (kind, key, digest, revision, payload)
    SELECT kind, key, md5(payload::text), NEW.row_version, payload FROM (
        SELECT 'source' AS kind, NEW.payload->>'source_id' AS key, NEW.payload AS payload
        WHERE TG_TABLE_NAME = 'cc_object_source'
        UNION ALL
        SELECT 'sensor_profile', concat(NEW.payload->'sensor_profile'->>'id', ':',
                                        NEW.payload->'sensor_profile'->>'version'),
               NEW.payload->'sensor_profile'
        WHERE TG_TABLE_NAME = 'cc_object_source'
          AND jsonb_typeof(NEW.payload->'sensor_profile') = 'object'
        UNION ALL
        SELECT 'definition', concat(NEW.payload->>'type_id', ':', NEW.payload->>'type_version'),
               NEW.payload
        WHERE TG_TABLE_NAME = 'cc_object_definition'
    ) AS saved
    ON CONFLICT (kind, key, digest) DO UPDATE SET revision = EXCLUDED.revision
    WHERE known.revision < EXCLUDED.revision;
    RETURN NULL;
END
$$;
CREATE TRIGGER cc_object_source_version AFTER INSERT OR UPDATE ON cc_object_source
    FOR EACH ROW EXECUTE FUNCTION public.cc_keep_version();
CREATE TRIGGER cc_object_definition_version AFTER INSERT OR UPDATE ON cc_object_definition
    FOR EACH ROW EXECUTE FUNCTION public.cc_keep_version();
