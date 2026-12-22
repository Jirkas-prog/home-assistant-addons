"""Short-lived, per-operation byte and file counters for the Ingress job view."""
from __future__ import annotations

from collections import deque
from math import ceil
import time


def _file_counts(done, total):
    return type(done) is int and type(total) is int and 0 <= done <= total


class PhaseProgress:
    """Keep normal log calls and high-frequency byte samples separate."""

    def __init__(self, report):
        self.report = report
        self._basis = None
        self._next = 0

    def __call__(self, message, percent=None, status="running"):
        self.report(message, percent, status, None)

    def measure(self, basis, done, total=None, remaining=None, *, force=False,
                files_done=None, total_files=None):
        # A gzip read or local transfer can report thousands of blocks per second.
        now = time.monotonic()
        counted = _file_counts(files_done, total_files)
        finished = done == total and (not counted or files_done == total_files)
        # A run of empty files reaches the byte total before the first file.
        if (not force and not finished and (basis != "processed" or counted)
                and basis == self._basis and now < self._next):
            return
        self._basis = basis
        self._next = now + 1
        sample = (basis, done, total, remaining)
        if counted:
            sample += (files_done, total_files)
        self.report(None, None, "running", sample)


class OperationProgress:
    """Track one restore or one verification target without storing file names."""

    def __init__(self, report, **context):
        self._emit = PhaseProgress(lambda _m, _p, _s, sample: report(context, sample))
        self.size = self.count = None
        self.done = self.files = 0
        self._reading = None
        self._send(force=True)

    def start(self, size, count):
        self.size, self.count = size, count
        self._send(force=True)

    def _send(self, force=False):
        self._emit.measure("operation", self.done, self.size, force=force,
                           files_done=self.files, total_files=self.count)

    def advance(self, size):
        self.done += size
        self._send()

    def complete(self):
        # A file is counted only after its content and metadata have passed.
        self.files += 1
        self._reading = None
        self._send()

    def readback(self, offset):
        # Switching the rate basis for each tiny file would bypass throttling
        # and continually reset the sampling window.
        now = time.monotonic()
        if self._reading is None:
            self._reading = now
        if now - self._reading >= 1:
            self._emit.measure("rescue_verify", offset)


class PhaseMetrics:
    """Called under the controller lock. No paths, file lists or disk access."""

    def __init__(self, key, now):
        self.started = now
        self.basis = "processed" if key == "data" else "archive"
        self.points = deque(maxlen=64)
        self.done = self.total = self.remaining = None
        self.files_done = self.total_files = None
        self.verification = None
        if key == "data":
            self.record(("processed", 0, None, None), now)

    def record(self, sample, now):
        basis, done, total, remaining = sample[:4]
        if basis == "rescue_verify":
            # Read-back speed is useful for large files, but these bytes were
            # already counted when written. Keep the transfer counters intact.
            if self.verification is None:
                self.verification = PhaseMetrics("archive", now)
            self.verification.record(("verify", done, None, None), now)
            return
        files_done, total_files = sample[4:] if len(sample) == 6 else (None, None)
        if not _file_counts(files_done, total_files):
            files_done = total_files = None
        if self.verification is not None:
            # Time spent checking the file was not a stalled write.
            self.changed = now
            self.verification = None
        if basis != self.basis or self.done is None or done < self.done:
            self.points.clear()
            self.total = None
            self.changed = now
        if self.done != done or self.files_done != files_done:
            self.changed = now
        if basis == "processed" and total_files is None:
            # Discovery totals may change until the scan is complete.
            if remaining is None and total != self.total:
                total = None
        self.basis, self.done = basis, done
        self.files_done, self.total_files = files_done, total_files
        self.total = total if total is not None and total >= done else None
        self.remaining = remaining if self.total else None
        self.points.append((now, done))
        while len(self.points) > 1 and self.points[0][0] < now - 30:
            self.points.popleft()

    def percent(self):
        if self.total:
            return min(99, 100 * self.done / self.total)
        if self.total == 0 and self.total_files:
            return min(99, 100 * self.files_done / self.total_files)
        return None

    def snapshot(self, now, *, status="running"):
        if self.verification is not None and status == "running":
            reading = self.verification.snapshot(now)
            reason = "stalled" if reading["eta_reason"] == "stalled" else "verifying"
            return dict(basis="verify", elapsed_seconds=int(now - self.started),
                        bytes_done=self.done, total_bytes=self.total,
                        files_done=self.files_done, total_files=self.total_files,
                        bytes_per_second=reading["bytes_per_second"], eta_seconds=None, eta_reason=reason)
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
        elif self.total is not None and self.done == self.total:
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
                    files_done=self.files_done, total_files=self.total_files,
                    bytes_per_second=rate, eta_seconds=eta, eta_reason=reason)
