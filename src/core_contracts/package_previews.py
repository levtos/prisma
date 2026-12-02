"""Store a package preview privately and verify its write prerequisites."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from .errors import AuthoringError
from .model import canonical, checksum
from .object_activation import configuration_rows
from .object_storage import COLLECTIONS, ObjectKey, ObjectKind

if TYPE_CHECKING:
    from .persistence import State
    from .runtime import Runtime

PLAN_KIND = "package_save"
LIFETIME = timedelta(minutes=15)


def remember(runtime: Runtime, records: dict[tuple[str, str], dict[str, Any]]) -> None:
    now = runtime.clock.now_utc()
    for key, plan in list(runtime.package_previews.items()):
        if datetime.fromisoformat(plan["expires"]) <= now:
            del runtime.package_previews[key]
    updated = {**runtime.package_previews, **records}
    if len(updated) > 64:
        raise AuthoringError("object_preview_limit")
    runtime.package_previews.update(records)


async def seal(
    runtime: Runtime,
    state: State,
    plan: dict[str, Any],
    request: dict[str, Any],
    *,
    kind: str = "portable",
    digest: str | None = None,
) -> str:
    actor = request.get("_actor")
    rows_mode = getattr(runtime.store, "object_storage", False) is True
    targets: list[ObjectKey] = []
    if rows_mode and plan.get("can_stage") is not False and not plan["unresolved"]:
        before = (state.registry_head() or {}).get("config", {})
        after = plan["config"]
        for field, object_kind, identity in COLLECTIONS:
            old = configuration_rows(before, field, identity)
            new = configuration_rows(after, field, identity)
            targets.extend(
                ObjectKey(object_kind, key)
                for key in sorted(old.keys() | new.keys())
                if canonical(old.get(key)) != canonical(new.get(key))
            )
    rows = await runtime.store.object_rows(targets) if targets else {}
    now = runtime.clock.now_utc()
    owner = checksum(actor)
    # Document clients can still pass their previous digest as an opaque lookup key.
    key = str(uuid4()) if rows_mode else digest or plan["plan_digest"]
    record = {
        "expires": (now + LIFETIME).isoformat(),
        "kind": kind,
        "active_target": request.get("apply_to_active") is True,
        "plan": {**plan, "actor": actor},
        "row_versions": [
            [target.kind, target.key, rows[target].version if target in rows else None]
            for target in targets
        ],
    }
    remember(runtime, {(owner, key): record})
    return key


async def load(
    runtime: Runtime, request: dict[str, Any], *, kind: str, active_target: bool
) -> dict[str, Any]:
    key = request.get("preview_id")
    if key is None and not getattr(runtime.store, "object_storage", False):
        key = request.get("plan_digest")
    if not isinstance(key, str):
        raise AuthoringError("import_plan_conflict")
    owner = checksum(request.get("_actor"))
    record = runtime.package_previews.get((owner, key))
    if record is None:
        record = await runtime.store.work_plan(PLAN_KIND, key, owner)
    if (
        record is None
        or record["kind"] != kind
        or record["active_target"] != active_target
        or datetime.fromisoformat(record["expires"]) <= runtime.clock.now_utc()
    ):
        raise AuthoringError("import_plan_conflict")
    return record


async def check_basis(
    runtime: Runtime, state: State, plan: dict[str, Any], versions: list[list[Any]]
) -> None:
    if (
        state.active_revision != plan["expected_active_revision"]
        or any(
            state.tables["catalog_head"].get(key, {}).get("revision", 0) != revision
            for key, revision in plan["catalog_heads"].items()
        )
        or any(
            state.tables["editorial_current"].get(key, {}).get("editorial_version", 0) != version
            for key, version in plan["editorial_versions"].items()
        )
    ):
        raise AuthoringError("import_plan_conflict")
    if versions:
        expected = {ObjectKey(ObjectKind(kind), key): version for kind, key, version in versions}
        rows = await runtime.store.object_rows(list(expected))
        if any(
            (rows[key].version if key in rows else None) != version
            for key, version in expected.items()
        ):
            raise AuthoringError("import_plan_conflict")
