"""Per-reader half-life regression fitted in event-time order, in memory only."""
from collections import defaultdict, deque
from dataclasses import dataclass, field
import math

DAY = 86_400_000
HOUR = DAY // 24
SESSION = 6 * HOUR
# Minimum intervals in the Android reader for a miss and 1–5 consecutive successes.
INTERVALS = (1, 1, 3, 7, 14, 30)
LOG_TWO = math.log(2)


@dataclass
class Trace:
    last: int = 0
    streak: int = 0
    outcomes: deque = field(default_factory=lambda: deque(maxlen=3))


class Memory:
    """Build from one account's accessible cards. Visits are never training labels."""

    def __init__(self):
        self.traces = {}
        self.reader = 0.
        self.subject = defaultdict(float)
        self.samples = 0

    def half_life(self, topic, streak):
        # The initial chance at the reader's minimum interval is 2 ** -0.5.
        adjustment = self.reader + self.subject.get(topic, 0.)
        return 2 * INTERVALS[streak] * math.exp(adjustment)

    def estimate(self, topic, streak, days):
        return 2 ** (-days / self.half_life(topic, streak))

    def observe(self, article, topic, ts, outcome):
        trace = self.traces.setdefault(article, Trace())
        if trace.outcomes:
            # Score the gap using the state *before* the new answer. The first
            # attempt establishes an anchor, and cannot train a forgetting rate.
            days = (ts - trace.last) / DAY
            if days >= SESSION / DAY:
                x = LOG_TWO * days / self.half_life(topic, trace.streak)
                # Bernoulli log likelihood gradient with respect to log half-life.
                # Clipping bounds the influence of a lucky answer after a long gap.
                gradient = min(2., x) if outcome == "yes" else -x / math.expm1(x)
                self.reader = max(-0.7, min(0.7, 0.98 * self.reader + 0.10 * gradient))
                local = self.subject[topic]
                self.subject[topic] = max(-0.5, min(0.5, 0.96 * local + 0.08 * gradient))
                self.samples += 1
        trace.outcomes.append(outcome)
        trace.last = ts
        trace.streak = min(trace.streak + 1, len(INTERVALS) - 1) if outcome == "yes" else 0

    def review_priority(self, article, topic, now):
        trace = self.traces.get(article)
        if trace is None:
            return 0.
        days = (now - trace.last) / DAY
        if days < INTERVALS[trace.streak]:
            return 0.
        chance = self.estimate(topic, trace.streak, days)
        # Revisit a miss as soon as the reader can try again. A well remembered
        # card can wait, but never postpone it beyond twice the base interval.
        # A single unusual answer must not defer an entire library. Require
        # several spaced observations and a margin above the initial estimate.
        if (trace.streak and self.samples >= 4 and chance > 0.76
                and days < 2 * INTERVALS[trace.streak]):
            return 0.
        return 1. - chance + (0.25 if not trace.streak else 0.)


def train(topics, recalls):
    """Collapse corrections before fitting so a superseded tap leaves no weight."""
    latest, sessions = {}, []
    for ts, i, value in recalls:
        previous = latest.get(i)
        if previous is not None and ts - sessions[previous][0] < SESSION:
            sessions[previous] = (ts, i, value)
        else:
            latest[i] = len(sessions)
            sessions.append((ts, i, value))
    # A correction can move a session past another article's attempt.
    memory = Memory()
    for ts, i, value in sorted(sessions, key=lambda row: row[0]):
        memory.observe(i, topics[i], ts, value)
    return memory
