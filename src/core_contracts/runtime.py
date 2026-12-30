"""One serial authority: stage, evaluate, commit, then make results visible."""

import asyncio
import copy
import logging
from collections import deque
from collections.abc import Awaitable, Callable, Iterable, Iterator, Mapping, MutableMapping
from contextvars import ContextVar
from dataclasses import dataclass, replace
from dataclasses import field as dataclass_field
from datetime import datetime, timedelta
from statistics import median
from time import perf_counter
from typing import Any, cast
from uuid import uuid4

from pydantic import Field, ValidationError, field_validator

from . import slots
from .answer_hold import hold_answer, hold_due
from .calendar_inputs import project
from .clock import Alarm, Clock
from .declarative import GuardEvaluationError, records_answers
from .errors import AuthoringError, RegistryValidationError, diagnostic_code, failure_details
from .evaluation_deadlines import DeadlineOwner, EvaluationDeadlines
from .evidence import Observation, assess, is_new, is_older
from .ha_context import MANUAL_CHANGE_TYPE, ContextIndex, EngineRegistration
from .load_guard import LoadGuard
from .model import Model, checksum, utc
from .object_storage import (
    ConfigurationConflict,
    ObjectChange,
    ObjectConflict,
    ObjectKey,
    ObjectKind,
    ObjectWrite,
)
from .operation_timing import (
    Activities,
    ObservationTimings,
    StallSampler,
    TimedStore,
    Timing,
    TruthTimings,
    current,
    phase,
    timed_sync,
)
from .operations import OperationsSettings
from .pacing import Pace, requested_inputs, waits_until
from .persistence import DATABASE_LOST, State, Store
from .producer import Context, Producer
from .quality import FieldValue, ReasonCode, unknown
from .registry import (
    Contract,
    RegistryConfig,
    fingerprints,
    legacy_context_compatibility,
    observation_fingerprints,
    registry_types,
    resolve_ref,
)
from .resolver import Bucket
from .retention import RetentionPolicy
from .rules.replacements import same_answer
from .schema import Envelope, TypeRegistry, validate_fields
from .state_tracking import Changes, Owner, RowDict, detached
from .statemachine import MachineState
from .temporal import start_case
from .truth_latency import TruthLatency
from .validation_cache import ValidationCache

LOGGER = logging.getLogger(__name__)
_measure_commit_load: ContextVar[bool] = ContextVar("measure_commit_load", default=False)


class ObservationRows(Mapping[str, Observation]):
    def __init__(
        self, rows: dict[str, dict[str, Any]], parse: Callable[[dict[str, Any]], Observation]
    ) -> None:
        self.rows = rows
        self.parse = parse

    def __getitem__(self, key: str) -> Observation:
        row = dict.get(self.rows, key)
        if row is None:
            raise KeyError(key)
        return self.parse(row)

    def __iter__(self) -> Iterator[str]:
        return iter(self.rows)

    def __len__(self) -> int:
        return len(self.rows)

    def evidence(self, references: Iterable[str]) -> list[Observation]:
        found: dict[str, Observation] = {}
        for reference in set(references):
            parts = reference.split(":", 5 if reference.startswith("v2:") else 2)
            observation = self.get(parts[-1]) if len(parts) in {3, 6} else None
            if observation is not None and observation.reference == reference:
                found[observation.binding_id] = observation
        if len(found) < 2:
            return list(found.values())
        # Preserve the staged order for sources with tied ingest sequences.
        return [found[key] for key in self.rows if key in found]


class CommandOrigin(Model):
    kind: str = Field(min_length=1)
    actor: str = Field(min_length=1)
    client_name: str = Field(min_length=1)


class Command(Model):
    command_id: str = Field(min_length=1)
    contract_id: str
    command: str
    args: dict[str, Any]
    origin: CommandOrigin
    issued_at: datetime
    valid_until: datetime
    expected_registry_revision: int | None = None

    _times = field_validator("issued_at", "valid_until")(utc)


@dataclass
class Work:
    operation: str
    payload: Any
    future: asyncio.Future[Any] | None = None
    queued_at: float = dataclass_field(default_factory=perf_counter)
    observation_config: RegistryConfig | None = None
    due_at: datetime | None = None


@dataclass
class SnapshotBatch:
    observations: list[Observation]
    registry_revision: int
    complete: bool = True


@dataclass(frozen=True)
class EvaluationPlan:
    fingerprints: dict[str, str]
    types: TypeRegistry
    order: list[Contract]
    refresh_fingerprints: dict[str, str]


@dataclass(frozen=True)
class RegistryProjection:
    config: RegistryConfig
    structure: Any
    evaluation: EvaluationPlan
    reuse_deadlines: bool


class LatchTransaction(MutableMapping[str, Bucket]):
    """Keep mutable latch instances private until the owning operation commits."""

    def __init__(self, base: MutableMapping[str, Bucket]) -> None:
        self.base = base
        self.staged: dict[str, Bucket] = {}
        self.removed: set[str] = set()
        self.copied = 0

    def peek(self, key: str) -> Bucket:
        if key in self.removed:
            raise KeyError(key)
        if key in self.staged:
            return self.staged[key]
        return self.base.peek(key) if isinstance(self.base, LatchTransaction) else self.base[key]

    def __getitem__(self, key: str) -> Bucket:
        if key not in self.staged:
            self.staged[key] = copy.copy(self.peek(key))
            self.copied += 1
        return self.staged[key]

    def __setitem__(self, key: str, value: Bucket) -> None:
        self.removed.discard(key)
        self.staged[key] = value

    def __delitem__(self, key: str) -> None:
        self.peek(key)
        self.staged.pop(key, None)
        self.removed.add(key)

    def __iter__(self) -> Iterator[str]:
        yield from (key for key in self.base if key not in self.removed and key not in self.staged)
        yield from self.staged

    def __len__(self) -> int:
        return sum(1 for _ in self)

    def __bool__(self) -> bool:
        if self.staged:
            return True
        if not self.removed:
            return bool(self.base)
        return any(key not in self.removed for key in self.base)

    def commit(self) -> None:
        for key in self.removed:
            self.base.pop(key, None)
        self.base.update(self.staged)


class Delta(dict[str, Any]):
    """The delta every reader knows; ``touched`` names what changed since the one before."""

    touched: frozenset[str]


