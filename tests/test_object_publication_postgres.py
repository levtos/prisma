"""Atomic publication of prepared b38 object writes."""

import pytest

from core_contracts.clock import FakeClock
from core_contracts.model import checksum
from core_contracts.object_storage import ObjectChange, ObjectKey, ObjectKind, ObjectWrite
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_core import NOW
from .test_postgres import MIGRATIONS
from .test_postgres import database as database

pytestmark = pytest.mark.postgres


async def test_object_publication_commits_rows_runtime_and_receipt_together(
    database, config, monkeypatch
):
    clock = FakeClock(NOW)
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    await legacy.open()
    original = Runtime(legacy, clock, type_registry())
    try:
        await original.start()
        await activate(original, config)
    finally:
        await original.stop()
        await legacy.close()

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
        current = runtime.state.peek("registry_revision", str(previous))
        assert current is not None
        next_revision = previous + 1
        document = {**current["config"], "contracts": [changed]}
        candidate = runtime.state.catalog_clone()
        candidate.active_revision = next_revision
        candidate.tables["registry_revision"][str(next_revision)] = {
            "revision": next_revision,
            "config": document,
            "checksum": checksum(document),
        }
        receipt = "synthetic-object-receipt"
        candidate.tables["activation_receipt"][receipt] = {"revision": next_revision}
        write = ObjectWrite((ObjectChange(target, opened.version, changed),), {"kind": "test"}, NOW)

        from core_contracts import persistence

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
        await runtime._commit(candidate, object_write=write)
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
