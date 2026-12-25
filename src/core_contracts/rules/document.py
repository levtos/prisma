"""The shared file format of blueprints and tools: safe reader, ports and value checks."""

import json
import re
from collections.abc import Mapping
from datetime import datetime
from fractions import Fraction
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field
from yaml.events import (
    AliasEvent,
    MappingEndEvent,
    MappingStartEvent,
    ScalarEvent,
    SequenceEndEvent,
    SequenceStartEvent,
)

from ..model import canonical, utc

type Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
type Data = dict[str, Any]
type Scalar = bool | int | float | str
REF = r"^[a-z][a-z0-9_]{0,63}@[1-9]\d{0,9}$"
# A list collects named values as members, a mapping builds one record.
type Feed = str | list[Name] | dict[Name, Name]
ITEMS = 1024
VALUE_BYTES = 256 * 1024
OUTPUT_BYTES = 64 * 1024
STATE_BYTES = 16 * 1024


def parse_blueprint(source: str) -> Data:
    if type(source) is not str or len(source.encode()) > 1048576:
        raise ValueError("file_size")
    try:
        # Event reader, never construct tagged objects or resolve YAML 1.1 scalars.
        stack: list[Any] = [[]]
        keys: list[str | None] = [None]
        for index, e in enumerate(yaml.parse(source, Loader=yaml.BaseLoader)):
            if index > 16384 or len(stack) > 33:
                raise ValueError("structure_limit")
            if isinstance(e, AliasEvent) or getattr(e, "anchor", None) or getattr(e, "tag", None):
                raise ValueError("unsafe_yaml")
            if isinstance(e, (MappingEndEvent, SequenceEndEvent)):
                stack.pop()
                keys.pop()
                continue
            if not isinstance(e, (MappingStartEvent, SequenceStartEvent, ScalarEvent)):
                continue
            val: Any
            if isinstance(e, ScalarEvent):
                val = e.value
                if e.style is None:
                    if not val:
                        raise ValueError("empty_scalar")
                    if val in ("true", "false", "null") or re.fullmatch(
                        r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?", val
                    ):
                        val = json.loads(val)
                    elif re.match(r"[+.-]?\d|^[.](?:nan|inf)$", val, re.I):
                        raise ValueError("ambiguous_scalar")
            else:
                val = {} if isinstance(e, MappingStartEvent) else []
            parent = stack[-1]
            if isinstance(parent, dict):
                if keys[-1] is None:
                    if not isinstance(val, str) or val in parent or val == "<<":
                        raise ValueError("invalid_key")
                    keys[-1] = val
                    continue
                parent[keys[-1]] = val
                keys[-1] = None
            else:
                if len(parent) >= 1024:
                    raise ValueError("list_limit")
                parent.append(val)
            if isinstance(val, (list, dict)):
                stack.append(val)
                keys.append(None)
        if len(stack[0]) != 1 or not isinstance(stack[0][0], dict):
            raise ValueError("single_document")
        obj: Data = stack[0][0]
        canonical(obj)
        return obj
    except (yaml.YAMLError, RecursionError) as exc:
        mark = getattr(exc, "problem_mark", None)
        raise ValueError(f"invalid_yaml:line.{mark.line + 1}" if mark else "invalid_yaml") from exc


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Text(Strict):
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    help: str = Field(min_length=1)
    diagnosis: str = Field(min_length=1)
    unavailable: str = Field(min_length=1)


# ``event`` is one happening ``{id, at, value}``: the same value twice is two events.
type Shape = Literal["integer", "number", "instant", "text", "boolean", "list", "object", "event"]
STRUCTURED = frozenset({"list", "object", "event"})


class Port(Strict):
    type: Shape
    label: str = Field(min_length=1)
    help: str = Field(min_length=1)
    minimum: float | None = None
    maximum: float | None = None
    unit: str | None = None
    range: Literal["(now,end]"] | None = None


class Input(Port):
    # The calculation of an optional input runs without it instead of not at all.
    required: bool
    quality: Literal["valid"]


