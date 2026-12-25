"""Persons belong to the household (#309): stored on the server, pictures checked strictly."""

from __future__ import annotations

import base64
import struct
import zlib

import pytest

from core_contracts.person_looks import checked_image

from .conftest import activate
from .test_workbench_api import api_client

XMLNS = 'xmlns="http://www.w3.org/2000/svg"'


def data(kind: str, raw: bytes) -> str:
    return f"data:image/{kind};base64,{base64.b64encode(raw).decode()}"


def chunk(name: bytes, content: bytes) -> bytes:
    return (
        struct.pack(">I", len(content))
        + name
        + content
        + struct.pack(">I", zlib.crc32(name + content))
    )


def png(width: int = 4, height: int = 4) -> bytes:
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    pixels = zlib.compress((b"\x00" + b"\x10" * 3 * min(width, 64)) * min(height, 64))
    return (
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")
    )


def svg(body: str, attributes: str = 'viewBox="0 0 10 10"') -> str:
    return data("svg+xml", f"<svg {XMLNS} {attributes}>{body}</svg>".encode())


async def test_one_person_looks_the_same_on_every_device(runtime, config, aiohttp_client, tmp_path):
    await activate(runtime, config)
    api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
    consumer = {"Authorization": "Bearer " + api.tokens.values["consumer"]}
    before = runtime.snapshot()
    look = {"id": "mika", "expected_version": 0, "name": " Mika ", "figure": 2, "colour": 1}
    assert (await client.get("/api/v1/people/looks", headers=consumer)).status == 403
    assert (await client.put("/api/v1/people/looks", headers=consumer, json=look)).status == 403
    assert (await client.put("/api/v1/people/looks", json=look)).status == 401

    saved = await client.put(
        "/api/v1/people/looks", headers=admin, json={**look, "image": data("png", png())}
    )
    assert saved.status == 200
    assert (await saved.json())["version"] == 1
    # A second device that has not seen this version must not overwrite it silently.
    stale = await client.put("/api/v1/people/looks", headers=admin, json=look)
    assert stale.status == 409 and (await stale.json())["error"] == "person_look_conflict"
    listed = await (await client.get("/api/v1/people/looks", headers=admin)).json()
    assert listed["items"] == [
        {
            "id": "mika",
            "version": 1,
            "name": "Mika",
            "figure": 2,
            "colour": 1,
            "image": data("png", png()),
        }
    ]
    assert runtime.snapshot() == before
    log = str(await runtime.store.rows("diagnostic_event"))
    assert "person_look_saved" in log and "base64" not in log


async def test_a_refused_picture_changes_nothing(runtime, config, aiohttp_client, tmp_path):
    await activate(runtime, config)
    _, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
    refused = await client.put(
        "/api/v1/people/looks",
        headers=admin,
        json={"id": "mika", "expected_version": 0, "image": svg("<script/>")},
    )
    assert refused.status == 400 and (await refused.json())["error"] == "person_image_unsafe"
    assert runtime.state.tables["person_look"] == {}
    assert "img-src 'self' data:" in refused.headers["Content-Security-Policy"]


@pytest.mark.parametrize(
    "picture",
    [
        data("png", png()),
        svg('<circle cx="5" cy="5" r="4" fill="#336699"/>'),
        svg(
            '<defs><linearGradient id="a"><stop offset="0" stop-color="red"/></linearGradient>'
            '</defs><rect width="10" height="10" fill="url(#a)" style="stroke: none"/>'
            '<use href="#a"/>'
        ),
        svg("<g/>", 'width="24px" height="24px"'),
        data(
            "svg+xml",
            b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" '
            b'xmlns:sodipodi="urn:editor" sodipodi:docname="a" viewBox="0,0,8,8"/>',
        ),
    ],
    ids=["png", "circle", "gradient-and-use", "sized", "editor-namespace"],
)
def test_a_plain_square_picture_is_kept(picture: str) -> None:
    assert checked_image(picture) == picture


