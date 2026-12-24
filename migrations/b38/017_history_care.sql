-- Additive: nothing here reads, changes or removes stored history. The clean-up and the
-- daily values only start when the owner asks for them.

-- What an answer means to a reader, as one comparable value. Same rule as history_rows.py:
-- evidence and times may differ, status, value, quality and reasons may not.
CREATE FUNCTION public.cc_history_meaning(document jsonb) RETURNS bytea
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
AS $$
    SELECT sha256(convert_to(jsonb_build_array(
        document - ARRAY['computed_at', 'published_at', 'publication_seq', 'fields',
                         'evaluation', 'state_machine'],
        (SELECT jsonb_object_agg(name, jsonb_build_array(
                    field->'status', field->'value', field->'quality', field->'reasons'))
         FROM jsonb_each(CASE WHEN jsonb_typeof(document->'fields') = 'object'
                              THEN document->'fields' ELSE '{}'::jsonb END) AS entries(name, field)),
        CASE WHEN jsonb_typeof(document->'state_machine') = 'object'
             THEN (document->'state_machine') - 'evidence' END
    )::text, 'UTF8'))
$$;

-- Copies new rows into the table that is about to replace this one. A confirmation brings
-- the full row it needs along, whatever the clean-up decides about that row.
CREATE FUNCTION public.cc_mirror_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_TABLE_NAME = 'contract_confirmation' THEN
        INSERT INTO cc_new_contract_state_history SELECT * FROM contract_state_history
        WHERE key = NEW.base || ':' || NEW.contract_id ON CONFLICT DO NOTHING;
    END IF;
    EXECUTE format('INSERT INTO %I SELECT ($1).* ON CONFLICT DO NOTHING',
                   'cc_new_' || TG_TABLE_NAME) USING NEW;
    RETURN NULL;
END
$$;

-- A full row cannot go while a confirmation still needs it, whoever deletes. The first
-- confirmation after a full row names it, if any does.
CREATE FUNCTION public.cc_keep_confirmed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (OLD.payload->>'publication_seq')::bigint = (
        SELECT base FROM contract_confirmation
        WHERE contract_id = OLD.payload->>'contract_id'
          AND publication_seq > (OLD.payload->>'publication_seq')::bigint
        ORDER BY publication_seq LIMIT 1) THEN
        RAISE EXCEPTION 'history_row_still_confirmed' USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN OLD;
END
$$;
CREATE TRIGGER contract_state_history_confirmed BEFORE DELETE ON contract_state_history
    FOR EACH ROW EXECUTE FUNCTION public.cc_keep_confirmed();

-- One row per field and local day: numbers as average, lowest and highest value with their
-- time, everything else as its changes. Never deleted. The day is part of the key, so a
-- later split by time needs no other key.
CREATE TABLE contract_history_day (
    contract_id text NOT NULL,
    field text NOT NULL,
    day date NOT NULL,
    payload jsonb NOT NULL,
    PRIMARY KEY (contract_id, field, day)
);

-- How far a contract is condensed, and what it answered at that moment.
CREATE TABLE contract_history_condensed (
    contract_id text PRIMARY KEY,
    through timestamptz NOT NULL,
    payload jsonb NOT NULL
);

CREATE TABLE cc_history_care (key text PRIMARY KEY, payload jsonb NOT NULL);
