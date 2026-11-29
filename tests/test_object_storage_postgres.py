"""Synthetic PostgreSQL evidence for the b38 storage and b37 return path."""

import json
import os
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

import asyncpg
import pytest

from core_contracts.b38_backup import B37_TABLES, restore_b37
from core_contracts.clock import FakeClock
from core_contracts.model import canonical, checksum
from core_contracts.object_migration import COLLECTIONS, prepare_object_storage
from core_contracts.object_storage import (
    ObjectChange,
    ObjectConflict,
    ObjectKey,
    ObjectKind,
    apply_object_changes,
    read_object,
)
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_core import NOW
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_runtime import obs

pytestmark = pytest.mark.postgres
OBJECT_SCHEMA = MIGRATIONS / "b38" / "012_object_storage.sql"


@pytest.fixture
def b37_schema(tmp_path):
    path = tmp_path / "b37"
    path.mkdir()
    for migration in sorted(MIGRATIONS.glob("0*.sql"))[:11]:
        shutil.copyfile(migration, path / migration.name)
    return path


async def test_migration_retries_and_verifies_every_row(database, b37_schema, config):
    store = PostgresStore(database, b37_schema, tls=False)
    await store.open()
    try:
        writer = store.writer
        collections = {
            field: [{name: i or field for i, name in enumerate(keys)}]
            for field, _, keys in COLLECTIONS
        }
        config = {
            **collections,
            **config,
            "catalogs": [
                {
                    "catalog_id": "synthetic.map",
                    "version": 1,
                    "kind": "map",
                    "entries": {"entry": None},
                }
            ],
        }
        await store.put_metadata("runtime", {"active_revision": 13})
        await writer.execute(
            "INSERT INTO registry_revision VALUES ('13',$1)", canonical({"config": config})
        )
        catalog = checksum(["synthetic.managed", 1])
        await writer.execute("INSERT INTO catalog_head VALUES ($1,'{}')", catalog)
        drafts = [
            {"draft_id": f"draft-{i}", "base_revision": i, "config": {"example": i}}
            for i in range(9)
        ]
        await writer.executemany(
            "INSERT INTO registry_draft VALUES ($1,$2)",
            [(draft["draft_id"], canonical(draft)) for draft in drafts]
            + [("closed", '{"lifecycle":"applied"}')],
        )
        with pytest.raises(KeyError, match="entries"):
            await prepare_object_storage(writer, OBJECT_SCHEMA)
        assert await writer.fetchval("SELECT to_regclass('cc_pre_b38_cc_meta')") is None
        assert await writer.fetchval("SELECT to_regclass('cc_object_state')") is None
        assert await writer.fetchval("SELECT max(version) FROM cc_schema_migrations") == 11
        assert (
            await writer.fetchval(
                "SELECT count(*) FROM registry_draft WHERE payload->>'lifecycle'='archived'"
            )
            == 0
        )

        entries = {f"entry-{i}": {"normalized_key": f"Synthetic {i}"} for i in range(10_000)}
        head = {"entries": entries, "revision": 2}
        await writer.execute("UPDATE catalog_head SET payload=$1", canonical(head))
        await writer.execute(
            "INSERT INTO catalog_sighting VALUES ('entry-0','{\"seen_count\":42}')"
        )
        result = await prepare_object_storage(writer, OBJECT_SCHEMA)
        assert result.active_revision == 13
        assert result.counts == {
            **{kind: len(config[field]) for field, kind, _ in COLLECTIONS},
            ObjectKind.CATALOG_ENTRY: 10_001,
            ObjectKind.SETTINGS: 1,
        }
        assert result.archived_drafts == tuple(
            (draft["draft_id"], i) for i, draft in enumerate(drafts)
        )
        assert json.loads(await writer.fetchval("SELECT payload FROM catalog_head")) == head
        assert (
            json.loads(await writer.fetchval("SELECT payload FROM registry_revision"))["config"]
            == config
        )
        for draft in drafts:
            value = await writer.fetchval(
                "SELECT payload FROM registry_draft WHERE key=$1", draft["draft_id"]
            )
            assert json.loads(value) == {**draft, "lifecycle": "archived"}
        assert (
            await writer.fetchval(
                "SELECT payload->>'lifecycle' FROM registry_draft WHERE key='closed'"
            )
            == "applied"
        )
        entry = await read_object(writer, ObjectKey(ObjectKind.CATALOG_ENTRY, "entry-23", catalog))
        assert entry.version == 13 and entry.payload == entries["entry-23"]
        assert await writer.fetchval("SELECT payload->>'seen_count' FROM catalog_sighting") == "42"
        assert await prepare_object_storage(writer, OBJECT_SCHEMA) is None
    finally:
        await store.close()


