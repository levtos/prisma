"""Package 3: exercise the serial writer with synthetic evidence and a controlled clock."""

from datetime import timedelta

from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.blueprint_runtime import advance_slots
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
