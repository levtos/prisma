"""Writer operations owned by catalog_operations."""

from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

from core_contracts import slots
from core_contracts.authoring import AuthoringError
from core_contracts.model import Model, checksum
from core_contracts.object_storage import ObjectConflict, ObjectKey, ObjectKind
from core_contracts.persistence import State
from core_contracts.registry import RegistryConfig, resolve_ref, topological

if TYPE_CHECKING:
    from core_contracts.runtime import Runtime

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core_contracts.runtime import Runtime


def care_timing(runtime: Runtime, payload: Any, care_started: float) -> None:
    runtime.catalog_care_timings = {
        "writer_wait_ms": (care_started - payload.get("_queued_at", care_started)) * 1000,
        "state_copy_ms": (runtime.clock.monotonic() - care_started) * 1000,
    }


async def operation_catalog_scope_preview(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    from core_contracts.extensions.catalog.catalog_scope import process as scope_process

    # Row storage reads the live state and forks only the catalog tables it writes;
    # the document path keeps its full writer fork.
    if getattr(runtime.store, "object_storage", False) is not True:
        state = runtime.state.clone()
    return await scope_process(runtime, state, operation, payload, now)


slots.OPERATIONS["catalog_scope_preview"] = slots.Operation(
    operation_catalog_scope_preview, state="none", early=False, heavy=True
)
slots.OPERATIONS["catalog_scope_apply"] = slots.Operation(
    operation_catalog_scope_preview, state="none", early=False, heavy=True
)


async def operation_catalog_cleanup_snapshot(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    if getattr(runtime.store, "object_storage", False) is not True:
        return state, None
    from core_contracts.extensions.catalog.managed_catalog import definition, head_key

    catalog = definition(config, payload["catalog_id"], payload["definition_version"])
    row = await runtime.store.get_object(ObjectKey(ObjectKind.CATALOG, head_key(catalog)))
    if row is None:
        raise ValueError("catalog_cleanup_conflict")
    return state, row.version


slots.OPERATIONS["catalog_cleanup_snapshot"] = slots.Operation(
    operation_catalog_cleanup_snapshot, state="full", early=False
)


async def operation_catalog_cleanup_apply(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    from uuid import UUID

    from core_contracts.extensions.catalog.catalog_cleanup import apply, owned

    cleanup_previous = await runtime.store.get("catalog_request", str(UUID(payload["request_id"])))
    if cleanup_previous:
        state.tables["catalog_request"][str(UUID(payload["request_id"]))] = cleanup_previous
    if cleanup_previous:
        return apply(runtime, state, payload)
    plan = owned(runtime, payload)
    result = apply(runtime, state, payload, sealed=plan)
    await commit_cleanup(runtime, state, plan)
    runtime.catalog_cleanup_plans.pop(payload.get("plan_id"), None)
    return result


async def commit_cleanup(runtime: Runtime, state: State, plan: dict[str, Any]) -> None:
    from core_contracts.extensions.catalog.catalog_cleanup import object_versions

    try:
        await runtime._commit(state, object_versions=object_versions(plan))
    except ObjectConflict as error:
        raise AuthoringError(
            "catalog_cleanup_conflict",
            catalog=plan["catalog"],
            object_id=error.target.key,
            expected=error.expected_version,
            actual=error.actual_version,
        ) from error


slots.OPERATIONS["catalog_cleanup_apply"] = slots.Operation(
    operation_catalog_cleanup_apply, state="full", early=False, heavy=True
)


class PreparedCatalogCleanup(Model):
    request: dict[str, Any]
    plan: dict[str, Any]
    result: dict[str, Any]


async def prepare_work_cleanup(runtime: Runtime, payload: dict[str, Any]) -> Any:
    from uuid import UUID

    from core_contracts.extensions.catalog.catalog_cleanup import apply, owned

    state = runtime.state.clone()
    request_id = str(UUID(payload["request_id"]))
    if previous := await runtime.store.get("catalog_request", request_id):
        state.tables["catalog_request"][request_id] = previous
        return apply(runtime, state, payload)
    plan = owned(runtime, payload)
    sealed = {
        key: plan[key]
        for key in (
            "owner",
            "at",
            "digest",
            "basis",
            "catalog",
            "selected",
            "reset",
            "catalog_count",
        )
    }
    return PreparedCatalogCleanup(
        request=payload, plan=sealed, result=apply(runtime, state, payload, sealed=sealed)
    )


async def publish_cleanup(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: PreparedCatalogCleanup,
    now: datetime,
    config: RegistryConfig | None,
) -> dict[str, Any]:
    from uuid import UUID

    from core_contracts.extensions.catalog.catalog_cleanup import apply

    request_id = str(UUID(payload.request["request_id"]))
    previous = await runtime.store.get("catalog_request", request_id)
    if previous is not None:
        state.tables["catalog_request"][request_id] = previous
    result = apply(runtime, state, payload.request, sealed=payload.plan)
    if previous is None:
        await commit_cleanup(runtime, state, payload.plan)
    return result


slots.OPERATIONS["catalog_cleanup_prepared"] = slots.Operation(
    publish_cleanup, state="full", early=False
)


async def operation_catalog_tick(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    from core_contracts.extensions.catalog.catalog_playback import flush

    flush(state, now)
    if state.tables != runtime.state.tables:
        await runtime._commit(state)
    return None


slots.OPERATIONS["catalog_tick"] = slots.Operation(
    operation_catalog_tick, state="live", early=False, offline=True
)


async def operation_catalog_revision(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    from core_contracts.extensions.catalog.managed_catalog import definition, historical_entries

    catalog = definition(config, payload["catalog_id"], payload["definition_version"])
    entries = await historical_entries(runtime.store, catalog, payload["revision"])
    selected = [
        (key, row) for key, row in sorted(entries.items()) if key > payload.get("after", "")
    ]
    return {
        "items": [{"identity": key, **row} for key, row in selected[:100]],
        "total": len(entries),
        "next_cursor": selected[99][0] if len(selected) > 100 else None,
    }


slots.OPERATIONS["catalog_revision"] = slots.Operation(
    operation_catalog_revision, state="none", early=False
)


async def operation_catalog_write(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
    *,
    prepare_only: bool = False,
) -> Any:
    import copy

    from core_contracts.extensions.catalog.managed_catalog import (
        affected_contracts,
        definition,
        head,
        historical_entries,
        invalidate,
        prepare,
    )
    from core_contracts.registry import safe_document
    from core_contracts.rules.catalog_models import CatalogRestore, CatalogWrite, EntryChange

    care = operation.startswith("catalog_care_")
    rows_mode = getattr(runtime.store, "object_storage", False) is True
    if rows_mode and prepare_only:
        # Row storage: nothing to prepare off the writer. The raw request travels
        # unchanged (explicit nulls survive) and the writer reads only its rows.
        return PreparedCatalogWrite(
            expected_active_revision=None,
            expected_content_revision=0,
            sighting_digest="",
            request_id=str(payload["request"].get("request_id", "")),
            request_digest="",
            care=care,
            result={"object_rows": {"operation": operation, "payload": copy.deepcopy(payload)}},
            rows={},
        )
    care_phase = runtime.clock.monotonic()
    care_digest = None
    if care:
        from core_contracts.extensions.catalog.catalog_care import CareRequest, change_request

        care_request = CareRequest.model_validate(payload["request"])
        care_digest = checksum(care_request)
        if operation == "catalog_care_write":
            previous_care = await runtime.store.get("catalog_request", care_request.request_id)
            if previous_care:
                if previous_care["digest"] != care_digest:
                    raise ValueError("catalog_request_conflict")
                return previous_care["result"]
        care_catalog = definition(config, care_request.catalog_id, care_request.definition_version)
        family_scope = None
        if rows_mode and care_request.action in {"promote", "group"}:
            from core_contracts.extensions.catalog.catalog_rows import family_keys

            # Families come from the master index, not from a pass over the catalog.
            family_scope = await family_keys(runtime, state, care_catalog, care_request)
        payload = {
            **payload,
            # Row storage advances the configuration counter with every save; the
            # catalog content revision stays the care precondition.
            "request": change_request(
                state,
                care_catalog,
                care_request,
                now,
                check_revision=not rows_mode,
                family_scope=family_scope,
            ),
        }
        operation = "catalog_preview" if operation.endswith("preview") else "catalog_write"
    restoring = not care and "restore_revision" in payload["request"]
    request = (
        payload["request"]
        if care
        else (CatalogRestore if restoring else CatalogWrite).model_validate(payload["request"])
    )
    safe_document(request.model_dump(mode="json"))
    digest = care_digest or checksum(request)
    catalog_previous = (
        await runtime.store.get("catalog_request", request.request_id)
        if operation == "catalog_write"
        else None
    )
    if catalog_previous:
        if catalog_previous["digest"] != digest:
            raise ValueError("catalog_request_conflict")
        return catalog_previous["result"]
    if rows_mode:
        # Row storage: the entry rows are written, never the whole head (ADR 0035).
        if restoring:
            raise ValueError("catalog_restore_unavailable")
        from core_contracts.extensions.catalog.catalog_rows import legacy_write

        return await legacy_write(
            runtime, state, config, operation, request, payload.get("_actor"), now, digest, care
        )
    if isinstance(request, CatalogRestore):
        catalog = definition(config, request.catalog_id, request.definition_version)
        past = await historical_entries(runtime.store, catalog, request.restore_revision)
        current_entries = head(state, catalog)["entries"]
        changes = []
        for key in past.keys() | current_entries.keys():
            row = past.get(key) or {**current_entries[key], "tombstone": True}
            if catalog.class_assignments and "class_values" not in row:
                row = {**row, "class_values": {}}
            changes.append(
                EntryChange.model_validate(
                    {k: v for k, v in row.items() if k not in {"normalized_key", "master_identity"}}
                )
            )
        request = request.model_copy(update={"changes": tuple(changes)})
    if care:
        runtime.catalog_care_timings["catalog_plan_ms"] = (
            runtime.clock.monotonic() - care_phase
        ) * 1000
    care_phase = runtime.clock.monotonic()
    result = prepare(
        state,
        config,
        request,
        payload.get("_actor"),
        now,
        expanded_limit=100_000 if restoring else 1000,
    )
    if care:
        runtime.catalog_care_timings["prepare_ms"] = (runtime.clock.monotonic() - care_phase) * 1000
    care_phase = runtime.clock.monotonic()
    if operation == "catalog_preview":
        care_effects: list[dict[str, str]] = []
        if care:
            invalidate(state, result, runtime.latches, care_effects)
        affected = affected_contracts(runtime.state, result)
        if config:
            for contract in topological(config):
                if any(resolve_ref(item.ref, config)[0] in affected for item in contract.inputs):
                    affected.add(contract.contract_id)
        if care:
            runtime.catalog_care_timings["impact_ms"] = (
                runtime.clock.monotonic() - care_phase
            ) * 1000
        return {
            "affected_keys": len(result["affected_keys"]),
            "affected_contracts": len(affected),
            **(
                {
                    "context_effects": care_effects,
                    "changes": [row.model_dump(mode="json") for row in request.changes],
                    "timings_ms": dict(runtime.catalog_care_timings),
                }
                if care
                else {}
            ),
        }
    if prepare_only:
        key = result["catalog"]
        return PreparedCatalogWrite(
            expected_active_revision=state.active_revision,
            expected_content_revision=request.expected_content_revision,
            sighting_digest=sighting_digest(runtime.state, key),
            request_id=request.request_id,
            request_digest=digest,
            care=care,
            result=result,
            rows={
                table: {
                    key: state.tables[table][key] for key in state._changes.changed.get(table, ())
                }
                for table in CATALOG_WRITE_TABLES
            },
        )
    return await finalize_catalog_write(
        runtime, state, config, result, request.request_id, digest, care, care_phase
    )


async def finalize_catalog_write(
    runtime: Runtime,
    state: State,
    config: RegistryConfig | None,
    result: dict[str, Any],
    request_id: str,
    digest: str,
    care: bool,
    care_phase: float,
) -> dict[str, Any]:
    from core_contracts.extensions.catalog.managed_catalog import affected_contracts, invalidate

    if result["affected_keys"]:
        assert config is not None
        direct_catalog_contracts = affected_contracts(state, result)
        latches = invalidate(state, result, runtime.latches)
        failures = runtime._evaluate(
            state,
            config,
            origin="revision",
            initial_latches=latches,
            affected_contracts=direct_catalog_contracts,
        )
        if failures:
            runtime.pending_latches = None
            runtime.pending_refresh.clear()
            raise ValueError("catalog_evaluation_failed")
    result["publication_seq"] = state.publication_seq
    if care:
        runtime.catalog_care_timings["impact_ms"] = (runtime.clock.monotonic() - care_phase) * 1000
    state.tables["catalog_request"][request_id] = {
        "digest": digest,
        "result": result,
    }
    care_phase = runtime.clock.monotonic()
    await runtime._commit(state, publication=bool(result["affected_keys"]))
    if care:
        runtime.catalog_care_timings["commit_ms"] = (runtime.clock.monotonic() - care_phase) * 1000
    return result


type CatalogWriteTable = Literal[
    "catalog_head", "catalog_content_revision", "catalog_entry_revision"
]
CATALOG_WRITE_TABLES: tuple[CatalogWriteTable, ...] = (
    "catalog_head",
    "catalog_content_revision",
    "catalog_entry_revision",
)


class PreparedCatalogWrite(Model):
    expected_active_revision: int | None
    expected_content_revision: int
    sighting_digest: str
    request_id: str
    request_digest: str
    care: bool
    result: dict[str, Any]
    rows: dict[CatalogWriteTable, dict[str, dict[str, Any]]]


def sighting_digest(state: State, catalog: str) -> str:
    return checksum(
        {
            key: row
            for key, row in state.tables["catalog_sighting"].items()
            if row["catalog"] == catalog
        }
    )


async def prepare_work_catalog_write(runtime: Runtime, operation: str, payload: Any) -> Any:
    return await operation_catalog_write(
        runtime,
        runtime.state.catalog_clone(),
        operation,
        payload,
        runtime.clock.now_utc(),
        runtime.config,
        prepare_only=True,
    )


async def publish_catalog_write(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: PreparedCatalogWrite,
    now: datetime,
    config: RegistryConfig | None,
) -> dict[str, Any]:
    if "object_rows" in payload.result:
        # Row storage: the writer runs the original request (receipt check included).
        prepared = payload.result["object_rows"]
        written: dict[str, Any] = await operation_catalog_write(
            runtime, state, prepared["operation"], prepared["payload"], now, config
        )
        return written
    if previous := await runtime.store.get("catalog_request", payload.request_id):
        if previous["digest"] != payload.request_digest:
            raise ValueError("catalog_request_conflict")
        result: dict[str, Any] = previous["result"]
        return result
    if state.active_revision != payload.expected_active_revision:
        raise ValueError("active_revision_conflict")
    key = payload.result["catalog"]
    if (
        state.tables["catalog_head"].get(key, {}).get("revision", 0)
        != payload.expected_content_revision
        or sighting_digest(state, key) != payload.sighting_digest
    ):
        raise ValueError("catalog_content_conflict")
    for table, rows in payload.rows.items():
        state.tables[table].update(rows)
    return await finalize_catalog_write(
        runtime,
        state,
        config,
        payload.result,
        payload.request_id,
        payload.request_digest,
        payload.care,
        runtime.clock.monotonic(),
    )


slots.OPERATIONS["catalog_write_prepared"] = slots.Operation(
    publish_catalog_write, state="catalog", early=False
)


slots.OPERATIONS["catalog_write"] = slots.Operation(
    operation_catalog_write, state="full", early=False, heavy=True
)
slots.OPERATIONS["catalog_preview"] = slots.Operation(
    operation_catalog_write, state="full", early=False, heavy=True
)
slots.OPERATIONS["catalog_care_write"] = slots.Operation(
    operation_catalog_write, state="catalog", early=False, after_prepare=care_timing, heavy=True
)
slots.OPERATIONS["catalog_care_preview"] = slots.Operation(
    operation_catalog_write, state="catalog", early=False, after_prepare=care_timing, heavy=True
)


async def submit_care(runtime: Runtime, operation: str, payload: Any) -> Any:
    payload = {**payload, "_queued_at": runtime.clock.monotonic()}
    return await runtime._enqueue(operation, payload)


slots.SUBMIT_PREFIXES["catalog_care_"] = submit_care
