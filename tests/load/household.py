"""Invented households of a chosen size on a throw-away PostgreSQL database.

Every name and value is synthetic. The database is created for one run and dropped
afterwards; TEST_DATABASE_DSN must point at an isolated ``*_test`` database.
"""

import json
import os
import sys
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import asyncpg

from core_contracts import wiring  # noqa: F401
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.clock import FakeClock
from core_contracts.evidence import Observation
from core_contracts.extension_tools import digest
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.authoring import activate_draft
from core_contracts.testing.contract_types import type_registry

ROOT_DIR = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT_DIR / "migrations"
START = datetime(2026, 1, 1, 12, tzinfo=UTC)
FOLLOWERS = 5  # plus the consumer itself: at most ten values follow one tool change
# name: stored versions, contracts
SIZES = {"small": (20, 12), "medium": (1000, 500), "large": (2000, 1000)}


def progress(*parts) -> None:
    print(*parts, file=sys.stderr, flush=True)


def value_blueprint(version: int = 1) -> str:
    """A contract that repeats one number; version 2 is the same meaning, newly released."""
    return f"""kind: contract_blueprint
id: load_value
version: {version}
interface: 1
origin: local
text: {{name: "Lastwert", description: "Gibt eine Zahl weiter.", help: "Wähle die Quelle.", diagnosis: "Ergebnis: {{result}}.", unavailable: "Prüfe die Quelle."}}
inputs:
  minutes: {{type: number, required: true, quality: valid, minimum: 0, maximum: 1000000, label: "Quelle", help: "Wähle die Quelle."}}
settings: {{}}
outputs:
  result: {{type: number, minimum: 0, maximum: 1000000, label: "Ergebnis", help: "Hier siehst du das Ergebnis."}}
requires: {{formula: 1}}
cost: small
compute: {{missing: {{status: unknown, reason: input_unavailable}}, guards: [], steps: {{result: {{expr: "minutes"}}}}, return: [result]}}
state: {{}}
schedule: {{"on": [input_change, settings_change, start_up]}}
tests:
  defaults: {{minutes: 2}}
  cases:
    - {{case: two, now: "2030-01-01T12:00:00Z", expect: {{status: valid, result: 2}}}}
    - {{case: half, now: "2030-01-01T12:00:00Z", expect: {{status: valid, result: 0.5}}, input: {{minutes: 0.5}}}}
    - {{case: missing, now: "2030-01-01T12:00:00Z", expect: {{status: unknown, reason: input_unavailable}}, input: {{minutes: null}}}}
"""


def factor_tool(version: int, factor: int) -> str:
    return f"""kind: tool
category: transform
id: load_factor
interface: 1
version: {version}
origin: local
text: {{name: "Lastfaktor", description: "Rechnet um.", help: "Wähle eine Dauer.", diagnosis: "Das sind {{value}} Sekunden.", unavailable: "Prüfe den Wert."}}
inputs:
  value: {{type: number, unit: "min", label: "Minuten", help: "Wähle eine Dauer."}}
  unit: {{type: text, required: false, label: "Gemeldete Einheit", help: "Eine andere Einheit wird abgewiesen."}}
settings: {{}}
outputs:
  value: {{type: number, unit: "s", label: "Sekunden", help: "Hier siehst du das Ergebnis."}}
requires: {{tool: 1}}
cost: small
spec: {{factor: {factor}, digits: 0}}
tests:
  cases:
    - {{case: two, input: {{value: 2}}, expect: {{status: valid, value: {2 * factor}}}}}
    - {{case: half, input: {{value: 1.5, unit: min}}, expect: {{status: valid, value: {3 * factor // 2}}}}}
    - {{case: hours, input: {{value: 2, unit: h}}, expect: {{status: unknown, reason: unit_mismatch}}}}
"""


HOST = """kind: contract_blueprint
id: load_host
version: 1
interface: 1
origin: local
text: {name: "Lastverbraucher", description: "Nutzt ein Werkzeug.", help: "Wähle die Quelle.", diagnosis: "Ergebnis: {result}.", unavailable: "Prüfe die Quelle."}
inputs:
  minutes: {type: number, required: true, quality: valid, minimum: 0, maximum: 10000, label: "Quelle", help: "Wähle die Quelle."}
settings: {}
outputs:
  result: {type: number, minimum: 0, maximum: 1000000, label: "Ergebnis", help: "Hier siehst du das Ergebnis."}
requires: {formula: 1, tool: 1}
cost: small
compute: {missing: {status: unknown, reason: input_unavailable}, guards: [], steps: {result: {use: "load_factor@1", take: value, with: {value: minutes}}}, return: [result]}
state: {}
schedule: {"on": [input_change, settings_change, start_up]}
# Zero holds for every factor, so both tool versions pass the consumer's own examples.
tests:
  defaults: {minutes: 0}
  cases:
    - {case: zero, now: "2030-01-01T12:00:00Z", expect: {status: valid, result: 0}}
    - {case: later, now: "2030-01-02T12:00:00Z", expect: {status: valid, result: 0}}
    - {case: missing, now: "2030-01-01T12:00:00Z", expect: {status: unknown, reason: input_unavailable}, input: {minutes: null}}
"""


