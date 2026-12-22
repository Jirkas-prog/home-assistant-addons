"""Retention for verified pairs of a Home Assistant archive and a file generation.

The caller supplies complete, tracked pairs only. It must gate normal cleanup on
backup success and verify the mounted disk and pair ownership in the callbacks.
No paths are discovered or deleted here.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

DEFAULT_DAILY = 7
DEFAULT_WEEKLY = 4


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


def validate_retention(keep_daily: int, keep_weekly: int) -> None:
    if type(keep_daily) is not int or not 1 <= keep_daily <= 365:
        raise ValueError("Daily retention must be between 1 and 365.")
    if type(keep_weekly) is not int or not 0 <= keep_weekly <= 104:
        raise ValueError("Weekly retention must be between 0 and 104.")


def normal_removals(generations: list[Generation], *, keep_daily: int = DEFAULT_DAILY,
                    keep_weekly: int = DEFAULT_WEEKLY) -> list[Generation]:
    """Keep the newest pair per local day and ISO week up to the configured counts.

    Only days and weeks with backups count. A pair may satisfy both rules.
    Return the other pairs oldest first, leaving the input unchanged.
    """
    validate_retention(keep_daily, keep_weekly)
    days, weeks = set(), set()
    removals = []
    for pair in reversed(_oldest_first(generations)):
        day = pair.time.date()
        week = day.isocalendar()[:2]
        daily = len(days) < keep_daily and day not in days
        weekly = len(weeks) < keep_weekly and week not in weeks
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
    Measure again after every removal because several days can reference one file.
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
