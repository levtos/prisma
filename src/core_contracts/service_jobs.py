"""Persisted intent before network I/O; results belong to their original generation."""

import copy
import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from . import slots
from .evidence import Observation
from .model import checksum
from .persistence import State
from .registry import (
    RegistryConfig,
)

if TYPE_CHECKING:
    from .runtime import Runtime

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .runtime import Runtime

from datetime import time
from zoneinfo import ZoneInfo

from .calendar_cache import normalize_events
from .calendar_coverage import status as coverage_status
from .registry import Binding, Source


def calendar_error_code(value: Any) -> str:
    """Expose only fixed transport codes, never provider text or calendar contents."""
    return (
        value
        if isinstance(value, str)
        and value
        in {
            "invalid_arguments",
            "not_allowed",
            "unsupported_operation",
            "ha_unavailable",
            "request_conflict",
            "busy",
            "timeout",
            "calendar_response_invalid",
        }
        else "calendar_fetch_failed"
    )


def calendar_status(
    state: State, config: RegistryConfig | None, now: datetime | None = None
) -> list[dict[str, Any]]:
    """Cache metadata for the source view, deliberately excluding event data."""
    return [
        {
            "binding_id": binding.binding_id,
            "source_id": binding.source_id,
            "fetched_at": row.get("fetched_at"),
            "expires_at": row.get("expires_at"),
            "error_code": calendar_error_code(row.get("error_code"))
            if row.get("failures")
            else None,
            **(
                {
                    "coverage": coverage_status(
                        state,
                        binding,
                        source.calendar_coverage_months,
                        now,
                        max_gap_months=source.calendar_max_gap_months,
                    )
                }
                if now and source.calendar_coverage_months
                else {}
            ),
        }
        for binding in (config.bindings if config else [])
        if binding.adapter.kind == "ha_calendar"
        for source in [
            next(s for s in (config.sources if config else []) if s.source_id == binding.source_id)
        ]
        for row in [state.tables["service_state"].get(f"calendar:{binding.binding_id}", {})]
    ]


def calendar_evidence(binding: Binding, source: Source) -> set[str]:
    """What fetched events belong to; the second form is the one stored before 2.0.0b2."""
    from .calendar_coverage import reported

    return {
        checksum(reported(binding)),
        checksum(
            {"binding": binding.model_dump(mode="json"), "source": source.model_dump(mode="json")}
        ),
    }


def calendar_key(binding: Binding, source: Source, now: datetime) -> tuple[str, datetime, datetime]:
    adapter = binding.adapter
    assert adapter.window
    start, end = adapter.window.bounds(now)
    return (
        checksum(
            {
                "binding": binding.model_dump(mode="json"),
                "source": source.model_dump(mode="json"),
                "start": start.isoformat(),
                "end": end.isoformat(),
            }
        ),
        start,
        end,
    )


FETCHED = ("window_start", "window_end", "fetched_at", "expires_at", "events")


def plan_calendars(
    state: State,
    config: RegistryConfig,
    now: datetime,
    structure: Any = None,
    source_ids: set[str] | None = None,
) -> None:
    from .calendar_coverage import reported

    if structure is None:
        from .revision_plan import build

        structure = build(config)
    rows, jobs = state.tables["service_state"], state.tables["service_job"]
    active = set()
    previous_jobs = set()
    if source_ids is None:
        bindings = structure.calendar_bindings.values()
    else:
        bindings = (
            structure.calendar_bindings[key]
            for key in sorted(source_ids & structure.calendar_bindings.keys())
        )
    for binding in bindings:
        adapter = binding.adapter
        identity = f"calendar:{binding.binding_id}"
        active.add(identity)
        key, start, end = calendar_key(binding, structure.sources[binding.source_id], now)
        row = rows.get(identity, {})
        if row.get("job_id"):
            previous_jobs.add(row["job_id"])
        if row.get("cache_key") != key:
            zone = ZoneInfo("Europe/Berlin")
            tomorrow = now.astimezone(zone).date() + timedelta(days=1)
            signature = checksum(binding.model_dump(mode="json", exclude={"display_name"}))
            last_event_end = (
                row.get("last_event_end") if row.get("binding_signature") == signature else None
            )
            # Only the window moved, as at midnight: what was fetched counts until its own end.
            # So does everything saved around it, such as a name (#345).
            source = structure.sources[binding.source_id]
            kept = (
                {name: row[name] for name in FETCHED if name in row}
                if row.get("evidence_key") in calendar_evidence(binding, source)
                else {}
            )
            row = rows[identity] = {
                **kept,
                "evidence_key": checksum(reported(binding)),
                "cache_key": key,
                "binding_id": binding.binding_id,
                "next_at": now.isoformat(),
                "day_change_at": datetime.combine(tomorrow, time(), zone).isoformat(),
                "failures": 0,
                "failure_warning_emitted": row.get("failure_warning_emitted", False),
                "binding_signature": signature,
                "last_event_end": last_event_end,
            }
        job = jobs.get(row.get("job_id", ""), {})
        if (
            job
            and job.get("revision") == state.active_revision
            and job["status"] in {"planned", "sent"}
        ):
            continue
        if datetime.fromisoformat(row["next_at"]) > now:
            continue
        identifier = str(uuid4())
        jobs[identifier] = {
            "job_id": identifier,
            "request_id": identifier,
            "kind": "calendar",
            "state_key": identity,
            "cache_key": key,
            "binding_id": binding.binding_id,
            "revision": state.active_revision,
            "operation": "calendar_events",
            "target_ids": [adapter.ha_entity_id],
            "arguments": {"start": start.isoformat(), "end": end.isoformat()},
            "status": "planned",
            "created_at": now.isoformat(),
        }
        row["job_id"] = identifier
    from .calendar_coverage import plan as plan_coverage

    plan_coverage(state, structure.coverages, now, source_ids)
    if source_ids is None:
        for identity in list(rows):
            if identity.startswith("calendar:") and identity not in active:
                del rows[identity]
        previous_jobs.update(key for key, job in dict.items(jobs) if job["kind"] == "calendar")
    for key in previous_jobs:
        prior = jobs.get(key)
        if not prior:
            continue
        row = state.peek("service_state", prior["state_key"]) or {}
        if prior["status"] in {"planned", "sent"} and (
            prior["revision"] != state.active_revision or row.get("job_id") != prior["job_id"]
        ):
            prior["status"] = "cancelled"
    if source_ids is None or previous_jobs:
        prune_completed_jobs(state)


