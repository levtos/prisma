"""Prepared register and portable changes without a working draft (ADR 0035)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from pydantic import Field

from . import slots
from .editorial import EditorialWrite, put
from .errors import AuthoringError
from .model import Model, canonical, checksum
from .object_activation import configuration_rows
from .object_storage import COLLECTIONS
from .package_previews import check_basis, load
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


class BatchPlan(Model):
    actor: str
    revision: int
    expires: datetime
    candidate: RegistryConfig
    editorial: tuple[EditorialWrite, ...]
    retention_fields: tuple[str, ...]
    portable: dict[str, Any] | None
    row_versions: list[list[Any]]
    package_expires: datetime | None


def field_changes(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    changes = []
    for field, _, identity in COLLECTIONS:
        old = configuration_rows(before, field, identity)
        new = configuration_rows(after, field, identity)
        for key in sorted(old.keys() | new.keys()):
            left, right = old.get(key, {}), new.get(key, {})
            fields = [
                {"field": name, "before": left.get(name), "after": right.get(name)}
                for name in sorted(left.keys() | right.keys())
                if name not in identity and canonical(left.get(name)) != canonical(right.get(name))
            ]
            if fields:
                row = right or left
                changes.append(
                    {"object_id": " · ".join(str(row[name]) for name in identity), "fields": fields}
                )
    return changes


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
    package = body.portable if body.portable is not None else body.title_import
    versions: list[list[Any]] = []
    package_expires = None
    if package is not None:
        record = await load(
            runtime,
            {**package, "_actor": actor},
            kind="portable" if body.portable is not None else "title",
            active_target=True,
        )
        package_expires = datetime.fromisoformat(record["expires"])
        import_plan = record["plan"]
        if import_plan.get("can_stage") is False or import_plan["unresolved"]:
            raise AuthoringError("import_unresolved_conflicts")
        versions = record["row_versions"]
        await check_basis(runtime, state, import_plan, versions, precise=True)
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
        actor=checksum(actor),
        revision=body.expected_active_revision,
        expires=runtime.clock.now_utc() + timedelta(minutes=15),
        candidate=candidate,
        editorial=body.editorial,
        retention_fields=retention,
        portable=import_plan,
        row_versions=versions,
        package_expires=package_expires,
    )
    return plan, {
        "field_changes": field_changes(
            storage_document(config) if config else {}, storage_document(candidate)
        ),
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
        now = runtime.clock.now_utc()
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
        if plan is None:
            record = await runtime.store.work_plan(
                "package_save", str(command.preview_id), checksum(actor)
            )
            if record and "batch" in record:
                plan = BatchPlan.model_validate(record["batch"])
        result: dict[str, Any] = await runtime.submit(
            "activate_batch", {"_actor": actor, "command": command, "plan": plan}
        )
        self.plans.pop(command.preview_id, None)
        return result


slots.OPERATIONS["batch_preview"] = slots.Operation(prepare, state="full", early=False, heavy=True)
