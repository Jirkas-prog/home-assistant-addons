"""Short-lived, per-operation byte counters for the Ingress job view."""
from __future__ import annotations

from collections import deque
from math import ceil
import time


class PhaseProgress:
    """Keep normal log calls and high-frequency byte samples separate."""

    def __init__(self, report):
        self.report = report
        self._basis = None
        self._next = 0

    def __call__(self, message, percent=None, status="running"):
        self.report(message, percent, status, None)

    def measure(self, basis, done, total=None, remaining=None):
        # A gzip read or local transfer can report thousands of blocks per second.
        now = time.monotonic()
        if basis != "processed" and basis == self._basis and now < self._next and done != total:
            return
        self._basis = basis
        self._next = now + 1
        self.report(None, None, "running", (basis, done, total, remaining))


class PhaseMetrics:
    """Called under the controller lock. No paths, file lists or disk access."""

    def __init__(self, key, now):
        self.started = now
        self.basis = "processed" if key == "data" else "archive"
        self.points = deque(maxlen=64)
        self.done = self.total = self.remaining = None
        if key == "data":
            self.record(("processed", 0, None, None), now)

    def record(self, sample, now):
        basis, done, total, remaining = sample
        if basis != self.basis or self.done is None or done < self.done:
            self.points.clear()
            self.total = None
            self.changed = now
        if self.done != done:
            self.changed = now
        if basis == "processed":
            # Restic 0.20.0 computes seconds_remaining only after scanFinished.
            # Earlier totals and percent_done can change even after reaching 100%.
            if remaining is None and total != self.total:
                total = None
        self.basis, self.done = basis, done
        self.total = total if total and total >= done else None
        self.remaining = remaining if self.total else None
        self.points.append((now, done))
        while len(self.points) > 1 and self.points[0][0] < now - 30:
            self.points.popleft()

    def percent(self):
        return min(99, 100 * self.done / self.total) if self.total else None

    def snapshot(self, now, *, status="running"):
        rate = eta = None
        stalled = False
        if self.points:
            start, initial = self.points[0]
            duration = self.points[-1][0] - start
            stalled = self.done > 0 and now - self.changed >= 15
            if stalled:
                rate = 0
            elif duration >= 2 and self.done > initial:
                rate = (self.done - initial) / duration
        if status != "running":
            reason = None
        elif self.total and self.done == self.total:
            reason = "finalizing"
        elif stalled:
            reason = "stalled"
        elif not self.total:
            reason = "scanning" if self.basis == "processed" else "unknown_total"
        elif not rate:
            reason = "sampling"
        else:
            reason = None
            eta = self.remaining or ceil((self.total - self.done) / rate)
        return dict(basis=self.basis, elapsed_seconds=int(now - self.started),
                    bytes_done=self.done, total_bytes=self.total,
                    bytes_per_second=rate, eta_seconds=eta, eta_reason=reason)
