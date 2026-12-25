"""Shipped tool files and recipe blueprints. All example data is invented."""

from functools import lru_cache
from importlib.resources import files

# Importing it is what teaches ``load_tool`` to read tools made of tools.
from ..rules import composite as composite
from ..rules.toolbox import load_tool, tool_key


def _sources(folder: str) -> list[str]:
    entries = files(__package__).joinpath(folder).iterdir()
    return [
        entry.read_text(encoding="utf-8")
        for entry in sorted(entries, key=lambda item: item.name)
        if entry.name.endswith((".yaml", ".py"))
    ]


@lru_cache(maxsize=1)
def tools() -> dict[str, str]:
    """Source of every shipped tool version by ``id@version``."""
    return {tool_key(load_tool(source)): source for source in _sources("tools")}


@lru_cache(maxsize=1)
def recipes() -> list[str]:
    return _sources("recipes")


@lru_cache(maxsize=1)
def starts() -> dict[str, str]:
    """A small working file to begin with, by kind: ``blueprint``, ``python``, ``tool``."""
    return dict(zip(("blueprint", "python", "tool"), _sources("start"), strict=True))
