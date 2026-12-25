""" "Seit" survives a restart: the same answer before and after keeps its beginning (#346)."""

from datetime import datetime, timedelta

import pytest

from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_runtime import obs


def field(runtime, key="fixture.echo"):
    return runtime.snapshot()["contracts"][key]["fields"]["value"]


def since(runtime, key="fixture.echo"):
    return field(runtime, key)["since_at"]


async def restarted(runtime):
    again = Runtime(runtime.store, runtime.clock, type_registry())
    await again.start()
    return again


async def report(runtime, value, seq, **kwargs):
    await runtime.submit(
        "observation", obs(runtime, value).model_copy(update={"ingest_seq": seq, **kwargs})
    )


async def test_the_same_answer_keeps_its_beginning(runtime, config):
    await activate(runtime, config)
    await report(runtime, True, 1)
    begun = since(runtime)
    for number in range(2):
        runtime.clock.advance(600)
        runtime = await restarted(runtime)
        # Two restarts before the first report are one interruption.
        assert field(runtime)["status"] == "unknown" and since(runtime) is None
    runtime.clock.advance(30)
    await report(runtime, True, 1)
    assert field(runtime)["status"] == "valid"
    assert since(runtime) == begun
    runtime.clock.advance(600)
    await report(runtime, True, 2)
    assert since(runtime) == begun
    runtime = await restarted(runtime)
    runtime.clock.advance(30)
    await report(runtime, True, 1)
    assert since(runtime) == begun


async def test_another_answer_begins_now(runtime, config):
    await activate(runtime, config)
    await report(runtime, True, 1)
    runtime.clock.advance(600)
    runtime = await restarted(runtime)
    runtime.clock.advance(30)
    await report(runtime, False, 1)
    changed = since(runtime)
    assert datetime.fromisoformat(changed) == runtime.clock.now_utc()
    runtime.clock.advance(60)
    # The answer from before the restart is over; it never comes back with its old beginning.
    await report(runtime, True, 2)
    assert since(runtime) > changed


@pytest.mark.parametrize("home_assistant_too", [False, True])
async def test_the_time_of_home_assistant_does_not_shorten_it(runtime, config, home_assistant_too):
    """After its own restart Home Assistant names its start as the last change."""
    await activate(runtime, config)
    changed = runtime.clock.now_utc() - timedelta(hours=3)
    await report(runtime, True, 1, ha_last_changed=changed)
    begun = since(runtime)
    runtime.clock.advance(600)
    runtime = await restarted(runtime)
    if home_assistant_too:
        changed = runtime.clock.now_utc()
    for seq in (1, 2, 3):
        runtime.clock.advance(60)
        await report(runtime, True, seq, ha_last_changed=changed)
        assert since(runtime) == begun
    changed = runtime.clock.now_utc()
    await report(runtime, False, 4, ha_last_changed=changed)
    runtime.clock.advance(60)
    await report(runtime, True, 5, ha_last_changed=runtime.clock.now_utc())
    assert since(runtime) > begun


async def test_other_contracts_still_measure_from_what_is_proven(runtime, config):
    config["contracts"].append(
        {
            **config["contracts"][0],
            "contract_id": "fixture.next",
            "inputs": [{"name": "a", "ref": "fixture.echo"}],
        }
    )
    await activate(runtime, config)
    await report(runtime, True, 1)
    begun = since(runtime)
    runtime.clock.advance(600)
    runtime = await restarted(runtime)
    runtime.clock.advance(30)
    now = runtime.clock.now_utc()
    await report(runtime, True, 1)
    assert since(runtime) == since(runtime, "fixture.next") == begun
    contract = next(c for c in runtime.config.contracts if c.contract_id == "fixture.next")
    seen = runtime._inputs(contract, runtime.config, runtime.state)["a"]
    assert seen.since_at == now
