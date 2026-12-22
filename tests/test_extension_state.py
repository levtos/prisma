"""What a stateful tool remembers survives a version switch and shows in comparisons."""

from core_contracts.blueprint_changes import HUMAN, execute
from tests.test_toolbox_matrix import answer, bumped, commit, install, observe, tool_of


async def running_timer(runtime, config):
    roles, _ = await install(runtime, config, "timer")
    await observe(runtime, roles, {"on": True})
    runtime.clock.advance(3600)
    await runtime.submit("tick")
    assert answer(runtime) is True
    return roles


async def test_a_new_tool_version_keeps_the_running_timer(runtime, config):
    await running_timer(runtime, config)
    newer = bumped(tool_of("timer"), 2)
    plan = await execute(runtime, "preview", {"source": newer}, HUMAN)
    shown = plan["comparison"]["demo.first"]
    assert shown["before"]["result"] is True and shown["after"]["result"] is True
    # What the tool knew before the recorded history begins cannot be proven.
    assert "tool_state_unknown" in [gap["reason"] for gap in shown["history"]["gaps"]]
    assert plan["verdict"] == "incomplete"
    await execute(runtime, "activate", commit(plan), HUMAN)
    assert answer(runtime) is True
    await runtime.submit("tick")
    assert answer(runtime) is True


async def test_changed_rules_start_the_timer_afresh(runtime, config):
    await running_timer(runtime, config)
    changed = bumped(tool_of("timer"), 2)
    for before, after in (
        ("seconds: 300", "seconds: 299"),
        ('00:05:00Z", path: waiting', '00:04:59Z", path: waiting'),
        ("00:09:00Z", "00:08:59Z"),
    ):
        assert before in changed
        changed = changed.replace(before, after)
    plan = await execute(runtime, "preview", {"source": changed}, HUMAN)
    assert plan["comparison"]["demo.first"]["after"]["result"] is False
    await execute(runtime, "activate", commit(plan), HUMAN)
    assert answer(runtime) is False
    runtime.clock.advance(299)
    await runtime.submit("tick")
    assert answer(runtime) is True
