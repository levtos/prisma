"""Synthetic #189 target inventory, with reference checkpoints recorded on b33."""

import asyncio
import json
import os
from collections import Counter, defaultdict
from contextlib import asynccontextmanager
from copy import deepcopy
from datetime import timedelta
from itertools import count
from pathlib import Path
from time import perf_counter
from uuid import UUID

import aiohttp
import pytest

from core_contracts import operation_timing, persistence
from core_contracts.adapters.ha import BridgeAdapter
from core_contracts.adapters.mqtt import MQTTAdapter
from core_contracts.clock import FakeClock, SystemClock
from core_contracts.contract_types import type_registry
from core_contracts.extensions.catalog.managed_catalog import definition as catalog_definition
from core_contracts.extensions.catalog.managed_catalog import head, prepare
from core_contracts.model import canonical, checksum
from core_contracts.operations import OperationsSettings
from core_contracts.persistence import PostgresStore
from core_contracts.rules.catalog_models import CatalogWrite, EntryChange
from core_contracts.runtime import Runtime
from dev.truth_lane_profile import distribution

from .conftest import activate
from .test_catalog_playback import player_event
from .test_managed_catalog import change
from .test_postgres import MIGRATIONS, database
from .test_truth_shadow import (
    BASELINE,
    FIXTURES,
    INSTALLATION,
    START,
    ProjectionPeer,
    before_b2,
    comparable_node,
    ha_state,
    report,
    seed_catalog,
    shadow_document,
)

__all__ = ["database"]

GOLDEN = FIXTURES / "replay" / "truth-target-b33.json"


def target_document(config):
    document = shadow_document(config, replicas=11)
    root = Path(__file__).parents[1]
    definitions = json.loads(
        (root / "examples/completion-templates-v1.json").read_text(encoding="utf-8")
    )
    climate = next(item for item in definitions if item["type_id"] == "climate.room_temperature")
    boolean = {"type": "bool", "required": True, "physical_state": False}
    number = {"type": "number", "required": True, "physical_state": False}
    light = {
        "type_id": "lighting.synthetic_zone",
        "type_version": 1,
        "language_version": 6,
        "inputs": [
            {"name": "switched", "schema": boolean},
            {"name": "level", "schema": number},
        ],
        "schema": {
            "fields": {"value": boolean, "brightness": number},
            "available_projection": ["value"],
            "fixture": False,
        },
        "outputs": {
            "value": {"op": "input", "name": "switched"},
            "brightness": {"op": "input", "name": "level"},
        },
    }
    document["definitions"].extend([climate, light])
    for definition, amount, category in [(climate, 48, "climate"), (light, 44, "light")]:
        for index in range(amount):
            entity = f"light.synthetic_{index}" if category == "light" else f"sensor.room_{index}"
            inputs = []
            for item in definition["inputs"]:
                name, schema = item["name"], item["schema"]
                key = f"{category}.{index}.{name}"
                source = {
                    "source_id": f"source.{key}",
                    "source_type": "boolean" if schema["type"] == "bool" else "numeric",
                    "source_origin": "local",
                    "dependency_id": "dep.ha",
                    "physical_source_key": f"synthetic.{key}",
                    "value_schema": schema,
                    "freshness_selection": {
                        "kind": "own",
                        "rule": (
                            {"mode": "event_stateful", "future_tolerance_s": 0}
                            if category == "light"
                            else {"mode": "periodic_ttl", "interval_s": 67, "future_tolerance_s": 0}
                        ),
                    },
                }
                adapter = (
                    {"kind": "ha_attribute", "ha_entity_id": entity, "ha_attribute": "brightness"}
                    if name == "level"
                    else {"kind": "ha_state", "ha_entity_id": entity}
                )
                binding = {
                    "binding_id": f"binding.{key}",
                    "source_id": source["source_id"],
                    "adapter": adapter,
                    "transform": {"kind": "type_cast", "target": schema["type"]},
                }
                document["sources"].append(source)
                document["bindings"].append(binding)
                inputs.append({"name": name, "ref": source["source_id"]})
            document["contracts"].append(
                {
                    "contract_id": f"synthetic.{category}.{index}",
                    "type_id": definition["type_id"],
                    "type_version": 1,
                    "enabled": True,
                    "ha_projection": index < 12,
                    "parameters": {},
                    "inputs": inputs,
                }
            )
    control = next(row for row in document["contracts"] if row["type_id"] == "test.echo")
    control.update(
        contract_id="synthetic.light.control",
        type_id=light["type_id"],
        ha_projection=True,
        inputs=[
            {"name": "switched", "ref": "source.a"},
            {"name": "level", "ref": "source.light.0.level"},
        ],
    )
    primary = document["contracts"][0]
    for index in range(25):
        replica = deepcopy(primary)
        replica["contract_id"] = f"synthetic.media.{index}"
        replica["ha_projection"] = index < 8
        document["contracts"].append(replica)
    return document


