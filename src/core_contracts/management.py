"""Prepare management requests on private snapshots; publish through the writer.

Published Runtime states are immutable. A snapshot pins their rows while the
worker owns every row it edits. Async database connections stay on their owning
loop; only immutable historical reads cross that boundary.
"""

import asyncio
import copy
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from time import perf_counter
from typing import TYPE_CHECKING, Any

from . import slots
from .object_storage import ConfigurationConflict, ObjectConflict, ObjectKey, ObjectWrite
from .operation_timing import Timing, current
from .persistence import State, Store
from .registry import (
    RegistryConfig,
)

if TYPE_CHECKING:
    from .runtime import Runtime

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .runtime import Runtime

from typing import cast

from .persistence import ARCHIVE, PersistenceUnavailable
from .runtime import RegistryProjection, Runtime

OPERATIONS = frozenset(
    {
        "validate",
        "draft_preview",
        "portable_preview",
        "portable_export",
        "draft_create",
        "draft_update",
        "activate",
        "activate_batch",
        "batch_preview",
        "rollback",
    }
)
CONTROL_TABLES = (
    "registry_draft",
    "registry_revision",
    "editorial_current",
    "editorial_draft",
    "catalog_head",
    "catalog_import",
    "catalog_request",
    "service_state",
)


class SnapshotStore:
    def __init__(self, store: Store, state: State, loop: asyncio.AbstractEventLoop) -> None:
        self.store, self.state, self.loop = store, state, loop
        # Planned operations take the writer's storage mode, not a proxied read.
        self.object_storage = getattr(store, "object_storage", False) is True

    def __getattr__(self, name: str) -> Any:
        async def read(*args: Any, **kwargs: Any) -> Any:
            if name in {"commit", "maintain_history", "close", "load"}:
                raise RuntimeError("management_read_only_store")
            if name == "get" and (args[0] not in ARCHIVE or args[1] in self.state.tables[args[0]]):
                return copy.deepcopy(self.state.tables[args[0]].get(args[1]))
            future = asyncio.run_coroutine_threadsafe(
                getattr(self.store, name)(*args, **kwargs), self.loop
            )
            return await asyncio.wrap_future(future)

        return read


@dataclass
class Preparation:
    base: State
    environment: dict[str, Any]
    operation: str = ""
    result: Any = None
    staged: State | None = None
    publication: bool = False
    package_previews: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
    pending_latches: Any = None
    pending_refresh: Any = None
    changes: Any = None
    live_conflict: bool = False
    # Row storage: the activation's object rows and projected revision (ADR 0035).
    object_write: ObjectWrite | None = None
    registry_projection: Any = None


def capture(runtime: Runtime) -> Preparation:
    return Preparation(
        runtime.state,
        {
            name: copy.copy(getattr(runtime, name))
            for name in (
                "installation_id",
                "ingress_slug",
                "confirmed",
                "persistence",
                "first_snapshot",
                "bridge",
                "ha",
                "mqtt",
                "dependency_connections",
                "latches",
                "require_history_retention",
                "context_index",
            )
        },
    )


class Planner(Runtime):
    preparation: Preparation

    async def _commit(
        self,
        state: State,
        *,
        publication: bool = False,
        resync: bool = False,
        measure_load: bool | None = None,
        object_versions: Mapping[ObjectKey, int | None] | None = None,
        object_write: ObjectWrite | None = None,
        registry_projection: RegistryProjection | None = None,
    ) -> None:
        if object_versions is not None or (object_write is None) != (registry_projection is None):
            raise RuntimeError("management_object_commit_requires_writer")
        if self.preparation.staged is not None:
            raise RuntimeError("management_multiple_commits")
        # An activation on row storage publishes its rows and projection in the writer.
        self.preparation.object_write = object_write
        self.preparation.registry_projection = registry_projection
        self.preparation.staged = state
        self.preparation.publication = publication
        self.preparation.pending_latches = self.pending_latches
        self.preparation.pending_refresh = self.pending_refresh
        self.state = state

    def _broadcast(self, event: dict[str, Any]) -> None:
        pass


def prepare(
    runtime: Runtime, plan: Preparation, payload: Any, loop: asyncio.AbstractEventLoop
) -> Preparation:
    worker = Planner(
        cast(Store, SnapshotStore(runtime.store, plan.base, loop)), runtime.clock, runtime.types
    )
    worker.preparation = plan
    worker.validation_cache = runtime.validation_cache
    worker.state = plan.base.clone()
    previous_previews = runtime.package_previews.copy()
    worker.package_previews = previous_previews.copy()
    for name, value in plan.environment.items():
        setattr(worker, name, copy.deepcopy(value))

    async def run() -> Any:
        started = perf_counter()
        timing = Timing(asyncio.current_task())
        token = current.set(timing)
        try:
            return await worker.process(plan.operation, copy.deepcopy(payload))
        finally:
            logging.getLogger(__name__).debug(
                "operation_timing",
                extra={
                    "operation": plan.operation,
                    "queue_wait_ms": 0,
                    "run_ms": (perf_counter() - started) * 1000,
                    "db_calls": timing.db_calls,
                    "db_ms": timing.db_ms,
                    "phases_ms": timing.phases_ms,
                },
            )
            current.reset(token)

    plan.result = asyncio.run(run())
    if plan.operation in {"portable_preview", "title_preview"}:
        plan.package_previews = {
            key: value
            for key, value in worker.package_previews.items()
            if previous_previews.get(key) is not value
        }
    if plan.staged is not None:
        missing = object()
        plan.changes = {
            table: {
                key: rows.get(key)
                for key in rows.keys() | plan.base.tables[table].keys()
                if rows.get(key, missing) != plan.base.tables[table].get(key, missing)
            }
            for table, rows in plan.staged.tables.items()
        }
    return plan


