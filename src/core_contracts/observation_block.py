"""Sequential evaluation in a private fork; one durable publication per block."""

import asyncio
import logging
from collections import ChainMap, deque
from collections.abc import Mapping
from time import perf_counter

from . import slots
from .errors import failure_details
from .evidence import Observation
from .object_storage import ObjectKey, ObjectWrite
from .operation_timing import Timing, current, phase
from .pacing import Pace
from .persistence import DATABASE_LOST, State
from .runtime import LatchTransaction, RegistryProjection, Runtime, Work

LOGGER = logging.getLogger(__name__)


class IngestQueue(asyncio.Queue[Work]):
    """A soft bound for coalescible state; protected events keep FIFO order."""

    _queue: deque[Work]
    ordered_put = False
    TRUTH_OPERATIONS = frozenset(
        {
            "observation",
            "snapshot",
            "snapshot_complete",
            "tick",
            "catalog_tick",
            "recover",
            "gap",
            "bridge_state",
            "mqtt_state",
            "command",
            "manual_source_enter",
            "manual_restart",
            "context_register",
            "engine_context_register",
            "service_claim",
            "service_complete",
            "legacy_refresh_prepare",
        }
    )

    def __init__(self, maxsize: int = 0) -> None:
        super().__init__(maxsize)
        self.truth_queued: deque[float] = deque()
        self.ha_queued: deque[float] = deque()

    @staticmethod
    def ha_truth(item: Work) -> bool:
        return item.operation in {"snapshot", "snapshot_complete"} or (
            item.operation == "observation"
            and isinstance(item.payload, Observation)
            and item.payload.adapter.startswith("ha_")
        )

    def _put(self, item: Work) -> None:
        # A queued alarm is a barrier for later instants only. Never move an
        # input across a command, activation or another input.
        tail = self._queue[-1] if self._queue else None
        if (
            tail
            and tail.due_at
            and item.operation == "observation"
            and item.payload.received_at == tail.due_at
        ):
            self._queue.insert(len(self._queue) - 1, item)
            self.truth_queued.insert(len(self.truth_queued) - 1, item.queued_at)
        else:
            super()._put(item)
            if item.operation in self.TRUTH_OPERATIONS:
                self.truth_queued.append(item.queued_at)
        if self.ha_truth(item):
            self.ha_queued.append(item.queued_at)

    def _get(self) -> Work:
        item = super()._get()
        if item.operation in self.TRUTH_OPERATIONS:
            self.truth_queued.popleft()
        if self.ha_truth(item):
            self.ha_queued.popleft()
        return item

    def full(self) -> bool:
        return False if self.ordered_put else super().full()

    def put_event(self, work: Work) -> None:
        self.ordered_put = True
        try:
            self.put_nowait(work)
        finally:
            self.ordered_put = False


class BlockRuntime(Runtime):
    _block_latches: LatchTransaction

    def _evaluation_latches(self) -> LatchTransaction:
        return self._block_latches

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
        if (
            object_versions is not None
            or object_write is not None
            or registry_projection is not None
        ):
            raise RuntimeError("observation_object_commit_requires_writer")
        self.state = state
        self._commit_latches()
        self._block_refresh.update(self.pending_refresh)
        self._block_changed = True