class Setting(Port):
    default: Any


class Memory(Strict):
    type: Literal["integer"]
    minimum: int
    maximum: int
    initial: None
    write_on_valid: Name
    use: Literal["diagnosis"]
    restore: Literal["compatible_only"]
    reset: Literal["interval_changed"]


class Kept(Strict):
    """What a tool remembers for itself, over a restart too. Its own data, never a truth."""

    type: Literal["integer", "number", "instant", "text", "boolean", "list", "object"]
    label: str = Field(default="", max_length=128)
    initial: Any = None


class Guard(Strict):
    require: str
    otherwise: Name


class Expression(Strict):
    expr: str


class ToolStep(Strict):
    use: str = Field(pattern=REF)
    take: Name
    with_: dict[Name, Feed] = Field(alias="with", max_length=32)
    settings: dict[Name, Scalar] = Field(default_factory=dict, max_length=32)


class Schedule(Strict):
    on: list[Literal["input_change", "settings_change", "start_up"]] = Field(default_factory=list)
    next: Name | None = None
    before_interval: Name | None = None
    on_missing_or_expired: Literal["wait_for_input"] | None = None
    on_invalid: Literal["wait_for_input"] | None = None
    # Newer measurements wait so long after a calculation, under load at most ``max_wait_s``.
    min_interval_s: float | None = Field(
        default=None, ge=1, le=3600, exclude_if=lambda value: value is None
    )
    max_wait_s: float | None = Field(
        default=None, ge=1, le=86400, exclude_if=lambda value: value is None
    )

    @property
    def pace(self) -> tuple[float, float] | None:
        if self.min_interval_s is None:
            return None
        return self.min_interval_s, self.max_wait_s or self.min_interval_s


def instant(value: Any) -> datetime:
    if isinstance(value, datetime):
        return utc(value)
    if not isinstance(value, str):
        raise ValueError("invalid_instant")
    return utc(datetime.fromisoformat(value))


def structured(kind: str, value: Any) -> Any:
    """A list, a record or one event as bounded plain data. Nothing inside is interpreted."""
    if not isinstance(value, list if kind == "list" else dict) or len(value) > ITEMS:
        raise ValueError("invalid_type")
    if kind == "event" and isinstance(value, dict):
        if (
            not {"id", "at"} <= value.keys() <= {"id", "at", "value", "name"}
            or type(value["id"]) not in (str, int)
            or len(str(value["id"])) > 128
        ):
            raise ValueError("invalid_type")
        instant(value["at"])
    try:
        size = len(canonical(value).encode())
    except TypeError, ValueError, RecursionError:
        raise ValueError("invalid_type") from None
    if size > VALUE_BYTES:
        raise ValueError("value_size")
    return value


def kept_state(rules: Mapping[str, Any], state: Data) -> Data:
    """The checked memory of one tool. It is bounded as a whole, not per entry."""
    for name, value in state.items():
        rule = rules[name]
        if value is not None:
            checked(Port(type=rule.type, label="-", help="-"), value)
    if len(canonical(state).encode()) > STATE_BYTES:
        raise ValueError("state_size")
    return state


def checked(port: Port, value: Any) -> Any:
    if port.type in STRUCTURED:
        return structured(port.type, value)
    if port.type == "instant":
        return instant(value)
    if port.type == "boolean" and type(value) is bool:
        return value
    if port.type == "text" and isinstance(value, str) and len(value) <= 4096:
        return value
    if port.type in ("integer", "number") and type(value) in (int, float, Fraction):
        number = Fraction(str(value))
        if (
            port.type == "integer"
            and number.denominator != 1
            or port.minimum is not None
            and number < port.minimum
            or port.maximum is not None
            and number > port.maximum
            or abs(number) > 2**53 - 1
        ):
            raise ValueError("invalid_range")
        return number
    raise ValueError("invalid_type")


def wire(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    if isinstance(value, Fraction):
        return int(value) if value.denominator == 1 else float(value)
    return value
