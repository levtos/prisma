"""Tool and blueprint files as editable fields, and back without losing program text."""

import json
import math
import re
from functools import lru_cache
from typing import Any

import yaml

from . import library
from .persistence import State
from .registry import RegistryConfig
from .rules import python_tool
from .rules.blueprint import Blueprint
from .rules.document import Data, parse_blueprint
from .rules.python_tool import CLOSING, OPENING
from .rules.toolbox import CATEGORIES, ToolHeader, is_tool


def _split(source: str) -> tuple[str, str]:
    """Header text and everything from the closing line on, byte for byte."""
    lines = source.split("\n")
    end = next(i for i, line in enumerate(lines) if line.rstrip("\r") == CLOSING)
    return "\n".join(line.rstrip("\r")[2:] for line in lines[1:end]), "\n".join(lines[end:])


def is_python(source: str) -> bool:
    return source.split("\n", 1)[0].rstrip("\r") == OPENING


def head_of(source: str) -> Data:
    # The opening line counts, so a place in an error is the line you see.
    return parse_blueprint("\n" + _split(source)[0] if is_python(source) else source)


def outline(source: str) -> Data:
    """The fields of a file with their schema. The program text itself is never part of it."""
    head = head_of(source)
    head.pop("lock", None)
    head.pop("variant", None)
    head.pop("swap", None)
    if is_python(source):
        schema = python_tool.ToolHeader.model_json_schema()
    elif is_tool(source):
        schema = ToolHeader.model_json_schema()
        spec = CATEGORIES[head["category"]].spec.model_json_schema()
        schema.setdefault("$defs", {}).update(spec.pop("$defs", {}))
        schema["properties"]["spec"] = spec
    else:
        schema = Blueprint.model_json_schema()
    return {"document": head, "schema": schema, "python": is_python(source)}


def render(document: Data, base: str) -> str:
    """A changed document as a file. A Python file keeps its program text unchanged."""
    text = json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False)
    readable = yaml.dump(
        document,
        Dumper=_Readable,
        allow_unicode=True,
        default_flow_style=None,
        sort_keys=False,
        width=math.inf,
    ).rstrip("\n")
    if parse_blueprint(readable) == document:
        text = readable
    if not is_python(base):
        return text + "\n"
    header = "\n".join("# " + line for line in text.split("\n"))
    return f"{OPENING}\n{header}\n{_split(base)[1]}"


class _Readable(yaml.SafeDumper):
    """The way a person writes these files: words plain, sentences in quotes, no references."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


_PLAIN = re.compile(r"(?!(?:true|false|null|yes|no|on|off|y|n)$)[a-z][a-z0-9_]*(?:@\d+)?", re.I)
_Readable.add_representer(
    str,
    lambda dumper, value: dumper.represent_scalar(
        "tag:yaml.org,2002:str", value, None if _PLAIN.fullmatch(value) else '"'
    ),
)


def revised(source: str, *, version: int, tool_id: str = "", name: str = "") -> str:
    """The same file under another number, id or name. Comments and layout stay as they are."""
    head = head_of(source)
    wanted = {**head, "version": version}
    if tool_id:
        wanted["id"] = tool_id
    if name:
        wanted["text"] = {**head["text"], "name": name}
    text, rest = (_split(source)[0], _split(source)[1]) if is_python(source) else (source, "")
    changed = re.sub(r"(?m)^version:.*$", f"version: {version}", text, count=1)
    if tool_id:
        changed = re.sub(r"(?m)^id:.*$", f"id: {tool_id}", changed, count=1)
    if name:
        quoted = json.dumps(name, ensure_ascii=False)
        changed = re.sub(
            r"(?m)^(text:\s*(?:\{\s*)?name: *)(?:\"(?:[^\"\\\n]|\\.)*\"|'[^'\n]*'|[^,}\n]*)",
            lambda found: found[1] + quoted,
            changed,
            count=1,
        )
    if parse_blueprint(changed) != wanted:
        return render(wanted, source)
    if not is_python(source):
        return changed
    header = "\n".join("# " + line for line in changed.split("\n"))
    return f"{OPENING}\n{header}\n{rest}"


def slug(words: str) -> str:
    """The technical name behind a German one."""
    for letter, plain in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        words = words.casefold().replace(letter, plain)
    return re.sub(r"^[^a-z]+|_+$", "", re.sub(r"[^a-z0-9]+", "_", words))[:56].rstrip("_")


def shipped_sources(tool: bool) -> list[str]:
    return list(library.tools().values()) if tool else library.recipes()


@lru_cache(maxsize=2)
def shipped_ids(tool: bool) -> frozenset[str]:
    return frozenset(head_of(source)["id"] for source in shipped_sources(tool))


def is_shipped_change(source: str, tool_id: str) -> bool:
    """Another content under the id of a shipped tool or recipe changes the shipped one."""
    tool = is_tool(source)
    return tool_id in shipped_ids(tool) and source not in shipped_sources(tool)


def next_version(state: State, config: RegistryConfig | None, document: Data, tool: bool) -> int:
    """An unused number stays. A taken one becomes the next free number of this id."""
    name, wanted = document["id"], document["version"]
    taken = {
        row["version"]
        for row in dict.values(state.tables["extension_version"])
        if row["id"] == name and (row.get("kind") == "tool") is tool
    }
    taken |= {head["version"] for head in map(head_of, shipped_sources(tool)) if head["id"] == name}
    if not tool and config:
        taken |= {
            item.type_version
            for item in config.definitions
            if item.blueprint and item.type_id.split(".")[:2] == ["blueprint", name]
        }
    return max(taken) + 1 if wanted in taken else int(wanted)


def spoken(value: Any) -> str | None:
    if type(value) is bool:
        return "Ja" if value else "Nein"
    if type(value) in (int, float):
        return str(value).replace(".", ",")
    if isinstance(value, str) and value and not re.match(r"\d{4}-\d\d-\d\dT", value):
        return value
    return None


# Above the stored inventory: the list reads every row in order, so a smaller cache
# would evict each row just before it is needed again and never hit.
@lru_cache(maxsize=8192)
def described(source: str) -> Data:
    """Human-facing metadata for a list row, without the file or its test data."""
    head = head_of(source)
    text = head["text"]
    example = None
    for case in head["tests"]["cases"]:
        if case["expect"].get("status") != "valid":
            continue
        found = {
            name: spoken(case["expect"].get(name))
            for name in re.findall(r"{([^{}]*)}", text["diagnosis"])
        }
        if None not in found.values():
            example = re.sub(r"{([^{}]*)}", lambda m: str(found[m[1]]), text["diagnosis"])
            break
    return {
        "description": text["description"],
        "help": text.get("help", ""),
        "inputs": [port["label"] for port in head.get("inputs", {}).values()],
        "outputs": [port["label"] for port in head.get("outputs", {}).values()],
        "example": example,
    }
