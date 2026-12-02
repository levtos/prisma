"""Keep the single-object preview and commit paths on indexed reads and writes."""

import ast
import inspect
from textwrap import dedent

import pytest

from core_contracts import editorial, registry_objects, registry_sources
from core_contracts.extensions.catalog import catalog_classes, catalog_rows

WHOLE_STATE_CALLS = {
    "load",
    "load_registry",
    "registry_head",
    "read_head",
    "write_head",
    "managed_entries",
    "discovered_entries",
    "replace_catalog",
    "replace_registry",
    "write_revision",
    "build_revision_plan",
}


@pytest.mark.parametrize(
    "path",
    [
        registry_objects.ObjectPreviews.preview,
        registry_objects.save,
        registry_objects.publish,
        registry_objects.stage_contract,
        editorial.put_current_contract,
        registry_sources.preview_source_side,
        registry_sources.save_source_side,
        registry_sources._neighbours,
        registry_sources._surroundings,
        catalog_rows.RowsPreviews.preview,
        catalog_rows.gather,
        catalog_rows.compute,
        catalog_rows.save,
        catalog_rows.stage_rows,
        catalog_rows.publish_many,
        catalog_classes.ClassPreviews.preview,
        catalog_classes.cascade_keys,
        catalog_classes.save,
    ],
    ids=lambda path: f"{path.__module__.rsplit('.', 1)[-1]}.{path.__qualname__}",
)
def test_single_object_path_has_no_whole_state_io(path):
    tree = ast.parse(dedent(inspect.getsource(path)))
    accesses = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    accesses.update(node.id for node in ast.walk(tree) if isinstance(node, ast.Name))
    assert not accesses & WHOLE_STATE_CALLS


def test_production_app_opens_the_postgres_row_store():
    from core_contracts.app import run

    tree = ast.parse(dedent(inspect.getsource(run)))
    stores = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "PostgresStore"
    ]
    assert len(stores) == 1
    assert any(
        argument.arg == "object_storage"
        and isinstance(argument.value, ast.Constant)
        and argument.value.value is True
        for argument in stores[0].keywords
    )