class Runtime:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        types: TypeRegistry,
        *,
        queue_size: int | None = None,
        require_history_retention: bool = False,
        operations: OperationsSettings | None = None,
    ) -> None:
        self.store, self.clock, self.types = TimedStore(store), clock, types
        self.operations = operations or OperationsSettings()
        self.load_guard = LoadGuard(self.operations)
        self.truth_latency = TruthLatency()
        self.truth_delayed = False
        self.active_truth_since: float | None = None
        self.active_work: Work | None = None
        self.pending_truth_ages: dict[str, float | None] = {
            "waiting_ms": None,
            "active_ms": None,
            "unacknowledged_ms": None,
        }
        self.projection_paused = False
        self.projection_changed = asyncio.Event()
        self.observation_timings = ObservationTimings()
        self.truth_timings = TruthTimings()
        self.activities = Activities(lambda: self.clock.monotonic())
        self.validation_cache = ValidationCache()
        self.require_history_retention = require_history_retention
        self.installation_id: str | None = None
        self.ingress_slug: str | None = None
        self.context_index: ContextIndex | None = None
        self.state = State()
        self.sleep_upgrade: str | None = None
        self.button_sequence = 0
        self.button_events: list[dict[str, Any]] = []
        self._config_cache: tuple[int, str, RegistryConfig | None] | None = None
        self._plans: dict[tuple[Any, ...], EvaluationPlan] = {}
        self._structures: dict[int, Any] = {}
        self._observation_models: MutableMapping[str, tuple[dict[str, Any], Observation]] = {}
        self._field_models: MutableMapping[str, tuple[dict[str, Any], FieldValue]] = {}
        self._block_active = False
        self._block_changed = False
        self._block_refresh: set[str] = set()
        self._next_work: Work | None = None
        self._outage_events: deque[Observation] = deque()
        self.reuse_unaffected = True
        # Object saves name the deadline owners whose rules changed with the row.
        self.deadline_hints: set[tuple[str, str]] = set()
        self.evaluation_stats = {"evaluated": 0, "reused": 0}
        self.paces: MutableMapping[str, Pace] = {}
        self.pending_paces: tuple[State, dict[str, Pace]] | None = None
        self.evaluation_copies = {"nodes": 0, "latches": 0}
        from .observation_block import IngestQueue

        self.queue: asyncio.Queue[Work] = IngestQueue(
            self.operations.ingest_queue_size if queue_size is None else queue_size
        )
        self.task: asyncio.Task[None] | None = None
        self.confirmed = False
        self.persistence = False
        self.configuration_error = False
        self.first_snapshot = False
        self.bridge = "not_needed"
        self.bridge_version: str | None = None
        self.bridge_domain: str | None = None
        self.bridge_protocol_selected: int | None = None
        self.bridge_features: list[str] = []
        self.bridge_subscriptions = 0
        self.dependency_connections: dict[str, bool] = {}
        self.ha = "not_needed"
        self.ha_changed_at = self.clock.now_utc()
        self.next_retention = self.clock.now_utc()
        self.retention_receipt: dict[str, Any] | None = None
        self.retention_dispatch: Callable[[], None] | None = None
        self.mqtt = "disabled"
        self.mqtt_queue: asyncio.Queue[Any] | None = None
        self.mqtt_overflow = 0
        self.mqtt_mode: str | None = None
        self.mqtt_external_settings_present: bool | None = None
        self.latest: dict[str, Observation] = {}
        self.overflow = False
        self.snapshot_pending = False
        self.snapshot_revision: int | None = None
        self.overflow_bindings: set[str] = set()
        self.overflow_serial = 0
        self.next_evaluation: datetime | None = None
        self._deadlines: EvaluationDeadlines | None = None
        self._deadline_clock = clock.now_utc()
        self._clock_due_contracts: set[str] = set()
        self.evaluation_alarm: Alarm | None = None
        self.catalog_alarm: Alarm | None = None
        self.last_clock = clock.now_utc()
        self.resubscribe = asyncio.Event()
        self.revision_changed = asyncio.Event()
        self.mqtt_revision_changed = asyncio.Event()
        self.subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self.unannounced: set[str] = set()
        self.latches: dict[str, Bucket] = {}
        self.title_sync_plans: dict[str, dict[str, Any]] = {}
        self.package_previews: dict[tuple[str, str], dict[str, Any]] = {}
        self.catalog_cleanup_plans: dict[str, dict[str, Any]] = {}
        self.pending_latches: dict[str, Bucket] | LatchTransaction | None = None
        self.stopping = False
        self.commit_duration = 0.0
        self.commit_samples: deque[tuple[float, float]] = deque()
        self.event_loop_lag_ms: float | None = None
        self.event_loop_lag_max_ms: float | None = None
        self.retries: dict[str, dict[str, Any]] = {
            name: {
                "count": 0,
                "consecutive": 0,
                "last_error": None,
                "last_error_at": None,
                "started_at": None,
                "warning": False,
            }
            for name in (
                "startup",
                "database",
                "ha",
                "mqtt",
                "projection",
                "management",
                "refresh",
                "service",
            )
        }
        self.catalog_care_timings: dict[str, float] = {}
        self.startup_timings: dict[str, float] = {}
        self.startup_attempts = 0
        self.last_heartbeat = clock.monotonic()
        self.refresh_requests: asyncio.Queue[tuple[int, str]] = asyncio.Queue(
            self.operations.refresh_queue_size
        )
        self.pending_refresh: set[str] = set()
        self.refresh_overflow = 0
        self.entity_discovery: Callable[..., Awaitable[list[dict[str, Any]]]] | None = None
        self.discovered_areas: list[dict[str, Any]] | None = None
        self.service_jobs_changed = asyncio.Event()
        self.management_slots = asyncio.Semaphore(self.operations.management_concurrency)

    def retry_failed(self, name: str, error: Exception) -> None:
        retry = self.retries[name]
        if not retry["consecutive"]:
            retry["started_at"] = self.clock.now_utc().isoformat()
        retry["count"] += 1
        retry["consecutive"] += 1
        retry["last_error"] = type(error).__name__
        retry["last_error_at"] = self.clock.now_utc().isoformat()
        warning = retry["consecutive"] >= self.operations.retry_warning_after
        if warning and not retry["warning"]:
            LOGGER.warning(
                "retry_limit_notice", extra={"operation": name, "count": retry["consecutive"]}
            )
        retry["warning"] = warning
        self._broadcast(self.service_state())

    def retry_succeeded(self, name: str) -> None:
        retry = self.retries[name]
        was_warning = retry["warning"]
        retry.update(consecutive=0, started_at=None, warning=False)
        if was_warning:
            self._broadcast(self.service_state())

    def set_projection_paused(self, paused: bool) -> None:
        self.projection_paused = paused
        if paused:
            self.truth_latency.reset_pending()
        self.projection_changed.set()
        LOGGER.info("projection_pause_changed", extra={"paused": paused})
        self._broadcast(self.service_state())

    def _expire_commit_samples(self) -> None:
        cutoff = self.clock.monotonic() - self.operations.load_commit_window_s
        while self.commit_samples and self.commit_samples[0][0] <= cutoff:
            self.commit_samples.popleft()

    def _commit_window(self) -> list[float]:
        self._expire_commit_samples()
        return sorted(duration for _, duration in self.commit_samples)

    def writer_idle(self) -> bool:
        return (
            self.persistence
            and not self.stopping
            and not self.overflow
            and self.active_work is None
            and self._next_work is None
            and self.queue.empty()
        )

    def load_view(self, now: float = 0.0) -> dict[str, Any]:
        return {**self.load_guard.view(now), "pending_truth": dict(self.pending_truth_ages)}

    def sample_load(self) -> None:
        now = self.clock.monotonic()
        guard = self.load_guard
        previous_state = guard.state
        previous_hint = (guard.candidate, guard.reasons)
        from .observation_block import IngestQueue

        queue = self.queue
        truth_queued = queue.truth_queued if isinstance(queue, IngestQueue) else ()
        ha_queued = queue.ha_queued if isinstance(queue, IngestQueue) else ()
        next_work = self._next_work
        oldest_waiting = ha_queued[0] if ha_queued else None
        if next_work is not None and IngestQueue.ha_truth(next_work):
            oldest_waiting = next_work.queued_at
        queue_depth = len(truth_queued) + sum(
            item is not None and item.operation in IngestQueue.TRUTH_OPERATIONS
            for item in (self.active_work, next_work)
        )

        def age(since: float | None) -> float | None:
            return max(0.0, (now - since) * 1000) if since is not None else None

        pending_ms = self.truth_latency.oldest_ms(now)
        self.pending_truth_ages = {
            "waiting_ms": age(oldest_waiting),
            "active_ms": age(self.active_truth_since),
            "unacknowledged_ms": pending_ms,
        }
        self.truth_delayed = pending_ms is not None and pending_ms >= 1000
        changed = guard.sample(
            now,
            lag_ms=self.event_loop_lag_ms,
            queue_depth=queue_depth,
            queue_capacity=self.queue.maxsize,
            overflow_total=self.overflow_serial,
            commit_p95_ms=self.truth_latency.p95_ms(now),
            pending_ms=max((value or 0.0) for value in self.pending_truth_ages.values()) or None,
        )
        if changed:
            LOGGER.warning(
                "load_state_changed",
                extra={
                    "previous_load_state": previous_state,
                    "load_state": guard.state,
                    "reasons": guard.reasons,
                    "metrics": {
                        name: round(value, 3) if value is not None else None
                        for name, value in guard.metrics.items()
                    },
                    **self.activities.operation(),
                    **self.activities.request(),
                },
            )
        if changed or (
            guard.state != "normal" and previous_hint != (guard.candidate, guard.reasons)
        ):
            self._broadcast(self.service_state())

    async def measure_event_loop(self) -> None:
        interval = 0.02
        count = 0
        peak = 0.0
        activities: list[dict[str, str | float]] = []

        def report() -> None:
            LOGGER.warning(
                "event_loop_stall", extra={"lag_ms": peak, "count": count, "activities": activities}
            )

        sampler = StallSampler()
        sampler.thread.start()
        try:
            while True:
                started = self.clock.monotonic()
                sampler.heartbeat = perf_counter() + interval
                await self.clock.sleep(interval)
                finished = self.clock.monotonic()
                lag = round(max(0.0, (finished - started - interval) * 1000), 3)
                self.event_loop_lag_ms = lag
                self.event_loop_lag_max_ms = max(self.event_loop_lag_max_ms or 0, lag)
                if lag >= self.operations.load_lag_ms_strained:
                    count += 1
                    if lag > peak:
                        peak = lag
                        activities = self.activities.overlapping(started + interval, finished)
                elif count:
                    report()
                    count = 0
                    peak = 0.0
                    activities = []
                self.sample_load()
                self.truth_timings.report(sampler, self.pending_truth_ages)
        finally:
            sampler.stop.set()
            sampler.thread.join()
            if count:
                report()

    def system_state(self) -> dict[str, Any]:
        samples = self._commit_window()
        return {
            **self.service_state(),
            "load": self.load_view(self.clock.monotonic()),
            "truth_delayed": self.truth_delayed,
            "publication_seq": self.state.publication_seq,
            "queues": {
                "ingest": {
                    "depth": self.queue.qsize(),
                    "capacity": self.queue.maxsize,
                    "overflows": self.overflow_serial,
                },
                "refresh": {
                    "depth": self.refresh_requests.qsize(),
                    "capacity": self.refresh_requests.maxsize,
                    "overflows": self.refresh_overflow,
                },
                "mqtt": {
                    "depth": self.mqtt_queue.qsize() if self.mqtt_queue is not None else None,
                    "capacity": self.operations.mqtt_queue_size,
                    "overflows": self.mqtt_overflow,
                },
            },
            "event_loop": {
                "lag_ms": self.event_loop_lag_ms,
                "max_lag_ms": self.event_loop_lag_max_ms,
            },
            "commits": {
                "count": len(samples),
                "window_s": self.operations.load_commit_window_s,
                "median_ms": round(median(samples), 3) if len(samples) >= 5 else None,
                "p95_ms": round(samples[max(0, (95 * len(samples) + 99) // 100 - 1)], 3)
                if len(samples) >= 5
                else None,
            },
            "retries": copy.deepcopy(self.retries),
            "traber_version": self.bridge_version,
            "bridge_domain": self.bridge_domain,
            "bridge_version": self.bridge_version,
        }

    @property
    def config(self) -> RegistryConfig | None:
        revision = self.state.tables["registry_revision"].get(str(self.state.active_revision), {})
        key = (self.state.active_revision, str(revision.get("checksum", "")))
        if self._config_cache is None or self._config_cache[:2] != key:
            self._config_cache = (*key, self._config(self.state))
        return self._config_cache[2]

    def _evaluation_key(self, state: State) -> tuple[Any, ...]:
        revision = state.tables["registry_revision"].get(str(state.active_revision), {})
        return (
            state.active_revision,
            revision.get("checksum"),
            tuple((key, id(value)) for key, value in self.types.types.items()),
        )

    def _cache_evaluation(self, state: State, plan: EvaluationPlan) -> None:
        self._plans[self._evaluation_key(state)] = plan
        if len(self._plans) > 4:
            self._plans.pop(next(iter(self._plans)))

    def _evaluation_plan(self, state: State, config: RegistryConfig) -> EvaluationPlan:
        key = self._evaluation_key(state)
        if key not in self._plans:
            # Refresh jobs keep their original lineage across fingerprint upgrades.
            legacy = (
                legacy_context_compatibility(config, self.types)
                if config.fingerprint_version == 4
                else None
            )
            lineage = fingerprints(config, self.types, legacy=legacy)
            self._cache_evaluation(
                state,
                EvaluationPlan(
                    fingerprints=lineage,
                    types=registry_types(config, self.types),
                    order=self._structure(config).order,
                    refresh_fingerprints=lineage if legacy is None else legacy,
                ),
            )
        return self._plans[key]

    def stage_contract_metadata(self, state: State, change: ObjectChange) -> RegistryProjection:
        if change.target.kind != ObjectKind.CONTRACT or change.delete:
            raise ValueError("contract_metadata_only")
        updated = Contract.model_validate(change.payload)
        if change.target.key != updated.contract_id or self.config is None:
            raise ValueError("contract_metadata_only")
        current = self._structure(self.config)
        config, structure, position = slots.CONFIGURATION["contract_metadata_projection"](
            current, updated
        )
        evaluation = replace(self._evaluation_plan(self.state, self.config), order=structure.order)
        state.project_registry(
            config,
            collection="contracts",
            position=position,
            payload=updated.model_dump(mode="json"),
        )
        return RegistryProjection(config, structure, evaluation, reuse_deadlines=True)

    def stage_counter_projection(self, state: State, config: RegistryConfig) -> RegistryProjection:
        """Advance the configuration counter for a row save that keeps the document."""
        state.advance_registry(config)
        evaluation = self._evaluation_plan(self.state, config)
        self._cache_evaluation(state, evaluation)
        return RegistryProjection(config, self._structure(config), evaluation, reuse_deadlines=True)

    def registry_projection(
        self,
        config: RegistryConfig,
        structure: Any,
        types: TypeRegistry,
        fingerprints: dict[str, str],
        refresh: dict[str, str],
        *,
        reuse_deadlines: bool = True,
    ) -> RegistryProjection:
        """A projected revision whose fingerprints the caller derived incrementally."""
        return RegistryProjection(
            config,
            structure,
            EvaluationPlan(fingerprints, types, structure.order, refresh),
            reuse_deadlines=reuse_deadlines,
        )

    def stage_registry_metadata(self, state: State, change: ObjectChange) -> RegistryProjection:
        kind = change.target.kind
        if kind == ObjectKind.CONTRACT:
            return self.stage_contract_metadata(state, change)
        collection = {ObjectKind.SOURCE: "sources", ObjectKind.BINDING: "bindings"}.get(kind)
        config = self.config
        name = change.payload.get("display_name")
        if collection is None or config is None or not isinstance(name, str) or change.delete:
            raise ValueError("registry_metadata_only")
        candidate, structure, position = slots.CONFIGURATION[f"{kind.value}_metadata_projection"](
            self._structure(config), change.target.key, name
        )
        current = state.peek("registry_revision", str(state.active_revision))
        if (
            current is None
            or {**current["config"][collection][position], "display_name": name} != change.payload
        ):
            raise ValueError("registry_metadata_only")
        evaluation = self._evaluation_plan(self.state, config)
        state.project_registry(
            candidate, collection=collection, position=position, payload=change.payload
        )
        return RegistryProjection(candidate, structure, evaluation, reuse_deadlines=True)

    def _structure(self, config: RegistryConfig) -> Any:
        return slots.CONFIGURATION["_structure"](self, config)

    def _records_answers(self, contract: Contract, config: RegistryConfig) -> bool:
        if not contract.type_id.startswith("blueprint."):
            return False
        positions = self._structure(config).definition_positions
        return records_answers(
            config.definitions[positions[contract.type_id, contract.type_version]]
        )

    def _resolve(self, ref: str, config: RegistryConfig) -> tuple[str, str | None]:
        references = self._structure(config).references
        if ref not in references:
            references[ref] = resolve_ref(ref, config)
        return references[ref]  # type: ignore[no-any-return]

    def _observation(self, row: dict[str, Any]) -> Observation:
        cached = self._observation_models.get(row["binding_id"])
        if cached is not None and (row is cached[0] or row == cached[0]):
            return cached[1]
        # New database/restored rows are a system boundary. Adapter observations
        # seed this cache from their already fully validated models instead.
        result = Observation.model_validate(row)
        self._observation_models[row["binding_id"]] = (row.copy(), result)
        return result

    def _remember_observation(self, state: State, observation: Observation) -> None:
        row = observation.storage_document()
        state.tables["source_observation_current"][observation.binding_id] = row
        self._observation_models[observation.binding_id] = (row.copy(), observation)

    def _observations(self, state: State) -> ObservationRows:
        return ObservationRows(state.tables["source_observation_current"], self._observation)

    def current_sources(self, state: State) -> list[dict[str, Any]]:
        """Read-only: the newest stored report of each source, for the source list."""
        newest: dict[str, Observation] = {}
        for row in state.tables["source_observation_current"].values():
            observation = self._observation(row)
            previous = newest.get(observation.source_id)
            if previous is None or observation.received_at > previous.received_at:
                newest[observation.source_id] = observation
        config = self._config(state)
        sources = {source.source_id: source for source in config.sources} if config else {}
        now = self.clock.now_utc()

        def assumed(item: Observation) -> str | None:
            """Refused means: nothing but the assumption keeps this report from counting."""
            source = sources.get(item.source_id)
            if source is None or not item.assumed_state:
                return None
            admitted = assess(
                item,
                source.freshness,
                now,
                source.source_id,
                newest.get(source.freshness.liveness_source or ""),
                accept_assumed=True,
            )
            if admitted.status != "valid":
                return None
            return "accepted" if source.accept_assumed_state else "refused"

        return [
            {
                "source_id": source_id,
                **({"assumed": mark} if (mark := assumed(item)) else {}),
                "value": None if item.forecast else item.value,
                "forecast_points": len(item.forecast),
                "availability": item.availability,
                "problem": item.transform_error,
                "received_at": item.received_at.isoformat(),
                "measured_at": item.measurement.isoformat() if item.measurement else None,
                "valid_until": item.manual.valid_until.isoformat()
                if item.manual and item.manual.valid_until
                else None,
            }
            for source_id, item in sorted(newest.items())
        ]

    def _field(self, key: str, row: dict[str, Any]) -> FieldValue:
        cached = self._field_models.get(key)
        if cached is not None and (row is cached[0] or row == cached[0]):
            return cached[1]
        # Restored/database fields are validated on their first use. Live output
        # fields enter this cache directly after schema/invariant checks.
        result = FieldValue.model_validate(row)
        self._field_models[key] = (row.copy(), result)
        return result

    def _buffer_outage(self, observation: Observation) -> None:
        for reading in observation.readings:
            if self.config and reading.source_id in self._structure(self.config).protected:
                self._outage_events.append(reading)
            else:
                self.latest[reading.binding_id] = reading

    @staticmethod
    def _config(state: State) -> RegistryConfig | None:
        if (projected := state.projected_config()) is not None:
            return cast(RegistryConfig, projected)
        revision = state.tables["registry_revision"].get(str(state.active_revision))
        return RegistryConfig.model_validate(revision["config"]) if revision else None

    def service_state(self) -> dict[str, Any]:
        return {
            "type": "service_state",
            **({"sleep_upgrade": self.sleep_upgrade} if self.sleep_upgrade else {}),
            "startup": {key: round(value) for key, value in self.startup_timings.items()},
            "startup_attempts": self.startup_attempts,
            "load": self.load_view(),
            "projection_paused": self.projection_paused,
            "retry_notices": [name for name, retry in self.retries.items() if retry["warning"]],
            "ready": self.ready,
            "publication_confirmed": self.confirmed,
            "persistence": "available" if self.persistence else "persistence_unavailable",
            "ha": self.ha if self.requires_ha_snapshot else "not_needed",
            "bridge": self.bridge if self.requires_ha_snapshot else "not_needed",
            "mqtt": self.mqtt,
            "mqtt_mode": self.mqtt_mode,
            "mqtt_external_settings_present": self.mqtt_external_settings_present,
            "reasons": self.readiness_reasons,
            "conditions": self.readiness_conditions,
            "ha_disconnected_since": self.ha_changed_at.isoformat()
            if self.bridge == "unavailable"
            else None,
            "ha_unbounded_values": self._unbounded_ha_values(),
        }

    def _unbounded_ha_values(self) -> int:
        config = self.config
        if config is None or self.bridge != "unavailable":
            return 0
        bindings = {b.source_id: b for b in config.bindings if b.adapter.kind.startswith("ha_")}
        return sum(
            1
            for source in config.sources
            if source.source_id in bindings
            and source.freshness.mode == "event_stateful"
            and assess(
                Observation.model_validate(raw)
                if (
                    raw := self.state.tables["source_observation_current"].get(
                        bindings[source.source_id].binding_id
                    )
                )
                else None,
                source.freshness,
                self.clock.now_utc(),
                source.source_id,
                accept_assumed=source.accept_assumed_state,
            ).status
            == "valid"
        )

    @property
    def readiness_reasons(self) -> list[str]:
        reasons = []
        if self.configuration_error:
            reasons.append("invalid_supervisor_options")
        if not self.persistence:
            reasons.append("persistence_unavailable")
        if self.state.active_revision == 0:
            reasons.append("no_active_registry")
        if self.require_history_retention and (
            self.config is None or self.config.history_retention is None
        ):
            reasons.append("history_retention_required")
        if self.requires_ha_snapshot and not self.first_snapshot:
            reasons.append("first_bridge_snapshot_pending")
        return reasons

    @property
    def readiness_conditions(self) -> list[dict[str, Any]]:
        config = self.config
        known = self.persistence
        return [
            {"code": "supervisor_options", "satisfied": not bool(self.configuration_error)},
            {"code": "database", "satisfied": known},
            {
                "code": "active_configuration",
                "satisfied": self.state.active_revision > 0 if known else None,
            },
            {
                "code": "history_retention",
                "satisfied": (
                    not self.require_history_retention or bool(config and config.history_retention)
                )
                if known
                else None,
            },
            {
                "code": "first_ha_state",
                "satisfied": (not self.requires_ha_snapshot or self.first_snapshot)
                if known and config
                else None,
            },
            {
                "code": "ha_connection",
                "satisfied": (
                    not self.requires_ha_snapshot or self.ha == self.bridge == "connected"
                )
                if known and config
                else None,
            },
            {"code": "publication", "satisfied": self.confirmed if known and config else None},
            {"code": "input_capacity", "satisfied": not self.queue.full()},
        ]

    def _audit(self, state: State, operation: str, payload: dict[str, Any], **details: Any) -> None:
        state.tables["diagnostic_event"][str(uuid4())] = {
            "kind": "administrative",
            "operation": operation,
            "at": self.clock.now_utc().isoformat(),
            "epoch_id": state.epoch_id,
            "registry_revision": state.active_revision,
            "actor": payload.get("_actor", {"kind": "internal", "role": "system"}),
            **details,
        }

    async def _restore_numbers(
        self, document: dict[str, Any], previous: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        return cast(
            dict[str, Any], await slots.CONFIGURATION["_restore_numbers"](self, document, previous)
        )

    async def _portable_numbers(
        self, request: dict[str, Any], package: dict[str, Any]
    ) -> dict[str, Any]:
        return cast(
            dict[str, Any], await slots.CONFIGURATION["_portable_numbers"](self, request, package)
        )

    async def _definition_versions(self, config: RegistryConfig) -> None:
        await slots.CONFIGURATION["_definition_versions"](self, config)

    async def _source_types(self, config: RegistryConfig) -> None:
        await slots.CONFIGURATION["_source_types"](self, config)

    async def _checked_config(
        self, document: dict[str, Any], *, restore: bool = True
    ) -> RegistryConfig:
        return cast(
            RegistryConfig,
            await slots.CONFIGURATION["_checked_config"](self, document, restore=restore),
        )

    @property
    def live(self) -> bool:
        return (
            self.task is not None
            and not self.task.done()
            and self.clock.monotonic() - self.last_heartbeat < 5
        )

    @property
    def ready(self) -> bool:
        return not self.readiness_reasons

    @property
    def requires_ha_snapshot(self) -> bool:
        config = self.config
        if config is None:
            return False
        if self._structure(config).requires_ha:
            return True
        if any(
            key.startswith("notice:") and (row.get("acknowledged") or row.get("desired"))
            for key, row in self.state.tables["service_state"].items()
        ) or any(
            job.get("kind") == "notice" and job["status"] in {"planned", "sent"}
            for job in self.state.tables["service_job"].values()
        ):
            return True
        return False

    def begin_startup(self) -> float:
        """Count an initialization attempt, including failures before store.load()."""
        self.startup_attempts += 1
        self.startup_timings = {}
        return perf_counter()

    async def start(
        self, *, startup_started: float | None = None, store_open_ms: float = 0.0
    ) -> None:
        # App initialization calls begin_startup before opening the database.
        started = self.begin_startup() if startup_started is None else startup_started
        phases = self.startup_timings
        phases["store_open"] = store_open_ms
        try:
            loaded_at = perf_counter()
            self.state = await self.store.load()
            phases["load"] = (perf_counter() - loaded_at) * 1000
            self.persistence = True
            restored_at = perf_counter()
            await self._restore("process_restart", phases=phases)
            if upgrade := slots.CONFIGURATION.get("sleep_upgrade"):
                await upgrade(self, True)
            if raise_counts := slots.CONFIGURATION.get("catalog_seen_floor"):
                await raise_counts(self)
            phases["restore"] = (perf_counter() - restored_at) * 1000
            if self.task is None:
                self.task = asyncio.create_task(self.run(), name="processor")
        finally:
            phases["total"] = (perf_counter() - started) * 1000
        LOGGER.info("startup_timing", extra={"phases_ms": phases})

    def _gap(self, state: State, reason: str) -> None:
        for sensor_key in list(state.tables["service_state"]):
            if sensor_key.startswith("sensor:"):
                del state.tables["service_state"][sensor_key]
        key = str(uuid4())
        state.tables["history_gap"][key] = {
            "reason": reason,
            "at": self.clock.now_utc().isoformat(),
            "epoch_id": state.epoch_id,
        }
        LOGGER.warning("history_gap", extra={"reason": reason})

    def _hooks(self, register: dict[int, slots.Hook], hook_phase: str, *args: Any) -> None:
        for order in sorted(register):
            hook = register[order]
            if hook.phase == hook_phase:
                hook.handler(*args)

    async def _restore_hooks(
        self,
        phase: str,
        state: State,
        context: Any = None,
        *,
        timings: dict[str, float] | None = None,
    ) -> None:
        for order in sorted(slots.RESTORE):
            hook = slots.RESTORE[order]
            if hook.phase == phase:
                started = perf_counter()
                try:
                    await hook.handler(self, state, context)
                finally:
                    if timings is not None and hook.timing is not None:
                        timings[hook.timing] = (perf_counter() - started) * 1000

    async def _restore(self, reason: str, *, phases: dict[str, float] | None = None) -> None:
        timings = phases if phases is not None else {}
        started = perf_counter()
        await self._restore_hooks("heads", self.state)
        timings["restore_catalog_heads"] = (perf_counter() - started) * 1000
        started = perf_counter()
        self.first_snapshot = False
        if self.context_index:
            self.context_index.clear_registered()
        cloned_at = perf_counter()
        state = self.state.clone()
        timings["restore_clone"] = (perf_counter() - cloned_at) * 1000
        await self._restore_hooks("migration", state, timings=timings)
        config = (
            self.config
            if state.active_revision == self.state.active_revision
            else self._config(state)
        )
        planned_at = perf_counter()
        plan = await asyncio.to_thread(self._evaluation_plan, state, config) if config else None
        timings["restore_plan"] = (perf_counter() - planned_at) * 1000
        await self._restore_hooks("contexts", state, plan, timings=timings)
        timings["restore_migration"] = (perf_counter() - started) * 1000 - timings["restore_plan"]
        started = perf_counter()
        old_epoch = state.epoch_id
        state.epoch_id = str(uuid4())
        if old_epoch:
            self._gap(state, reason)
        state.tables["runtime_epoch"][state.epoch_id] = {
            "started_at": self.clock.now_utc().isoformat(),
            "ended_at": None,
        }
        await self._record_observations(
            state,
            (
                Observation.model_validate(row)
                for row in state.tables["source_observation_current"].values()
            ),
        )
        await self._restore_hooks("jobs", state)
        await self._restore_hooks("observations", state, reason)
        for node in state.tables["node_state"].values():
            for context in self._temporal_contexts(node):
                if "temporal" in context:
                    context["restore_pending"] = copy.deepcopy(context["temporal"])
        timings["restore_observations"] = (perf_counter() - started) * 1000
        started = perf_counter()
        if config:
            self._evaluate(state, config, origin="restore", initial_latches={})
        else:
            self.pending_latches = {}
        timings["restore_evaluation"] = (perf_counter() - started) * 1000
        started = perf_counter()
        await self._commit(state, publication=bool(config), resync=True)
        timings["first_commit"] = (perf_counter() - started) * 1000
        self._broadcast(self.service_state())

    async def submit(self, operation: str, payload: Any = None) -> Any:
        if self.stopping:
            raise RuntimeError("going_away")
        handler = slots.SUBMIT.get(operation)
        if handler is None:
            handler = next(
                (
                    item
                    for prefix, item in slots.SUBMIT_PREFIXES.items()
                    if operation.startswith(prefix)
                ),
                None,
            )
        if handler is not None:
            with self.activities.track(operation):
                return await handler(self, operation, payload)
        return await self._enqueue(operation, payload)

    async def _enqueue(self, operation: str, payload: Any) -> Any:
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        await self.queue.put(Work(operation, payload, future))
        return await asyncio.shield(future)

    def ingest(self, observation: Observation) -> None:
        if self.stopping:
            return
        if observation.registry_revision not in {None, self.state.active_revision}:
            return
        if not self.persistence:
            self._buffer_outage(observation)
            return
        config = self.config
        if observation.partner is not None and any(
            reading.binding_id in self.latest
            or config
            and reading.source_id in self._structure(config).protected
            for reading in observation.readings
        ):
            for reading in observation.readings:
                self.ingest(reading)
            return
        if config and observation.source_id in self._structure(config).protected:
            from .observation_block import IngestQueue

            basis = (
                config
                if observation.adapter in {"ha_state", "ha_attribute"}
                and observation.observation_kind in {"live_change", "report"}
                else None
            )
            assert isinstance(self.queue, IngestQueue)
            self.queue.put_event(Work("observation", observation, observation_config=basis))
            return
        if observation.binding_id in self.latest:
            self.latest[observation.binding_id] = observation
            self.overflow = True
            return
        try:
            self.queue.put_nowait(Work("observation", observation))
        except asyncio.QueueFull:
            self.latest.update({reading.binding_id: reading for reading in observation.readings})
            self.overflow = True
            self.overflow_serial += 1

    def queued_observation(self, work: Work) -> Observation:
        observation: Observation = work.payload
        before = work.observation_config
        revision = self.state.active_revision
        if before is None or observation.registry_revision in {None, revision}:
            return observation
        after = self.config
        if after and (
            observation_fingerprints(before, source_id=observation.source_id)
            == observation_fingerprints(after, source_id=observation.source_id)
        ):
            # A compatible queued HA event carries the same evidence across activation.
            moved = observation.model_copy(update={"registry_revision": revision})
            if (partner := observation.partner) is not None:
                moved = moved.with_partner(
                    partner.model_copy(update={"registry_revision": revision})
                )
            return moved
        return observation

    def tick(self) -> None:
        self.last_heartbeat = self.clock.monotonic()
        if not self.queue.full() and not self.stopping:
            due = self.next_evaluation if self.state.tables["extension_binding"] else None
            self.queue.put_nowait(Work("tick", None, due_at=due))

    def _queue_operation(self, operation: str) -> None:
        if not self.queue.full() and not self.stopping:
            self.queue.put_nowait(Work(operation, None))

    def ingest_snapshot(self, observations: list[Observation], revision: int | None = None) -> None:
        if self.stopping:
            return
        if revision is not None and revision != self.state.active_revision:
            return
        revision = self.state.active_revision if revision is None else revision
        for offset in range(0, max(1, len(observations)), 32):
            part = observations[offset : offset + 32]
            try:
                self.queue.put_nowait(
                    Work(
                        "snapshot", SnapshotBatch(part, revision, offset + 32 >= len(observations))
                    )
                )
            except asyncio.QueueFull:
                self.latest.update({o.binding_id: o for o in part})
                self.overflow = True
                self.overflow_serial += 1
                self.snapshot_pending = True
                self.snapshot_revision = revision

    async def run(self) -> None:
        while True:
            if self._next_work is not None:
                work, self._next_work = self._next_work, None
            else:
                work = await self.queue.get()
            from .observation_block import IngestQueue, process_block

            self.active_work = work
            self.active_truth_since = work.queued_at if IngestQueue.ha_truth(work) else None
            try:
                if work.operation == "observation" and self.persistence:
                    with self.activities.track("observation_block"):
                        await process_block(self, work)
                else:
                    with self.activities.track(work.operation):
                        await self._run_work(work)
            finally:
                self.active_work = None
                self.active_truth_since = None

    async def _run_work(self, work: Work) -> None:
        started = perf_counter()
        timing = Timing(asyncio.current_task())
        timing_token = current.set(timing)
        try:
            payload = self.queued_observation(work) if work.observation_config else work.payload
            result = await self.process(work.operation, payload)
            if work.future and not work.future.done():
                work.future.set_result(result)
        except Exception as error:
            expected_error = isinstance(error, (RegistryValidationError, AuthoringError)) or (
                type(error) is ValueError
                and str(error)
                in {
                    "draft_limit",
                    "draft_identity_conflict",
                    "draft_version_conflict",
                    "active_revision_conflict",
                    "sensitive key",
                    "credential URL",
                    "document too large",
                    "document too deep",
                    "configuration object required",
                    "invalid_draft_id",
                    "invalid_draft_version",
                    "invalid_draft_display_name",
                    "invalid_expected_revision",
                    "revision_not_found",
                }
            )
            LOGGER.log(
                logging.DEBUG if expected_error else logging.ERROR,
                "processor_request_failed",
                extra={"operation": work.operation, **failure_details(error)},
            )
            if isinstance(error, DATABASE_LOST) and self.persistence:
                self._unavailable()
            if work.future and not work.future.done():
                work.future.set_exception(error)
        finally:
            # Older queued events must finish before their coalesced successors.
            # Ingest keeps buffering a binding until this buffer is committed.
            if self.overflow and self.queue.empty() and self.persistence:
                try:
                    await self._drain_overflow()
                except Exception as error:
                    LOGGER.warning(
                        "buffer_drain_failed", extra={"error_type": type(error).__name__}
                    )
            self.queue.task_done()
            elapsed = (perf_counter() - started) * 1000
            wait = (started - work.queued_at) * 1000
            if work.operation in {
                "observation",
                "tick",
                "snapshot",
                "mqtt_state",
                "bridge_state",
                "service_claim",
            }:
                self.truth_timings.record(work.operation, timing, elapsed)
            if work.operation == "observation":
                self.observation_timings.add(wait, elapsed)
            else:
                LOGGER.debug(
                    "operation_timing",
                    extra={
                        "operation": work.operation,
                        "queue_wait_ms": wait,
                        "run_ms": elapsed,
                        "db_calls": timing.db_calls,
                        "db_ms": timing.db_ms,
                        "phases_ms": timing.phases_ms,
                        "evaluated": timing.evaluated,
                    },
                )
            current.reset(timing_token)

    async def process(self, operation: str, payload: Any) -> Any:
        entry = slots.OPERATIONS.get(operation)
        if entry is None:
            entry = next(
                (
                    item
                    for prefix, item in slots.OPERATION_PREFIXES.items()
                    if operation.startswith(prefix)
                ),
                None,
            )
        if (
            self.overflow
            and self.persistence
            and self.queue.empty()
            and operation not in {"observation", "snapshot", "recover"}
            and (entry is None or entry.drain)
        ):
            await self._drain_overflow()
        token = _measure_commit_load.set(entry is None)
        try:
            result = await self._process(operation, payload, entry)
            if (
                not self._block_active
                and self.sleep_upgrade == "waiting"
                and operation
                in {
                    "command",
                    "observation",
                    "tick",
                    "snapshot",
                    "recover",
                    "manual_source_enter",
                }
            ):
                await slots.CONFIGURATION["sleep_upgrade"](self, False)
            return result
        finally:
            _measure_commit_load.reset(token)

    async def _process(self, operation: str, payload: Any, entry: slots.Operation | None) -> Any:
        if entry is not None and entry.early:
            return await entry.handler(
                self, self.state, operation, payload, self.clock.now_utc(), self.config
            )
        snapshot_complete = True
        if operation == "snapshot" and isinstance(payload, SnapshotBatch):
            if payload.registry_revision != self.state.active_revision:
                return None
            snapshot_complete = payload.complete
            payload = payload.observations
        if operation == "observation" and payload.registry_revision not in {
            None,
            self.state.active_revision,
        }:
            return None
        if operation == "recover":
            recovery: dict[str, Any] = {}
            await self._restore_hooks("recover_capture", self.state, recovery)
            last_sequence = self.state.publication_seq
            recovered = await self.store.load()
            await self._restore_hooks("recover_merge", recovered, recovery)
            rollback = recovered.publication_seq < last_sequence
            recovered.publication_seq = max(last_sequence, recovered.publication_seq)
            self.persistence = True
            self.first_snapshot = False
            for observation in recovered.tables["source_observation_current"].values():
                if observation["adapter"] not in {"ha_calendar", "manual"}:
                    observation["observation_kind"] = "restore"
            # Coalesced outage input is snapshot evidence, never replayed as events.
            buffered = dict(self.latest)
            for obs in buffered.values():
                if obs.registry_revision not in {None, self.state.active_revision}:
                    continue
                if self._older_than_stored(recovered, obs):
                    continue
                recovered.tables["source_observation_current"][obs.binding_id] = obs.model_copy(
                    update={"observation_kind": "snapshot"}
                ).storage_document()
            # Publish only after recovery's in-place preparation is complete.
            # Background catalog planners may still hold the previous reference.
            self.state = recovered
            await self._restore("database_rollback" if rollback else "db_outage")
            for key, value in buffered.items():
                if self.latest.get(key) is value:
                    self.latest.pop(key)
            self.overflow = bool(self.latest)
            while self._outage_events:
                observation = self._outage_events[0]
                await self.process("observation", observation)
                self._outage_events.popleft()
            self.resubscribe.set()
            self.mqtt_revision_changed.set()
            return None
        if operation in {"bridge_state", "mqtt_state"}:
            await self._transport_changed(operation, payload)
            return None

        if operation == "snapshot_complete":
            self.first_snapshot = True
            self._broadcast(self.service_state())
            return None
        if not self.persistence:
            if operation in {"tick", "gap"} or (entry is not None and entry.offline):
                return None
            if operation == "observation":
                self._buffer_outage(payload)
                return None
            if operation == "snapshot":
                self.latest.update({o.binding_id: o for o in payload})
                self.snapshot_pending = True
                self.snapshot_revision = self.state.active_revision
                return None
            raise RuntimeError("persistence_unavailable")
        if entry is not None and entry.state == "none":
            return await entry.handler(
                self, self.state, operation, payload, self.clock.now_utc(), self.config
            )
        if operation == "tick":
            try:
                await self.store.probe()
            except Exception:
                self._unavailable()
                raise
            now = self.clock.now_utc()
            if (
                self.config
                and (policy := self.config.history_retention)
                and now >= self.next_retention
            ):
                if self.retention_dispatch is not None:
                    self.retention_dispatch()
                    self.next_retention = now + timedelta(seconds=policy.interval_s)
                else:
                    self.retention_receipt = await self.store.maintain_history(
                        self.state, now, policy
                    )
                    self.next_retention = now + timedelta(
                        seconds=60
                        if self.retention_receipt["selected"] == policy.batch_size
                        else policy.interval_s
                    )
                self._plan_evaluation(changes={})
            clock_went_back = now < self.last_clock
            self.last_clock = now
            if (
                not clock_went_back
                and now >= self._deadline_clock
                and (self.next_evaluation is None or now < self.next_evaluation)
            ):
                self.evaluation_stats = {"evaluated": 0, "reused": 0}
                self.evaluation_copies = {"nodes": 0, "latches": 0}
                return None
        care_started = self.clock.monotonic()
        state = (
            self.state
            if self._block_active and operation == "observation"
            else self.state.catalog_clone()
            if entry is not None and entry.state == "catalog"
            else self.state.prepared_activation_clone()
            if entry is not None and entry.state == "prepared_activation"
            else self.state.live_clone()
            if (entry is not None and entry.state == "live")
            or operation in {"observation", "snapshot", "tick"}
            else self.state.clone()
        )
        now = self.clock.now_utc()
        config = self.config
        if entry is not None:
            if entry.after_prepare is not None:
                entry.after_prepare(self, payload, care_started)
            return await entry.handler(self, state, operation, payload, now, config)
        if operation == "engine_context_register":
            return await self._register_engine_context(state, payload, now)
        if operation == "context_register":
            from .ha_context import ContextRegistration

            registration = ContextRegistration.model_validate(payload["request"])
            index = self.context_index
            if (
                config is None
                or index is None
                or self.bridge_protocol_selected != 2
                or self.bridge != "connected"
            ):
                raise ValueError("ha_context_unavailable")
            if registration.producer_id not in {
                producer.producer_id for producer in config.context_producers
            }:
                raise ValueError("context_producer_not_allowed")
            if registration.ha_epoch_id != index.epoch or registration.context.id is None:
                raise ValueError("ha_context_epoch_conflict")
            self._audit(
                state,
                "context_register_attempt",
                {"_actor": payload.get("_actor")},
                producer_id=registration.producer_id,
                context_digest=checksum(registration.context.id),
            )
            await self._commit(state)
            index.register(
                registration.context,
                now,
                lifetime_s=registration.lifetime_s,
                producer_id=registration.producer_id,
            )
            return {
                "registered": True,
                "expires_at": index.proofs[registration.context.id][1].isoformat(),
            }
        if operation == "gap":
            await self._restore_hooks("gap", state)
            self._gap(state, str(payload))
            if config:
                bindings = {
                    b.binding_id
                    for b in config.bindings
                    if not str(payload).startswith("mqtt") or b.adapter.kind == "mqtt"
                }
                self._invalidate(state, config, bindings)
            try:
                await self._commit(state)
            except Exception as error:
                LOGGER.warning("gap_uncommitted", extra=failure_details(error))
            return None
        if operation == "command":
            return await self._command(state, Command.model_validate(payload))
        if operation == "manual_source_enter":
            from .manual_entry import enter

            return await enter(self, state, payload)
        changed_sources: set[str] = set()
        if operation == "snapshot":
            bindings = self._structure(config).bindings if config else {}
            accepted: list[Observation] = []
            for obs in payload:
                if obs.binding_id in bindings and not self._older_than_stored(state, obs):
                    with phase("hook_frame"):
                        self._hooks(slots.OBSERVATION, "frame", state, obs)
                    self._remember_observation(state, obs)
                    accepted.append(obs)
                    changed_sources.add(bindings[obs.binding_id].source_id)
            await self._record_observations(state, accepted)
        elif operation == "observation":
            if config is None:
                return None
            readings = []
            for reading in payload.readings:
                if await self._accept(state, config, reading, now):
                    readings.append(reading)
                    changed_sources.add(reading.source_id)
            if not readings:
                return None
            payload = readings[0]
        elif operation != "tick":
            raise ValueError("unknown runtime operation")
        if config:
            origin = "snapshot" if operation == "snapshot" else "timer"
            if operation == "observation":
                origin = (
                    "input" if payload.observation_kind in {"live_change", "report"} else "revision"
                )
            self._evaluate(
                state,
                config,
                origin=origin,
                trigger_source=payload.source_id if operation == "observation" else None,
                changed_sources=changed_sources,
            )
            # Timer evaluation is bounded by current state; persist only actual
            # context/evidence/quality changes, including due temporal operations.
            if (
                self._block_active
                and operation == "observation"
                or state.differs(self.state)
                or state.publication_seq != self.state.publication_seq
            ):
                await self._commit(state, publication=True)
            else:
                self.pending_latches = None
                self._settle_paces(state)
                self._plan_evaluation(evaluated_at=state._evaluated_at)
        elif operation != "tick":
            await self._commit(state)
        if operation == "snapshot" and snapshot_complete:
            self.first_snapshot = True
            if self.installation_id and config and config.notifications:
                await self._commit(self.state.clone())
            self._broadcast(self.service_state())
        return None

    async def _transport_changed(self, operation: str, payload: Any) -> None:
        now = self.clock.now_utc()
        config = self.config
        ha = operation == "bridge_state"
        if ha:
            previous = self.bridge
            changed = (self.bridge, self.ha) != payload
            self.bridge, self.ha = payload
            if changed:
                self.ha_changed_at = now
            self.dependency_connections["ha"] = self.bridge == "connected"
        else:
            previous = self.mqtt
            self.mqtt = str(payload)
            changed = previous != self.mqtt
            self.dependency_connections["mqtt"] = self.mqtt == "connected"
        self._broadcast(self.service_state())
        if not changed or not self.persistence or config is None:
            return
        structure = self._structure(config)
        roots = set(structure.transports.get("ha" if ha else "mqtt", ()))
        lost = (
            (self.bridge == "unavailable" and previous != "unavailable")
            if ha
            else (self.mqtt == "disconnected" and previous == "connected")
        )
        if not ha and not lost and not structure.mqtt_connectivity:
            return
        staged = self.state.live_clone()
        if ha and self.bridge == "connected":
            for binding in structure.calendar_bindings.values():
                if calendar_cache := staged.tables["service_state"].get(
                    f"calendar:{binding.binding_id}"
                ):
                    calendar_cache["next_at"] = now.isoformat()
                    roots.add(binding.source_id)
        if lost:
            bindings = structure.ha_bindings if ha else structure.mqtt_bindings
            self._gap(staged, "ha_disconnect" if ha else "mqtt_disconnect")
            self._invalidate(staged, config, bindings)
            roots.update(structure.bindings[key].source_id for key in bindings)
            if not ha:
                staged.detach_rows("source_observation_current", bindings)
                for binding_id in bindings:
                    if row := staged.tables["source_observation_current"].get(binding_id):
                        row["availability"] = "unavailable"
        self._evaluate(staged, config, origin="revision", changed_sources=roots)
        try:
            await self._commit(staged, publication=True)
        except Exception as error:
            LOGGER.warning(
                "transport_status_uncommitted", extra={"error_type": type(error).__name__}
            )
        else:
            if ha:
                self._broadcast(self.service_state())

    async def _register_engine_context(
        self, state: State, payload: dict[str, Any], now: datetime
    ) -> dict[str, Any]:
        from .manual_change import apply_registration

        request = EngineRegistration.model_validate(payload["request"])
        index, config = self.context_index, self.config
        if (
            index is None
            or config is None
            or self.bridge != "connected"
            or self.bridge_protocol_selected != 2
        ):
            return {"status": "rejected", "reason": "disconnected"}
        if not any(
            row.producer_id == request.producer_id and row.kind == "policy"
            for row in config.context_producers
        ):
            return {"status": "rejected", "reason": "producer_not_allowed"}
        try:
            proof, new = index.prepare_engine(request, now)
        except ValueError as error:
            return {"status": "rejected", "reason": str(error)}
        if new:
            affected = {
                contract.contract_id
                for contract in config.contracts
                if contract.enabled
                and contract.type_id in {MANUAL_CHANGE_TYPE, "resource.light", "resource.cover"}
                and (node := state.tables["node_state"].get(contract.contract_id))
                and apply_registration(node, index, request.context_id, proof)
            }
            self._audit(
                state,
                "engine_context_register",
                payload,
                producer_id=request.producer_id,
                context_digest=checksum(request.context_id),
                expires_at=proof.expires_at.isoformat(),
            )
            if affected:
                self._evaluate(state, config, origin="revision", affected_contracts=affected)
            await self._commit(state, publication=bool(affected))
            if index.epoch != request.ha_epoch_id:
                return {"status": "rejected", "reason": "context_epoch_conflict"}
            index.engine_proofs[request.context_id] = proof
        return {"status": "accepted", "expires_at": proof.expires_at.isoformat()}

    async def _accept(
        self, state: State, config: RegistryConfig, obs: Observation, now: datetime
    ) -> bool:
        """Keep a reading, but only if it says something new."""
        structure = self._structure(config)
        if obs.binding_id not in structure.bindings:
            return False
        stored = state.tables["source_observation_current"].get(obs.binding_id)
        previous = self._observation(stored) if stored else None
        with phase("hook_filter"):
            lineage = (
                self._evaluation_plan(state, config).fingerprints if obs.adapter == "mqtt" else {}
            )
            if any(
                slots.OBSERVATION[order].handler(obs, previous, structure, lineage, now)
                for order in sorted(slots.OBSERVATION)
                if slots.OBSERVATION[order].phase == "filter"
            ):
                return False
        # Overflow drains the newest coalesced observation before older queue
        # entries. Quality changes must obey measurement order too. Without
        # comparable source times, keep the conservative negative-evidence
        # path below; receipt time must never manufacture a measurement.
        if is_older(obs, previous):
            return False
        if (
            not is_new(obs, previous)
            and previous is not None
            and obs.observation_kind != "snapshot"
            and not (
                (
                    obs.availability != "available"
                    or obs.ha_restored
                    or obs.mqtt_retained
                    or obs.assumed_state
                    or obs.invalid_timestamp
                    or obs.transform_error
                )
                and (
                    obs.availability,
                    obs.ha_restored,
                    obs.mqtt_retained,
                    obs.assumed_state,
                    obs.invalid_timestamp,
                    obs.transform_error,
                )
                != (
                    previous.availability,
                    previous.ha_restored,
                    previous.mqtt_retained,
                    previous.assumed_state,
                    previous.invalid_timestamp,
                    previous.transform_error,
                )
            )
        ):
            return False
        # A retransmission can arrive after an intervening change with the
        # same device time. Check the durable identity before staging effects.
        extensions = state.tables["extension_binding"]
        ordered = bool(extensions) and any(
            owner in extensions for owner in structure.affected({obs.source_id})
        )
        if ordered and (
            obs.reference in state.tables["source_observation_history"]
            or await self.store.get("source_observation_history", obs.reference) is not None
        ):
            return False
        with phase("hook_remember"):
            for order in sorted(slots.OBSERVATION):
                hook = slots.OBSERVATION[order]
                if hook.phase == "remember":
                    obs = hook.handler(obs, structure, lineage, self.clock.now_utc())
        with phase("hook_frame"):
            self._hooks(slots.OBSERVATION, "frame", state, obs)
        self._remember_observation(state, obs)
        if ordered:
            state.tables["source_observation_history"][obs.reference] = obs.storage_document()
        else:
            await self._record_observation(state, obs)
        return True

    def _older_than_stored(self, state: State, observation: Observation) -> bool:
        stored = state.tables["source_observation_current"].get(observation.binding_id)
        return is_older(observation, self._observation(stored) if stored else None)

    async def _record_observation(self, state: State, observation: Observation) -> None:
        if observation.reference not in state.tables["source_observation_history"] and (
            await self.store.get("source_observation_history", observation.reference) is None
        ):
            state.tables["source_observation_history"][observation.reference] = (
                observation.storage_document()
            )

    async def _record_observations(self, state: State, observations: Iterable[Observation]) -> None:
        history = state.tables["source_observation_history"]
        pending: dict[str, Observation] = {}
        for observation in observations:
            if observation.reference not in history:
                pending.setdefault(observation.reference, observation)
        if not pending:
            return
        existing = await self.store.observation_history_keys(list(pending))
        for reference, observation in pending.items():
            if reference not in existing:
                history[reference] = observation.storage_document()

    def _invalidate(self, state: State, config: RegistryConfig, bindings: set[str]) -> None:
        structure = self._structure(config)
        roots = {structure.bindings[key].source_id for key in bindings if key in structure.bindings}
        for contract in structure.selected(structure.affected(roots)):
            state.detach_rows("node_state", [contract.contract_id])
            node = state.tables["node_state"].get(contract.contract_id, {})
            if contract.type_id in {MANUAL_CHANGE_TYPE, "resource.light", "resource.cover"}:
                node.pop("manual_change", None)
            for context in self._temporal_contexts(node):
                if "temporal" in context:
                    context["restore_pending"] = copy.deepcopy(context["temporal"])
                    context["restore_pending"]["grace_armed"] = False
                    context["temporal"].update(
                        since_at=None,
                        grace_armed=False,
                        gap_at=self.clock.now_utc().isoformat(),
                    )

    @staticmethod
    def _temporal_contexts(node: dict[str, Any]) -> list[dict[str, Any]]:
        rules = node.get("rules", {})
        return [
            node,
            *(
                context
                for context in (rules.values() if isinstance(rules, dict) else ())
                if isinstance(context, dict)
            ),
        ]

    async def _drain_overflow(self) -> None:
        serial = self.overflow_serial
        buffered = dict(self.latest)
        state = self.state.clone()
        config = self._config(state)
        self._gap(state, "ingest_overflow")
        if config:
            self._invalidate(state, config, set(buffered) | self.overflow_bindings)
            for binding_id in self.overflow_bindings:
                if binding_id in state.tables["source_observation_current"]:
                    state.tables["source_observation_current"][binding_id]["availability"] = (
                        "unavailable"
                    )
        for obs in buffered.values():
            if obs.registry_revision not in {None, state.active_revision}:
                continue
            if self._older_than_stored(state, obs):
                continue
            state.tables["source_observation_current"][obs.binding_id] = obs.model_copy(
                update={"observation_kind": "snapshot"}
            ).storage_document()
            await self._record_observation(
                state, obs.model_copy(update={"observation_kind": "snapshot"})
            )
        if config:
            self._evaluate(state, config, origin="revision")
        await self._commit(state, publication=True, measure_load=True)
        for key, value in buffered.items():
            if self.latest.get(key) is value:
                self.latest.pop(key)
        newer_overflow = self.overflow_serial != serial
        self.overflow = bool(self.latest) or newer_overflow
        if not newer_overflow:
            self.overflow_bindings.clear()
        if self.snapshot_pending and not self.overflow:
            if self.snapshot_revision in {None, state.active_revision}:
                self.first_snapshot = True
            self.snapshot_pending = False
            self._broadcast(self.service_state())

    def inspect_inputs(
        self, contract: Contract, config: RegistryConfig, state: State
    ) -> dict[str, FieldValue]:
        """Canonical input assessment for read-only UI; sensor caches stay isolated."""
        view = state.model_copy(
            update={
                "tables": {
                    **state.tables,
                    "service_state": copy.deepcopy(state.tables["service_state"]),
                }
            }
        )
        return self._inputs(contract, config, view)

    def _inputs(
        self,
        contract: Contract,
        config: RegistryConfig,
        state: State,
        *,
        trigger_source: str | None = None,
        observations: Mapping[str, Observation] | None = None,
    ) -> dict[str, FieldValue]:
        now = self.clock.now_utc()
        structure = self._structure(config)
        by_source = structure.by_source
        sources = structure.sources
        records = self._records_answers(contract, config)
        if observations is None:
            observations = self._observations(state)
        dependencies = structure.dependencies

        def source_value(ref: str, visited: set[str]) -> FieldValue:
            if ref in visited:
                return unknown(ReasonCode.DEPENDENCY_UNAVAILABLE, ref, now)
            source = sources[ref]
            manual_observation = observations.get(by_source.get(ref, ""))
            if source.value_origin and manual_observation:
                recorded_origins = tuple(
                    point.value_origin for point in manual_observation.forecast
                ) or ((manual_observation.value_origin,) if manual_observation.value_origin else ())
                if not recorded_origins or any(
                    (item.kind, item.provider)
                    != (source.value_origin.kind, source.value_origin.provider)
                    for item in recorded_origins
                ):
                    return unknown(ReasonCode.RESTORE_INCOMPATIBLE, ref, now)
            if (
                source.origin == "manual"
                and manual_observation
                and manual_observation.manual
                and manual_observation.manual.source_fingerprint
                != self._evaluation_plan(state, config).fingerprints[ref]
            ):
                return unknown(ReasonCode.RESTORE_INCOMPATIBLE, ref, now)
            bindings = structure.source_bindings.get(ref, ())
            calendar_binding = next(
                (binding for binding in bindings if binding.adapter.kind == "ha_calendar"), None
            )
            if calendar_binding:
                cache = state.tables["service_state"].get(
                    f"calendar:{calendar_binding.binding_id}", {}
                )
                if (
                    not cache.get("expires_at")
                    or datetime.fromisoformat(cache["expires_at"]) <= now
                ):
                    return unknown(ReasonCode.INPUT_STALE, ref, now)
            dependency = dependencies[source.dependency_id]
            available = self.dependency_connections.get(dependency.kind, True)
            if any(binding.adapter.kind == "connectivity" for binding in bindings):
                available = (
                    True  # The monitor reports the connection itself, not a sensor behind it.
                )
            if dependency.kind == "ha" and dependency.monitor == "internal":
                available = True  # Transport loss is not sensor evidence.
            if dependency.monitor == "source":
                monitor = source_value(dependency.source_id or "", visited | {ref})
                available = (
                    monitor.usable(now) and monitor.quality == "healthy" and monitor.value is True
                )
            if not available:
                return unknown(ReasonCode.DEPENDENCY_UNAVAILABLE, source.dependency_id, now)
            liveness = observations.get(by_source.get(source.freshness.liveness_source or "", ""))
            observation = observations.get(by_source.get(ref, ""))
            if (
                observation
                and observation.mqtt_revalidated
                and observation.mqtt_device_proof
                != self._evaluation_plan(state, config).fingerprints[ref]
            ):
                observation = observation.model_copy(update={"mqtt_revalidated": False})
            value = assess(
                observation,
                source.freshness,
                now,
                ref,
                liveness,
                accept_assumed=source.accept_assumed_state,
            )
            if calendar_binding and source.calendar_coverage_months:
                from .calendar_coverage import assess as assess_coverage

                value = assess_coverage(
                    value,
                    state,
                    calendar_binding,
                    source.calendar_coverage_months,
                    now,
                    max_gap_months=source.calendar_max_gap_months,
                )
            if source.sensor_profile:
                from .sensor_profile import assess_sensor

                reference_spec = source.sensor_profile.stuck.reference
                reference_value = (
                    source_value(reference_spec.ref, visited | {ref}) if reference_spec else None
                )
                peer_observation = (
                    observations.get(by_source.get(reference_spec.ref, ""))
                    if reference_spec
                    else None
                )
                if peer_observation and peer_observation.observation_kind not in {
                    "report",
                    "live_change",
                }:
                    reference_value = None
                value = assess_sensor(
                    value,
                    observations.get(by_source.get(ref, "")),
                    source,
                    reference_value,
                    state.tables["service_state"],
                    self._evaluation_plan(state, config).fingerprints[ref],
                    now,
                    new_report=trigger_source == ref,
                )
            return value

        result: dict[str, FieldValue] = {}
        for item in contract.inputs:
            ref, field = self._resolve(item.ref, config)
            if field is not None:
                envelope = state.peek("contract_state_current", ref)
                result[item.name] = (
                    self._field(ref + "." + field, envelope["fields"][field])
                    if envelope
                    else unknown(ReasonCode.DEPENDENCY_UNAVAILABLE, ref, now)
                )
                if resumed := (state.peek("contract_lifecycle", ref) or {}).get("resumed"):
                    if field in resumed:
                        result[item.name] = result[item.name].model_copy(
                            update={"since_at": datetime.fromisoformat(resumed[field]["proven"])}
                        )
            else:
                value = source_value(ref, set())
                if records and value.status == "valid":
                    policy = sources[ref].freshness
                    observed = observations.get(by_source.get(ref, ""))
                    stamp = value.measured_at
                    if policy.mode == "liveness_source":
                        live = observations.get(by_source.get(policy.liveness_source or "", ""))
                        stamp = live.measurement if live else None
                    if stamp and policy.interval_s and policy.mode != "event_stateful":
                        expiry = stamp + timedelta(
                            seconds=policy.interval_s,
                            microseconds=0 if observed and observed.manual else 1,
                        )
                        if not value.valid_until or expiry < value.valid_until:
                            value = value.model_copy(update={"valid_until": expiry})
                result[item.name] = value
        return result

    @timed_sync
    def _evaluate(
        self,
        state: State,
        config: RegistryConfig,
        *,
        origin: str,
        machine_override: dict[str, MachineState] | None = None,
        trigger_source: str | None = None,
        initial_latches: dict[str, Bucket] | None = None,
        affected_contracts: set[str] | None = None,
        changed_sources: set[str] | None = None,
        reassessment: bool = False,
        removed_contracts: set[str] | None = None,
        projected: bool = False,
        unaffected: frozenset[str] = frozenset(),
    ) -> set[str]:
        """Return transaction-local failures after discarding their staged producer effects."""
        evaluation_errors: set[str] = set()
        structure = self._structure(config)
        now, seq = self.clock.now_utc(), state.publication_seq + 1
        state._evaluated_at = now
        roots = ({trigger_source} if trigger_source is not None else set()) | (
            changed_sources or set()
        )
        # An object save evaluates its projected revision before the commit
        # publishes it; the committed deadline index still names the old one.
        timer_roots = self._due_roots(
            state, config, now, revision=self.state.active_revision if projected else None
        )
        incremental = (
            self.reuse_unaffected
            and (
                changed_sources is not None
                or affected_contracts is not None
                or origin == "input"
                and trigger_source is not None
            )
            and machine_override is None
            and (projected or state.active_revision == self.state.active_revision)
            and timer_roots is not None
        )
        state.allow_row_mutations("service_state", "service_job")
        evaluated_sources = roots | (timer_roots or set()) if incremental else None
        self._hooks(
            slots.AFTER_EVALUATE, "prepare", state, config, now, structure, evaluated_sources
        )
        calendar_changed = self._calendar_observations(state, config, origin, evaluated_sources)
        observations = self._observations(state)
        input_event = (
            observations.get(structure.by_source.get(trigger_source, ""))
            if origin == "input" and trigger_source is not None
            else None
        )
        latches = LatchTransaction(
            self._evaluation_latches() if initial_latches is None else initial_latches
        )
        self.pending_latches = latches
        plan = self._evaluation_plan(state, config)
        fps, types, order = plan.fingerprints, plan.types, plan.order
        if not incremental:
            for sensor_key in list(state.tables["service_state"]):
                if (
                    sensor_key.startswith("sensor:")
                    and sensor_key not in structure.profiled_sources
                ):
                    del state.tables["service_state"][sensor_key]
        self.evaluation_stats = {"evaluated": 0, "reused": 0}
        self.pending_refresh = set()
        paces: dict[str, Pace] = {}
        self.pending_paces = state, paces
        previous_config = self.config
        if previous_config and not incremental:
            new_contracts = {c.contract_id: c for c in config.contracts}
            for old in previous_config.contracts:
                replacement = new_contracts.get(old.contract_id)
                old_node = state.peek("node_state", old.contract_id) or {}
                if old.enabled and (
                    replacement is None
                    or not replacement.enabled
                    or old_node.get("fingerprint") != fps.get(old.contract_id)
                ):
                    state.detach_rows("node_state", [old.contract_id])
                    old_node = state.tables["node_state"].get(old.contract_id, {})
                    self._dispose(old, old_node, state)
                    old_node.pop("trace", None)
        if (
            projected
            and affected_contracts
            and any(
                c.type_id == "sleep.flow" and c.contract_id in affected_contracts for c in order
            )
        ):
            # Date projections read the same settings, without a value cycle.
            affected_contracts = affected_contracts | {
                c.contract_id for c in order if c.type_id in {"day.context_at", "daily.window"}
            }
        affected = structure.affected(roots | calendar_changed | (affected_contracts or set()))
        current_contracts = state.tables["contract_state_current"]
        if incremental:
            assert timer_roots is not None
            selected = structure.selected(affected | structure.affected(timer_roots))
            self.evaluation_stats["reused"] = structure.enabled_contracts - len(selected)
            # An object save deletes one contract without a full reevaluation.
            removed: set[str] = {key for key in removed_contracts or () if key in current_contracts}
            for key in removed:
                del current_contracts[key]
        else:
            selected = [c for c in order if c.contract_id not in unaffected]
            self.evaluation_stats["reused"] = len(order) - len(selected)
            removed = current_contracts.keys() - {c.contract_id for c in order if c.enabled}
            for key in removed:
                del current_contracts[key]
        self.evaluation_copies = {"nodes": 0, "latches": 0}
        chain_ends: dict[str, float] = {}
        for contract in selected:
            key = contract.contract_id
            lifecycle = state.peek("contract_lifecycle", key)
            if not contract.enabled:
                disabled = {
                    "ever_active": bool(lifecycle and lifecycle.get("ever_active")),
                    "enabled": False,
                }
                if lifecycle != disabled:
                    state.tables["contract_lifecycle"][key] = disabled
                continue
            triggered = key in affected
            inputs = self._inputs(
                contract,
                config,
                state,
                trigger_source=trigger_source if origin == "input" else None,
                observations=observations,
            )
            declaration = types.get(contract.type_id, contract.type_version)
            if limits := declaration.pace:
                pace = self.paces.get(key) if incremental else None
                previous = state.peek("contract_state_current", key)
                known = state.peek("node_state", key) or {}
                if pace is None or previous is None or known.get("fingerprint") != fps[key]:
                    paces[key] = Pace(now, inputs)
                elif key in (affected_contracts or ()):
                    # An answer from outside belongs to the inputs it was asked for.
                    asked = requested_inputs(pace, inputs, now) if origin == "input" else inputs
                    if asked is inputs:
                        paces[key] = Pace(now, inputs)
                    inputs = dict(asked)
                elif (
                    not (
                        (source := structure.sources.get(trigger_source or ""))
                        and source.source_type == "event"
                    )
                    and all(datetime.fromisoformat(at) > now for at in known.get("clock_due", ()))
                    and not ((held := hold_due(known)) and held <= now)
                    and (
                        due := waits_until(
                            pace,
                            limits,
                            inputs,
                            previous["fields"],
                            now,
                            strained=self.load_guard.state != "normal",
                        )
                    )
                ):
                    paces[key] = replace(pace, due=due)
                    continue
                else:
                    paces[key] = Pace(now, inputs)
            self.evaluation_stats["evaluated"] += 1
            contract_origin = "revision" if origin == "input" and not triggered else origin
            if origin == "tick" and triggered:
                contract_origin = "input"
            if origin == "tick" and any(
                datetime.fromisoformat(at) <= now
                for at in (state.peek("node_state", key) or {}).get("clock_due", [])
            ):
                contract_origin = "input"
            original_node = state.peek("node_state", key)
            blueprint = self._records_answers(contract, config)
            replay_inputs: dict[str, Any] = {}
            if blueprint:
                # A child inherits the earliest parent end. Independent roots
                # each start their own small-class budget.
                end = self.clock.monotonic() + 3
                for port in contract.inputs:
                    ref, field = self._resolve(port.ref, config)
                    context = inputs[port.name].replay_context(port.ref)
                    if field is not None:
                        end = min(end, chain_ends.get(ref, end))
                        if parent := state.peek("contract_state_current", ref):
                            context.update(parent=f"{parent['publication_seq']}:{ref}", field=field)
                    replay_inputs[port.name] = context
                chain_ends[key] = end
            node = original_node
            case = start_case(
                ever_active=bool(lifecycle and lifecycle.get("ever_active")),
                context=node,
                fingerprint=fps[key],
                stale=bool(lifecycle and not lifecycle.get("enabled")),
            )
            if node is None or node.get("fingerprint") != fps[key] or case == "stale":
                prior = node
                original_node = node = {"fingerprint": fps[key]}
                if blueprint:
                    # Carry only candidates. Each slot must prove compatibility again.
                    if prior and case != "stale" and "slot_candidates" in prior:
                        kept = {"slots": prior["slot_candidates"]}
                        if "memory_candidates" in prior:
                            kept["memory"] = prior["memory_candidates"]
                        if "answer_candidate" in prior:
                            kept["last"] = prior["answer_candidate"]
                        node["rules"] = {"blueprint": kept}
                    lineage = {}
                    for port in contract.inputs:
                        ref, field = self._resolve(port.ref, config)
                        if field is not None:
                            lineage[port.name] = fps[ref]
                            continue
                        source = structure.sources[ref]
                        policy = source.freshness
                        lineage[port.name] = checksum(
                            [
                                observation_fingerprints(config, source_id=ref)[ref],
                                policy.model_dump(exclude={"interval_s"}),
                                structure.dependencies[source.dependency_id].model_dump(),
                                fps.get(policy.liveness_source or ""),
                                *(["assumed"] if source.accept_assumed_state else []),
                            ]
                        )
                    node["input_lineage"] = lineage
            anchor = (
                node.get("rules", {}).get("blueprint", {}).get("slots", {}) if blueprint else {}
            )
            owner = Owner(Changes(), "node_state", key)
            node = (
                RowDict(node, owner)
                if isinstance(node, RowDict) and node.owner.shared
                else detached(node, owner)
            )
            self.evaluation_copies["nodes"] += 1
            machine_state: MachineState | None = None
            producer_latches = LatchTransaction(latches)
            refresh: set[str] = set()
            try:
                with state.savepoint():
                    result, node, machine_state = declaration.evaluate(
                        self.clock,
                        producer_latches,
                        contract,
                        inputs,
                        node,
                        state,
                        contract_origin,
                        case,
                        (machine_override or {}).get(key),
                        **(
                            {
                                "reassessment": reassessment,
                                "event": input_event,
                                "registry": config,
                                "evidence_lookup": observations.evidence,
                                "group_end": chain_ends.get(key),
                            }
                            if isinstance(declaration.evaluate, Producer)
                            else {}
                        ),
                    )
                    for input_name in node.pop("refresh_requests", []):
                        if input_name not in declaration.refresh_inputs:
                            raise ValueError("undeclared refresh capability")
                        ref = next(i.ref for i in contract.inputs if i.name == input_name)
                        source_id, field = self._resolve(ref, config)
                        if field is not None:
                            raise ValueError("refresh requires source binding")
                        refresh.add(source_id)
                    fields = validate_fields(
                        declaration.schema,
                        {"value": result} if isinstance(result, FieldValue) else result,
                        now,
                        inputs,
                        declaration.grace_outputs,
                    )
                    fields = hold_answer(fields, node, contract.hold_s, now)
                    self.pending_refresh.update(refresh)
                producer_latches.commit()
            except Exception as error:
                evaluation_errors.add(key)
                LOGGER.error(
                    "evaluation_error",
                    extra={
                        "contract_id": key,
                        "error_type": type(error).__name__,
                        "error_code": diagnostic_code(error, location=True),
                    },
                )
                assert original_node is not None
                node, machine_state = original_node, None
                fields = {
                    name: unknown(ReasonCode.EVALUATION_ERROR, key, now)
                    for name in declaration.schema.fields
                }
            self.evaluation_copies["latches"] += producer_latches.copied
            from .field_since import resume_fields, track_fields

            previous_envelope = state.peek("contract_state_current", key)
            previous_fields = (previous_envelope or {}).get("fields", {})
            comparable = case == "valid" or same_answer(
                (previous_envelope or {}).get("type"),
                (contract.type_id, contract.type_version),
            )
            fields = track_fields(
                fields,
                previous_fields,
                now,
                compatible=comparable,
                restoring=origin == "restore",
            )
            interrupted: dict[str, Any] = {}
            if machine_state is None and (
                origin == "restore" or lifecycle and lifecycle.keys() & {"resume", "resumed"}
            ):
                # An episode of a machine survives a restart by itself.
                fields, interrupted = resume_fields(
                    fields,
                    previous_fields,
                    lifecycle or {},
                    compatible=comparable,
                    restoring=origin == "restore",
                )
            required = [fields[k] for k, v in declaration.schema.fields.items() if v.required]
            self._hooks(
                slots.AFTER_EVALUATE, "contract", state, key, fields, contract_origin, input_event
            )
            healthy = all(v.quality == "healthy" for v in required)
            available = all(
                fields[k].quality == "healthy" for k in declaration.schema.available_projection
            )
            envelope = Envelope.model_construct(
                contract_id=key,
                type={"id": contract.type_id, "version": contract.type_version},
                contract_health="healthy" if healthy else "degraded",
                fields=fields,
                available=available,
                state_machine=machine_state.model_dump(mode="json") if machine_state else None,
                computed_at=now,
                published_at=now,
                publication_seq=seq,
                registry_revision=state.active_revision,
                epoch_id=state.epoch_id,
                fixture=declaration.schema.fixture,
            )
            if state.peek("node_state", key) != node:
                state.tables["node_state"][key] = node
            lifecycle_data = {
                "ever_active": True,
                "enabled": True,
                "start_case": case,
                **interrupted,
            }
            if lifecycle != lifecycle_data:
                state.tables["contract_lifecycle"][key] = lifecycle_data
            data_envelope = envelope.model_dump(mode="json")
            # Reasons describe an interval; an unchanged reason retains its onset.
            if previous_envelope:
                for name, field in data_envelope["fields"].items():
                    old_reasons = previous_envelope["fields"].get(name, {}).get("reasons", [])
                    for reason in field["reasons"]:
                        old_reason = next(
                            (
                                r
                                for r in old_reasons
                                if all(
                                    r.get(k) == reason.get(k)
                                    for k in ("code", "input", "source_id", "detail")
                                )
                            ),
                            None,
                        )
                        if old_reason:
                            reason["since"] = old_reason["since"]
            volatile = {"computed_at", "published_at", "publication_seq"}
            same = previous_envelope is not None and {
                k: v for k, v in data_envelope.items() if k not in volatile
            } == {k: v for k, v in previous_envelope.items() if k not in volatile}
            if not same:
                current_contracts[key] = data_envelope
                for name, value in fields.items():
                    row = data_envelope["fields"][name]
                    reasons = tuple(
                        reason.model_copy(update={"since": datetime.fromisoformat(stored["since"])})
                        for reason, stored in zip(value.reasons, row["reasons"], strict=True)
                    )
                    self._field_models[key + "." + name] = (
                        row.copy(),
                        value.model_copy(update={"reasons": reasons}),
                    )
            if not same or (blueprint and triggered and input_event):
                history_row = data_envelope
                if blueprint and key not in evaluation_errors:
                    # Only references and missing context. The accepted sequence,
                    # version, epoch and clock already belong to this history row.
                    binding = state.peek("extension_binding", key) or {}
                    history_row = {
                        **data_envelope,
                        "evaluation": {
                            "event": input_event.reference if triggered and input_event else None,
                            "generation": binding.get("generation"),
                            "origin": contract_origin,
                            "at": node.get("rules", {}).get("blueprint", {}).get("evaluated_at"),
                            "previous": (previous_envelope or {}).get("publication_seq"),
                            "lineage": node.get("input_lineage", {}),
                            "start": anchor,
                            "inputs": replay_inputs,
                        },
                    }
                state.tables["contract_state_history"][f"{seq}:{key}"] = history_row
            if machine_state:
                previous_sm = state.peek("sm_instance", key)
                data = machine_state.model_dump(mode="json")
                if previous_sm != data:
                    state.tables["sm_instance"][key] = data
                    state.tables["sm_episode"][machine_state.episode_id] = {
                        "contract_id": key,
                        **data,
                    }
                    state.tables["sm_transition"][str(uuid4())] = {"contract_id": key, **data}
                if machine_state.deadline and previous_sm != data:
                    state.tables["deadline"][machine_state.deadline.deadline_id] = {
                        "contract_id": key,
                        **machine_state.deadline.model_dump(mode="json"),
                    }
            elif declaration.machine_factory and not node.get("machine"):
                state.tables["sm_instance"].pop(key, None)
        if (
            state.tables["contract_state_history"]
            or removed
            or state.active_revision != self.state.active_revision
            or state.epoch_id != self.state.epoch_id
        ):
            state.publication_seq = seq
            state.publications[seq] = {
                "created_at": now.isoformat(),
                "epoch_id": state.epoch_id,
                "registry_revision": state.active_revision,
            }
        if self.installation_id and self.first_snapshot and origin not in {"restore", "revision"}:
            from .notifications import plan_notices

            plan_notices(
                state,
                config,
                now,
                self.installation_id,
                self.ingress_slug,
                contract_order=structure.contract_ids,
                contract_names=structure.contract_names,
            )
        from .refresh_plan import plan_refreshes

        plan_refreshes(
            state,
            structure,
            now,
            origin,
            self.bridge == "connected" and self.bridge_protocol_selected == 2,
            plan.refresh_fingerprints,
            affected=affected | structure.affected(timer_roots or set()) if incremental else None,
            due_refreshes={
                key.removeprefix("refresh:")
                for kind, key in self._deadlines.due(now)
                if kind == "service" and key.startswith("refresh:")
            }
            if self._deadlines is not None and incremental
            else set(),
        )
        if (timing := current.get()) is not None and timing.task is asyncio.current_task():
            timing.evaluated += self.evaluation_stats["evaluated"]
        return evaluation_errors

    def _evaluation_latches(self) -> MutableMapping[str, Bucket]:
        return self.latches

    def _settle_paces(self, state: State) -> None:
        """Dates count only for an evaluation that became the running state."""
        pending, self.pending_paces = self.pending_paces, None
        if pending is not None and pending[0] is state:
            self.paces.update(pending[1])
            self.deadline_hints.update(("contract", key) for key in pending[1])

    def _commit_latches(self) -> None:
        self._settle_paces(self.state)
        pending = self.pending_latches
        if isinstance(pending, LatchTransaction):
            pending.commit()
            if isinstance(pending.base, dict):
                self.latches = pending.base
        elif pending is not None:
            self.latches = pending
        self.pending_latches = None

    def _dispose(self, contract: Contract, node: dict[str, Any], state: State) -> None:
        config = self.config
        # A cached revision plan carries the same compiled registry.
        cached = self._plans.get(self._evaluation_key(self.state)) if config else None
        types = (
            cached.types
            if cached is not None
            else registry_types(config, self.types)
            if config
            else self.types
        )
        producer = types.get(contract.type_id, contract.type_version).evaluate
        if isinstance(producer, Producer) and node.get("producer_epoch") == state.epoch_id:
            try:
                producer.dispose(
                    Context(
                        self.clock,
                        self.pending_latches or {},
                        contract,
                        {},
                        node,
                        state,
                        "dispose",
                        "valid",
                        None,
                        registry=config,
                    )
                )
            except Exception as error:
                LOGGER.error(
                    "producer_dispose_failed",
                    extra={"contract_id": contract.contract_id, "error_type": type(error).__name__},
                )
            node.pop("producer_epoch", None)

    def read_buttons(self, after: str | None) -> dict[str, Any]:
        epoch = self.state.epoch_id
        head = self.button_sequence
        result: dict[str, Any] = {
            "stream": "button.events.v1",
            "publication_seq": self.state.publication_seq,
            "cursor": f"{epoch}:{head}",
            "events": [],
            "status": "ok",
        }
        if after is None:
            return result
        token, _, raw = after.rpartition(":")
        seq = int(raw) if raw.isascii() and raw.isdigit() and len(raw) <= 18 else -1
        now = self.clock.now_utc()
        rows = [
            row for row in self.button_events if row["seq"] > seq and row["stream_epoch"] == epoch
        ]
        if (
            token != str(epoch)
            or seq < 0
            or seq > head
            or len(rows) != head - seq
            or any(datetime.fromisoformat(row["valid_until"]) <= now for row in rows)
        ):
            result["status"] = "resync_required"
            return result
        result["events"] = rows[:64]
        if rows:
            result["cursor"] = f"{epoch}:{result['events'][-1]['seq']}"
        return result

    async def _command(self, state: State, command: Command) -> dict[str, Any]:
        digest, now = checksum(command), self.clock.now_utc()
        old = await self.store.get("command_log", command.command_id)
        if old:
            return old["result"] if old["digest"] == digest else {"status": "command_id_conflict"}
        config = self._config(state)
        contract = (
            next((c for c in config.contracts if c.contract_id == command.contract_id), None)
            if config
            else None
        )
        result: dict[str, Any] = {"command_id": command.command_id, "status": "not_supported"}
        declaration = (
            registry_types(config, self.types).get(contract.type_id, contract.type_version)
            if config and contract
            else None
        )
        override: dict[str, MachineState] = {}
        gesture = bool(
            contract and contract.type_id == "sleep.flow" and command.command == "button_gesture"
        )
        event_row: dict[str, Any] | None = None
        if gesture:
            self.button_events = [
                r
                for r in self.button_events
                if datetime.fromisoformat(r["valid_until"]) > now
                and r["stream_epoch"] == state.epoch_id
            ]
        if command.valid_until <= now:
            result["status"] = "expired"
        elif command.issued_at > now or command.valid_until <= command.issued_at:
            result.update(status="rejected", reason="invalid_value")
        elif (
            command.expected_registry_revision is not None
            and command.expected_registry_revision != state.active_revision
        ):
            result.update(status="rejected", reason="active_revision_conflict")
        elif (
            contract and contract.enabled and config and declaration and declaration.machine_factory
        ):
            factory = declaration.machine_factory
            assert factory is not None
            machine = factory(contract.parameters)
            if declaration.definition:
                from .declarative import Evaluation, compile_machine
                from .declarative_models import DeclarativeDefinition

                definition = DeclarativeDefinition.model_validate(declaration.definition)
                observations = self._observations(state)
                inputs = self._inputs(contract, config, state, observations=observations)
                # Guards read the transaction's catalog head. A rejected command
                # must not mutate a live temporal slot or its dependency trace.
                context = Context(
                    self.clock,
                    LatchTransaction(self.latches),
                    contract,
                    inputs,
                    copy.deepcopy(state.tables["node_state"].get(contract.contract_id, {})),
                    state,
                    "command",
                    "valid",
                    None,
                    registry=config,
                    evidence_lookup=observations.evidence,
                )
                machine = compile_machine(
                    definition, evaluation=Evaluation(definition, inputs, now, context)
                )
            data = state.tables["node_state"].get(contract.contract_id, {}).get("machine")
            args_model = declaration.commands.get(command.command)
            args = command.args
            invalid_args = bool(args) and args_model is None
            if args_model:
                try:
                    args = args_model.model_validate(args, strict=True).model_dump()
                except ValidationError:
                    invalid_args = True
            if gesture and not invalid_args and args_model:
                settings = (
                    slots.PARAMETER_MODELS["wake_planning_v2"]
                    .model_validate(contract.parameters["wake_settings"])
                    .model_dump()
                )
                invalid_args = (
                    args.get("button") not in settings["button_sources"].get(args.get("source"), [])
                    or args.get("gesture") not in settings["gestures"]
                )
            if gesture and len(self.button_events) >= 256:
                result["status"] = "busy"
            elif gesture and command.issued_at + timedelta(seconds=30) <= now:
                result["status"] = "expired"
            elif command.command not in machine.definition.commands:
                result["status"] = "not_supported"
            elif invalid_args:
                result.update(status="rejected", reason="invalid_value")
            elif not data:
                result.update(status="rejected", reason="state_unknown")
            else:
                try:
                    before = MachineState.model_validate(data)
                    updated, status = machine.step(
                        before,
                        command.command,
                        self._inputs(contract, config, state),
                        now,
                        state.active_revision,
                        manual=True,
                        args=args,
                    )
                except GuardEvaluationError:
                    result.update(status="rejected", reason="evaluation_error")
                else:
                    result["status"] = (
                        "rejected" if status in {"guard_rejected", "guard_unknown"} else status
                    )
                    if status in {"guard_rejected", "guard_unknown"}:
                        result["reason"] = status
                    if status == "accepted":
                        if (
                            machine.definition.sleep_schedule
                            and before.state in ("sleep", "waking")
                            and updated.state == "awake"
                            and command.issued_at <= before.since_at
                        ):
                            updated = before
                        override[contract.contract_id] = updated
                        if gesture:
                            event_row = {
                                **args,
                                "event_id": command.command_id,
                                "stream_epoch": state.epoch_id,
                                "seq": self.button_sequence + 1,
                                "occurred_at": command.issued_at.isoformat(),
                                "valid_until": min(
                                    command.valid_until, command.issued_at + timedelta(seconds=30)
                                ).isoformat(),
                                "revision": state.active_revision,
                                "before": before.state,
                                "after": updated.state,
                                "episode_before": before.episode_id,
                                "episode_after": updated.episode_id,
                                "wake_only": before.state in ("sleep", "waking")
                                and args["button"] == "on_key"
                                and args["gesture"] == "long"
                                and args["source"] == "bedside",
                            }
        if override and config:
            if (
                event_row
                and result["status"] == "accepted"
                and not event_row["wake_only"]
                and args.get("button") == "on_key"
                and args.get("gesture") == "long"
            ):
                for mode in config.contracts:
                    if mode.enabled and mode.type_id == "activity.work_light":
                        state.detach_rows("node_state", [mode.contract_id])
                        state.tables["node_state"].setdefault(mode.contract_id, {})[
                            "work_light_on"
                        ] = command.issued_at.isoformat()
            evaluation_errors = self._evaluate(
                state, config, origin="command", machine_override=override
            )
            if command.contract_id in evaluation_errors:
                result.update(status="rejected", reason="evaluation_error")
        if event_row and result["status"] == "accepted":
            for key, snapshot in (("before", self.state), ("after", state)):
                value = (
                    snapshot.tables["contract_state_current"]
                    .get(command.contract_id, {})
                    .get("fields", {})
                    .get("value", {})
                )
                event_row["quality_" + key] = value.get("quality", "unknown")
        else:
            event_row = None
        state.tables["command_log"][command.command_id] = {
            **({"button_event": event_row} if event_row else {}),
            "digest": digest,
            "result": result,
            "at": now.isoformat(),
            "command": command.model_dump(mode="json"),
        }
        await self._commit(state, publication=bool(override))
        if event_row:
            self.button_sequence += 1
            self.button_events.append(event_row)
        if result["status"] != "accepted":
            LOGGER.debug(
                "command_rejected",
                extra={
                    "contract_id": command.contract_id,
                    "reason": result.get("reason", result["status"]),
                },
            )
        return result

    async def _maintain_history(
        self, state: State, now: datetime, policy: RetentionPolicy, *, dry_run: bool = False
    ) -> dict[str, Any]:
        return cast(
            dict[str, Any], await self.store.maintain_history(state, now, policy, dry_run=dry_run)
        )

    def _unavailable(self) -> None:
        self.persistence = False
        self.confirmed = False
        self._broadcast(self.service_state())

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
        advances_registry = state.active_revision != self.state.active_revision
        if (
            (object_write is not None and advances_registry) != (registry_projection is not None)
            or registry_projection is not None
            and registry_projection.config is not state.projected_config()
        ):
            raise ValueError("object_storage_invalid_projection")
        started = self.clock.monotonic()
        measured_at = perf_counter()
        with phase("commit_before_store"):
            current_changes = tuple(state._changes.changed.get("contract_state_current", ()))
            touched = state.dirty_keys("contract_state_current")
            catalog_changed = (
                state.table_differs(self.state, "catalog_sighting")
                or state.table_differs(self.state, "catalog_head")
                or state.tables["service_state"].get("catalog_counter_epoch")
                != self.state.tables["service_state"].get("catalog_counter_epoch")
            )
            self._hooks(slots.BEFORE_COMMIT, "archive", self.state, state)
            config = (
                self.config
                if state.active_revision == self.state.active_revision
                else self._config(state)
            )
            if config and self.installation_id:
                from .notifications import plan_notices

                if self.first_snapshot or not self.requires_ha_snapshot:
                    state.allow_row_mutations("service_state", "service_job")
                    structure = (
                        registry_projection.structure
                        if registry_projection is not None
                        else self._structure(config)
                    )
                    plan_notices(
                        state,
                        config,
                        self.clock.now_utc(),
                        self.installation_id,
                        self.ingress_slug,
                        contract_order=structure.contract_ids,
                        contract_names=structure.contract_names,
                    )
            deadline_changes = {
                name: state.dirty_keys(name)
                for name in ("node_state", "service_state", "source_observation_current")
            }
        try:
            if object_write is not None:
                if self.state.collides_with_alias(object_write):
                    raise AuthoringError("identity_taken")
                await self.store.commit(
                    state, object_versions=object_versions, object_write=object_write
                )
            elif object_versions is None:
                await self.store.commit(state)
            else:
                await self.store.commit(state, object_versions=object_versions)
        except Exception as error:
            self.pending_latches = None
            self.pending_refresh.clear()
            if not isinstance(error, (AuthoringError, ConfigurationConflict, ObjectConflict)):
                self._unavailable()
            raise
        with phase("commit_after_store"):
            previous_seq = self.state.publication_seq
            previous_producers = self.config.context_producers if self.config else ()
            if self.context_index and previous_producers != (
                config.context_producers if config else ()
            ):
                self.context_index.clear_registered()
            previous_contracts = self.state.tables["contract_state_current"]
            previously_needed_ha = self.requires_ha_snapshot
            self.state = state
            if registry_projection is not None:
                self._structures[id(registry_projection.config)] = registry_projection.structure
                if len(self._structures) > 4:
                    self._structures.pop(next(iter(self._structures)))
                self._cache_evaluation(state, registry_projection.evaluation)
                if (
                    registry_projection.reuse_deadlines
                    and self._deadlines is not None
                    and self._deadlines.revision[1] == state.epoch_id
                ):
                    self._deadlines.revision = (state.active_revision, state.epoch_id)
            self._hooks(slots.NEXT_DUE, "commit", self, state)
            if not self.requires_ha_snapshot:
                self.ha = self.bridge = "not_needed"
                self.bridge_subscriptions = 0
                self.first_snapshot = False
                self.dependency_connections.pop("ha", None)
            elif not previously_needed_ha:
                self.ha = self.bridge = "disconnected"
                self.first_snapshot = False
            self._commit_latches()
            self.persistence = True
            self.confirmed = True
            for source_id in self.pending_refresh:
                try:
                    self.refresh_requests.put_nowait((state.active_revision, source_id))
                except asyncio.QueueFull:
                    self.refresh_overflow += 1
                    LOGGER.warning("refresh_queue_overflow")
            self.pending_refresh.clear()
            self.commit_duration = self.clock.monotonic() - started
            if _measure_commit_load.get() if measure_load is None else measure_load:
                self.commit_samples.append(
                    (self.clock.monotonic(), (perf_counter() - measured_at) * 1000)
                )
                self._expire_commit_samples()
            self._plan_evaluation(changes=deadline_changes, evaluated_at=state._evaluated_at)
            state._evaluated_at = None
            self.service_jobs_changed.set()
            if catalog_changed:
                self._broadcast({"type": "catalog_changed"})
            for key in current_changes:
                envelope = state.peek("contract_state_current", key)
                if envelope is None:
                    continue
                previous_fields = dict.get(previous_contracts, key, {}).get("fields", {})
                for name, field in envelope["fields"].items():
                    old = previous_fields.get(name, {}).get("status")
                    if old != field["status"]:
                        LOGGER.info(
                            "quality_transition",
                            extra={
                                "contract_id": key,
                                "field": name,
                                "previous_status": old,
                                "status": field["status"],
                            },
                        )
            self.unannounced |= touched
            if resync:
                self.unannounced.clear()
                self._broadcast({"type": "resync_required", "reason": "epoch"})
            elif publication and state.publication_seq != previous_seq:
                delta = Delta(
                    type="delta",
                    publication_seq=state.publication_seq,
                    prev_seq=previous_seq,
                    epoch_id=state.epoch_id,
                    registry_revision=state.active_revision,
                    contracts=state.tables["contract_state_current"],
                )
                # A commit without a publication adds its contracts to the next delta.
                delta.touched = frozenset(self.unannounced)
                self.unannounced.clear()
                self._broadcast(delta)

    def _calendar_observations(
        self, state: State, config: RegistryConfig, origin: str, sources: set[str] | None = None
    ) -> set[str]:
        changed: set[str] = set()
        now = self.clock.now_utc()
        structure = self._structure(config)
        synthesized = structure.synthesized
        bindings = (
            synthesized.values()
            if sources is None
            else (synthesized[key] for key in sources if key in synthesized)
        )
        for binding in bindings:
            calendar = binding.adapter.calendar
            if calendar is not None:
                value, _ = project(calendar, now)
            else:
                source = structure.sources[binding.source_id]
                kind = structure.dependencies[source.dependency_id].kind
                if kind == "mqtt":
                    value = (
                        "ready"
                        if self.mqtt == "connected"
                        else "starting"
                        if self.mqtt == "connecting"
                        else "unavailable"
                        if self.mqtt in {"disconnected", "unavailable"}
                        else None
                    )
                else:
                    value = (
                        "ready"
                        if self.bridge == "connected" and self.ha == "connected"
                        else "starting"
                        if self.ha in {"starting", "stopping"}
                        else "unavailable"
                        if self.bridge == "unavailable"
                        else None
                    )
            old = state.tables["source_observation_current"].get(binding.binding_id)
            if old and old.get("value_raw") == value and old.get("observation_kind") != "restore":
                continue
            observation = Observation(
                source_id=binding.source_id,
                binding_id=binding.binding_id,
                adapter="scheduler" if calendar is not None else "connectivity",
                value_raw=value,
                device_time=now,
                received_at=now,
                observation_kind="snapshot" if origin in {"restore", "revision"} else "live_change",
                epoch_id=state.epoch_id,
                ingest_seq=int(old["ingest_seq"]) + 1 if old else 0,
                reference_version=2,
                registry_revision=state.active_revision,
                availability="available" if value is not None else "unknown",
            )
            self._remember_observation(state, observation)
            state.tables["source_observation_history"][observation.reference] = (
                observation.storage_document()
            )
            changed.add(binding.source_id)
        return changed

    def _due_roots(
        self, state: State, config: RegistryConfig, now: datetime, *, revision: int | None = None
    ) -> set[str] | None:
        index = self._deadlines
        if (
            index is None
            or index.revision
            != (state.active_revision if revision is None else revision, state.epoch_id)
            or now < self._deadline_clock
        ):
            return None
        due = index.due(now)
        if not due and self.next_evaluation is not None and self.next_evaluation <= now:
            return None
        roots = {key for kind, key in due if kind in {"source", "contract"}}
        bindings = self._structure(config).bindings
        for kind, key in due:
            if kind == "service":
                row = state.peek("service_state", key) or {}
                if bound := bindings.get(row.get("binding_id", "")):
                    roots.add(bound.source_id)
        return roots

    def _source_deadlines(
        self, config: RegistryConfig, key: str, now: datetime
    ) -> Iterator[datetime]:
        structure = self._structure(config)
        source = structure.sources[key]
        binding = structure.synthesized.get(key)
        if binding is not None and binding.adapter.calendar is not None:
            yield project(binding.adapter.calendar, now)[1]
        for measured in {key, source.freshness.liveness_source or key}:
            raw = self.state.peek(
                "source_observation_current", structure.by_source.get(measured, "")
            )
            if not raw:
                continue
            item = self._observation(raw)
            metadata = ((item.value_origin,) if item.value_origin else ()) + tuple(
                point.value_origin for point in item.forecast
            )
            for value in metadata:
                if value.valid_from:
                    yield value.valid_from
                if value.valid_until:
                    yield value.valid_until
                if value.issued_at and source.freshness.interval_s:
                    yield value.issued_at + timedelta(
                        seconds=source.freshness.interval_s, microseconds=1
                    )
            if stamp := item.measurement:
                yield stamp - timedelta(seconds=source.freshness.future_tolerance_s)
                if item.manual:
                    yield item.manual.valid_from
                    if item.manual.valid_until:
                        yield item.manual.valid_until
                if source.freshness.interval_s is not None:
                    yield stamp + timedelta(
                        seconds=source.freshness.interval_s,
                        microseconds=0 if item.adapter == "manual" else 1,
                    )

    def _deadline_values(
        self, owner: DeadlineOwner, config: RegistryConfig, now: datetime
    ) -> Iterable[datetime]:
        kind, key = owner
        if kind == "source":
            return self._source_deadlines(config, key, now)
        if kind == "service":
            return (
                at
                for hook in slots.NEXT_DUE.values()
                if hook.phase == "evaluation"
                for at in hook.handler(self.state, key)
            )
        if kind == "retention":
            return (self.next_retention,) if config.history_retention else ()
        structure = self._structure(config)
        position = structure.contract_rank.get(key)
        if position is None:
            return ()
        contract = structure.order[position]
        node = self.state.peek("node_state", key) or {}
        pace = self.paces.get(key)
        waiting = (pace.due,) if pace and pace.due else ()
        if held := hold_due(node):
            waiting = (*waiting, held)
        if waiting or node.get("clock_due"):
            self._clock_due_contracts.add(key)
        else:
            self._clock_due_contracts.discard(key)
        types = self._evaluation_plan(self.state, config).types
        callback = types.get(contract.type_id, contract.type_version).next_due
        if callback and contract.enabled:
            try:
                if at := callback(contract.parameters, node, now):
                    return (at, *waiting)
            except ValueError, TypeError, KeyError, AttributeError:
                # A scheduling hint must not undo a durable publication.
                pass
        return waiting

    @timed_sync
    def _plan_evaluation(
        self,
        *,
        changes: Mapping[str, set[str]] | None = None,
        evaluated_at: datetime | None = None,
    ) -> None:
        now, config = self.clock.now_utc(), self.config
        through = evaluated_at if evaluated_at is not None else now
        index = self._deadlines
        if index is not None:
            index.cancel_alarm()
        revision = (self.state.active_revision, self.state.epoch_id)
        if config is not None:
            structure = self._structure(config)
            if (
                index is None
                or index.revision != revision
                or now < self._deadline_clock
                or (changes is None and evaluated_at is None)
            ):
                index = self._deadlines = EvaluationDeadlines(revision)
                self._clock_due_contracts.clear()
                owners = (
                    {("source", key) for key in structure.sources}
                    | {("contract", key) for key in structure.contract_rank}
                    | {("service", key) for key in self.state.tables["service_state"]}
                )
            else:
                owners = index.due(evaluated_at) if evaluated_at is not None else set()
                owners.update(self.deadline_hints)
                if changes is not None:
                    owners.update(("contract", key) for key in changes.get("node_state", ()))
                    owners.update(("service", key) for key in changes.get("service_state", ()))
                    for key in changes.get("source_observation_current", ()):
                        binding = structure.bindings.get(key)
                        if binding is not None:
                            owners.update(
                                ("source", key) for key in structure.measured_by[binding.source_id]
                            )
            owners.add(("retention", "history"))
            self.deadline_hints.clear()
            for owner in [o for o in owners if o[0] == "source" and o[1] not in structure.sources]:
                # A deleted source leaves no deadline behind.
                owners.discard(owner)
                index.replace(owner, (), through)
            for owner in owners:
                index.replace(owner, self._deadline_values(owner, config, through), through)
            self.next_evaluation = index.next()
        else:
            self._deadlines = None
            self.next_evaluation = None
        self._deadline_clock = now
        if self.evaluation_alarm:
            self.evaluation_alarm.cancel()
        if (
            self.next_evaluation
            and config
            and (
                structure.scheduled_alarms
                or self.state.tables["service_state"]
                or self._clock_due_contracts
            )
        ):
            assert index is not None
            self.evaluation_alarm = self.clock.call_at_utc(
                self.next_evaluation, index.alarm(self.tick)
            )

    def snapshot(self, contracts: list[str] | None = None) -> dict[str, Any]:
        items = self.state.tables["contract_state_current"]
        selected = set(contracts) if contracts is not None else None
        return {
            "type": "snapshot",
            "publication_seq": self.state.publication_seq,
            "epoch_id": self.state.epoch_id,
            "registry_revision": self.state.active_revision,
            "publication_confirmed": self.confirmed,
            "contracts": {k: v for k, v in dict.items(items) if selected is None or k in selected},
        }

    def subscribe(self, max_queue: int | None = None) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(
            self.operations.subscriber_queue_size if max_queue is None else max_queue
        )
        self.subscribers.add(queue)
        return queue

    def _broadcast(self, event: dict[str, Any]) -> None:
        for queue in self.subscribers:
            if queue.full():
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait({"type": "resync_required", "reason": "slow_subscriber"})
            else:
                queue.put_nowait(event)

    async def stop(self) -> None:
        if self.stopping:
            return
        self.stopping = True
        if self.catalog_alarm:
            self.catalog_alarm.cancel()
        for run in self.title_sync_plans.values():
            run["_cancelled"] = True
            if reading := run.get("_reading"):
                reading.cancel()
        self.title_sync_plans.clear()
        await self.queue.join()
        self.observation_timings.flush()
        self._broadcast({"type": "going_away"})
        if self.persistence and self.state.epoch_id in self.state.tables["runtime_epoch"]:
            state = self.state.clone()
            if self.config:
                for contract in self.config.contracts:
                    self._dispose(
                        contract, state.tables["node_state"].get(contract.contract_id, {}), state
                    )
            state.tables["runtime_epoch"][state.epoch_id]["ended_at"] = (
                self.clock.now_utc().isoformat()
            )
            try:
                await self._commit(state)
            except Exception as error:
                # The epoch stays open, so the next start records the gap. Keep shutting down.
                LOGGER.warning("epoch_end_not_stored", extra=failure_details(error))
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
