-- Own filters and other small lists that every device of the household shares (#346). No configuration.
CREATE TABLE household_list (key text PRIMARY KEY, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'));
