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
    runtime: Runtime,
    state: State,
    plan: dict[str, Any],
    versions: list[list[Any]],
    *,
    precise: bool = False,
) -> None:
    if state.active_revision != plan["expected_active_revision"]:
        raise AuthoringError(
            "active_revision_conflict" if precise else "import_plan_conflict",
            expected_revision=plan["expected_active_revision"],
            current_revision=state.active_revision,
        )
    for versions_key, table, field, code in (
        ("catalog_heads", "catalog_head", "revision", "catalog_content_conflict"),
        (
            "editorial_versions",
            "editorial_current",
            "editorial_version",
            "editorial_version_conflict",
        ),
    ):
        for key, expected_version in plan[versions_key].items():
            actual = (state.peek(table, key) or {}).get(field, 0)
            if actual != expected_version:
                raise AuthoringError(
                    code if precise else "import_plan_conflict",
                    object_id=key,
                    expected_version=expected_version,
                    current_version=actual,
                )
    if versions:
        expected = {ObjectKey(ObjectKind(kind), key): version for kind, key, version in versions}
        rows = await runtime.store.object_rows(list(expected))
        for target, wanted in expected.items():
            version = rows[target].version if target in rows else None
            if version != wanted:
                raise AuthoringError(
                    "object_version_conflict" if precise else "import_plan_conflict",
                    object_id=target.key,
                    expected_version=wanted,
                    current_version=version,
                )
