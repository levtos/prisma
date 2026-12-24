"""Moving a contract between a built-in type and its blueprint is an ordinary change."""

import pytest

from core_contracts import replacement
from core_contracts.rules.replacements import BLUEPRINTS, ORIGINALS, same_answer
from tests.equivalence import cases


def test_only_named_contracts_move_and_the_input_stays_untouched():
    document = cases.climate()
    before = str(document)
    moved = replacement.replaced(document, {"climate.dew"})
    types = {row["contract_id"]: row["type_id"] for row in moved["contracts"]}
    assert types["climate.dew"] == "blueprint.climate_dew_point"
    assert types["climate.dew_bridged"] == "climate.dew_point"
    assert len(moved["definitions"]) == len(document["definitions"]) + 1
    assert str(document) == before
    again = replacement.replaced(moved, {"climate.dew_bridged"})
    assert len(again["definitions"]) == len(moved["definitions"])


@pytest.mark.parametrize(
    "contract_id, code", [("climate.bridged", "no_replacement"), ("climate.none", "not_found")]
)
def test_a_contract_without_a_replacement_is_refused(contract_id, code):
    with pytest.raises(ValueError, match=code):
        replacement.replaced(cases.climate(), {contract_id})
    with pytest.raises(ValueError, match=code):
        replacement.returned(cases.climate(), {contract_id})


def test_an_unbound_input_keeps_the_built_in_type():
    document = cases.climate()
    row = next(r for r in document["contracts"] if r["contract_id"] == "climate.dew")
    row["inputs"].pop()
    with pytest.raises(ValueError, match="incomplete_binding"):
        replacement.replaced(document, {"climate.dew"})


def test_since_when_goes_on_only_between_the_two_of_a_pair():
    for built_in, blueprint in ((v, k) for k, v in ORIGINALS.items()):
        for old, new in ((built_in, blueprint), (blueprint, built_in)):
            assert same_answer({"id": old[0], "version": old[1]}, new)
    assert len(ORIGINALS) == len(BLUEPRINTS)
    assert not same_answer(None, ("climate.dew_point", 1))
    assert not same_answer(
        {"id": "climate.absolute_humidity", "version": 1}, ("blueprint.climate_dew_point", 1)
    )