async def execute(runtime: Runtime, operation: str, payload: Any) -> Any:
    async with runtime.management_slots:
        if operation == "activate":
            # Keep management admission, but decide the UUID and the effects together.
            # A private planner cannot persist a terminal conflict on its own.
            return await runtime._enqueue(operation, payload)
        for attempt in range(3):
            plan = await runtime.submit("management_snapshot")
            plan.operation = operation
            try:
                plan = await asyncio.to_thread(
                    prepare, runtime, plan, payload, asyncio.get_running_loop()
                )
            except (PersistenceUnavailable, OSError) as error:
                runtime.retry_failed("management", error)
                runtime._unavailable()
                logging.getLogger(__name__).error(
                    "management_unavailable", extra={"error_type": type(error).__name__}
                )
                raise
            try:
                result = await runtime.submit("management_commit", plan)
                runtime.retry_succeeded("management")
                return result
            except ValueError as error:
                # This OCC rejection happens before writing anything. Recompute
                # from a fresh snapshot only for changed live state, never for
                # changed configuration, drafts or catalog content.
                if not plan.live_conflict or attempt == 2:
                    if plan.live_conflict:
                        runtime.retry_failed("management", error)
                    raise
                runtime.retry_failed("management", error)
        raise AssertionError("management_attempts_exhausted")


async def commit(runtime: Runtime, plan: Preparation) -> Any:
    current, base = runtime.state, plan.base
    if not runtime.persistence:
        raise RuntimeError("persistence_unavailable")
    # Live observations may advance during draft editing. Control changes may
    # not: they can invalidate guards, import plans, history or validation.
    if current.active_revision != base.active_revision or any(
        current.tables[name] != base.tables[name]
        for name in CONTROL_TABLES
        if name != "service_state"
    ):
        raise ValueError("active_revision_conflict")
    if plan.staged is None:
        if plan.package_previews:
            from .package_previews import remember

            remember(runtime, plan.package_previews)
        return plan.result
    activation = plan.operation in {"activate", "activate_batch", "rollback"}
    if activation and (
        current.generation != base.generation
        or any(
            getattr(runtime, name) != plan.environment[name]
            for name in ("bridge", "ha", "mqtt", "dependency_connections")
        )
    ):
        plan.live_conflict = True
        raise ValueError("active_revision_conflict")
    merged = current.catalog_clone()
    for table, changes in plan.changes.items():
        for key, value in changes.items():
            if value is None:
                merged.tables[table].pop(key, None)
            else:
                merged.tables[table][key] = value
    if activation:
        merged.active_revision = plan.staged.active_revision
        merged.publication_seq = plan.staged.publication_seq
        merged.publications = plan.staged.publications
        runtime.pending_latches = plan.pending_latches
        runtime.pending_refresh = plan.pending_refresh
    old_config = runtime.config
    if plan.object_write is not None:
        projection = plan.registry_projection
        merged.adopt_projection(projection.config)
        try:
            await runtime._commit(
                merged,
                publication=plan.publication,
                object_write=plan.object_write,
                registry_projection=projection,
            )
        except ObjectConflict, ConfigurationConflict:
            # A row or the configuration moved since the snapshot: plan afresh.
            raise ValueError("active_revision_conflict") from None
    else:
        await runtime._commit(merged, publication=plan.publication)
    if activation:
        from .reconfiguration import same_ha_subscription

        if not same_ha_subscription(old_config, runtime.config):
            runtime.first_snapshot = False
        runtime.revision_changed.set()
        runtime.mqtt_revision_changed.set()
        runtime._broadcast(runtime.service_state())
    return plan.result


async def operation_management_snapshot(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    from .management import capture

    return capture(runtime)


slots.OPERATIONS["management_snapshot"] = slots.Operation(
    operation_management_snapshot, state="none", early=True
)


async def operation_management_commit(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    from .management import commit

    return await commit(runtime, payload)


slots.OPERATIONS["management_commit"] = slots.Operation(
    operation_management_commit, state="none", early=True, drain=False
)


async def operation_legacy_refresh_prepare(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    from .refresh_plan import prepare_legacy_refresh

    if config is None or payload["revision"] != state.active_revision:
        return None
    job = prepare_legacy_refresh(state, config, payload["source_id"], now)
    if job:
        await runtime._commit(state)
    return copy.deepcopy(job)


slots.OPERATIONS["legacy_refresh_prepare"] = slots.Operation(
    operation_legacy_refresh_prepare, state="full", early=False
)


async def operation_audit(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    runtime._audit(state, payload["operation"], payload, **payload.get("details", {}))
    await runtime._commit(state)
    return None


slots.OPERATIONS["audit"] = slots.Operation(operation_audit, state="full", early=False)


for operation in OPERATIONS:
    slots.SUBMIT[operation] = execute
