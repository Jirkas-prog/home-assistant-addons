"""Retention for verified pairs of a Home Assistant archive and a Restic snapshot.

The caller supplies complete, tracked pairs only. It must gate normal cleanup on
backup success and verify the mounted disk and pair ownership in the callbacks.
No paths are discovered or deleted here.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Generation:
    """One pair, dated in the configured local time zone."""

    id: str
    time: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("A generation must have a nonempty ID")
        if not isinstance(self.time, datetime) or self.time.utcoffset() is None:
            raise ValueError("A generation must have a timezone-aware timestamp")


def _oldest_first(generations: list[Generation]) -> list[Generation]:
    pairs = list(generations)
    if any(not isinstance(pair, Generation) for pair in pairs):
        raise ValueError("Expected complete generations")
    if len({pair.id for pair in pairs}) != len(pairs):
        raise ValueError("Duplicate generation ID")
    # UTC correctly orders the two occurrences of a clock time at DST fallback.
    # IDs break exact ties independently of directory enumeration order.
    return sorted(pairs, key=lambda pair: (pair.time.astimezone(timezone.utc), pair.id))


def normal_removals(generations: list[Generation]) -> list[Generation]:
    """Keep the newest pair on each of 7 distinct local days and 4 ISO weeks.

    Only days and weeks with backups count. A pair may satisfy both rules.
    Return the other pairs oldest first, leaving the input unchanged.
    """
    days, weeks = set(), set()
    removals = []
    for pair in reversed(_oldest_first(generations)):
        day = pair.time.date()
        week = day.isocalendar()[:2]
        daily = len(days) < 7 and day not in days
        weekly = len(weeks) < 4 and week not in weeks
        if daily:
            days.add(day)
        if weekly:
            weeks.add(week)
        if not (daily or weekly):
            removals.append(pair)
    return removals[::-1]


def _checked_bytes(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("Byte counts must be nonnegative integers")
    return value


def make_room(
    generations: list[Generation],
    free_bytes: Callable[[], int],
    required_bytes: int,
    remove: Callable[[Generation], None],
) -> list[Generation]:
    """Under space pressure, remove oldest pairs until the full reserve fits.

    Include any working space in required_bytes. The callbacks must raise on
    failure. The remove callback must finish reclaiming space before returning.
    Measure again after every removal because deduplicated sizes aren't additive.
    If capacity remains insufficient, earlier removals stand and the newest
    completed pair is still protected.
    """
    pairs = _oldest_first(generations)
    target = _checked_bytes(required_bytes)
    available = _checked_bytes(free_bytes())
    removed = []
    for pair in pairs[:-1]:
        if available >= target:
            break
        remove(pair)
        removed.append(pair)
        available = _checked_bytes(free_bytes())
    if available < target:
        raise RuntimeError(
            f"Insufficient space: {available} bytes free, {target} bytes required. "
            "No more generations can safely be removed."
        )
    return removed