def base_config() -> dict:
    return {
        "config_schema_version": 3,
        "fingerprint_version": 3,
        "dependencies": [{"dependency_id": "dep.load", "kind": "ha", "monitor": "internal"}],
        "sources": [
            {
                "source_id": "source.minutes",
                "source_type": "numeric",
                "source_origin": "local",
                "freshness": {"mode": "event_stateful", "future_tolerance_s": 1},
                "dependency_id": "dep.load",
                "physical_source_key": "physical.minutes",
                "value_schema": {"type": "number", "required": True, "physical_state": False},
            }
        ],
        "bindings": [
            {
                "binding_id": "binding.minutes",
                "source_id": "source.minutes",
                "adapter": {"kind": "ha_state", "ha_entity_id": "sensor.synthetic_minutes"},
                "transform": {"kind": "type_cast", "target": "number"},
            }
        ],
        "contracts": [],
        "catalogs": [],
    }


@asynccontextmanager
async def database():
    dsn = os.environ.get("TEST_DATABASE_DSN", "")
    parts = urlsplit(dsn)
    if not parts.path.endswith("_test"):
        raise SystemExit("TEST_DATABASE_DSN must name an isolated *_test database")
    name = "load_" + uuid4().hex + "_test"
    admin = await asyncpg.connect(dsn, ssl=False)
    try:
        await admin.execute(f'CREATE DATABASE "{name}"')
        try:
            yield urlunsplit(parts._replace(path="/" + name))
        finally:
            await admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
    finally:
        await admin.close()


async def opened(dsn: str, clock: FakeClock, *, object_storage: bool = True):
    store = PostgresStore(dsn, MIGRATIONS, tls=False, object_storage=object_storage)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    try:
        await runtime.start()
    except BaseException:
        await store.close()
        raise
    return runtime, store


async def closed(runtime, store) -> None:
    await runtime.stop()
    await store.close()


def commit(plan: dict) -> dict:
    return {
        "request_id": str(uuid4()),
        "plan_id": plan["plan_id"],
        "plan_digest": plan["plan_digest"],
    }


async def switch(runtime, body: dict) -> dict:
    plan = await execute(runtime, "preview", body, HUMAN)
    await execute(runtime, "activate", commit(plan), HUMAN)
    return plan


async def report_minutes(runtime, value: float, seq: int) -> None:
    await report(runtime, "minutes", value, seq)


async def report(runtime, name: str, value, seq: int) -> None:
    now = runtime.clock.now_utc()
    await runtime.submit(
        "observation",
        Observation(
            source_id=f"source.{name}",
            binding_id=f"binding.{name}",
            adapter="ha_state",
            value_raw=value,
            observation_kind="report",
            ha_last_reported=now,
            received_at=now,
            epoch_id=runtime.state.epoch_id,
            ingest_seq=seq,
            registry_revision=runtime.state.active_revision,
            reference_version=2,
        ),
    )


def answer(runtime, contract_id: str):
    return runtime.snapshot()["contracts"][contract_id]["fields"]["result"]["value"]


def users(contracts: int) -> list[dict]:
    return [
        {"contract_id": f"load.c{i}", "inputs": {"minutes": "source.minutes"}}
        for i in range(contracts - FOLLOWERS - 1)
    ]


def chain() -> list[dict]:
    refs = ["load.consumer.result", *(f"load.follow{i}.result" for i in range(1, FOLLOWERS))]
    return [
        {"contract_id": f"load.follow{i}", "inputs": {"minutes": ref}}
        for i, ref in enumerate(refs, 1)
    ]


async def build(dsn: str, clock: FakeClock, versions: int, contracts: int) -> None:
    """Fill one database: real contracts through the service, unused versions as rows."""
    runtime, store = await opened(dsn, clock, object_storage=False)
    try:
        draft = await runtime.submit("draft_create", {"config": base_config()})
        await activate_draft(runtime, draft, expected_active_revision=0)
    finally:
        await closed(runtime, store)

    runtime, store = await opened(dsn, clock)
    try:
        clock.advance(1)
        await report_minutes(runtime, 2, 1)
        progress(f"  building {contracts} contracts")
        await switch(runtime, {"source": value_blueprint(), "bindings": users(contracts)})
        await switch(
            runtime,
            {
                "source": HOST,
                "tools": {"load_factor@1": factor_tool(1, 60)},
                "bindings": [
                    {"contract_id": "load.consumer", "inputs": {"minutes": "source.minutes"}}
                ],
            },
        )
        await switch(runtime, {"source": value_blueprint(), "bindings": chain()})
        row = await store.writer.fetchval(
            "SELECT payload FROM extension_version WHERE key='load_value@1'"
        )
        stored = await store.writer.fetchval("SELECT count(*) FROM extension_version")
    finally:
        await closed(runtime, store)

    progress(f"  seeding {versions - stored} further versions")
    template = json.loads(row)
    rows = []
    for number in range(versions - stored):
        name = f"load_unused_{number}"
        source = template["source"].replace("id: load_value", f"id: {name}")
        payload = {**template, "id": name, "source": source, "digest": digest(source, {})}
        rows.append((f"{name}@1", json.dumps(payload)))
    connection = await asyncpg.connect(dsn, ssl=False)
    try:
        await connection.copy_records_to_table(
            "extension_version", records=rows, columns=("key", "payload")
        )
        await connection.execute("ANALYZE")
    finally:
        await connection.close()
