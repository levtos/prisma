"""PostgreSQL evidence for export from the b38 row store."""

from io import BytesIO

import asyncpg
import pytest

from core_contracts.clock import FakeClock
from core_contracts.model import canonical, checksum
from core_contracts.object_storage import ObjectChange, ObjectKey, ObjectKind, apply_object_changes
from core_contracts.persistence import PostgresStore
from core_contracts.portable import read_package
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry
from core_contracts.work_worker import WorkerRuntime, WorkerStore

from .conftest import activate
from .test_core import NOW
from .test_managed_catalog import configured, request
from .test_postgres import MIGRATIONS
from .test_postgres import database as database

pytestmark = pytest.mark.postgres


async def test_portable_worker_exports_committed_configuration_and_catalog_rows(
    database, config, tmp_path
):
    clock = FakeClock(NOW)
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    runtime = Runtime(legacy, clock, type_registry())
    await legacy.open()
    try:
        await runtime.start()
        await activate(runtime, configured(config))
        await runtime.submit("catalog_write", {"request": request(runtime)})
        catalog = checksum(["example.titles", 1])
        identity = next(iter(runtime.state.tables["catalog_head"][catalog]["entries"]))
    finally:
        await runtime.stop()
        await legacy.close()

    rows = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await rows.open()
    try:
        contract_key = ObjectKey(ObjectKind.CONTRACT, "fixture.echo")
        entry_key = ObjectKey(ObjectKind.CATALOG_ENTRY, identity, catalog)
        contract = await rows.get_object(contract_key)
        entry = await rows.get_object(entry_key)
        assert contract is not None and entry is not None
        async with rows.writer.transaction():
            version = await apply_object_changes(
                rows.writer,
                [
                    ObjectChange(
                        contract_key,
                        contract.version,
                        {**contract.payload, "display_name": "Synthetic row name"},
                    ),
                    ObjectChange(
                        entry_key, entry.version, {**entry.payload, "note": "Synthetic row note"}
                    ),
                ],
                actor={"kind": "test"},
                now=NOW,
            )
            await rows.writer.execute(
                "UPDATE cc_meta SET value=jsonb_set(value,'{active_revision}',to_jsonb($1::bigint))"
                " WHERE key='runtime'",
                version,
            )
            await rows.writer.execute(
                "UPDATE cc_object_catalog_state SET payload=jsonb_set(payload,'{revision}','2')"
                " WHERE key=$1",
                catalog,
            )
            await rows.writer.execute("INSERT INTO node_state VALUES ('synthetic-extra','{}')")
    finally:
        await rows.close()

    connection = await asyncpg.connect(database, ssl=False)
    try:
        store = WorkerStore("", tmp_path)
        store.pool = connection
        worker = WorkerRuntime(store, clock, type_registry())
        worker.persistence = worker.confirmed = True
        request_body = {"expected_active_revision": version}
        body = BytesIO(canonical(request_body).encode())
        async with connection.transaction(isolation="repeatable_read", readonly=True):
            worker.state = await store.load_export_state(connection, body)
            package = await worker.submit("portable_export", request_body)
        assert store.object_storage and body.tell() == 0
        assert not worker.state.tables["node_state"]
        exported = read_package(package)
        assert exported["config"]["contracts"][0]["display_name"] == "Synthetic row name"
        contents = exported["catalog_contents"][0]
        assert contents["source_revision"] == 2
        assert contents["entries"][0]["note"] == "Synthetic row note"
    finally:
        await connection.close()
