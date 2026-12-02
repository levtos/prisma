"""Prepared register and portable changes without a working draft (ADR 0035)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from pydantic import Field

from . import slots
from .editorial import EditorialWrite, put
from .errors import AuthoringError
from .model import Model, canonical, checksum
from .persistence import State
from .registry import RegistryConfig, diff, safe_document, storage_document

if TYPE_CHECKING:
    from .runtime import Runtime


class BatchRequest(Model):
    config: dict[str, Any] | None = None
    expected_active_revision: int = Field(ge=0, strict=True)
    editorial: tuple[EditorialWrite, ...] = Field(default=(), max_length=128)
    portable: dict[str, Any] | None = None
    title_import: dict[str, Any] | None = None


class BatchSave(Model):
    preview_id: UUID
    request_id: UUID
    confirm_retention: bool = False


@dataclass(frozen=True)
class BatchPlan:
    actor: str
    revision: int
    expires: float
    candidate: RegistryConfig
    editorial: tuple[EditorialWrite, ...]
    retention_fields: tuple[str, ...]
    portable: dict[str, Any] | None


async def prepare(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: tuple[BatchRequest, dict[str, Any]],
    now: datetime,
    config: RegistryConfig | None,
) -> tuple[BatchPlan, dict[str, Any]]:
    body, actor = payload
    if state.active_revision != body.expected_active_revision:
        raise AuthoringError("active_revision_conflict")
    if sum(value is not None for value in (body.config, body.portable, body.title_import)) != 1:
        raise AuthoringError("object_request_invalid")
    import_plan = None
    document = body.config
    if body.portable is not None:
        from .portable import preview, request_package

        incoming = {**body.portable, "_actor": actor}
        if incoming.get("target_draft_id"):
            raise AuthoringError("object_request_invalid")
        package = request_package(incoming)
        import_plan = preview(
            runtime,
            state,
            incoming,
            restored=await runtime._portable_numbers(incoming, package),
            verified_package=package,
            active_target=True,
        )
        if incoming.get("plan_digest") != import_plan["plan_digest"]:
            raise AuthoringError("import_plan_conflict")
        if import_plan.get("can_stage") is False or import_plan["unresolved"]:
            raise AuthoringError("import_unresolved_conflicts")
        import_plan["actor"] = actor
        document = import_plan["config"]
    if body.title_import is not None:
        prepare_title = slots.PORTABLE["title_batch"]
        import_plan = await prepare_title(runtime, state, {**body.title_import, "_actor": actor})
        document = import_plan["config"]
    assert document is not None
    safe_document(document)
    if import_plan is None and len(canonical(document).encode()) > 2_000_000:
        raise AuthoringError("object_request_invalid")
    candidate = await runtime._checked_config(document)
    if config is None and import_plan is None and candidate.config_schema_version < 4:
        # The manual editor can start from an empty legacy-shaped document.
        from .freshness_templates import upgrade_document

        candidate = await runtime._checked_config(
            upgrade_document(storage_document(candidate), version=5)
        )
    if config and config.config_schema_version == 5 and candidate.config_schema_version < 5:
        raise AuthoringError("legacy_draft_upgrade_required")
    if check_legacy_catalogs := slots.AUTHORING.get("catalog_legacy_transition"):
        check_legacy_catalogs(config, candidate)
    for editorial in body.editorial:
        if editorial.draft_id is not None:
            raise AuthoringError("object_request_invalid")
        put(runtime, state, editorial, actor, candidate=candidate)
    before = config.history_retention.model_dump() if config and config.history_retention else {}
    after = candidate.history_retention.model_dump() if candidate.history_retention else {}
    retention = tuple(
        field
        for field in ("raw_days", "rollup_days")
        if field in after and (field not in before or after[field] < before[field])
    )
    plan = BatchPlan(
        checksum(actor),
        body.expected_active_revision,
        runtime.clock.monotonic() + 900,
        candidate,
        body.editorial,
        retention,
        import_plan,
    )
    return plan, {
        "diff": diff(config, candidate, runtime.types),
        "retention_shortening": list(retention),
        "catalog_entries": import_plan["catalog_entries"] if import_plan else 0,
    }


class BatchPreviews:
    def __init__(self) -> None:
        self.plans: dict[UUID, BatchPlan] = {}

    async def preview(
        self, runtime: Runtime, body: BatchRequest, actor: dict[str, Any]
    ) -> dict[str, Any]:
        plan, result = await runtime.submit("batch_preview", (body, actor))
        now = runtime.clock.monotonic()
        self.plans = {key: value for key, value in self.plans.items() if value.expires > now}
        if len(self.plans) >= 64:
            raise AuthoringError("object_preview_limit")
        key = uuid4()
        self.plans[key] = plan
        return {**result, "preview_id": str(key)}

    async def save(
        self, runtime: Runtime, command: BatchSave, actor: dict[str, Any]
    ) -> dict[str, Any]:
        plan = self.plans.get(command.preview_id)
        result: dict[str, Any] = await runtime.submit(
            "activate_batch", {"_actor": actor, "command": command, "plan": plan}
        )
        self.plans.pop(command.preview_id, None)
        return result


slots.OPERATIONS["batch_preview"] = slots.Operation(prepare, state="full", early=False, heavy=True)
