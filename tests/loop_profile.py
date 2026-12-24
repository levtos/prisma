"""Which code held the event loop: every delay with the frames that ran during it."""

import gc
import sys
import threading
from collections import Counter
from time import perf_counter

STEP_S = 0.005


def _place(frame) -> str:
    """The innermost frame and the two innermost ones of this project."""
    names = []
    inner = f"{frame.f_code.co_filename.replace(chr(92), '/').rsplit('/', 1)[-1]}:{frame.f_code.co_name}"
    while frame is not None and len(names) < 3:
        module = frame.f_globals.get("__name__", "")
        if module.startswith("core_contracts."):
            names.append(
                f"{module.removeprefix('core_contracts.')}.{frame.f_code.co_name}:{frame.f_lineno}"
            )
        frame = frame.f_back
    return " < ".join([inner, *names])


class LoopProfile:
    """Sample all threads from a side thread; ``delayed`` marks a late heartbeat of the loop."""

    def __init__(self) -> None:
        self.loop_thread = threading.get_ident()
        self.samples: list[tuple[float, str]] = []
        self.pauses: list[tuple[float, float]] = []
        self.delays: list[tuple[float, float]] = []
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self._sample, daemon=True)

    def __enter__(self) -> LoopProfile:
        gc.callbacks.append(self._collected)
        self.thread.start()
        return self

    def __exit__(self, *_) -> None:
        self.stopped.set()
        self.thread.join()
        gc.callbacks.remove(self._collected)

    def _collected(self, phase, info) -> None:
        if phase == "start":
            self.gc_started = perf_counter()
        else:
            self.pauses.append((self.gc_started, perf_counter()))

    def _sample(self) -> None:
        own = threading.get_ident()
        while not self.stopped.wait(STEP_S):
            now = perf_counter()
            for thread, frame in sys._current_frames().items():
                if thread != own:
                    kind = "loop" if thread == self.loop_thread else "thread"
                    self.samples.append((now, f"{kind} {_place(frame)}"))

    def delayed(self, started: float, ended: float) -> None:
        self.delays.append((started, ended))

    def clear(self) -> None:
        self.samples.clear()
        self.pauses.clear()
        self.delays.clear()

    def report(self, longest: int = 6) -> list[str]:
        lines = []
        for started, ended in sorted(self.delays, key=lambda row: row[0] - row[1])[:longest]:
            seen = Counter(place for at, place in self.samples if started <= at <= ended)
            collected = sum(
                max(0, min(ended, last) - max(started, first)) for first, last in self.pauses
            )
            lines.append(f"{1000 * (ended - started):.0f} ms, gc {1000 * collected:.0f} ms")
            lines += [f"    {count}x {place}" for place, count in seen.most_common(5)]
        return lines