def prune_completed_jobs(state: State) -> None:
    jobs = state.tables["service_job"]
    finished = [key for key, job in dict.items(jobs) if job["status"] not in {"planned", "sent"}]
    for key in finished[:-256]:
        del jobs[key]


def complete_calendar(
    state: State,
    structure: Any,
    job: dict[str, Any],
    response: dict[str, Any],
    now: datetime,
) -> Observation | None:
    binding = structure.bindings.get(job["binding_id"])
    if binding is None:
        return None
    source = structure.sources[binding.source_id]
    if job.get("coverage"):
        from .calendar_coverage import complete as complete_coverage

        complete_coverage(state, binding, source, job, response, now)
        return None
    row = state.tables["service_state"].get(job["state_key"], {})
    if job["revision"] != state.active_revision or row.get("job_id") != job["job_id"]:
        return None
    key, start, end = calendar_key(binding, source, now)
    if key != job["cache_key"]:
        return None
    adapter = binding.adapter
    assert adapter.window and adapter.ha_entity_id and adapter.refresh_s and adapter.max_age_s
    observation = None
    if response.get("outcome") == "completed":
        try:
            events = normalize_events(
                response.get("data"), adapter.ha_entity_id, start, end, adapter.window.timezone
            )
            ends = [event["end"] for event in events] + (
                [row["last_event_end"]] if row.get("last_event_end") else []
            )
            if ends:
                row["last_event_end"] = max(ends, key=datetime.fromisoformat)
            row.update(
                {
                    "window_start": start.isoformat(),
                    "window_end": end.isoformat(),
                    "fetched_at": now.isoformat(),
                    "expires_at": (now + timedelta(seconds=adapter.max_age_s)).isoformat(),
                    "events": events,
                    "failures": 0,
                    "failure_warning_emitted": False,
                    "next_at": (now + timedelta(seconds=adapter.refresh_s)).isoformat(),
                }
            )
            observation = Observation.model_validate(
                {
                    "source_id": source.source_id,
                    "binding_id": binding.binding_id,
                    "adapter": "ha_calendar",
                    "source_origin": source.source_origin,
                    "value_raw": {
                        key: row[key]
                        for key in (
                            "window_start",
                            "window_end",
                            "fetched_at",
                            "expires_at",
                            "events",
                        )
                    },
                    "device_time": now,
                    "received_at": now,
                    "observation_kind": "report",
                    "epoch_id": state.epoch_id,
                    "ingest_seq": state.generation + 1,
                    "reference_version": 2 if structure.config.fingerprint_version >= 2 else 1,
                    "registry_revision": state.active_revision,
                }
            )
        except ValueError, TypeError, KeyError, OverflowError:
            response = {"outcome": "failed", "error_code": "calendar_response_invalid"}
    if observation is None:
        row["failures"] = min(int(row.get("failures", 0)) + 1, 4)
        delay = (5, 30, 120, adapter.refresh_s)[row["failures"] - 1]
        row["next_at"] = (now + timedelta(seconds=delay)).isoformat()
    # Diagnostic only: never store raw errors, calendar contents, or source timestamps from ACKs.
    row["last_outcome"] = response.get("outcome", "indeterminate")
    row["error_code"] = (
        calendar_error_code(response.get("error_code")) if observation is None else None
    )
    return observation