async def change_catalog_head(runtime):
    catalog = catalog_definition(runtime.config, "media.homepods", 1)
    state = runtime.state.catalog_clone()
    previous = head(state, catalog)["revision"]
    entry = EntryChange.model_validate(
        change(
            canonical(["Synthetic Artist", "Synthetic Added Title"]),
            scope="homepods",
            classification="boost",
        )
    )
    request = CatalogWrite.model_construct(
        catalog_id=catalog.catalog_id,
        definition_version=catalog.version,
        expected_active_revision=state.active_revision,
        expected_content_revision=previous,
        request_id=str(UUID(int=191)),
        reason="Synthetic single catalog write",
        changes=(entry,),
    )
    prepare(state, runtime.config, request, None, runtime.clock.now_utc(), expanded_limit=100_000)
    await runtime._commit(state)
    assert head(runtime.state, catalog)["revision"] == previous + 1
    assert len(head(runtime.state, catalog)["entries"]) == 10_501


class MeteredPeer(ProjectionPeer):
    def __init__(self, samples):
        super().__init__()
        self.samples = samples
        self.dropped = asyncio.Event()
        self.drop_next = False

    async def send_json(self, request, *, dumps=json.dumps):
        self.samples["projection_bytes"].append(len(dumps(request).encode()))
        if self.drop_next:
            self.drop_next = False
            self.dropped.set()
            return
        await super().send_json(request, dumps=dumps)


@asynccontextmanager
async def adapters(runtime, samples):
    async with aiohttp.ClientSession() as session:
        bridge = BridgeAdapter(runtime, session, "ws://unused/websocket", "")
        peer = MeteredPeer(samples)
        bridge.connection = peer.connection
        bridge.projection_supported = bridge.projection_fields_supported = True
        bridge.projection_connected.set()
        mqtt = MQTTAdapter(runtime, session, "disabled", {}, "")
        await runtime.submit("mqtt_state", "connected")
        await runtime.submit("bridge_state", ("connected", "connected"))
        runtime.bridge_protocol_selected = 2
        runtime.bridge_features = ["contract_projection", "contract_projection_fields"]
        projection = asyncio.create_task(bridge.projection_worker())
        try:
            yield bridge, mqtt, peer
        finally:
            projection.cancel()
            await asyncio.gather(projection, return_exceptions=True)


async def projection_receipt(runtime, peer):
    async with asyncio.timeout(10):
        while (
            not peer.projections
            or peer.projections[-1]["publication_seq"] != runtime.state.publication_seq
        ):
            peer.changed.clear()
            await peer.changed.wait()


def ha_value(clock, value, **attributes):
    stamp = clock.now_utc().isoformat()
    return {
        "state": str(value),
        "attributes": attributes,
        "last_changed": stamp,
        "last_updated": stamp,
        "last_reported": stamp,
    }


async def ha_snapshot(runtime, bridge, states):
    await bridge.event({"kind": "snapshot", "states": states}, runtime.config)
    await runtime.queue.join()
    assert runtime.first_snapshot


def producer_state(node):
    node = comparable_node(node)
    temporal = node.get("temporal")
    retained = temporal.get("last_valid") if temporal else None
    if not retained or not retained.get("reasons"):
        return node
    # Grace uses this saved value's evidence, validity and origins. It creates
    # its own reasons and does not consult timestamps on these cached reasons.
    reasons = [
        {key: value for key, value in reason.items() if key != "since"}
        for reason in retained["reasons"]
    ]
    return {**node, "temporal": {**temporal, "last_valid": {**retained, "reasons": reasons}}}


