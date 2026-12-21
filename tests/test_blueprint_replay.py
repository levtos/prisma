"""Real writer order, bounded history reads, and incomplete evidence."""

from copy import deepcopy

from core_contracts.blueprint_changes import HUMAN, execute
from tests.test_blueprint import SOURCE, commit
from tests.test_blueprint_evaluation import END, KEY, event, installed


async def replay(runtime):
    plan = await execute(
        runtime, "replay", {"source": SOURCE.replace("version: 1", "version: 2")}, HUMAN
    )
    return plan["comparison"][KEY]["history"]


async def test_multiple_pages_have_a_fixed_upper_bound_and_no_effects(runtime, config, monkeypatch):
    await installed(runtime, config)
    for i in range(258):
        if i == 128:
            await runtime.queue.join()
        # Reverse device numbers. All arrivals have the same timestamp.
        runtime.ingest(event(runtime, "end", END if i % 2 else "2026-01-03T00:00:00Z", 500 - i))
    await runtime.queue.join()
    prefix = runtime.state.publication_seq
    pages = []
    original = runtime.store.replay_page

    async def page(*args):
        rows = await original(*args)
        pages.append(len(rows))
        return rows

    monkeypatch.setattr(runtime.store, "replay_page", page)
    result = await replay(runtime)
    assert pages == [256, 3]
    assert result["complete"] and result["changed"] == 0
    assert result["compared"] == 259
    assert [s["before"]["phase"] for s in result["samples"]] == [13, 7] * 4
    assert runtime.state.publication_seq == result["through"] == prefix
    assert not runtime.state.tables["extension_probe"]


async def test_linked_inputs_share_end_and_replay_the_published_field(runtime, config, monkeypatch):
    from core_contracts.declarative import EvaluationGroup

    binding = await installed(runtime, config)
    child = {
        "contract_id": "demo.child",
        "inputs": {"start": "source.start", "end": KEY + ".next_change"},
    }
    plan = await execute(runtime, "preview", {"source": SOURCE, "bindings": [child]}, HUMAN)
    await execute(runtime, "activate", commit(plan), HUMAN)
    ends = {}
    original = EvaluationGroup.validate

    def record(group, ctx, values, expected):
        ends[group.owner] = group.end
        original(group, ctx, values, expected)
        if group.owner == KEY:
            runtime.clock.advance(0.1)

    monkeypatch.setattr(EvaluationGroup, "validate", record)
    await runtime.submit("observation", event(runtime, "end", "2026-01-03T00:00:00Z", 5))
    assert ends[KEY] == ends["demo.child"]
    result = await execute(
        runtime, "replay", {"source": SOURCE, "bindings": [child, binding]}, HUMAN
    )
    history = result["comparison"]["demo.child"]["history"]
    assert history["complete"] and history["compared"] == 2 and history["changed"] == 0


async def test_overflow_is_visible_even_with_comparable_rows(runtime, config):
    await installed(runtime, config)
    for i in range(runtime.queue.maxsize + 2):
        runtime.ingest(event(runtime, "end", END if i % 2 else "2026-01-03T00:00:00Z", 5 + i))
    await runtime.queue.join()
    history = await replay(runtime)
    assert history["compared"] > 0
    assert not history["complete"]
    assert "history_gap" in {gap["reason"] for gap in history["gaps"]}


async def test_raw_days_missing_evidence_and_unproven_start(runtime, config):
    config["history_retention"] = {"raw_days": 3, "rollup_days": 7}
    await installed(runtime, config)
    runtime.clock.advance(25 * 3600)
    await runtime.submit("tick")
    history = await replay(runtime)
    assert history["since"] == "2025-12-30T13:00:00Z"
    assert history["compared"] == 2 and history["complete"]
    tables = runtime.store.state.tables
    row = next(r for r in tables["contract_state_history"].values() if r["contract_id"] == KEY)
    assert "value" not in row["evaluation"]["inputs"]["start"]
    context = deepcopy(row["evaluation"])
    del row["evaluation"]["start"]
    partial = await replay(runtime)
    assert partial["compared"] == 1 and not partial["complete"]
    assert partial["gaps"][0]["reason"] == "history_context_missing"
    del row["evaluation"]
    legacy = await replay(runtime)
    assert legacy["compared"] == 2 and not legacy["complete"]
    assert legacy["samples"][0]["origin"] == "snapshot"
    row["evaluation"] = context
    del tables["source_observation_history"][context["inputs"]["start"]["evidence"][0]]
    missing = await replay(runtime)
    assert not missing["complete"] and missing["compared"] == 0
    assert missing["gaps"][0] == {
        "reason": "raw_evidence_missing",
        "from": "2026-01-01T12:00:00Z",
        "until": "2026-01-02T13:00:00Z",
    }
