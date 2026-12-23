"""The editor of the UI is checked against every shipped file.

The UI turns the outline of a file into labelled fields. This fixture is what it
is tested with; it must stay what the server answers. Rewrite it with
``WRITE_OUTLINES=1 pytest tests/test_shipped_outlines.py``.
"""

import json
import os
from pathlib import Path

from core_contracts import extension_documents, library

FIXTURE = (
    Path(__file__).parents[1]
    / "frontend"
    / "src"
    / "features"
    / "extensions"
    / "shipped-outlines.fixture.json"
)


def _outlines() -> dict[str, object]:
    """Many tools share a schema, so each one is written down once."""
    files: dict[str, object] = {}
    schemas: list[object] = []
    recipes = [("", source) for source in library.recipes()]
    tools = [("tool:", source) for source in library.tools().values()]
    for prefix, source in [*recipes, *tools]:
        outline = extension_documents.outline(source)
        if outline["schema"] not in schemas:
            schemas.append(outline["schema"])
        head = outline["document"]
        files[f"{prefix}{head['id']}@{head['version']}"] = {
            **outline,
            "schema": schemas.index(outline["schema"]),
        }
    return {"schemas": schemas, "files": dict(sorted(files.items()))}


def test_the_editor_fixture_matches_the_shipped_files() -> None:
    text = json.dumps(_outlines(), ensure_ascii=False, indent=1, sort_keys=False) + "\n"
    if os.environ.get("WRITE_OUTLINES"):
        FIXTURE.write_text(text, encoding="utf-8", newline="\n")
    assert json.loads(FIXTURE.read_text(encoding="utf-8")) == json.loads(text)
