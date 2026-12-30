"""Small lists the household keeps for itself, the same on every device (#346).

A display choice like a room name: it never changes a contract or an answer. A
list is written as a whole on top of the version the device has seen, so adding,
renaming, moving and deleting an entry are all the same step.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import Field, StringConstraints, model_validator

from . import slots
from .model import Model

if TYPE_CHECKING:
    from .persistence import State
    from .registry import RegistryConfig
    from .runtime import Runtime

LIST_LIMIT = 30
ItemId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Colour = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
FilterField = Literal["q", "room", "category", "type", "health", "enabled", "area"]


class SavedFilter(Model):
    """A choice from the filter dialog of the contracts, by its own fields."""

    id: ItemId
    name: Name
    filter: dict[FilterField, Annotated[str, Field(min_length=1, max_length=200)]] = Field(
        min_length=1
    )


class Shades(Model):
    """The colours a person picks; every other tone of the page follows from them."""

    background: Colour
    surface: Colour
    text: Colour
    accent: Colour
    primary: Colour = Field(default_factory=lambda data: data["accent"])
    good: Colour
    warn: Colour
    bad: Colour


class ColourWorld(Model):
    """Own colours beside the shipped ones. Which of them applies is chosen on each device."""

    id: ItemId
    name: Name
    light: Shades
    dark: Shades


ToolReference = Annotated[str, Field(pattern=r"^(tool:)?[a-z][a-z0-9_]{0,63}$")]


class ToolFolder(Model):
    """A folder links to file families without modifying the files."""

    id: ItemId
    name: Name
    files: list[ToolReference] = Field(max_length=100)

    @model_validator(mode="after")
    def distinct_files(self) -> ToolFolder:
        if len(set(self.files)) != len(self.files):
            raise ValueError("household_list_duplicate")
        return self


class OverviewPins(Model):
    """The contracts somebody pinned to the overview, in their order (#365 point 13).

    One entry per view: "all" holds for every device; a view for one device can
    later be another entry.
    """

    id: ItemId
    name: Name
    contracts: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(
        min_length=1, max_length=LIST_LIMIT
    )

    @model_validator(mode="after")
    def distinct_contracts(self) -> OverviewPins:
        if len(set(self.contracts)) != len(self.contracts):
            raise ValueError("household_list_duplicate")
        return self


class Write(Model):
    expected_version: int = Field(ge=0, strict=True)
    items: Sequence[SavedFilter | ColourWorld | ToolFolder | OverviewPins]

    @model_validator(mode="after")
    def distinct(self) -> Write:
        if len({item.id for item in self.items}) != len(self.items):
            raise ValueError("household_list_duplicate")
        names = {item.name.casefold() for item in self.items}
        if len(names) != len(self.items):
            raise ValueError("household_list_name_taken")
        if any(ord(letter) < 32 for item in self.items for letter in item.name):
            raise ValueError("household_list_name")
        return self


class FiltersWrite(Write):
    kind: Literal["contract_filters"]
    items: list[SavedFilter] = Field(max_length=LIST_LIMIT)


class ColoursWrite(Write):
    kind: Literal["colour_worlds"]
    items: list[ColourWorld] = Field(max_length=LIST_LIMIT)


class ToolFoldersWrite(Write):
    kind: Literal["tool_folders"]
    items: list[ToolFolder] = Field(max_length=LIST_LIMIT)


class PinsWrite(Write):
    kind: Literal["overview_pins"]
    items: list[OverviewPins] = Field(max_length=LIST_LIMIT)


LISTS: dict[str, type[FiltersWrite | ColoursWrite | ToolFoldersWrite | PinsWrite]] = {
    "contract_filters": FiltersWrite,
    "colour_worlds": ColoursWrite,
    "tool_folders": ToolFoldersWrite,
    "overview_pins": PinsWrite,
}


def read(state: State, name: str) -> dict[str, Any]:
    if name not in LISTS:
        raise ValueError("unknown_household_list")
    return state.tables["household_list"].get(name) or {"kind": name, "version": 0, "items": []}


async def operation_household_list_put(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    # The name was checked with the address; a list without one never gets here.
    request = LISTS[payload["request"]["kind"]].model_validate(payload["request"])
    if request.expected_version != read(state, request.kind)["version"]:
        raise ValueError("household_list_conflict")
    result = {
        "kind": request.kind,
        "version": request.expected_version + 1,
        "items": [item.model_dump(mode="json", exclude_none=True) for item in request.items],
    }
    state.tables["household_list"][request.kind] = result
    runtime._audit(state, "household_list_saved", {"_actor": payload["_actor"]}, list=request.kind)
    await runtime._commit(state)
    return result


slots.OPERATIONS["household_list_put"] = slots.Operation(
    operation_household_list_put, state="full", early=False
)
