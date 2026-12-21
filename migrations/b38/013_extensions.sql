-- Additive after the existing object migration. Legacy rows remain authoritative.
-- The writer uses the same key/payload journal as activation_receipt.
CREATE TABLE extension_draft (key text PRIMARY KEY, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'));
CREATE TABLE extension_version (key text PRIMARY KEY, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'));
CREATE TABLE extension_binding (key text PRIMARY KEY, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'));
CREATE TABLE extension_probe (key text PRIMARY KEY, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'));
CREATE TABLE extension_receipt (key text PRIMARY KEY, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'));
CREATE TABLE extension_dependency (key text PRIMARY KEY, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'));
CREATE TABLE extension_pending (key text PRIMARY KEY, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'));
CREATE TABLE extension_policy (key text PRIMARY KEY, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'));
CREATE INDEX extension_uses ON extension_dependency ((payload->>'target'));
CREATE INDEX extension_owners ON extension_dependency ((payload->>'owner'));
CREATE INDEX extension_ai_window ON extension_receipt ((payload->>'at')) WHERE payload->>'ai' = 'true';
CREATE INDEX extension_probe_expiry ON extension_probe ((payload->>'expires_at'));
CREATE UNIQUE INDEX extension_version_identity ON extension_version ((payload->>'id'), (payload->>'version'));
