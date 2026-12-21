"""Revision-local evaluation deadlines keyed by the data that owns them."""

from collections.abc import Callable, Iterable
from datetime import datetime
from heapq import heapify, heappop, heappush

DeadlineOwner = tuple[str, str]


class EvaluationDeadlines:
    def __init__(self, revision: tuple[int, str]) -> None:
        self.revision = revision
        self._alarm_generation = 0
        self._times: dict[DeadlineOwner, datetime] = {}
        self._heap: list[tuple[datetime, DeadlineOwner]] = []

    def alarm(self, callback: Callable[[], None]) -> Callable[[], None]:
        """A cancelled callback may already be queued, even at the same instant."""
        self._alarm_generation += 1
        generation = self._alarm_generation

        def fire() -> None:
            if generation == self._alarm_generation:
                self._alarm_generation += 1
                callback()

        return fire

    def cancel_alarm(self) -> None:
        self._alarm_generation += 1

    def replace(
        self, owner: DeadlineOwner, candidates: Iterable[datetime], after: datetime
    ) -> None:
        at = min((candidate for candidate in candidates if candidate > after), default=None)
        if at == self._times.get(owner):
            return
        if at is None:
            self._times.pop(owner, None)
        else:
            self._times[owner] = at
            heappush(self._heap, (at, owner))
        if len(self._heap) > 2 * len(self._times) + 64:
            self._heap = [(when, key) for key, when in self._times.items()]
            heapify(self._heap)

    def next(self) -> datetime | None:
        while self._heap:
            at, owner = self._heap[0]
            if self._times.get(owner) == at:
                return at
            heappop(self._heap)
        return None

    def due(self, now: datetime) -> set[DeadlineOwner]:
        """Read due keys without consuming them before a successful commit."""
        owners: set[DeadlineOwner] = set()
        pending = [0] if self._heap else []
        while pending:
            index = pending.pop()
            at, owner = self._heap[index]
            if at > now:
                continue
            if self._times.get(owner) == at:
                owners.add(owner)
            for child in (index * 2 + 1, index * 2 + 2):
                if child < len(self._heap):
                    pending.append(child)
        return owners