async def process_block(runtime: Runtime, first: Work) -> None:
    fork_started = perf_counter()
    worker = BlockRuntime.__new__(BlockRuntime)
    worker.__dict__ = runtime.__dict__.copy()
    worker.__dict__.pop("process", None)
    worker.state = runtime.state.live_clone()
    worker._block_latches = LatchTransaction(runtime.latches)
    observations = ChainMap({}, runtime._observation_models)
    fields = ChainMap({}, runtime._field_models)
    worker._observation_models = observations
    worker._field_models = fields
    paces: ChainMap[str, Pace] = ChainMap({}, runtime.paces)
    worker.paces = paces
    worker.pending_latches = None
    worker.pending_refresh = set()
    worker._block_refresh = set()
    worker._block_changed = False
    worker._block_active = True
    works: list[Work] = []
    work = first
    started = perf_counter()
    timing = Timing(asyncio.current_task(), phases_ms={"fork": (started - fork_started) * 1000})
    token = current.set(timing)
    deadline = started + runtime.operations.observation_block_window_s
    error: Exception | None = None
    try:
        while True:
            works.append(work)
            if IngestQueue.ha_truth(work) and runtime.active_truth_since is None:
                runtime.active_truth_since = work.queued_at
            await worker.process("observation", worker.queued_observation(work))
            if (
                len(works) >= runtime.operations.observation_block_size
                or perf_counter() >= deadline
            ):
                break
            # Drain queued observations in order, but never wait for a future
            # arrival when this block can already be made durable.
            try:
                work = runtime.queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            if work.operation != "observation":
                runtime._next_work = work
                break
        if worker._block_changed:
            runtime.pending_latches = worker._block_latches
            runtime.pending_refresh = worker._block_refresh
            runtime.pending_paces = worker.state, dict(paces.maps[0])
            previous_sequence = runtime.state.publication_seq
            await runtime._commit(worker.state, publication=True, measure_load=True)
            if (
                runtime.state.publication_seq != previous_sequence
                and "contract_projection" in runtime.bridge_features
                and runtime.bridge == "connected"
                and not runtime.projection_paused
            ):
                observed = [
                    item.queued_at
                    for item in works
                    if item.payload.adapter == "ha_state"
                    and item.payload.observation_kind in {"live_change", "report"}
                ]
                if observed:
                    runtime.truth_latency.publish(runtime.state.publication_seq, min(observed))
            runtime._observation_models.update(observations.maps[0])
            runtime._field_models.update(fields.maps[0])
        if runtime.sleep_upgrade == "waiting":
            await slots.CONFIGURATION["sleep_upgrade"](runtime, False)
        runtime.evaluation_stats = worker.evaluation_stats
        runtime.evaluation_copies = worker.evaluation_copies
    except asyncio.CancelledError:
        error = RuntimeError("observation_block_interrupted")
        runtime.pending_latches = None
        runtime.pending_refresh.clear()
        raise
    except Exception as caught:
        error = caught
        runtime.pending_latches = None
        runtime.pending_refresh.clear()
        # A report block reaches nothing but the database.
        if isinstance(caught, (*DATABASE_LOST, OSError)) and runtime.persistence:
            runtime._unavailable()
        if not runtime.persistence:
            for item in works:
                if item.future is None:
                    runtime._buffer_outage(item.payload)
        LOGGER.warning("observation_block_failed", extra=failure_details(caught))
    finally:
        if (
            runtime.overflow
            and runtime.queue.empty()
            and runtime._next_work is None
            and runtime.persistence
        ):
            try:
                with phase("overflow"):
                    await runtime._drain_overflow()
            except Exception as caught:
                error = error or caught
                LOGGER.warning("buffer_drain_failed", extra=failure_details(caught))
        finished = perf_counter()
        writer_ms = (finished - fork_started) * 1000
        runtime.truth_timings.record("observation_block", timing, writer_ms)
        for item in works:
            if item.future is not None and not item.future.done():
                if error is None:
                    item.future.set_result(None)
                else:
                    item.future.set_exception(error)
            runtime.observation_timings.add(
                max(0, started - item.queued_at) * 1000, (finished - started) * 1000
            )
            runtime.queue.task_done()
        LOGGER.debug(
            "operation_timing",
            extra={
                "operation": "observation_block",
                "count": len(works),
                "run_ms": (finished - started) * 1000,
                "writer_ms": writer_ms,
                "unassigned_ms": max(0.0, writer_ms - timing.accounted_ms()),
                "db_calls": timing.db_calls,
                "db_ms": timing.db_ms,
                "phases_ms": timing.phases_ms,
            },
        )
        current.reset(token)
