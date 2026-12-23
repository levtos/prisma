-- How people are drawn, for the whole household (#309). A display choice, no configuration.
CREATE TABLE person_look (key text PRIMARY KEY, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'));
