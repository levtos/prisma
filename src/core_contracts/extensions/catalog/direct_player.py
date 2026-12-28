"""Music played on a HomePod itself, without Music Assistant (#365, point 23).

One contract per HomePod. It only records the title in the HomePod music
catalog; volume and light keep following the group of Music Assistant.
"""

import json

from core_contracts.declarative import EmptyParameters
from core_contracts.producer import Context, Producer
from core_contracts.quality import FieldValue, ReasonCode, derive, unknown
from core_contracts.rules.catalog_models import ManagedCatalog
from core_contracts.schema import ContractType, FieldSchema, InputDeclaration, Schema, TypeRegistry

TYPE_ID = "media.homepod_direct"
CATALOG_ID = "media.homepods"
SCOPE = "homepods"

SCHEMA = Schema(
    fields={"value": FieldSchema(type="bool", required=True, physical_state=False)},
    available_projection=("value",),
    fixture=False,
)


def record(ctx: Context) -> dict[str, FieldValue]:
    title, artist, through = (
        ctx.input("title"),
        ctx.input("artist"),
        ctx.input("via_music_assistant"),
    )
    catalogs = ctx.registry.catalogs if ctx.registry else ()
    current = [
        c
        for c in catalogs
        if isinstance(c, ManagedCatalog) and c.catalog_id == CATALOG_ID and c.lifecycle != "retired"
    ]
    if not current:
        return {"value": unknown(ReasonCode.EVALUATION_ERROR, CATALOG_ID, ctx.now)}
    if through.status != "valid":
        # Unsure whether Music Assistant plays here: record nothing, so nothing counts twice.
        return {"value": through}
    named = (
        through.value is False
        and title.status == artist.status == "valid"
        and str(title.value).strip() != ""
        and str(artist.value).strip() != ""
    )
    if not named:
        return {
            "value": FieldValue(
                status="not_applicable",
                value=None,
                quality="healthy",
                positively_not_applicable=True,
                evidence=through.evidence,
                measured_at=through.measured_at,
                since_at=through.since_at,
            )
        }
    offer_title(ctx, max(current, key=lambda item: item.version), title, artist)
    return {"value": derive(True, [title, artist, through], ctx.now)}


def offer_title(
    ctx: Context, catalog: ManagedCatalog, title: FieldValue, artist: FieldValue
) -> None:
    from .catalog_families import music_hierarchy
    from .catalog_playback import offer
    from .managed_catalog import head, identity

    raw = json.dumps(
        [str(artist.value), str(title.value)], ensure_ascii=False, separators=(",", ":")
    )
    known = identity(SCOPE, "music", "title", raw) in head(ctx.state, catalog)["entries"]
    offer(
        ctx,
        catalog,
        SCOPE,
        "music",
        "title",
        raw,
        (*artist.evidence, *title.evidence),
        hierarchy=None if known else music_hierarchy(raw),
        direct=True,
    )


def register(registry: TypeRegistry) -> None:
    registry.register(
        ContractType(
            type_id=TYPE_ID,
            type_version=1,
            schema=SCHEMA,
            producer="resolver",
            parameters=EmptyParameters,
            inputs=tuple(
                InputDeclaration(name=name, required=True)
                for name in ("title", "artist", "via_music_assistant")
            ),
            restore=(),
            evaluate=Producer(record),
        )
    )