async def test_row_occ_uses_atomic_log_and_monotonic_versions(database, b37_schema):
    store = PostgresStore(database, b37_schema, tls=False)
    await store.open()
    try:
        writer = store.writer
        await prepare_object_storage(writer, OBJECT_SCHEMA)
        assert await writer.fetchval("SELECT to_regclass('cc_pre_b38_cc_meta')") is None
        actor = {"kind": "operator", "id": "synthetic"}
        one = ObjectKey(ObjectKind.CONTRACT, "one")
        two = ObjectKey(ObjectKind.CONTRACT, "two")
        async with writer.transaction():
            assert (
                await apply_object_changes(
                    writer,
                    [ObjectChange(one, None, {"enabled": True}), ObjectChange(two, None, {})],
                    actor=actor,
                    now=NOW,
                )
                == 1
            )
        async with writer.transaction():
            with pytest.raises(ObjectConflict) as error:
                await apply_object_changes(
                    writer,
                    [ObjectChange(one, 1, {}), ObjectChange(two, None, {})],
                    actor=actor,
                    now=NOW,
                )
            assert error.value.target == two and error.value.actual_version == 1
        assert (await read_object(writer, one)).payload == {"enabled": True}
        assert await writer.fetchval("SELECT count(*) FROM cc_object_change") == 2
        async with writer.transaction():
            assert (
                await apply_object_changes(
                    writer, [ObjectChange(one, 1, delete=True)], actor=actor, now=NOW
                )
                == 2
            )
            assert (
                await apply_object_changes(
                    writer, [ObjectChange(one, None, {"enabled": False})], actor=actor, now=NOW
                )
                == 3
            )
        async with writer.transaction():
            with pytest.raises(ObjectConflict):
                await apply_object_changes(writer, [ObjectChange(one, 1, {})], actor=actor, now=NOW)
        assert (await read_object(writer, one)).version == 3
        assert (
            await writer.fetchval(
                "SELECT before->>'enabled' FROM cc_object_change WHERE registry_version=2"
            )
            == "true"
        )
    finally:
        await store.close()


async def test_b37_restart_after_documented_rollback_command(database, b37_schema, config):
    store = PostgresStore(database, b37_schema, tls=False)
    await store.open()
    runtime = Runtime(store, FakeClock(NOW), type_registry())
    await runtime.start()
    try:
        await activate(runtime, config)
        await runtime.submit("observation", obs(runtime))
        original = runtime.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]["value"]
        assert original is True
    finally:
        await runtime.stop()
    try:
        writer = store.writer
        inventory = await writer.fetch("SELECT tablename FROM pg_tables WHERE schemaname='public'")
        assert {row["tablename"] for row in inventory} == set(B37_TABLES)
        await writer.execute("CREATE TABLE other_service (id int PRIMARY KEY)")
        await writer.execute("INSERT INTO other_service VALUES (42)")
        original_history = await writer.fetchval("SELECT count(*) FROM cc_observation_index")
        await prepare_object_storage(writer, OBJECT_SCHEMA)
        second = await asyncpg.connect(database, ssl=False)
        try:
            with pytest.raises(ValueError, match="b38_restore_writer_running"):
                await restore_b37(second)
        finally:
            await second.close()
        await writer.execute("DELETE FROM registry_revision WHERE key='1'")
    finally:
        await store.close()

    parsed = urlsplit(database)
    process = subprocess.run(
        [sys.executable, "-m", "core_contracts.b38_backup", "--confirm"],
        env={
            **os.environ,
            "PGHOST": parsed.hostname or "",
            "PGPORT": str(parsed.port or 5432),
            "PGDATABASE": parsed.path[1:],
            "PGUSER": parsed.username or "",
            "PGPASSWORD": parsed.password or "",
            "PGSSLMODE": "disable",
        },
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert process.returncode == 0, process.stderr
    archive = int(process.stdout.strip().split("=")[-1])
    await store.open()
    restarted = Runtime(store, FakeClock(NOW), type_registry())
    await restarted.start()
    try:
        writer = store.writer
        assert await writer.fetchval("SELECT max(version) FROM cc_schema_migrations") == 11
        assert (
            await writer.fetchval("SELECT count(*) FROM cc_observation_index") >= original_history
        )
        assert await writer.fetchval("SELECT id FROM other_service") == 42
        assert (
            await writer.fetchval(f"SELECT count(*) FROM cc_b38_{archive}_registry_revision") == 0
        )
        restarted.clock.advance(1)
        await restarted.submit("observation", obs(restarted).model_copy(update={"ingest_seq": 2}))
        assert (
            restarted.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]["value"]
            is original
        )
    finally:
        await restarted.stop()
        await store.close()
