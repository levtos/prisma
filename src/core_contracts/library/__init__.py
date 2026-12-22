"""Shipped tool files and recipe blueprints. All example data is invented."""

from functools import lru_cache
from importlib.resources import files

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
