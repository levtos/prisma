"""Row parsing for source-side saves without PostgreSQL."""

from types import SimpleNamespace

import pytest

from core_contracts import wiring  # noqa: F401
from core_contracts.freshness_templates import upgrade_document
from core_contracts.object_storage import ObjectKind
from core_contracts.registry import RegistryConfig, storage_document
from core_contracts.registry_sources import _parse_row


def runtime_for(document):
    rows = {"1": {"revision": 1, "config": document}}
    state = SimpleNamespace(active_revision=1, peek=lambda table, key: rows.get(key))
    return SimpleNamespace(state=state)


def test_a_schema_4_source_row_resolves_its_freshness_selection(config):
    document = upgrade_document(config)
    runtime = runtime_for(document)
    row = document["sources"][0]
    parsed = _parse_row(runtime, ObjectKind.SOURCE, row)
    full = RegistryConfig.model_validate(document)
    assert parsed == full.sources[0]
    stored = storage_document(full)["sources"][0]
    assert parsed.model_dump(mode="json") | {} == {
        **stored,
        **({"value_schema": None} if "value_schema" not in stored else {}),
    }


def test_a_bad_freshness_selection_is_a_plain_code(config):
    document = upgrade_document(config)
    runtime = runtime_for(document)
    row = {**document["sources"][0], "freshness_selection": {"kind": "shared", "template_id": "x"}}
    with pytest.raises(ValueError, match="freshness_template_missing"):
        _parse_row(runtime, ObjectKind.SOURCE, row)
