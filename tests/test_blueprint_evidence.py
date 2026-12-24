"""Rules of ``evidence: tracked`` and of calculating in floating point."""

import pytest

from core_contracts import library
from core_contracts.rules.blueprint import compile_blueprint, tool_refs
from core_contracts.rules.blueprint_expression import parse, run_binary64
from core_contracts.rules.toolbox import load_tool

DEW = next(s for s in library.recipes() if b"id: climate_dew_point" in s.encode())


def compiled(source):
    tools = library.tools()
    return compile_blueprint(source, tuple((ref, tools[ref]) for ref in tool_refs(source)))


@pytest.mark.parametrize(
    "old, new, code",
    [
        ("  guards: []", "  guards: [{require: 'temperature > 0', otherwise: cold}]", "evidence"),
        ("evidence: tracked\n", "", "bounds_required"),
        ('unit: "°C", label: "Tau', 'unit: "°C", minimum: 3, label: "Tau', "bounds_required"),
    ],
)
def test_a_tracked_blueprint_refuses_what_it_cannot_prove(old, new, code):
    assert DEW.count(old) == 1
    with pytest.raises(ValueError, match=code):
        compiled(DEW.replace(old, new))


def test_an_ordinary_expression_knows_no_floating_point_function():
    assert parse("exp(a)", native=True)
    with pytest.raises(ValueError):
        parse("exp(a)")


def test_floating_point_keeps_the_written_order():
    values = {"a": 0.1, "b": 0.2, "c": 0.3}
    assert run_binary64(parse("a + b + c", native=True), values) == 0.1 + 0.2 + 0.3
    assert run_binary64(parse("a + (b + c)", native=True), values) == 0.1 + (0.2 + 0.3)
    assert run_binary64(parse("sum(a, b, c)", native=True), values) == sum([0.1, 0.2, 0.3])


def test_only_calculations_choose_their_arithmetic():
    tool = library.tools()["bright_switch@1"]
    changed = tool.replace("spec: {", "spec: {arithmetic: binary64, ")
    assert changed != tool
    with pytest.raises(ValueError):
        load_tool(changed)
