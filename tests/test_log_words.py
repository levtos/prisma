"""Every operation Prisma writes into its log has a German word (#345: entries said only "unbekannt")."""

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Written with the name of the running operation instead of a literal.
NAMED_BY_OPERATION = {
    "authoring.py": {"draft_create", "draft_update", "draft_delete", "activate", "rollback"},
    "management.py": {"history_care", "token_rotation_requested", "token_rotated"},
    "blueprint_changes.py": {"extension_switch"},
}


def written() -> tuple[set[str], set[str]]:
    literal: set[str] = set()
    variable: set[str] = set()
    for path in (ROOT / "src/core_contracts").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "_audit"
            ):
                operation = node.args[1]
                if isinstance(operation, ast.Constant):
                    literal.add(operation.value)
                else:
                    variable.add(path.name)
    return literal, variable


def test_every_log_entry_has_its_word() -> None:
    words = json.loads((ROOT / "frontend/src/i18n/de.json").read_text(encoding="utf-8"))
    literal, variable = written()
    assert literal and variable <= set(NAMED_BY_OPERATION)
    operations = literal.union(*NAMED_BY_OPERATION.values())
    assert not {name for name in operations if not words.get(f"ux.log.what.{name}")}
