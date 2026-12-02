"""Prepare a portable import off the truth lane and publish one draft atomically."""

from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from . import slots
from .authoring import guard, open_count
from .model import Model, checksum
from .package_previews import check_basis, load
from .persistence import State
from .portable import stage
from .registry import RegistryConfig

if TYPE_CHECKING:
    from .runtime import Runtime


class PreparedPortableStage(Model):
    request_id: UUID
    kind: Literal["stage", "title-stage"] = "stage"
    request_digest: str
    expected_active_revision: int | None
    target_draft_id: str | None
    target_draft_version: int | None
    catalog_heads: dict[str, int]
    editorial_versions: dict[str, int]
    row_versions: list[list[Any]]
    expires: datetime
    draft: dict[str, Any]


async def prepare_stage(
    runtime: Runtime,
    payload: dict[str, Any],
    *,
    state: State | None = None,
    kind: Literal["stage", "title-stage"] = "stage",
) -> tuple[dict[str, Any], PreparedPortableStage | None]:
    request_id = UUID(payload["request_id"])
    digest = checksum(payload)
    if previous := await runtime.store.get("catalog_import", f"{kind}:{request_id}"):
        if previous["digest"] != digest:
            raise ValueError("import_plan_conflict")
        return previous["result"], None

    if (
        "expected_active_revision" in payload
        and payload["expected_active_revision"] != runtime.state.active_revision
    ):
        raise ValueError("active_revision_conflict")
    record = await load(
        runtime, payload, kind="title" if kind == "title-stage" else "portable", active_target=False
    )
    plan = record["plan"]
    if plan.get("can_stage") is False or plan["unresolved"]:
        raise ValueError("import_unresolved_conflicts")
    if kind == "title-stage":
        imported = plan["title_import"]
        if applied := await runtime.store.get("catalog_import", "title:" + imported["import_id"]):
            return {**applied["result"], "already_applied": True}, None
    state = state if state is not None else runtime.state.catalog_clone()
    await check_basis(runtime, state, plan, record["row_versions"])
    target_id = plan["target_draft_id"]
    if target_id is not None:
        target = state.tables["registry_draft"].get(target_id)
        if target is None or target["draft_version"] != plan["target_draft_version"]:
            raise ValueError("import_plan_conflict")
    draft = stage(state, plan, payload.get("_actor"), runtime.clock.now_utc())
    if kind == "title-stage":
        draft["display_name"] = "Titelkataloge einlesen"
    return draft, seal_stage(
        request_id,
        digest,
        draft,
        kind=kind,
        versions=record["row_versions"],
        expires=datetime.fromisoformat(record["expires"]),
    )


def seal_stage(
    request_id: UUID,
    digest: str,
    draft: dict[str, Any],
    *,
    kind: Literal["stage", "title-stage"] = "stage",
    versions: list[list[Any]],
    expires: datetime,
) -> PreparedPortableStage:
    details = draft["portable"]
    return PreparedPortableStage(
        request_id=request_id,
        kind=kind,
        request_digest=digest,
        expected_active_revision=details["expected_active_revision"],
        target_draft_id=details["target_draft_id"],
        target_draft_version=details["target_draft_version"],
        catalog_heads=details["catalog_heads"],
        editorial_versions=details["editorial_versions"],
        row_versions=versions,
        expires=expires,
        draft=draft,
    )


async def publish_stage(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: PreparedPortableStage,
    now: datetime,
    config: RegistryConfig | None,
) -> dict[str, Any]:
    record = f"{payload.kind}:{payload.request_id}"
    if previous := await runtime.store.get("catalog_import", record):
        if previous["digest"] != payload.request_digest:
            raise ValueError("import_plan_conflict")
        result: dict[str, Any] = previous["result"]
        return result

    if payload.kind == "title-stage":
        import_id = payload.draft["portable"]["title_import"]["import_id"]
        if applied := await runtime.store.get("catalog_import", f"title:{import_id}"):
            return {**applied["result"], "already_applied": True}
    if payload.expires <= runtime.clock.now_utc():
        raise ValueError("import_plan_conflict")
    await check_basis(runtime, state, payload.draft["portable"], payload.row_versions)

    drafts = state.tables["registry_draft"]
    key = payload.draft["draft_id"]
    if payload.target_draft_id is not None:
        target = drafts.get(payload.target_draft_id)
        if (
            not target
            or target["draft_version"] != payload.target_draft_version
            or key != payload.target_draft_id
        ):
            raise ValueError("import_plan_conflict")
        guard(state, target)
    else:
        if key in drafts:
            raise ValueError("import_plan_conflict")
        if open_count(state) >= 100:
            raise ValueError("draft_limit")

    drafts[key] = payload.draft
    state.tables["catalog_import"][record] = {
        "digest": payload.request_digest,
        "result": payload.draft,
    }
    await runtime._commit(state)
    return payload.draft


slots.OPERATIONS["portable_stage_prepared"] = slots.Operation(
    publish_stage, state="catalog", early=False
)
