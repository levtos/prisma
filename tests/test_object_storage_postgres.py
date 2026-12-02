"""Synthetic PostgreSQL evidence for the b38 storage and b37 return path."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
from datetime import timedelta
from time import perf_counter
from urllib.parse import urlsplit
from uuid import uuid4

import asyncpg
import pytest
import yaml

from core_contracts.b38_backup import B37_TABLES, restore_b37
from core_contracts.clock import FakeClock, SystemClock
from core_contracts.extensions.catalog.catalog_operations import prepare_work_cleanup
from core_contracts.extensions.catalog.managed_catalog import entry_view, head_key, identity
from core_contracts.ha_projection import snapshot as ha_snapshot
from core_contracts.identity import write_private
from core_contracts.model import canonical, checksum
from core_contracts.object_migration import prepare_object_storage
from core_contracts.object_storage import (
    COLLECTIONS,
    ConfigurationConflict,
    ObjectChange,
    ObjectConflict,
    ObjectKey,
    ObjectKind,
    apply_object_changes,
    load_catalog_snapshot,
    load_registry_document,
    prune_object_changes,
    read_object,
)
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.setup import Connection, probe
from core_contracts.testing.contract_types import type_registry
from core_contracts.text_rules import normalize_key

from .conftest import activate
from .test_catalog_cleanup import application, initial, populated
from .test_core import NOW
from .test_declarative import definition, registry
from .test_managed_catalog import change, configured, request
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_runtime import obs
from .test_workbench_api import api_client

pytestmark = pytest.mark.postgres
OBJECT_SCHEMA = MIGRATIONS / "b38" / "012_object_storage.sql"


@pytest.mark.parametrize("changed_precondition", [None, "selected", "definition"])
async def test_cleanup_checks_only_its_catalog_definition_and_selected_rows(
    database, b37_schema, config, changed_precondition
):
    old = PostgresStore(database, b37_schema, tls=False)
    clock = FakeClock(NOW)
    before = Runtime(old, clock, type_registry())
    await old.open()
    try:
        await before.start()
        catalog = await populated(before, config)
    finally:
        await before.stop()
        await old.close()

    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    runtime = Runtime(store, clock, type_registry())
    await store.open()
    try:
        await runtime.start()
        scope = head_key(catalog)
        preview = await runtime.submit("catalog_cleanup_preview", initial(catalog))
        selected = next(row["identity"] for row in preview["items"] if not row["protected"])
        preview = await runtime.submit(
            "catalog_cleanup_preview",
            initial(catalog, plan_id=preview["plan_id"], selected=[selected], reset_counters=False),
        )
        request = application(preview)
        protected = next(row["identity"] for row in preview["items"] if row["protected"])
        entry_key = ObjectKey(ObjectKind.CATALOG_ENTRY, protected, scope)
        contract_key = ObjectKey(ObjectKind.CONTRACT, runtime.config.contracts[0].contract_id)
        entry = await store.get_object(entry_key)
        contract = await store.get_object(contract_key)
        assert entry is not None and contract is not None
        writes = [
            ObjectChange(
                entry_key,
                entry.version,
                {**entry.payload, "reviewed_at": (NOW + timedelta(seconds=1)).isoformat()},
            ),
            ObjectChange(
                contract_key,
                contract.version,
                {**contract.payload, "display_name": "Synthetic updated contract"},
            ),
        ]
        if changed_precondition == "selected":
            writes.append(
                ObjectChange(ObjectKey(ObjectKind.CATALOG_ENTRY, selected, scope), None, {})
            )
        if changed_precondition == "definition":
            key = ObjectKey(ObjectKind.CATALOG, scope)
            row = await store.get_object(key)
            assert row is not None
            writes.append(
                ObjectChange(key, row.version, {**row.payload, "description": "Synthetic"})
            )
        async with store.writer.transaction():
            new_version = await apply_object_changes(
                store.writer, writes, actor=request["_actor"], now=NOW
            )
        assert (await store.get_object(entry_key)).version == new_version
        assert (await store.get_object(contract_key)).version == new_version

        # Also exercise the worker's sealed handoff and publication using the current writer.
        prepared = await prepare_work_cleanup(runtime, request)
        stored_key = scope + ":" + selected
        if changed_precondition is None:
            clock.advance(1)
            await runtime.submit("observation", obs(runtime))
            await runtime.submit("tick")
            node = runtime.state.peek("node_state", contract_key.key)
            result = await runtime.submit("catalog_cleanup_prepared", prepared)
            assert runtime.state.peek("node_state", contract_key.key) == node
            assert runtime.state.peek("source_observation_current", "binding.a") is not None
            assert result["removed"] == 1
            assert await store.get("catalog_sighting", stored_key) is None
            assert await runtime.submit("catalog_cleanup_prepared", prepared) == result
        else:
            with pytest.raises(ValueError, match="catalog_cleanup_conflict"):
                await runtime.submit("catalog_cleanup_prepared", prepared)
            assert await store.get("catalog_sighting", stored_key) is not None
            assert await store.get("catalog_request", request["request_id"]) is None
        assert runtime.persistence
    finally:
        await runtime.stop()
        await store.close()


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
        assert await load_registry_document(writer) == config
        assert await load_catalog_snapshot(writer) == {catalog: head}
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


class CountedCatalogWrites:
    def __init__(self, writer):
        self.writer = writer
        self.catalog_reads = 0
        self.catalog_writes = 0

    def __getattr__(self, name):
        return getattr(self.writer, name)

    async def fetch(self, query, *args, **kwargs):
        rows = await self.writer.fetch(query, *args, **kwargs)
        if "cc_object_catalog_entry" in query:
            self.catalog_reads += len(rows)
        return rows

    async def executemany(self, query, args, **kwargs):
        if "cc_object_catalog_entry" in query:
            self.catalog_writes += len(args)
        await self.writer.executemany(query, args, **kwargs)


async def test_three_prepared_rows_of_10_000_ignore_live_state(
    database, b37_schema, record_property
):
    store = PostgresStore(database, b37_schema, tls=False)
    await store.open()
    try:
        writer = store.writer
        await prepare_object_storage(writer, OBJECT_SCHEMA)
        await writer.executemany(
            "INSERT INTO cc_object_catalog_entry VALUES ('synthetic',$1,0,'{\"class\":\"base\"}')",
            [(f"entry-{idx}",) for idx in range(10_000)],
        )
        targets = [
            ObjectKey(ObjectKind.CATALOG_ENTRY, f"entry-{idx}", "synthetic")
            for idx in (10, 100, 999)
        ]
        changes = [ObjectChange(key, 0, {"class": "edited"}) for key in targets]
        template = ObjectKey(ObjectKind.DEFINITION, "synthetic-template")
        counted = CountedCatalogWrites(writer)

        # Live inputs arrive after preparation while the three editable versions stay fixed.
        await writer.execute("INSERT INTO node_state VALUES ('synthetic','{\"latch\":true}')")
        await writer.execute(
            "INSERT INTO catalog_sighting VALUES ('entry-10','{\"seen_count\":23}')"
        )
        async with writer.transaction():
            assert (
                await apply_object_changes(
                    counted,
                    changes,
                    actor={"id": "operator"},
                    now=NOW,
                    read_versions={template: None},
                )
                == 1
            )
        assert counted.catalog_reads == counted.catalog_writes == 3
        assert (
            await writer.fetchval(
                "SELECT count(*) FROM cc_object_catalog_entry WHERE row_version=1"
            )
            == 3
        )
        assert await writer.fetchval("SELECT count(*) FROM cc_object_change") == 3
        assert await writer.fetchval("SELECT payload->>'seen_count' FROM catalog_sighting") == "23"
        record_property("catalog_reads", counted.catalog_reads)
        record_property("catalog_writes", counted.catalog_writes)

        untouched = ObjectKey(ObjectKind.CATALOG_ENTRY, "entry-0", "synthetic")
        untouched_change = ObjectChange(untouched, 0, {"class": "edited"})
        async with writer.transaction():
            with pytest.raises(ConfigurationConflict) as old:
                await apply_object_changes(
                    writer, [untouched_change], actor={}, now=NOW, expected_registry_version=0
                )
            assert (old.value.expected_version, old.value.actual_version) == (0, 1)
            assert (
                await apply_object_changes(
                    writer, [ObjectChange(template, None, {})], actor={}, now=NOW
                )
                == 2
            )
            with pytest.raises(ObjectConflict) as changed:
                await apply_object_changes(
                    writer, [untouched_change], actor={}, now=NOW, read_versions={template: None}
                )
            assert changed.value.target == template and changed.value.actual_version == 2
            assert (await read_object(writer, untouched)).version == 0
        assert await prune_object_changes(writer, NOW + timedelta(days=29)) == 0
        assert await prune_object_changes(writer, NOW + timedelta(days=31)) == 4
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
        assert await writer.fetchval("SELECT to_regclass('cc_object_discovered_master')")
        assert await writer.fetchval("SELECT to_regclass('cc_object_sighting_search_terms')")
        assert await writer.fetchval(
            "SELECT to_regprocedure('public.cc_b38_catalog_search(jsonb)')"
        )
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
        assert await writer.fetchval("SELECT to_regclass('cc_object_discovered_master')") is None
        assert (
            await writer.fetchval("SELECT to_regclass('cc_object_sighting_search_terms')") is None
        )
        assert (
            await writer.fetchval("SELECT to_regprocedure('public.cc_b38_catalog_search(jsonb)')")
            is None
        )
        assert (
            await writer.fetchval("SELECT count(*) FROM cc_observation_index") >= original_history
        )
        assert await writer.fetchval("SELECT id FROM other_service") == 42
        assert (
            await writer.fetchval(
                "SELECT value->>'rows' FROM cc_meta WHERE key=$1",
                f"b38_archive:{archive}:b38:registry_revision",
            )
            == "0"
        )
        archived = await writer.fetchval(
            "SELECT value->'payload'->>'revision' FROM cc_meta WHERE key=$1",
            f"b38_archive:{archive}:b37:registry_revision:1",
        )
        assert archived == "1"
        restarted.clock.advance(1)
        await restarted.submit("observation", obs(restarted).model_copy(update={"ingest_seq": 2}))
        assert (
            restarted.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]["value"]
            is original
        )
    finally:
        await restarted.stop()
        await store.close()


@pytest.fixture
async def dedicated_connection(database):
    parsed = urlsplit(database)
    role = "cc_rollback_" + uuid4().hex
    password = uuid4().hex
    admin = await asyncpg.connect(database, ssl=False)
    await admin.execute(f"CREATE ROLE {role} LOGIN PASSWORD '{password}'")
    try:
        await admin.execute(f"GRANT USAGE, CREATE ON SCHEMA public TO {role}")
        yield Connection(
            host=parsed.hostname,
            port=parsed.port or 5432,
            database=parsed.path[1:],
            user=role,
            password=password,
            sslmode="disable",
        )
    finally:
        await admin.execute(f"DROP OWNED BY {role}")
        await admin.execute(f"DROP ROLE {role}")
        await admin.close()


@pytest.mark.parametrize("authority", ["supervisor", "wizard"])
async def test_supervisor_rollback_exits_and_b37_setup_and_runtime_can_restart(
    dedicated_connection, b37_schema, config, tmp_path, authority
):
    connection = dedicated_connection
    installation = str(uuid4())
    store = PostgresStore(connection.dsn(), b37_schema, tls=False)
    await store.open()
    await store.put_metadata("installation_id", installation)
    runtime = Runtime(store, FakeClock(NOW), type_registry())
    await runtime.start()
    try:
        await activate(runtime, config)
        await runtime.submit("observation", obs(runtime))
        expected = runtime.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]["value"]
        assert expected is True
    finally:
        await runtime.stop()
    try:
        await prepare_object_storage(store.writer, OBJECT_SCHEMA)
        await store.writer.execute(
            "INSERT INTO cc_object_change VALUES (2,'contract','','synthetic',$1,'{}',NULL,'{}')",
            NOW,
        )
    finally:
        await store.close()

    options = yaml.safe_load(
        (MIGRATIONS.parent / "wuschel/config.yaml").read_text(encoding="utf-8")
    )["options"]
    assert options["rollback_to_b37"] is False
    options.update(rollback_to_b37=True, log_format="json", log_level="ERROR")
    if authority == "supervisor":
        options.update(
            {f"postgres_{field}": value for field, value in connection.private().items()}
        )
    else:
        write_private(
            tmp_path / "setup/connection.json", canonical({"connection": connection.private()})
        )
    write_private(tmp_path / "options.json", canonical(options))
    identity_path = tmp_path / "installation.json"

    async def start_app():
        return await asyncio.to_thread(
            subprocess.run,
            [sys.executable, "-m", "core_contracts.app"],
            env={**os.environ, "CORE_CONTRACTS_DATA": str(tmp_path)},
            capture_output=True,
            text=True,
            timeout=30,
        )

    write_private(identity_path, canonical({"installation_id": str(uuid4())}))
    wrong_database = await start_app()
    assert wrong_database.returncode == 1
    assert "b38_restore_installation_mismatch" in wrong_database.stderr

    write_private(identity_path, canonical({"installation_id": installation}))
    archives = []
    for _ in range(2):
        process = await start_app()
        assert process.returncode == 0, process.stderr
        log = [json.loads(line) for line in process.stderr.splitlines()]
        archives.append(next(row["archive"] for row in log if row["event"] == "b37_restored"))
    assert archives[0] == archives[1]
    assert (await probe(connection))["database_id"] == installation

    await store.open()
    restarted = Runtime(store, FakeClock(NOW), type_registry())
    await restarted.start()
    try:
        inventory = await store.writer.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname='public'"
        )
        assert {row["tablename"] for row in inventory} == set(B37_TABLES)
        assert (
            await store.writer.fetchval(
                "SELECT value->>'key' FROM cc_meta WHERE key=$1",
                f"b38_archive:{archives[0]}:b38:cc_object_change:1",
            )
            == "synthetic"
        )
        restarted.clock.advance(1)
        await restarted.submit("observation", obs(restarted).model_copy(update={"ingest_seq": 2}))
        assert (
            restarted.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]["value"]
            is expected
        )
    finally:
        await restarted.stop()
        await store.close()


async def _measured_start(store):
    clock = SystemClock()
    ready = asyncio.Event()
    stopped = False
    max_lag = 0.0

    async def measure_loop():
        nonlocal max_lag
        ready.set()
        while not stopped:
            before = perf_counter()
            await clock.sleep(0.01)
            max_lag = max(max_lag, perf_counter() - before - 0.01)

    sampler = asyncio.create_task(measure_loop())
    await ready.wait()
    start = perf_counter()
    try:
        await store.open()
        runtime = Runtime(store, FakeClock(NOW), type_registry())
        await runtime.start()
    except BaseException:
        await store.close()
        raise
    finally:
        total = perf_counter() - start
        stopped = True
        await sampler
    return runtime, round(total * 1000, 2), round(max_lag * 1000, 2)


async def test_startup_from_10_000_entry_rows_preserves_runtime_values(
    database, config, record_property, monkeypatch
):
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    await legacy.open()
    runtime = Runtime(legacy, FakeClock(NOW), type_registry())
    await runtime.start()
    try:
        registry(config, definition())
        config["contracts"][0]["ha_projection"] = True
        await activate(runtime, configured(config))
        await runtime.submit("observation", obs(runtime))
        await runtime.submit("catalog_write", {"request": request(runtime)})
        catalog = checksum(["example.titles", 1])
        header = dict(runtime.state.tables["catalog_head"][catalog])
        sample = next(iter(header["entries"].values()))
        entries = dict(header["entries"])
        history = []
        for index in range(9_999):
            key = f"Synthetic startup {index}"
            ref = identity(sample["scope"], sample["media_type"], sample["signal_type"], key)
            entries[ref] = {**sample, "key": key, "normalized_key": normalize_key(key)}
            history.append(
                (
                    f"{catalog}:{header['revision']}:{ref}",
                    canonical(
                        {
                            "catalog": catalog,
                            "revision": header["revision"],
                            "identity": ref,
                            "entry": entries[ref],
                        }
                    ),
                )
            )
        await legacy.writer.execute(
            "UPDATE catalog_head SET payload=$2 WHERE key=$1",
            catalog,
            canonical({**header, "entries": entries}),
        )
        await legacy.writer.executemany(
            "INSERT INTO catalog_entry_revision VALUES ($1,$2)", history
        )
    finally:
        await runtime.stop()
        await legacy.close()

    reference, legacy_ms, legacy_lag = await _measured_start(legacy)
    try:
        reference.clock.advance(1)
        observation = obs(reference).model_copy(update={"ingest_seq": 2})
        await reference.submit("observation", observation)
        expected_field = reference.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]
        assert expected_field["value"] is True
        expected_projection = [
            {key: value for key, value in row.items() if key != "since_at"}
            for row in ha_snapshot(reference, include_fields=False)["contracts"]
        ]
        assert len(expected_projection) == 1
    finally:
        await reference.stop()
        await legacy.close()

    rows = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    start_migration = perf_counter()
    await rows.open()
    migration_ms = (perf_counter() - start_migration) * 1000
    try:
        # Deliberately damage the legacy head inside the isolated test database.
        # Startup must take the complete catalog from the verified row storage.
        await rows.writer.execute("UPDATE catalog_head SET payload='{\"entries\":{}}'")
    finally:
        await rows.close()

    async def require_database_comparison(*_args):
        raise AssertionError("row startup read the complete catalog history")

    monkeypatch.setattr(rows, "managed_entries", require_database_comparison)
    restarted, row_ms, row_lag = await _measured_start(rows)
    try:
        assert restarted.state.tables["catalog_head"][catalog]["entries"] == entries
        restarted.clock.advance(2)
        await restarted.submit("observation", obs(restarted).model_copy(update={"ingest_seq": 3}))
        actual = restarted.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]
        assert {field: actual[field] for field in ("value", "status", "quality")} == {
            field: expected_field[field] for field in ("value", "status", "quality")
        }
        assert [
            {key: value for key, value in row.items() if key != "since_at"}
            for row in ha_snapshot(restarted, include_fields=False)["contracts"]
        ] == expected_projection
        staged = restarted.state.clone()
        staged.tables["catalog_head"][catalog] = {"entries": {}}
        with pytest.raises(ValueError, match="object_storage_legacy_write"):
            await rows.commit(staged)
        with pytest.raises(ValueError, match="revision_not_found"):
            await rows.verify_object_catalog_history(catalog, 2)
        await rows.writer.execute(
            "UPDATE cc_object_catalog_entry SET payload='{}' WHERE catalog_key=$1 AND key=$2",
            catalog,
            next(iter(entries)),
        )
        with pytest.raises(ValueError, match="catalog_restore_incompatible"):
            await rows.verify_object_catalog_history(catalog, 1)
    finally:
        await restarted.stop()
        await rows.close()
    record_property("b37_format_start_ms", legacy_ms)
    record_property("b37_format_loop_lag_ms", legacy_lag)
    record_property("b38_format_start_ms", row_ms)
    record_property("b38_format_loop_lag_ms", row_lag)
    record_property("b38_migration_open_ms", round(migration_ms, 2))


async def test_object_http_reads_one_key_and_its_version(
    database, config, aiohttp_client, tmp_path, monkeypatch, record_property
):
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    await legacy.open()
    runtime = Runtime(legacy, FakeClock(NOW), type_registry())
    await runtime.start()
    try:
        await activate(runtime, configured(config))
        await runtime.submit("catalog_write", {"request": request(runtime)})
        catalog = checksum(["example.titles", 1])
        entry_id = next(iter(runtime.state.tables["catalog_head"][catalog]["entries"]))
    finally:
        await runtime.stop()
        await legacy.close()

    rows = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await rows.open()
    runtime = Runtime(rows, FakeClock(NOW), type_registry())
    await runtime.start()
    try:
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
        calls = []
        get_object = rows.get_object
        exported = await client.get("/api/v1/registry/active/export", headers=admin)
        assert exported.status == 200
        displayed = (await exported.json())["contracts"][0]

        async def counted(key):
            calls.append(key)
            return await get_object(key)

        def no_full_read(*_args):
            raise AssertionError("opening an object read the configuration document")

        with monkeypatch.context() as context:
            context.setattr(Runtime, "config", property(no_full_read))
            context.setattr(rows, "get_object", counted)
            root = "/api/v1/registry/objects"
            denied = await client.get(
                f"{root}/contract/fixture.echo",
                headers={"Authorization": "Bearer " + api.tokens.values["consumer"]},
            )
            assert denied.status == 403 and not calls
            response = await client.get(f"{root}/contract/fixture.echo", headers=admin)
            assert response.status == 200
            body = await response.json()
            assert body["row_version"] == 1 and body["payload"]["contract_id"] == "fixture.echo"
            assert body["payload"] == displayed
            assert calls == [ObjectKey(ObjectKind.CONTRACT, "fixture.echo")]
            started = perf_counter()
            response = await client.get(
                f"{root}/catalog-entry/{entry_id}?catalog=example.titles&version=1", headers=admin
            )
            record_property("catalog_entry_open_ms", round((perf_counter() - started) * 1000, 2))
            assert response.status == 200
            assert (await response.json())["row_version"] == 1
            assert calls[-1] == ObjectKey(ObjectKind.CATALOG_ENTRY, entry_id, catalog)
            missing = await client.get(f"{root}/contract/fixture.missing", headers=admin)
            assert missing.status == 404
            malformed = await client.get(f"{root}/catalog/example.titles", headers=admin)
            assert malformed.status == 400
            assert len(calls) == 3
    finally:
        await runtime.stop()
        await rows.close()


async def test_entry_editor_reads_saved_and_discovered_rows_by_key(
    database, config, aiohttp_client, tmp_path, monkeypatch
):
    def key(name):
        return identity("example", "music", "title", name)

    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    runtime = Runtime(legacy, FakeClock(NOW), type_registry())
    await legacy.open()
    try:
        await runtime.start()
        await activate(runtime, configured(config))
        catalog = runtime.config.catalogs[0]
        await runtime.submit(
            "catalog_write",
            {
                "request": request(
                    runtime,
                    changes=[
                        change("Synthetic Master"),
                        change("Synthetic Mix", classification=None, master_key="Synthetic Master"),
                    ],
                )
            },
        )
        state = runtime.state.clone()
        scope = head_key(catalog)
        # Older discovery rows can identify a parent via the child alone.
        for name, parent in (("Synthetic Studio", None), ("Synthetic Live", "Synthetic Studio")):
            state.tables["catalog_sighting"][scope + ":" + key(name)] = {
                "catalog": scope,
                "identity": key(name),
                "key": name,
                "master_key": parent,
                "master_identity": key(parent) if parent else None,
            }
        await runtime._commit(state)
        names = ("Synthetic Mix", "Synthetic Live", "Synthetic Studio", "Synthetic Missing")
        expected = {name: entry_view(runtime.state, catalog, key(name)) for name in names}
    finally:
        await runtime.stop()
        await legacy.close()

    rows = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    runtime = Runtime(rows, FakeClock(NOW), type_registry())
    await rows.open()
    try:
        await runtime.start()
        _, client, admin = await api_client(runtime, aiohttp_client, tmp_path)

        def no_full_scan(*_args):
            raise AssertionError("editor used the complete catalog snapshot")

        monkeypatch.setattr(
            "core_contracts.extensions.catalog.managed_catalog.discovered_entries", no_full_scan
        )
        for name, projection in expected.items():
            reply = await client.get(
                "/api/v1/catalogs/entry",
                params={
                    "catalog_id": "example.titles",
                    "definition_version": 1,
                    "identity": key(name),
                },
                headers=admin,
            )
            assert reply.status == 200
            version = 1 if name == "Synthetic Mix" else None
            assert await reply.json() == {**projection, "row_version": version}
    finally:
        await runtime.stop()
        await rows.close()
