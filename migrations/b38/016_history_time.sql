-- Additive and immediate whatever the stock: this file reads, changes and removes no row.
-- history_upgrade.py fills the time of older rows in small steps while the app runs, then
-- builds the indexes without blocking writers.
CREATE FUNCTION public.cc_history_time(document jsonb) RETURNS timestamptz
    LANGUAGE sql STABLE PARALLEL SAFE
AS $$
    SELECT COALESCE(
        NULLIF(document->>'at', '')::timestamptz,
        NULLIF(document->>'published_at', '')::timestamptz,
        NULLIF(document->>'received_at', '')::timestamptz,
        NULLIF(document->>'since_at', '')::timestamptz,
        NULLIF(document->>'created_at', '')::timestamptz,
        NULLIF(document->>'updated_at', '')::timestamptz,
        '0001-01-01T00:00:00Z'::timestamptz)
$$;

CREATE FUNCTION public.cc_stamp_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.at := public.cc_history_time(NEW.payload);
    RETURN NEW;
END
$$;

DO $$
DECLARE
    history text;
BEGIN
    FOREACH history IN ARRAY ARRAY[
        'contract_state_history', 'source_observation_history', 'sm_transition', 'sm_episode',
        'deadline', 'command_log', 'history_gap', 'diagnostic_event'
    ] LOOP
        EXECUTE format('ALTER TABLE %I ADD COLUMN at timestamptz', history);
        EXECUTE format(
            'ALTER TABLE %I ADD CONSTRAINT %I CHECK (at IS NOT NULL) NOT VALID',
            history, history || '_at_set');
        EXECUTE format(
            'CREATE TRIGGER %I BEFORE INSERT OR UPDATE OF payload ON %I
             FOR EACH ROW EXECUTE FUNCTION public.cc_stamp_history()',
            history || '_stamp', history);
    END LOOP;
END
$$;

-- An answer that only confirms the one before it. The payload names what differs from the
-- full row "base:contract_id", so the original row can be rebuilt without loss. Time belongs
-- to no key yet; a later split by time only has to add it to the primary key.
CREATE TABLE contract_confirmation (
    contract_id text NOT NULL,
    publication_seq bigint NOT NULL,
    base bigint NOT NULL,
    at timestamptz NOT NULL,
    payload json NOT NULL CHECK (json_typeof(payload) = 'object'),
    PRIMARY KEY (contract_id, publication_seq)
);
CREATE INDEX contract_confirmation_time ON contract_confirmation (at DESC);
CREATE INDEX contract_confirmation_contract_time ON contract_confirmation (contract_id, at DESC);
