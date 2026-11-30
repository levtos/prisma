"""Dirty-key equivalence, nested writes and ownership at the commit boundary."""

import copy
from contextvars import ContextVar

import pytest

from core_contracts.persistence import MemoryStore, State, encoded_changes
from core_contracts.state_tracking import RowDict

from .conftest import activate
from .test_b23_acceptance import scale_runtime
from .test_runtime import obs


@pytest.mark.parametrize(
    "change",
    [
        lambda row: row["nested"].update(count=2),
        lambda row: row["nested"].pop("count"),
        lambda row: row["items"][0].update(count=3),
        lambda row: row["items"].append({"count": 4}),
        lambda row: row["items"].extend([{"count": 5}]),
        lambda row: row["items"].insert(0, {"count": 6}),
        lambda row: row["items"].pop(),
        lambda row: row["items"].reverse(),
        lambda row: row["items"].__setitem__(slice(None), [{"count": 7}]),
        lambda row: row["items"].__delitem__(slice(None)),
    ],
)
async def test_nested_writes_are_tracked_without_crossing_snapshot_ownership(change):
    store = MemoryStore()
    store.verify_changes = True
    state = State()
    state.tables["service_state"]["synthetic"] = {
        "nested": {"count": 1},
        "items": [{"count": 1}, {"count": 2}],
    }
    await store.commit(state)
    before = state.model_dump()
    fork = state.clone()
    change(fork.tables["service_state"]["synthetic"])
    assert state.model_dump() == before
    assert fork._changes.changed == {"service_state": {"synthetic"}}
    await store.commit(fork)
    assert (
        await store.get("service_state", "synthetic") == fork.tables["service_state"]["synthetic"]
    )
    assert state.model_dump() == before


async def test_source_writes_after_fork_and_store_writes_after_load_are_isolated():
    store = MemoryStore()
    state = State()
    state.tables["service_state"]["synthetic"] = {"nested": {"count": 1}}
    await store.commit(state)
    fork = state.clone()
    state.tables["service_state"]["synthetic"]["nested"]["count"] = 2
    assert fork.tables["service_state"]["synthetic"]["nested"]["count"] == 1
    loaded = await store.load()
    store.state.tables["service_state"]["synthetic"]["nested"]["count"] = 3
    assert loaded.tables["service_state"]["synthetic"]["nested"]["count"] == 1
    loaded.tables["service_state"]["synthetic"]["nested"]["count"] = 4
    assert (await store.get("service_state", "synthetic"))["nested"]["count"] == 3


async def test_reads_do_not_dirty_rows_and_successful_commit_detaches_local_aliases():
    store = MemoryStore()
    state = State()
    row = {"items": [{"count": 1}]}
    state.tables["service_state"]["synthetic"] = row
    row["items"][0]["count"] = 2
    await store.commit(state)
    row["items"][0]["count"] = 3
    assert state.tables["service_state"]["synthetic"]["items"][0]["count"] == 2
    fork = state.clone()
    assert list(fork.tables["service_state"].values())[0]["items"][0]["count"] == 2
    assert not any(fork._changes.changed.values())
    assert encoded_changes(store.state, fork, verify=True) == []


def test_live_fork_does_not_detach_clean_row_leases(monkeypatch):
    from core_contracts import persistence

    state = State()
    rows = state.tables["service_state"]
    rows.update({f"synthetic_{i}": {"nested": {"count": 1}} for i in range(100)})
    state.clean()
    leases = list(rows.values())
    leases[0]["nested"]["count"] = 2
    detached_keys = []
    detach = persistence.detached

    def counted(value, owner, **kwargs):
        if owner.table == "service_state":
            detached_keys.append(owner.key)
        return detach(value, owner, **kwargs)

    monkeypatch.setattr(persistence, "detached", counted)
    fork = state.live_clone()
    assert detached_keys == ["synthetic_0"]
    assert fork.peek("service_state", "synthetic_0")["nested"]["count"] == 2
    leases[1]["nested"]["count"] = 3
    assert fork.peek("service_state", "synthetic_1")["nested"]["count"] == 1


async def test_failed_commit_keeps_basis_and_all_dirty_mutations_for_retry():
    store = MemoryStore()
    store.verify_changes = True
    state = State()
    state.tables["service_state"]["synthetic"] = {"count": 1}
    await store.commit(state)
    fork = state.clone()
    fork.tables["service_state"]["synthetic"]["count"] = 2
    fork.tables["service_state"]["new"] = {"count": 3}
    del fork.tables["service_state"]["synthetic"]
    original = store.state.model_dump()
    store.before_commit = lambda: (_ for _ in ()).throw(OSError("synthetic rollback"))
    with pytest.raises(OSError):
        await store.commit(fork)
    assert store.state.model_dump() == original
    assert fork.generation == state.generation
    store.before_commit = None
    await store.commit(fork)
    assert await store.get("service_state", "synthetic") is None
    assert await store.get("service_state", "new") == {"count": 3}


async def test_editing_a_popped_row_cannot_cancel_its_pending_delete():
    store = MemoryStore()
    store.verify_changes = True
    state = State()
    state.tables["service_state"]["synthetic"] = {"nested": {"count": 1}}
    await store.commit(state)
    staged = state.clone()
    removed = staged.tables["service_state"].pop("synthetic")
    removed["nested"]["count"] = 2
    await store.commit(staged)
    assert await store.get("service_state", "synthetic") is None
    assert state.tables["service_state"]["synthetic"]["nested"]["count"] == 1