def restore_jobs(state: State, now: datetime) -> None:
    for job in state.tables["service_job"].values():
        if job["kind"] == "refresh" and job["status"] in {"planned", "sent"}:
            job["status"] = "indeterminate" if job["status"] == "sent" else "cancelled"
            continue
        if job["status"] == "sent":
            job["status"] = "indeterminate"
            row = state.tables["service_state"].get(job["state_key"])
            if row and row.get("job_id") == job["job_id"]:
                row["next_at"] = (now + timedelta(seconds=5)).isoformat()
                if job["kind"] == "notice":
                    row["retry_at"] = (now + timedelta(seconds=30)).isoformat()


def due_dates(state: State, key: str | None = None) -> list[datetime]:
    dates: list[datetime] = []
    rows = (
        dict.values(state.tables["service_state"])
        if key is None
        else [state.peek("service_state", key) or {}]
    )
    for row in rows:
        dates.extend(datetime.fromisoformat(value) for value in row.get("deadlines", []))
        for name in ("next_at", "expires_at", "day_change_at"):
            if row.get(name):
                dates.append(datetime.fromisoformat(row[name]))
    return dates


RUNTIME_LOGGER = logging.getLogger("core_contracts.runtime")


async def operation_service_claim(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    if runtime.bridge != "connected" or runtime.bridge_protocol_selected != 2:
        return None
    key = next(
        (
            key
            for key, job in dict.items(state.tables["service_job"])
            if job["status"] == "planned"
            and (
                job["kind"] != "notice"
                or dict.get(state.tables["service_state"], job["state_key"], {}).get(
                    "eligible_epoch"
                )
                == state.epoch_id
            )
        ),
        None,
    )
    if key is None:
        return None
    state = state.live_clone()
    job = state.tables["service_job"][key]
    job["status"] = "sent"
    job["sent_at"] = now.isoformat()
    await runtime._commit(state)
    return copy.deepcopy(job)


slots.OPERATIONS["service_claim"] = slots.Operation(
    operation_service_claim, state="none", early=False
)


async def operation_service_complete(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Any:
    from .operation_timing import phase

    job = state.peek("service_job", payload["job_id"])
    if job is None or job["status"] != "sent":
        return None
    with phase("service_complete_fork"):
        state = state.live_clone()
    job = state.tables["service_job"][payload["job_id"]]
    job["status"] = "finished"
    job["completed_at"] = now.isoformat()
    if job["kind"] == "notice":
        from .notifications import complete_notice

        complete_notice(state, job, payload["response"], now)
    if job["kind"] == "refresh":
        from .refresh_plan import complete_refresh

        complete_refresh(state, job, payload["response"])
    service_observation = (
        complete_calendar(state, runtime._structure(config), job, payload["response"], now)
        if config and job["kind"] == "calendar"
        else None
    )
    if service_observation is not None:
        state.tables["source_observation_current"][service_observation.binding_id] = (
            service_observation.storage_document()
        )
        await runtime._record_observation(state, service_observation)
    # An acknowledgement changes the outbox and its retry state. Calendar
    # responses and due timers can also change contract inputs or truth.
    publication = config is not None and (
        job["kind"] not in {"notice", "refresh", "legacy_refresh"}
        or now < runtime.last_clock
        or (runtime.next_evaluation is not None and runtime.next_evaluation <= now)
    )
    if config is not None and publication:
        binding = runtime._structure(config).bindings.get(job.get("binding_id", ""))
        source_id = (
            binding.source_id
            if binding and (service_observation is not None or job.get("coverage"))
            else None
        )
        with phase("service_complete_evaluation"):
            runtime._evaluate(
                state,
                config,
                origin="input" if source_id else "timer",
                trigger_source=source_id,
                changed_sources={source_id} if source_id else set(),
            )
    calendar_row = state.tables["service_state"].get(job.get("state_key", ""), {})
    warn_calendar_failure = (
        job["kind"] == "calendar"
        and bool(calendar_row.get("failures"))
        and not calendar_row.get("failure_warning_emitted", False)
        and calendar_row.get("job_id") == job["job_id"]
    )
    if warn_calendar_failure:
        calendar_row["failure_warning_emitted"] = True
    prune_completed_jobs(state)
    previous_due = runtime.next_evaluation
    await runtime._commit(state, publication=publication)
    if not publication and previous_due is not None and previous_due <= runtime.clock.now_utc():
        # A deadline can expire during persistence, after the decision above.
        # Let the queued timer see it even after commit replans future deadlines.
        runtime.next_evaluation = previous_due
        runtime.tick()
    if warn_calendar_failure:
        RUNTIME_LOGGER.warning(
            "calendar_fetch_failed",
            extra={
                "binding_id": job["binding_id"],
                "error_code": calendar_row["error_code"],
            },
        )
    return None


slots.OPERATIONS["service_complete"] = slots.Operation(
    operation_service_complete, state="none", early=False
)


async def restore_service_jobs(runtime: Runtime, state: State, context: Any) -> None:
    restore_jobs(state, runtime.clock.now_utc())


slots.RESTORE[50] = slots.Hook(restore_service_jobs, "jobs")
slots.AFTER_EVALUATE[10] = slots.Hook(plan_calendars, "prepare")
slots.NEXT_DUE[10] = slots.Hook(due_dates, "evaluation")
