"""Atomic publication of prepared b38 object writes."""

from collections import Counter

import pytest

from core_contracts import persistence, revision_plan
from core_contracts import runtime as runtime_module
from core_contracts.clock import FakeClock
from core_contracts.object_storage import ObjectChange, ObjectKey, ObjectKind, ObjectWrite
from core_contracts.persistence import PostgresStore
from core_contracts.registry import Contract, RegistryConfig
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_core import NOW
from .test_postgres import MIGRATIONS
from .test_postgres import database as database

pytestmark = pytest.mark.postgres


async def seed_legacy(database, config, clock):
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    await legacy.open()
    original = Runtime(legacy, clock, type_registry())
    try:
        await original.start()
        await activate(original, config)
    finally:
        await original.stop()
        await legacy.close()


async def test_object_publication_commits_rows_runtime_and_receipt_together(
    database, config, monkeypatch
):
    clock = FakeClock(NOW)
    await seed_legacy(database, config, clock)

    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    store.verify_changes = True
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    try:
        await runtime.start()
        previous = runtime.state.active_revision
        generation = runtime.state.generation
        target = ObjectKey(ObjectKind.CONTRACT, "fixture.echo")
        opened = await store.get_object(target)
        assert opened is not None
        changed = {**opened.payload, "display_name": "Synthetic edited contract"}
        next_revision = previous + 1
        candidate = runtime.state.catalog_clone()
        receipt = "synthetic-object-receipt"
        candidate.tables["activation_receipt"][receipt] = {"revision": next_revision}
        change = ObjectChange(target, opened.version, changed)
        projection = runtime.stage_contract_metadata(candidate, change)
        write = ObjectWrite((change,), {"kind": "test"}, NOW)

        canonical = persistence.canonical

        def only_row_documents(value):
            assert not isinstance(value, dict) or "config" not in value
            return canonical(value)

        monkeypatch.setattr(persistence, "canonical", only_row_documents)

        def fail():
            raise OSError("synthetic outage before commit")

        store.before_commit = fail
        with pytest.raises(OSError, match="synthetic outage"):
            await store.commit(candidate, object_write=write)
        assert await store.get_object(target) == opened
        assert await store.get("activation_receipt", receipt) is None
        assert runtime.state.active_revision == previous
        assert candidate.generation == generation
        assert (await store.writer.fetchval("SELECT count(*) FROM cc_object_change")) == 0

        store.before_commit = None
        await runtime._commit(candidate, object_write=write, registry_projection=projection)
        assert runtime.config.contracts[0].display_name == "Synthetic edited contract"
        assert runtime.state.active_revision == next_revision
        assert await store.get("activation_receipt", receipt) == {"revision": next_revision}
        assert await store.get("registry_revision", str(next_revision)) is None
        assert await store.get("registry_revision", str(previous)) is not None
        assert (await store.get_object(target)).version == next_revision
        assert (await store.writer.fetchval("SELECT count(*) FROM cc_object_change")) == 1
    finally:
        await runtime.stop()
        await store.close()

    await store.open()
    restarted = Runtime(store, clock, type_registry())
    try:
        await restarted.start()
        assert restarted.state.active_revision == next_revision
        assert restarted.config.contracts[0].display_name == "Synthetic edited contract"
    finally:
        await restarted.stop()
        await store.close()


async def test_one_thousand_object_saves_keep_only_one_incremental_projection(
    database, config, monkeypatch
):
    clock = FakeClock(NOW)
    config["contracts"] += [
        {**config["contracts"][0], "contract_id": f"fixture.synthetic_{index}"}
        for index in range(299)
    ]
    await seed_legacy(database, config, clock)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    try:
        await runtime.start()
        initial = runtime.state.active_revision
        unchanged = runtime.config.contracts[-1]
        evaluation = runtime._evaluation_plan(runtime.state, runtime.config)
        target = ObjectKey(ObjectKind.CONTRACT, "fixture.echo")
        opened = await store.get_object(target)
        assert opened is not None
        counters = Counter()

        def count(name, original):
            def counted(*args, **kwargs):
                counters[name] += 1
                return original(*args, **kwargs)

            return counted

        with monkeypatch.context() as counters_patch:
            counters_patch.setattr(
                RegistryConfig,
                "model_validate",
                staticmethod(count("full_validation", RegistryConfig.model_validate)),
            )
            counters_patch.setattr(
                RegistryConfig, "model_dump", count("full_document", RegistryConfig.model_dump)
            )
            counters_patch.setattr(
                Contract,
                "model_validate",
                staticmethod(count("contract_validation", Contract.model_validate)),
            )
            counters_patch.setattr(
                revision_plan, "build", count("full_structure", revision_plan.build)
            )
            counters_patch.setattr(
                runtime_module,
                "fingerprints",
                count("full_fingerprints", runtime_module.fingerprints),
            )
            counters_patch.setattr(
                runtime_module,
                "legacy_context_compatibility",
                count("full_legacy_fingerprints", runtime_module.legacy_context_compatibility),
            )
            counters_patch.setattr(
                runtime_module.EvaluationDeadlines,
                "__init__",
                count("full_deadlines", runtime_module.EvaluationDeadlines.__init__),
            )
            version = opened.version
            for index in range(1000):
                candidate = runtime.state.catalog_clone()
                change = ObjectChange(
                    target, version, {**opened.payload, "display_name": f"Synthetic edit {index}"}
                )
                projection = runtime.stage_contract_metadata(candidate, change)
                await runtime._commit(
                    candidate,
                    object_write=ObjectWrite((change,), {"kind": "test"}, NOW),
                    registry_projection=projection,
                )
                version = runtime.state.active_revision
                assert set(runtime.state.tables["registry_revision"]) == {str(version)}
                assert set(store._committed.tables["registry_revision"]) == {str(version)}
                assert runtime.config.contracts[-1] is unchanged
                assert (
                    runtime._evaluation_plan(runtime.state, runtime.config).fingerprints
                    is evaluation.fingerprints
                )

        assert counters == {"contract_validation": 1000}
        assert runtime.state.active_revision == initial + 1000
        assert runtime.config.contracts[0].display_name == "Synthetic edit 999"
        assert (await store.get_object(target)).version == initial + 1000
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 1000
        assert await store.writer.fetchval("SELECT count(*) FROM registry_revision") == 1
    finally:
        await runtime.stop()
        await store.close()
