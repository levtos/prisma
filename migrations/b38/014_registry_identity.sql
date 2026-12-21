CREATE TABLE registry_identity (
    key text PRIMARY KEY,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);
CREATE TABLE registry_alias (
    key text PRIMARY KEY,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);

UPDATE extension_dependency AS dependency
SET payload = dependency.payload || jsonb_build_object(
    'inputs', COALESCE(binding.payload->'inputs', '{}'::jsonb),
    'state_ref', binding.key
)
FROM extension_binding AS binding
WHERE dependency.key = binding.key;

CREATE INDEX extension_input_refs ON extension_dependency USING gin ((payload->'inputs') jsonb_path_ops);
CREATE INDEX extension_state_ref ON extension_dependency ((payload->>'state_ref'));
CREATE INDEX extension_inverse_refs ON extension_receipt USING gin ((payload->'inverse') jsonb_path_ops);
