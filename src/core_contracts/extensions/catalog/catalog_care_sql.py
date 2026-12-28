"""Translate care filters and catalog metadata for a bounded SQL page."""

from __future__ import annotations

import base64
import json
from typing import Any

from core_contracts.catalog_care_pages import CarePageQuery
from core_contracts.model import canonical, checksum
from core_contracts.text_rules import normalize_key

from .catalog_care import detail, validate_page
from .catalog_families import VERSION_PATTERN
from .catalog_mapping import current_mapping
from .interface_upgrade import CLASS_CODES
from .managed_catalog import LEGACY_DIMENSIONS, head_key


def definition_data(catalog: Any) -> dict[str, Any]:
    defaults = catalog.class_defaults()
    values = catalog.classification_schema.values
    legacy = {key: key for key in values}
    for old, new in CLASS_CODES.items():
        if old in values:
            legacy.setdefault(new, old)
    for old, new in (("stumm", "mute"), ("leiser", "quieter")):
        if old in values:
            legacy.setdefault(new, old)
    dimension = LEGACY_DIMENSIONS.get(catalog.catalog_id, "")
    light = catalog.assigned_classes.get("light_look")
    return {
        "scope": head_key(catalog),
        "catalog_id": catalog.catalog_id,
        "version": catalog.version,
        "defaults": defaults,
        "light_looks": sorted(light.values or {}) if light else [],
        "dimension": dimension if dimension in defaults else "",
        "audio": catalog.catalog_id == "media.homepods"
        and {"damped", "volume_offset"} <= defaults.keys(),
        "legacy": legacy,
        "unassigned": catalog.unassigned_value,
    }


async def care_page(
    runtime: Any,
    catalogs: list[Any],
    *,
    search: str,
    view: str,
    after: str,
    filters: dict[str, str],
    sort: str,
    grouped: bool,
    variants_first: bool,
    master: str = "",
    queue: bool = False,
    limit: int = 100,
) -> dict[str, Any]:
    validate_page(search, view, filters, sort, limit)
    if master:
        if sort != "series":
            sort = "identity"
        view = "all" if view == "masters" else view
        grouped = False
        filters = {name: value for name, value in filters.items() if name != "structure"}
    for key in ("class_value", "context"):
        value = filters.get(key, "")
        if value and (key == "class_value" or value.startswith("[")):
            try:
                json.loads(value)
            except ValueError:
                raise ValueError("catalog_page_invalid") from None
    definitions = [definition_data(catalog) for catalog in catalogs]
    # The cursor is only a position. It belongs to the search and its filters, not to
    # the catalog's state: saving a title must not strand the page it sits on (#365).
    binding = checksum(
        [
            [item["scope"] for item in definitions],
            search,
            view,
            filters,
            sort,
            grouped,
            variants_first,
            master,
            queue,
        ]
    )
    offset = 0
    if after:
        try:
            cursor = json.loads(base64.urlsafe_b64decode(after))
            offset = cursor["offset"]
            if cursor["binding"] != binding or type(offset) is not int or offset < 0:
                raise ValueError()
        except ValueError, KeyError, TypeError, UnicodeError:
            raise ValueError("catalog_page_invalid") from None

    async def read(start: int) -> dict[str, Any]:
        page: dict[str, Any] = await runtime.store.catalog_care_page(
            CarePageQuery(
                definitions,
                filters,
                normalize_key(search),
                view,
                sort,
                variants_first,
                grouped,
                start,
                limit,
                VERSION_PATTERN,
                master,
                queue,
            )
        )
        return page

    def cursor_at(start: int) -> str:
        return base64.urlsafe_b64encode(
            canonical({"binding": binding, "offset": start}).encode()
        ).decode()

    result = await read(offset)
    if offset and offset >= result["total"]:
        # Titles left the filter since this cursor was made: show the last page there is.
        offset = max(result["total"] - 1, 0) // limit * limit
        result = await read(offset)
    items = result["items"]
    for row in items:
        row["semantic_digest"] = checksum(
            [
                row["effective_classification"],
                row["complete"],
                bool(row.get("tombstone")),
            ]
        )
    cursor_next = cursor_at(offset + limit) if offset + limit < result["total"] else None
    cursor_previous = cursor_at(max(offset - limit, 0)) if offset else None
    if queue:
        return {
            "groups": result["groups"],
            "content_revision": result["content_revision"],
            "active_revision": runtime.state.active_revision,
        }
    if master:
        data = detail(runtime.state, catalogs[0], master, rows=result["related"])
        return {**data, "variants": items, "next_cursor": cursor_next}
    return {
        key: value
        for key, value in {
            **result,
            "next_cursor": cursor_next,
            "previous_cursor": cursor_previous,
            "offset": offset,
            "limit": limit,
            "contexts": sorted(canonical(context) for context in result["contexts"]),
            "context_targets": {
                key: {"catalog_id": value["catalog_id"], "scope": value["scope"]}
                for key, value in current_mapping(runtime.state)["mapping"]["mappings"].items()
            },
        }.items()
        if key not in {"related", "groups"}
    }
