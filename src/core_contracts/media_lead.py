"""Identify the active source without treating an audio sink as the picture."""

from typing import Any
from uuid import uuid4

from .model import checksum
from .quality import FieldValue, derive

SOURCES = ("appletv", "tv", "ps5", "nintendo", "pc", "homepods")
ACTIVE = {"playing", "paused", "menu"}


def lead(ev: Any) -> dict[str, FieldValue]:
    now = ev.now
    memory = ev.context.node.setdefault("media_sessions", {}) if ev.context else {}
    result: dict[str, FieldValue] = {}

    def read(key: str) -> Any:
        source = ev.inputs.get(key)
        return source.value if source and source.status == "valid" and source.usable(now) else None

    states = {}
    for name in SOURCES:
        state = read(name)
        if state in ("ps5_menu", "nintendo_menu", "appletv_menu"):
            state = "menu"
        if state == "stopped":
            state = "idle"
        if state not in ACTIVE | {"idle", "off"}:
            continue
        states[name] = state
        result[name] = derive(state, [ev.inputs[name]], now)
        if state in ACTIVE:
            memory.setdefault(name, str(uuid4()))
        else:
            memory.pop(name, None)
    power = read("tv_power")
    device = read("device")
    if device == "apple_tv":
        device = "appletv"
    picture = [name for name in SOURCES[:-2] if states.get(name) in ACTIVE]
    if "tv" in picture and len(picture) > 1:
        picture.remove("tv")
    deps = []
    if power is True and device in SOURCES[:-2]:
        selected = device
        deps = [ev.inputs["device"], ev.inputs["tv_power"]]
    elif power is not False and len(picture) == 1 and device in (None, "none", "other", picture[0]):
        selected = picture[0]
    elif power is False and not picture:
        deps = [ev.inputs["tv_power"]]
        active = [name for name in ("pc", "homepods") if states.get(name) in ACTIVE]
        if (
            len(active) > 1
            or not active
            and not all(k in states for k in ("pc", "homepods") if k in ev.inputs)
        ):
            return result
        selected = active[0] if active else "none"
    else:
        return result
    if selected in states:
        deps.append(ev.inputs[selected])
    result["value"] = derive(selected, deps, now)
    state = states.get(selected)
    if state is None:
        if selected == "none":
            result["paused"] = derive(False, deps, now)
        return result
    result["playback"] = derive(state, deps, now)
    result["paused"] = derive(state == "paused", deps, now)
    if state in ACTIVE:
        result["session_id"] = derive(memory[selected], deps, now)
        title = read(selected + "_title")
        if state == "menu" or title and title.strip():
            if state != "menu":
                deps.append(ev.inputs[selected + "_title"])
            key = checksum(
                [selected, "menu"] if state == "menu" else [selected, "title", title.strip()]
            )
            result["title_key"] = derive(key, deps, now)
    return result