@pytest.mark.parametrize("scale", [1, 3])
async def test_single_changed_contract_touches_only_its_current_row_and_latch(
    runtime, config, monkeypatch, scale
):
    contract = config["contracts"][0]
    contract.update(
        type_id="test.boolean",
        parameters={"operator": "bucket", "lower": 3, "upper": 5, "initial": False},
    )
    for index in range(34 * scale - 1):
        source_id = f"source.unrelated_{index}"
        config["sources"].append(
            {
                **config["sources"][0],
                "source_id": source_id,
                "physical_source_key": f"physical.unrelated_{index}",
            }
        )
        config["bindings"].append(
            {
                **config["bindings"][0],
                "binding_id": f"binding.unrelated_{index}",
                "source_id": source_id,
                "adapter": {"kind": "ha_state", "ha_entity_id": f"sensor.unrelated_{index}"},
            }
        )
        config["contracts"].append(
            {
                **contract,
                "contract_id": f"fixture.unrelated_{index}",
                "inputs": [{"name": "a", "ref": source_id}],
            }
        )
    await activate(runtime, config)
    await runtime.submit("observation", obs(runtime, 2))
    runtime.clock.advance(0.1)
    prior = runtime.state
    latches = dict(runtime.latches)
    assert len(latches) == 34 * scale
    assert isinstance(prior.peek("contract_state_current", "fixture.unrelated_0"), RowDict)
    commit = runtime.store.commit

    async def checked(next_state):
        assert next_state._changes.changed["contract_state_current"] == {"fixture.echo"}
        assert not next_state._changes.deleted.get("contract_state_current")
        batch = encoded_changes(runtime.store.state, next_state, verify=True)
        assert batch.upserts["contract_state_current"].keys() == {"fixture.echo"}
        assert set(batch.upserts.get("node_state", ())) <= {"fixture.echo"}
        await commit(next_state)

    with monkeypatch.context() as patch:
        patch.setattr(runtime.store, "commit", checked)
        await runtime.submit("observation", obs(runtime, 6))

    assert runtime.evaluation_stats["evaluated"] == 1
    assert runtime.evaluation_copies == {"latches": 1, "nodes": 1}
    for item in config["contracts"][1:]:
        key = item["contract_id"]
        for table in ("contract_state_current", "node_state", "contract_lifecycle"):
            assert runtime.state.peek(table, key) is prior.peek(table, key)
        assert runtime.latches[key] is latches[key]
    assert runtime.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]["value"] is True


async def test_live_size_full_comparison_equivalence_for_observations_and_management(monkeypatch):
    from core_contracts import persistence

    store = MemoryStore()
    store.verify_changes = True
    comparisons = []
    original = persistence.full_encoded_changes

    def oracle(previous, staged, *, projected_registry=False):
        result = original(previous, staged, projected_registry=projected_registry)
        comparisons.append(len(result))
        return result

    monkeypatch.setattr(persistence, "full_encoded_changes", oracle)
    runtime, config = await scale_runtime(store)
    try:
        for index in range(40):
            runtime.clock.now_utc()
            await runtime.submit(
                "observation",
                obs(runtime, bool(index % 2)).model_copy(
                    update={
                        "source_id": "source.synthetic0",
                        "binding_id": "binding.synthetic0",
                        "ingest_seq": index + 1,
                    }
                ),
            )
        draft = await runtime.submit("draft_create", {"config": copy.deepcopy(config)})
        changed = copy.deepcopy(config)
        changed["contracts"][0]["display_name"] = "Synthetic P7 label"
        await runtime.submit(
            "draft_update",
            {
                "draft_id": draft["draft_id"],
                "draft_version": draft["draft_version"],
                "config": changed,
            },
        )
        await activate(runtime, changed)
        staged = runtime.state.clone()
        staged.tables["service_state"]["synthetic:p7"] = {"nested": {"values": [1, 2]}}
        await runtime._commit(staged)
        staged = runtime.state.clone()
        staged.tables["service_state"]["synthetic:p7"]["nested"]["values"].append(3)
        await runtime._commit(staged)
        staged = runtime.state.clone()
        del staged.tables["service_state"]["synthetic:p7"]
        await runtime._commit(staged)
        assert comparisons and len(comparisons) > 60
        assert store.state.tables["source_observation_history"]
        assert store.state.publications
        assert not runtime.state._changes.changed
    finally:
        await runtime.stop()


async def test_memory_commit_never_clones_the_whole_state(monkeypatch):
    store = MemoryStore()
    state = State()
    state.tables["service_state"]["synthetic"] = {"count": 1}
    in_commit = ContextVar("p7_commit", default=False)
    clone = State.clone

    def guarded_clone(self):
        assert not in_commit.get(), "State.clone in commit"
        return clone(self)

    monkeypatch.setattr(State, "clone", guarded_clone)
    token = in_commit.set(True)
    try:
        await store.commit(state)
    finally:
        in_commit.reset(token)
    assert store.last_commit_timing["clone_calls"] == 0