@pytest.mark.parametrize(
    "picture",
    [
        svg("<script>alert(1)</script>"),
        svg('<rect onload="alert(1)"/>'),
        svg("<g/>", 'viewBox="0 0 1 1" onload="alert(1)"'),
        svg('<foreignObject><body xmlns="http://www.w3.org/1999/xhtml"/></foreignObject>'),
        svg('<a href="javascript:alert(1)"><rect/></a>'),
        svg('<image href="https://example.invalid/a.png"/>'),
        svg('<use href="https://example.invalid/a.svg#b"/>'),
        svg(
            '<use xmlns:x="http://www.w3.org/1999/xlink" x:href="data:image/svg+xml;base64,AA=="/>'
        ),
        svg('<rect fill="url(https://example.invalid/a)"/>'),
        svg('<rect style="fill: u\\72l(https://example.invalid/a)"/>'),
        svg("<style>@import 'https://example.invalid/a.css';</style>"),
        svg('<set attributeName="href" to="javascript:alert(1)"/>'),
        svg('<animate attributeName="x" values="0;1"/>'),
        svg('<h:script xmlns:h="http://www.w3.org/1999/xhtml">alert(1)</h:script>'),
        svg("<g/>", 'viewBox="0 0 1 1" xml:base="https://example.invalid/"'),
        data(
            "svg+xml",
            b'<!DOCTYPE svg [<!ENTITY a "b">]><svg xmlns="http://www.w3.org/2000/svg" '
            b'viewBox="0 0 1 1">&a;</svg>',
        ),
        data(
            "svg+xml",
            b'<?xml-stylesheet href="https://example.invalid/a.css"?>'
            b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>',
        ),
        data("svg+xml", b'<html xmlns="http://www.w3.org/1999/xhtml"/>'),
        data("svg+xml", b'<svg viewBox="0 0 1 1"/>'),
    ],
    ids=[
        "script",
        "onload-shape",
        "onload-root",
        "foreign-object",
        "link",
        "remote-image",
        "remote-use",
        "xlink-data",
        "remote-fill",
        "escaped-url",
        "style-import",
        "set",
        "animate",
        "html-script",
        "xml-base",
        "doctype",
        "stylesheet",
        "not-svg",
        "no-namespace",
    ],
)
def test_a_drawing_that_could_act_is_refused(picture: str) -> None:
    with pytest.raises(ValueError, match="^person_image_unsafe$"):
        checked_image(picture)


@pytest.mark.parametrize(
    ("picture", "code"),
    [
        (data("gif", b"GIF89a"), "person_image_type"),
        ("https://example.invalid/a.png", "person_image_type"),
        ("data:image/png;base64,not base64", "person_image_broken"),
        (data("png", b"<script>"), "person_image_broken"),
        (data("png", png()[:-12]), "person_image_broken"),
        (data("png", png() + b"<script>"), "person_image_broken"),
        (data("png", png()[:-1] + b"\x00"), "person_image_broken"),
        (data("svg+xml", b"<svg"), "person_image_broken"),
        (data("svg+xml", b"\xff\xfe\x00"), "person_image_broken"),
        (data("png", png(4, 5)), "person_image_square"),
        (data("png", png(5000, 5000)), "person_image_size"),
        (data("png", png() + b"\x00" * 200_001), "person_image_size"),
        (svg("<g/>", 'viewBox="0 0 10 12"'), "person_image_square"),
        (svg("<g/>", 'width="10" height="10em"'), "person_image_square"),
        (svg("<g/>", ""), "person_image_square"),
    ],
    ids=[
        "gif",
        "address",
        "not-base64",
        "not-png",
        "no-end",
        "trailing-bytes",
        "bad-checksum",
        "cut-svg",
        "not-utf8",
        "png-not-square",
        "png-too-wide",
        "too-many-bytes",
        "box-not-square",
        "mixed-units",
        "no-size",
    ],
)
def test_a_picture_that_cannot_be_used_says_why(picture: str, code: str) -> None:
    with pytest.raises(ValueError, match=f"^{code}$"):
        checked_image(picture)


def test_a_picture_never_keeps_where_it_was_taken() -> None:
    noted = png()[:-12] + b"".join(
        chunk(name, b"place") for name in (b"eXIf", b"tEXt", b"zTXt", b"iTXt", b"tIME")
    )
    kept = checked_image(data("png", noted + png()[-12:]))
    assert kept == data("png", png())
