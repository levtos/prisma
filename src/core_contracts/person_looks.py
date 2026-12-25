"""How a person is drawn, for the whole household (#309).

A display choice like a room name: name, colour and picture. It never
changes a contract or an answer. The picture comes from a browser, so it is
checked here: an SVG may draw, it may never run or load anything.
"""

from __future__ import annotations

import base64
import binascii
import struct
import zlib
from datetime import datetime
from typing import TYPE_CHECKING, Any
from xml.parsers import expat

from pydantic import Field

from . import slots
from .model import Model

if TYPE_CHECKING:
    from .persistence import State
    from .registry import RegistryConfig
    from .runtime import Runtime

IMAGE_LIMIT = 200_000
PEOPLE_LIMIT = 50
IMAGE_SIDE = 4096
PNG = "data:image/png"
SVG = "data:image/svg+xml"

_NOTES = frozenset({b"eXIf", b"tEXt", b"zTXt", b"iTXt", b"tIME"})
_SVG_NS = "http://www.w3.org/2000/svg"
_XLINK_NS = "http://www.w3.org/1999/xlink"
_XML_NS = "http://www.w3.org/XML/1998/namespace"
_ELEMENTS = frozenset(
    "svg g defs title desc metadata path rect circle ellipse line polyline polygon text tspan "
    "linearGradient radialGradient stop clipPath mask pattern symbol use".split()
)
_ATTRIBUTES = frozenset(
    "id class style version baseProfile xmlns d x y x1 y1 x2 y2 cx cy r rx ry fx fy dx dy width "
    "height viewBox preserveAspectRatio points pathLength fill fill-opacity fill-rule stroke "
    "stroke-width stroke-linecap stroke-linejoin stroke-miterlimit stroke-dasharray "
    "stroke-dashoffset stroke-opacity opacity color transform offset stop-color stop-opacity "
    "gradientUnits gradientTransform spreadMethod clip-path clip-rule clipPathUnits mask "
    "maskUnits maskContentUnits patternUnits patternContentUnits patternTransform font-family "
    "font-size font-weight font-style text-anchor dominant-baseline letter-spacing display "
    "visibility overflow vector-effect shape-rendering paint-order enable-background role "
    "focusable aria-hidden aria-label".split()
)


class PersonLookWrite(Model):
    id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
    expected_version: int = Field(ge=0, strict=True)
    name: str | None = Field(default=None, max_length=40)
    # No longer drawn (#346); a page from before may still send it.
    figure: int | None = Field(default=None, ge=0, le=31, strict=True)
    colour: int | None = Field(default=None, ge=0, le=31, strict=True)
    image: str | None = Field(default=None, max_length=300_000)


def _png(raw: bytes) -> tuple[float, float]:
    """Every chunk complete and intact, nothing behind the end."""
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("person_image_broken")
    position, size, data_seen = 8, None, False
    while position + 12 <= len(raw):
        length = struct.unpack_from(">I", raw, position)[0]
        end = position + 12 + length
        if end > len(raw):
            break
        name = raw[position + 4 : position + 8]
        if zlib.crc32(raw[position + 4 : end - 4]) != struct.unpack_from(">I", raw, end - 4)[0]:
            break
        if size is None:
            if name != b"IHDR" or length != 13:
                break
            size = struct.unpack_from(">II", raw, position + 8)
        data_seen = data_seen or name == b"IDAT"
        if name == b"IEND":
            if length or end != len(raw) or not data_seen or size is None:
                break
            if not all(0 < side <= IMAGE_SIDE for side in size):
                raise ValueError("person_image_size")
            return size
        position = end
    raise ValueError("person_image_broken")


def _bare(raw: bytes) -> bytes:
    """The checked picture without what a camera or a program noted in it, such as the place."""
    kept, position = [raw[:8]], 8
    while position < len(raw):
        end = position + 12 + struct.unpack_from(">I", raw, position)[0]
        if raw[position + 4 : position + 8] not in _NOTES:
            kept.append(raw[position:end])
        position = end
    return b"".join(kept)


def _inert(value: str) -> bool:
    """No address outside the picture, no script, no CSS escapes that hide one."""
    plain = "".join(value.split()).lower()
    if "\\" in plain or "javascript:" in plain or "@" in plain or "expression(" in plain:
        return False
    return plain.count("url(") == plain.count("url(#") + plain.count("url('#") + plain.count(
        'url("#'
    )