def checkpoint(runtime, peer, label, history):
    tables = runtime.state.tables
    return {
        "event": label,
        "observations": checksum(tables["source_observation_current"]),
        "fields": checksum(tables["contract_state_current"]),
        "producer_state": checksum(
            {key: producer_state(node) for key, node in dict.items(tables["node_state"])}
        ),
        "side_effects": checksum(
            {
                "machines": tables["sm_instance"],
                "jobs": tables["service_job"],
                "notices": {
                    key: value
                    for key, value in dict.items(tables["service_state"])
                    if key.startswith("notice:")
                },
                "sightings": {
                    key: value
                    for key, value in dict.items(tables["catalog_sighting"])
                    if value["seen_count"] > 1
                },
            }
        ),
        # Both transports may group sends. Compare the acknowledged v1
        # snapshot and every durable contract envelope in sequence order.
        "projection": checksum(peer.projections[-1]),
        "publications": checksum(history),
    }


@pytest.mark.postgres
async def test_target_truth_trajectory(database, config, monkeypatch):
    before_b2(monkeypatch)
    counts = count(10_000)
    episodes = count(100_000)
    monkeypatch.setattr("core_contracts.runtime.uuid4", lambda: UUID(int=next(counts)))
    monkeypatch.setattr("core_contracts.notifications.uuid4", lambda: UUID(int=next(counts)))
    monkeypatch.setattr("core_contracts.statemachine.uuid4", lambda: UUID(int=next(episodes)))
    clock = FakeClock(START)
    wall = SystemClock()
    measured = False
    checksum_at = None
    samples = defaultdict(list)
    trace = []
    sampler_type = getattr(operation_timing, "StallSampler", None)
    sampler = None
    started = perf_counter()
    encoded_changes = persistence.encoded_changes

    def measured_changes(*args, **kwargs):
        changes = encoded_changes(*args, **kwargs)
        if measured:
            samples["sql_rows"].append(len(changes))
            samples["sql_payload_bytes"].append(
                sum(
                    len(value.encode())
                    for _, row in changes
                    for value in row
                    if isinstance(value, str)
                )
            )
            samples["catalog_head_bytes"].extend(
                len(row[-1].encode())
                for sql, row in changes
                if "catalog_head" in sql and isinstance(row[-1], str)
            )
        return changes

    monkeypatch.setattr(persistence, "encoded_changes", measured_changes)
    store = PostgresStore(database, MIGRATIONS, tls=False)

    async def start_runtime():
        local = Runtime(
            store,
            clock,
            type_registry(include_test_types=True),
            operations=OperationsSettings(projection_timeout_s=1),
        )
        local.installation_id = INSTALLATION
        put, take = local.queue.put_nowait, local.queue.get_nowait
        queued = {}

        def record_put(work):
            if work.operation == "observation" and measured:
                queued[id(work)] = perf_counter()
            return put(work)

        def record_take():
            work = take()
            if (at := queued.pop(id(work), None)) is not None:
                samples["observation_queue_age_ms"].append((perf_counter() - at) * 1000)
            return work

        monkeypatch.setattr(local.queue, "put_nowait", record_put)
        monkeypatch.setattr(local.queue, "get_nowait", record_take)
        before = perf_counter()
        await local.start()
        samples["start_ms"].append((perf_counter() - before) * 1000)
        for phase, duration in (local.service_state().get("startup") or {}).items():
            samples[f"startup_{phase}_ms"].append(duration)
        return local

    last_sequence = 0

    async def capture(label):
        nonlocal checksum_at, last_sequence
        await runtime.queue.join()
        await projection_receipt(runtime, peer)
        sequence = runtime.state.publication_seq
        last_delta = None
        while not publications.empty():
            event = publications.get_nowait()
            if event["type"] == "delta":
                last_delta = event
        if last_delta:
            assert last_delta["publication_seq"] == sequence
            assert last_delta["contracts"] == runtime.state.tables["contract_state_current"]
        records = await store._writer().fetch(
            """SELECT payload FROM contract_state_history
               WHERE ((payload->>'publication_seq')::bigint) > $1
                 AND ((payload->>'publication_seq')::bigint) <= $2
               ORDER BY ((payload->>'publication_seq')::bigint), key""",
            last_sequence,
            sequence,
        )
        last_sequence = sequence
        checksum_at = perf_counter()
        trace.append(
            checkpoint(runtime, peer, label, [json.loads(record["payload"]) for record in records])
        )

    async def loop_meter():
        while True:
            before = perf_counter()
            await wall.sleep(0.02)
            if sampler is not None:
                sampler.heartbeat = perf_counter()
            if measured and (checksum_at is None or checksum_at < before):
                samples["loop_delay_ms"].append(max(0, (perf_counter() - before) * 1000 - 20))

    await store.open()
    runtime = await start_runtime()
    lag = None
    sampler_report = None
    try:
        document = target_document(config)
        inventory = Counter(item["type_id"].split(".")[0] for item in document["contracts"])
        assert 290 <= len(document["contracts"]) <= 320 and 290 <= len(document["sources"]) <= 320
        assert all(inventory[category] >= 25 for category in ("media", "lighting", "climate"))
        assert "test" not in inventory
        await activate(runtime, document)
        await seed_catalog(runtime, 3)
        assert len(runtime.state.tables["catalog_sighting"]) == 10_500
        if sampler_type is not None:
            sampler = sampler_type()
            sampler.thread.start()
        lag = asyncio.create_task(loop_meter())
        async with adapters(runtime, samples) as (bridge, mqtt, peer):
            publications = runtime.subscribe(max_queue=100)
            for name in list(samples):
                if name != "start_ms":
                    samples[name].clear()
            measured = True
            states = {
                **{
                    f"light.synthetic_{i}": ha_value(clock, "on", brightness=110) for i in range(44)
                },
                **{f"sensor.room_{i}": ha_value(clock, 21.5) for i in range(48)},
                "sensor.example_1": ha_value(clock, "off"),
                "binary_sensor.shadow_media": ha_value(clock, "on"),
            }
            before = perf_counter()
            await ha_snapshot(runtime, bridge, states)
            samples["snapshot_ms"].append((perf_counter() - before) * 1000)
            await capture("initial-snapshot")
            timing = getattr(runtime, "truth_timings", None)
            before_tick = timing.tick_evaluated if timing else 0
            before = perf_counter()
            await runtime.submit("tick")
            samples["idle_tick_ms"].append((perf_counter() - before) * 1000)
            if timing:
                assert timing.tick_evaluated == before_tick
                samples["idle_tick_evaluated"].append(0)
            assert runtime.state.publication_seq == peer.projections[-1]["publication_seq"]
            await ha_state(runtime, bridge, "sensor.room_0", "22.0")
            await player_event(runtime, bridge, "Synthetic Artist", "Synthetic Title 00001")
            await capture("climate-and-catalog-hit")
            binding = next(
                b for b in runtime.config.bindings if b.adapter.mqtt_time_path == "last_seen"
            )
            assert binding.source_id in runtime._structure(runtime.config).protected
            size = float(os.getenv("WUSCHEL_TARGET_PROFILE_SECONDS", "0"))
            for index in range(12):
                if size:
                    await wall.sleep(size / 12)
                clock.advance(2)
                began = perf_counter()
                await report(runtime, mqtt, binding, clock.now_utc(), bool(index % 2))
                await projection_receipt(runtime, peer)
                samples["report_to_ack_ms"].append((perf_counter() - began) * 1000)
                await capture(f"mqtt-{index:02}")
            clock.advance(2)
            stamp = clock.now_utc()
            await report(runtime, mqtt, binding, stamp, True)
            await capture("same-value-new-measurement")
            await report(runtime, mqtt, binding, stamp, True, retained=True)
            await report(runtime, mqtt, binding, stamp - timedelta(seconds=1), False)
            await capture("late-and-retained")
            initial_rows = len(samples["sql_rows"])
            burst = []
            for index in range(6):
                clock.advance(0.01)
                payload = json.dumps(
                    {
                        binding.adapter.mqtt_value_path: bool(index % 2),
                        "last_seen": clock.now_utc().isoformat(),
                    }
                ).encode()
                observation = mqtt.observation(binding, runtime.config, payload, False, 1)
                assert observation is not None
                burst.append(observation.reference)
                runtime.ingest(observation)
            await capture("protected-opposite-movement-burst")
            stored = [
                await store.get("source_observation_history", reference) for reference in burst
            ]
            assert all(item is not None for item in stored)
            assert [item["value_raw"] for item in stored] == [False, True] * 3
            samples["burst_sql_rows"].extend(samples["sql_rows"][initial_rows:])
            # Drop one real projection request. The following publication must be
            # retried and acknowledged on the same connection.
            peer.drop_next = True
            await ha_state(runtime, bridge, "sensor.example_1", "on")
            await asyncio.wait_for(peer.dropped.wait(), 5)
            await wall.sleep(1.05)
            clock.advance(0.5)
            await capture("projection-ack-retry")
            await runtime.submit("bridge_state", ("unavailable", "stopping"))
            await capture("core-down")
            assert runtime.mqtt == "connected"
            clock.advance(1)
            await report(runtime, mqtt, binding, clock.now_utc(), False)
            await capture("mqtt-while-core-down")
            bridge.contexts.set_epoch(str(UUID(int=333)))
            await runtime.submit("bridge_state", ("connected", "connected"))
            await ha_snapshot(runtime, bridge, states)
            await capture("core-restart-snapshot")
            before_tick = timing.tick_evaluated if timing else 0
            clock.advance(90)
            before = perf_counter()
            await runtime.submit("tick")
            samples["due_tick_ms"].append((perf_counter() - before) * 1000)
            if timing:
                samples["due_tick_evaluated"].append(timing.tick_evaluated - before_tick)
            await capture("forward-time-jump")
            while job := await runtime.submit("service_claim"):
                before = perf_counter()
                await runtime.submit(
                    "service_complete",
                    {"job_id": job["job_id"], "response": {"outcome": "completed"}},
                )
                samples["service_complete_ms"].append((perf_counter() - before) * 1000)
            await capture("service-complete")
            clock.jump(-10)
            await runtime.submit("tick")
            await capture("backward-time-jump")
            timing = getattr(runtime, "truth_timings", None)
            if timing:
                for name, values in timing.samples.items():
                    samples[f"phase_{name}_ms"].extend(values)
                samples["tick_max_evaluated"].append(timing.tick_evaluated_max)
                if timing.block_total_ms:
                    samples["unassigned_block_percent"].append(
                        100 * timing.block_unassigned_ms / timing.block_total_ms
                    )
        await runtime.stop()
        await store.close()
        await store.open()
        runtime = await start_runtime()
        async with adapters(runtime, samples) as (bridge, mqtt, peer):
            publications = runtime.subscribe(max_queue=100)
            await capture("wuschel-restart-restore")
            await ha_snapshot(
                runtime,
                bridge,
                {
                    "sensor.example_1": ha_value(clock, "on"),
                    "sensor.room_0": ha_value(clock, 22),
                },
            )
            await capture("wuschel-restart-snapshot")
            before = perf_counter()
            await change_catalog_head(runtime)
            samples["single_catalog_change_ms"].append((perf_counter() - before) * 1000)
            for phase, duration in store.last_commit_timing.items():
                if phase.endswith("_ms"):
                    samples[f"catalog_{phase}"].append(duration)
            await capture("catalog-write-after-restart")
        result = {"reference_commit": BASELINE, "trace": trace}
        if os.getenv("WUSCHEL_TARGET_RECORD_B33") == BASELINE:
            GOLDEN.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        reference = json.loads(GOLDEN.read_text(encoding="utf-8"))
        assert reference["reference_commit"] == BASELINE
        assert len(reference["trace"]) == len(trace)
        for actual, expected in zip(trace, reference["trace"], strict=True):
            for name in actual:
                assert actual[name] == expected[name], (actual["event"], name)
    finally:
        measured = False
        if lag:
            lag.cancel()
            await asyncio.gather(lag, return_exceptions=True)
        if sampler:
            sampler_report = sampler.take()
            sampler.stop.set()
            sampler.thread.join(timeout=1)
        await runtime.stop()
        await store.close()
        if "document" in locals():
            print(
                json.dumps(
                    {
                        "contracts": len(document["contracts"]),
                        "sources": len(document["sources"]),
                        "contract_families": inventory,
                        "catalog_entries_and_sightings": 10_500,
                        "elapsed_s": round(perf_counter() - started, 2),
                        "metrics": {
                            name: (
                                distribution(values)
                                if name.endswith("_ms")
                                else {
                                    key.removesuffix("_ms"): value
                                    for key, value in distribution(values).items()
                                }
                            )
                            for name, values in samples.items()
                            if values
                        },
                        "sampled_stalls": sampler_report,
                    },
                    sort_keys=True,
                )
            )
