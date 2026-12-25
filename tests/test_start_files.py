"""Beginning a file of your own: small starts, copies and readable text. Invented data only."""

import pytest
import yaml

from core_contracts import library
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.extension_actions import refusal
from core_contracts.extension_documents import head_of, outline, render, revised, slug
from tests.conftest import activate
from tests.test_tool_runs import executor  # noqa: F401


def test_a_new_name_keeps_every_comment_and_the_program() -> None:
    for source in (*library.starts().values(), *library.recipes(), *library.tools().values()):
        copy = revised(source, version=1, tool_id="mine", name='Mein "eigenes", neues')
        before, after = head_of(source), head_of(copy)
        assert after == {
            **before,
            "id": "mine",
            "version": 1,
            "text": {**before["text"], "name": 'Mein "eigenes", neues'},
        }
        assert copy.count("\n") == source.count("\n") and copy.count("#") == source.count("#")


def test_changed_fields_are_written_the_way_a_person_writes_them() -> None:
    for source in (*library.recipes(), *library.tools().values()):
        document = outline(source)["document"]
        text = render(document, source)
        assert head_of(text) == document
        assert '"label"' not in text.split("# --- end")[0]
    tricky = {
        "a": "on",
        "b": "5 Minuten",
        "c": "2030-01-01",
        "d": "",
        "e": 'x: "y"\nz # {n}',
        "f": [1, 1.5, None, True],
        "g": {"h": []},
        "i": "null",
        "j": 1e-07,
    }
    text = render(tricky, "")
    assert head_of(text) == tricky and not text.startswith("{")
    # The strict reader and an ordinary one agree on what is written.
    assert yaml.safe_load(text) == {**tricky, "j": pytest.approx(1e-07)}


def test_german_names_become_technical_ones() -> None:
    assert [slug(x) for x in ("Müll & Öfen", "3 Größen", "–")] == ["muell_oefen", "groessen", ""]


async def test_every_start_is_a_working_file(runtime, config, executor):  # noqa: F811
    await activate(runtime, config)
    for start in ("blueprint", "tool", "python"):
        made = await execute(runtime, "create", {"start": start, "copy": "Mein Versuch"}, HUMAN)
        body = {"draft_id": made["draft_id"], "outline": True}
        draft = await execute(runtime, "show", body, HUMAN)
        assert draft["name"] == draft["document"]["text"]["name"] == "Mein Versuch"
        plan = await execute(runtime, "check", {"source": draft["source"], "bindings": []}, HUMAN)
        assert plan["verdict"] == "green" and len(plan["cases"]) == 3
    # A second one with the same name gets its own technical name.
    ids = {head_of(row["source"])["id"] for row in runtime.state.tables["extension_draft"].values()}
    assert ids == {"mein_versuch", "mein_versuch_2", "mein_versuch_3"}
    with pytest.raises(ValueError, match="name_required"):
        await execute(runtime, "create", {"start": "tool", "copy": " "}, HUMAN)
    with pytest.raises(ValueError, match="unknown_option"):
        await execute(runtime, "create", {"start": "other", "copy": "x"}, HUMAN)


async def test_a_copy_of_a_template_is_yours_and_its_origin_stays(runtime, config, executor):  # noqa: F811
    await activate(runtime, config)
    body = {"target": "day_phase@1", "copy": "Unsere Tageszeiten"}
    made = await execute(runtime, "create", body, HUMAN)
    draft = await execute(runtime, "show", {"draft_id": made["draft_id"]}, HUMAN)
    assert head_of(draft["source"])["id"] == "unsere_tageszeiten"
    plan = await execute(
        runtime, "check", {"draft_id": made["draft_id"], "edit_no": 1, "bindings": []}, HUMAN
    )
    assert plan["verdict"] == "green"


async def test_a_text_may_stay_unfinished_and_never_meets_a_stored_number(
    runtime,
    config,
    executor,  # noqa: F811
):
    await activate(runtime, config)
    source = next(row for row in library.recipes() if "id: room_is_dark" in row)
    changed = source.replace("Raum dunkel", "Zimmer dunkel")
    body = {"source": changed, "renumber": True}
    made = await execute(runtime, "create", body, HUMAN)
    draft = await execute(runtime, "show", {"draft_id": made["draft_id"]}, HUMAN)
    assert draft["source"] == changed.replace("version: 1", "version: 2", 1)
    body = {
        "draft_id": made["draft_id"],
        "edit_no": 1,
        "source": "kind: [",
        "renumber": True,
    }
    assert (await execute(runtime, "edit", body, HUMAN))["edit_no"] == 2
    draft = await execute(runtime, "show", {"draft_id": made["draft_id"]}, HUMAN)
    assert draft["source"] == "kind: ["


async def test_a_refusal_names_the_place(runtime, config):
    await activate(runtime, config)
    source = library.starts()["blueprint"]
    cases = [
        (source.replace("measured > limit", "measured limit"), "expression_trailing", ""),
        (source.replace("kind: contract", "kind: [contract"), "invalid_yaml", "line."),
        (source.replace("cost: small\n", ""), "invalid_definition", "cost"),
        (source.replace("cost: small", "cost: small\nprice: 3"), "invalid_definition", "price"),
    ]
    for text, code, place in cases:
        assert text != source
        with pytest.raises(ValueError) as caught:
            await execute(runtime, "check", {"source": text, "bindings": []}, HUMAN)
        found = refusal(caught.value)
        assert found["code"] == code and found["path"].startswith(place), found
        assert "unvollständig" not in found["message"]