def _length(value: str) -> tuple[float, str]:
    text = value.strip()
    number = text.rstrip("abcdefghijklmnopqrstuvwxyz%")
    return float(number), text[len(number) :]


def _svg(raw: bytes) -> tuple[float, float]:
    """A drawing from a fixed set of shapes. Everything else is refused, not removed."""
    try:
        document = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("person_image_broken") from None
    root: dict[str, str] = {}
    depth = 0

    def refuse(*_: Any) -> None:
        raise ValueError("person_image_unsafe")

    def start(name: str, attributes: dict[str, str]) -> None:
        nonlocal depth
        namespace, _, local = name.rpartition(" ")
        if namespace != _SVG_NS or local not in _ELEMENTS or depth > 64:
            refuse()
        if not depth:
            if local != "svg":
                refuse()
            root.update(attributes)
        depth += 1
        for key, value in attributes.items():
            space, _, attribute = key.rpartition(" ")
            if not _inert(value):
                refuse()
            if attribute == "href" and space in ("", _XLINK_NS):
                if not value.startswith("#"):
                    refuse()
            elif not space and attribute not in _ATTRIBUTES and not attribute.startswith("data-"):
                refuse()
            elif space == _XML_NS and attribute == "base":
                refuse()

    def end(_: str) -> None:
        nonlocal depth
        depth -= 1

    parser = expat.ParserCreate(namespace_separator=" ")
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.StartDoctypeDeclHandler = refuse
    parser.EntityDeclHandler = refuse
    parser.ProcessingInstructionHandler = refuse
    try:
        parser.Parse(document, True)
    except expat.ExpatError:
        raise ValueError("person_image_broken") from None
    try:
        if "width" in root and "height" in root:
            (width, first), (height, second) = _length(root["width"]), _length(root["height"])
            if first != second:
                raise ValueError("person_image_square")
        else:
            box = root["viewBox"].replace(",", " ").split()
            width, height = float(box[2]), float(box[3])
    except KeyError, IndexError:
        raise ValueError("person_image_square") from None
    except ValueError as error:
        if str(error) == "person_image_square":
            raise
        raise ValueError("person_image_square") from None
    if not (width > 0 and height > 0):
        raise ValueError("person_image_square")
    return width, height


def checked_image(value: str) -> str:
    kind, _, payload = value.partition(";base64,")
    if kind not in {PNG, SVG}:
        raise ValueError("person_image_type")
    try:
        raw = base64.b64decode(payload, validate=True)
    except binascii.Error, ValueError:
        raise ValueError("person_image_broken") from None
    if len(raw) > IMAGE_LIMIT:
        raise ValueError("person_image_size")
    width, height = _png(raw) if kind == PNG else _svg(raw)
    if width != height:
        raise ValueError("person_image_square")
    if kind == PNG:
        raw = _bare(raw)
    return f"{kind};base64,{base64.b64encode(raw).decode()}"


def put(
    runtime: Runtime, state: State, request: PersonLookWrite, actor: dict[str, Any]
) -> dict[str, Any]:
    """Stores one person as sent; a field left out means: draw the standard one."""
    looks = state.tables["person_look"]
    previous = looks.get(request.id)
    version = previous["version"] if previous else 0
    if request.expected_version != version:
        raise ValueError("person_look_conflict")
    if previous is None and len(looks) >= PEOPLE_LIMIT:
        raise ValueError("person_look_limit")
    name = (request.name or "").strip()
    if any(ord(letter) < 32 for letter in name):
        raise ValueError("person_look_name")
    chosen = {
        "name": name or None,
        "figure": request.figure,
        "colour": request.colour,
        "image": checked_image(request.image) if request.image else None,
    }
    result = {
        "id": request.id,
        "version": version + 1,
        **{key: value for key, value in chosen.items() if value is not None},
    }
    looks[request.id] = result
    # The picture itself stays out of the log.
    runtime._audit(state, "person_look_saved", {"_actor": actor}, person=request.id)
    return result


async def operation_person_look_put(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    result = put(
        runtime, state, PersonLookWrite.model_validate(payload["request"]), payload["_actor"]
    )
    await runtime._commit(state)
    return result


slots.OPERATIONS["person_look_put"] = slots.Operation(
    operation_person_look_put, state="full", early=False
)
