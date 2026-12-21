"""Package 3: exercise the serial writer with synthetic evidence and a controlled clock."""

from datetime import timedelta

import pytest

from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.blueprint_runtime import advance_slots
from core_contracts.declarative import EvaluationGroup
from core_contracts.producer import Context
from core_contracts.rules.blueprint import compile_blueprint, instant
from core_contracts.runtime import Runtime
from tests.conftest import activate
from tests.test_blueprint import SOURCE, commit, install_inputs
from tests.test_runtime import obs

KEY = "demo.phases"
START = "2026-01-01T00:00:00Z"
END = "2026-01-02T00:00:00Z"


def event(runtime, name, value, seq):
    return obs(runtime, value).model_copy(
        update={"binding_id": "binding." + name, "source_id": "source." + name, "ingest_seq": seq}
    )


async def installed(runtime, config):
    binding = install_inputs(config)
    await activate(runtime, config)
    await runtime.submit("observation", event(runtime, "start", START, 1))
    await runtime.submit("observation", event(runtime, "end", END, 2))
    plan = await execute(runtime, "preview", {"source": SOURCE, "bindings": [binding]}, HUMAN)
    await execute(runtime, "activate", commit(plan), HUMAN)
    return binding


def slot(runtime):
    node = runtime.state.peek("node_state", KEY)
    return next(iter(node["rules"]["blueprint"]["slots"].values()))


async def test_switch_and_restore_keep_absolute_due(runtime, config):
    await installed(runtime, config)
    first = dict(slot(runtime))
    assert first["deadline"] == "2026-01-01T13:00:00Z"
    runtime.clock.advance(3599)
    source = SOURCE.replace("version: 1", "version: 2").replace("Du siehst", "Du erkennst")
    plan = await execute(runtime, "preview", {"source": source}, HUMAN)
    await execute(runtime, "activate", commit(plan), HUMAN)
    assert slot(runtime) == {**first, "generation": 3, "previous": 13}
    await runtime.stop()
    restarted = Runtime(runtime.store, runtime.clock, runtime.types)
    await restarted.start()
    try:
        assert slot(restarted)["deadline"] == first["deadline"]
        # HA evidence must be confirmed again after a process restart.
        assert slot(restarted)["value"] is None
        await restarted.submit("observation", event(restarted, "start", START, 3))
        await restarted.submit("observation", event(restarted, "end", END, 4))
        assert slot(restarted)["value"] == 13
        restarted.clock.advance(1)
        await restarted.submit("tick")
        assert slot(restarted)["value"] == 14
        assert slot(restarted)["previous"] == 13
        seq = restarted.state.publication_seq
        await restarted.submit("tick")
        assert restarted.state.publication_seq == seq
    finally:
        await restarted.stop()


async def test_shorter_and_longer_ttl_reassess_the_original_measurement(runtime, config):
    from core_contracts.registry import storage_document

    await installed(runtime, config)
    initial = dict(slot(runtime))
    runtime.clock.advance(30)
    for seconds in (10, 60):
        document = storage_document(runtime.config)
        source = next(s for s in document["sources"] if s["source_id"] == "source.end")
        source["freshness"] = {
            "mode": "periodic_ttl",
            "interval_s": seconds,
            "future_tolerance_s": 1,
        }
        await activate(runtime, document)
        current = slot(runtime)
        if seconds == 10:
            assert current["value"] is None and current["since"] is None
        else:
            assert current["measured_at"] == initial["measured_at"]
            assert current["value"] == 13 and current["since"] == "2026-01-01T12:00:30Z"
            assert current["deadline"] == initial["deadline"]
            assert current["valid_until"] == "2026-01-01T12:01:00.000001Z"


def test_expiry_gap_and_independent_slot_compatibility():
    program = compile_blueprint(SOURCE)
    observed = instant("2026-01-01T12:00:00Z")
    values = {"start": START, "end": END}

    def step(old, seconds, inputs=values, source="a", ttl=60):
        now = observed + timedelta(seconds=seconds)
        return advance_slots(
            program,
            {},
            {"start": source},
            old,
            inputs,
            program.evaluate(inputs, {}, now),
            now,
            observed,
            1,
            observed + timedelta(seconds=ttl, microseconds=1),
        )

    initial = step({}, 0)
    key, first = next(iter(initial.items()))
    assert step(initial, 60)[key]["since"] == first["since"]
    extended = step(initial, 61, ttl=120)[key]
    assert extended["since"] == "2026-01-01T12:01:01Z"
    assert extended["measured_at"] == first["measured_at"]
    assert extended["deadline"] == first["deadline"]
    assert step(initial, 2, source="b")[key]["previous"] is None
    gap = step(initial, 10, {})
    assert gap[key]["since"] is None and gap[key]["deadline"] == first["deadline"]
    assert step(gap, 3600, {})[key]["deadline"] is None
    assert step(gap, 20)[key]["since"] != first["since"]
    assert step(initial, 3, {**values, "end": "2026-01-01T18:00:00Z"})[key]["previous"] is None


async def test_input_wins_tie_and_retransmission_does_not_reopen_interval(runtime, config):
    await installed(runtime, config)
    seq = runtime.state.publication_seq
    runtime.clock.advance(3600)  # alarm queued first
    changed = event(runtime, "end", "2026-01-03T00:00:00Z", 9)
    runtime.ingest(changed)
    await runtime.queue.join()
    assert runtime.state.publication_seq == seq + 1
    assert slot(runtime)["value"] == 7
    await runtime.submit("observation", event(runtime, "end", END, 10))
    assert slot(runtime)["value"] == 14
    seq = runtime.state.publication_seq
    await runtime.submit("observation", changed)
    assert runtime.state.publication_seq == seq
    assert slot(runtime)["value"] == 14


async def test_group_rejects_replaced_generation_and_partial_result(runtime, config):
    await installed(runtime, config)
    contract = next(c for c in runtime.config.contracts if c.contract_id == KEY)
    state = runtime.state.clone()
    ctx = Context(runtime.clock, {}, contract, {}, {}, state, "input", "valid", None)
    ticket = EvaluationGroup.begin(ctx)
    with pytest.raises(ValueError, match="incomplete_result"):
        ticket.validate(ctx, {}, {"phase"})
    state.tables["extension_binding"][KEY]["generation"] += 1
    with pytest.raises(ValueError, match="superseded_result"):
        ticket.validate(ctx, {}, set())


async def test_late_group_is_discarded_without_losing_independent_branch(
    runtime, config, monkeypatch
):
    await installed(runtime, config)
    await runtime.submit("observation", obs(runtime))
    previous = dict(slot(runtime))
    program = compile_blueprint(runtime.config.definitions[-1].blueprint)
    original = program.evaluate

    def slow(*args):
        result = original(*args)
        runtime.clock.advance(3)
        return result

    monkeypatch.setattr(program, "evaluate", slow)
    await runtime.submit("observation", event(runtime, "end", "2026-01-03T00:00:00Z", 3))
    contracts = runtime.snapshot()["contracts"]
    assert {v["status"] for v in contracts[KEY]["fields"].values()} == {"unknown"}
    assert contracts["fixture.echo"]["fields"]["value"]["value"] is True
    assert slot(runtime) == previous


def test_replaced_alarm_at_same_instant_only_fires_once():
    from core_contracts.evaluation_deadlines import EvaluationDeadlines

    deadlines = EvaluationDeadlines((1, "epoch"))
    fired = []
    replaced = deadlines.alarm(lambda: fired.append(1))
    current = deadlines.alarm(lambda: fired.append(2))
    replaced()
    current()
    current()
    assert fired == [2]
