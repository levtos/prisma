"""Preview and serialize editorial changes to one registry row."""

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID, uuid4

from pydantic import Field

from . import slots
from .errors import AuthoringError
from .model import Model, checksum
from .object_storage import (
    ObjectChange,
    ObjectConflict,
    ObjectKey,
    ObjectKind,
    ObjectRow,
    ObjectWrite,
)
from .registry import Contract, RegistryConfig, safe_document

if TYPE_CHECKING:
    from .persistence import State
    from .runtime import Runtime


class MetadataRequest(Model):
    row_version: int = Field(ge=1, strict=True)
    display_name: str | None = Field(default=None, max_length=256)
    description: str | None = Field(default=None, max_length=4096)


class MetadataSave(Model):
    preview_id: UUID
    request_id: UUID


@dataclass(frozen=True)
class MetadataPreview:
    expires: float
    owner: str
    change: ObjectChange


def version_conflict(key: str, expected: int | None, actual: int | None) -> AuthoringError:
    return AuthoringError(
        "object_version_conflict", object_id=key, expected_version=expected, current_version=actual
    )


class MetadataPreviews:
    def __init__(self) -> None:
        self.plans: dict[UUID, MetadataPreview] = {}

    async def preview(
        self, runtime: Runtime, target: ObjectKey, body: MetadataRequest, actor: dict[str, Any]
    ) -> dict[str, Any]:
        key = target.key
        if target.kind != ObjectKind.CONTRACT and body.description is not None:
            raise AuthoringError("object_metadata_invalid_field")
        row: ObjectRow | None = await runtime.store.get_object(target)
        if row is None or row.version != body.row_version:
            raise version_conflict(key, body.row_version, row.version if row else None)
        changed = body.model_dump(exclude_none=True, exclude={"row_version"})
        safe_document(changed)
        if not changed or all(
            row.payload.get(field, "") == value for field, value in changed.items()
        ):
            raise AuthoringError("object_metadata_no_change")
        updated = {**row.payload, **changed}
        if target.kind == ObjectKind.CONTRACT:
            updated = Contract.model_validate(updated).model_dump(mode="json")
        now = runtime.clock.monotonic()
        self.plans = {key: plan for key, plan in self.plans.items() if plan.expires > now}
        if len(self.plans) >= 64:
            raise AuthoringError("object_metadata_preview_limit")
        preview_id = uuid4()
        self.plans[preview_id] = MetadataPreview(
            now + 900,
            checksum(actor),
            ObjectChange(target, row.version, updated),
        )
        return {
            "preview_id": str(preview_id),
            "object_id": key,
            "row_version": row.version,
            "before": {field: row.payload.get(field, "") for field in changed},
            "after": changed,
            "affected_contracts": [key] if target.kind == ObjectKind.CONTRACT else [],
        }


@dataclass(frozen=True)
class SaveMetadata:
    target: ObjectKey
    request: MetadataSave
    actor: dict[str, Any]
    preview: MetadataPreview | None


async def save(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: SaveMetadata,
    now: datetime,
    config: RegistryConfig | None,
) -> dict[str, Any]:
    if getattr(runtime.store, "object_storage", False) is not True:
        raise AuthoringError("object_metadata_preview_conflict")
    owner = checksum(payload.actor)
    key = payload.target.key
    digest = checksum([payload.target.kind.value, key, str(payload.request.preview_id), owner])
    receipt_key = "object-metadata:" + str(payload.request.request_id)
    if previous := await runtime.store.get("activation_receipt", receipt_key):
        if previous["request_digest"] != digest:
            raise AuthoringError("request_identity_conflict")
        return cast(dict[str, Any], previous["result"])
    preview = payload.preview
    if (
        preview is None
        or preview.expires <= runtime.clock.monotonic()
        or preview.owner != owner
        or preview.change.target != payload.target
    ):
        raise AuthoringError("object_metadata_preview_conflict")
    change = preview.change
    current: ObjectRow | None = await runtime.store.get_object(change.target)
    if current is None or current.version != change.expected_version:
        raise version_conflict(key, change.expected_version, current.version if current else None)
    projection = runtime.stage_registry_metadata(state, change)
    result = {"object_id": key, "row_version": state.active_revision}
    state.tables["activation_receipt"][receipt_key] = {"request_digest": digest, "result": result}
    try:
        await runtime._commit(
            state,
            object_write=ObjectWrite((change,), payload.actor, now),
            registry_projection=projection,
        )
    except ObjectConflict as error:
        raise version_conflict(key, error.expected_version, error.actual_version) from error
    runtime.revision_changed.set()
    runtime.mqtt_revision_changed.set()
    return result


slots.OPERATIONS["registry_metadata_save"] = slots.Operation(save, state="catalog")
