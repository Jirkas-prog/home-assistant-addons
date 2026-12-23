"""Compare ranking policies on the same starter cards and synthetic clock.

Run with Python 3.9+ from any directory. Point --baseline at a trusted 1.2.0
ranking.py and leave its metadata.py beside it. With no arguments this runs
only the installed candidate. Its probability forecasts are scored separately
against the untrained model. No accounts, network, or event database are used.

For the historical 24-card benchmark pass its archived default-feed.json with
--feed. Compare ranks and losses only on the same feed hash. Both policies
always see identical cards, regardless of which release supplied the feed.

Example: python -B tests/evaluate_install_knowledge_memory.py --baseline ../previous/ranking.py
"""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from itertools import combinations, groupby, product
import json
from pathlib import Path
from random import Random
import runpy
from statistics import mean, median
import sys
import unicodedata


APP = Path(__file__).resolve().parents[1] / "install_knowledge"
NOW = 1_767_225_600_000  # 2026-01-01 00:00:00 UTC
MINUTE = 60_000
DAY = 1440 * MINUTE
SEED = 20260101
PROFILES = 60  # Per retention scenario
MIN_GAPS = (1, 1, 3, 7, 14, 30)  # Android review schedule in days


def starter(raw):
    # Match the single "starter" grant and the public IDs produced by Accounts.cards.
    cards = json.loads(raw)["articles"]
    for card in cards:
        card["folder"] = "starter"
        card["id"] = "starter." + sha256(card["id"].encode()).hexdigest()[:32]
    if len(cards) < 24 or len({c["id"] for c in cards}) != len(cards):
        raise ValueError("This benchmark requires at least 24 cards and unique IDs")
    return cards


def action(card, ts, kind="visit", tag=""):
    return dict(article=card, scope="account", ts=ts, kind=kind, tag=tag)


def response(card, ts, answer, kind="recall"):
    return [action(card, ts - 30_000), action(card, ts, kind, answer)]


def cold_start(cards, order):
    def canonical(text):
        return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

    teachers = defaultdict(set)
    topics = {}
    for card in cards:
        topics[card["id"]] = card["topic"]
        for term in card["learning"]["concepts"]:
            teachers[canonical(term)].add(card["id"])
    pairs = {(teacher, card["id"]) for card in cards
             for term in card["learning"]["prerequisites"]
             for teacher in teachers[canonical(term)]}
    if not pairs:
        raise ValueError("Expected links between learning objectives and prerequisites")
    sequence = order([])
    if sequence != order([]):
        raise ValueError("Identical cold starts produced different orders")
    subjects = [topics[i] for i in sequence]
    return {
        "Cold / distinct topics in first 12": len(set(subjects[:12])),
        "Cold / longest same-topic run": max(len(list(g)) for _, g in groupby(subjects)),
        f"Cold / prerequisite placed first (of {len(pairs)})":
            sum(sequence.index(a) < sequence.index(b) for a, b in pairs),
    }


def memory(ids, order):
    # Each card takes a turn as the only visited item. All others are unseen.
    # A third consecutive success follows gaps of one and three days. Its next
    # scheduled review is seven days away, so two days is a negative control.
    scenarios = {
        "Miss 5 min ago": [(5 * MINUTE, "no")],
        "Miss 24 h ago": [(DAY, "no")],
        "Miss 48 h ago": [(2 * DAY, "no")],
        "Third success 48 h ago": [(6 * DAY, "yes"), (5 * DAY, "yes"), (2 * DAY, "yes")],
        "Miss 48 h ago, success 5 min ago": [(2 * DAY, "no"), (5 * MINUTE, "yes")],
    }
    scores = {}
    for label, timeline in scenarios.items():
        positions = []
        for target in ids:
            events = [event for age, answer in timeline
                      for event in response(target, NOW - age, answer)]
            positions.append(1 + order(events).index(target))
        scores[label + " / median rank"] = median(positions)
        scores[f"{label} / top 5 (of {len(ids)})"] = sum(p <= 5 for p in positions)

    # Roll a six-card window through the starter order. Each card appears in
    # each slot once, alternating between one- and two-day-old failures.
    reviews = []
    for i in range(len(ids)):
        failed = (ids[i:] + ids[:i])[:6]
        events = [e for j, target in enumerate(failed)
                  for e in response(target, NOW - (1 + j % 2) * DAY - j * MINUTE, "no")]
        reviews.append(len(set(order(events)[:6]) & set(failed)))
    mixed = f"6 misses, {len(ids) - 6} unseen"
    scores[mixed + " / mean misses in first 6"] = mean(reviews)
    scores[mixed + " / mean unseen in first 6"] = 6 - mean(reviews)
    return scores


def earlier_history(ids, order):
    # Paired counterfactual. Only the second of five answers on a separate
    # card changes. The final three answers, streak, dates and visits agree.
    # The reader recently reopened that card, without submitting a new answer.
    # Probe the first successful recall on each target at one and two days.
    scores = {}
    for days in (1, 2):
        for earlier in ("no", "yes"):
            hits = 0
            for i, target in enumerate(ids):
                other = ids[(i + 1) % len(ids)]
                answers = ("no", earlier, "no", "yes", "yes")
                history = [e for j, answer in enumerate(answers)
                           for e in response(other, NOW - (45 - j) * DAY, answer)]
                history.extend(response(target, NOW - days * DAY, "yes"))
                history.append(action(other, NOW - 5 * MINUTE))
                hits += target in order(history)[:5]
            label = f"Older {earlier} on other card / target top 5 at {24 * days} h (of {len(ids)})"
            scores[label] = hits
    return scores


def full_deck(ids, order):
    # All cards have visits. Rotate the last-read item rather than assuming
    # the original first card is representative of the entire collection.
    history = [action(i, NOW - 7 * DAY + j * 2 * MINUTE) for j, i in enumerate(ids)]
    positions = [1 + order(history + [action(i, NOW - 5 * MINUTE)]).index(i) for i in ids]
    scores = {
        "Revisited 5 min ago / median rank": median(positions),
        f"Revisited 5 min ago / immediately first (of {len(ids)})": positions.count(1),
        f"Revisited 5 min ago / top 5 (of {len(ids)})": sum(p <= 5 for p in positions),
    }

    # Closed loop: follow the first suggestion, read it for two minutes and
    # refresh. Policies can create different histories in this scenario only.
    picks = []
    for step in range(12):
        now = NOW + step * 2 * MINUTE
        picks.append(order(history, now)[0])
        history.append(action(picks[-1], now))
    scores["12 successive first picks / unique cards"] = len(set(picks))
    scores["12 successive first picks / adjacent repeats (of 11)"] = sum(
        a == b for a, b in zip(picks, picks[1:]))
    return scores


def interest(cards, order):
    # Same two positive ratings in both runs. Swap only their ages (one day
    # and sixty days), then inspect unseen cards from each respective topic.
    # Weight topic pairs equally so the larger RF group does not dominate.
    groups = defaultdict(list)
    for card in cards:
        groups[card["topic"]].append(card["id"])
    eligible = [group for group in groups.values() if len(group) >= 2]
    pair_gains = []
    for left, right in combinations(eligible, 2):
        gains = []
        for a, b in product(left, right):
            def recent(newer, older):
                return order(response(older, NOW - 60 * DAY, "np", "vote")
                             + response(newer, NOW - DAY, "np", "vote"))

            a_recent, b_recent = recent(a, b), recent(b, a)
            gains.append(mean(b_recent.index(i) - a_recent.index(i) for i in left if i != a))
            gains.append(mean(a_recent.index(i) - b_recent.index(i) for i in right if i != b))
        pair_gains.append(mean(gains))
    return {f"Recent vs old interest / mean places gained ({len(pair_gains)} topic pairs)":
            mean(pair_gains)}


def evaluate(path, cards, timed):
    # Each version imports its own local helpers, independent of load order.
    saved = {name: sys.modules.pop(name, None) for name in ("metadata", "memory_model")}
    sys.path.insert(0, str(path.parent))
    try:
        rank = runpy.run_path(str(path))["rank"]
        ids = [card["id"] for card in cards]
        expected = Counter(ids)

        def order(events, now=NOW):
            ordered = sorted(events, key=lambda e: e["ts"])
            rows = [dict(e, seq=i) for i, e in enumerate(ordered, 1)]
            result = rank(deepcopy(cards), rows, **({"now_ms": now} if timed else {}))
            sequence = [item["id"] for item in result]
            if Counter(sequence) != expected:
                raise ValueError("Ranking dropped, duplicated or introduced a card")
            return sequence

        return {**cold_start(cards, order), **memory(ids, order),
                **earlier_history(ids, order), **full_deck(ids, order), **interest(cards, order)}
    finally:
        sys.path.pop(0)
        for name, module in saved.items():
            sys.modules.pop(name, None)
            if module is not None:
                sys.modules[name] = module


def synthetic_attempts(groups, scales, rng):
    """Generate an independent 89-day timeline before either predictor runs."""
    events = []
    reader_factor = rng.uniform(0.8, 1.2)
    for j, (topic, ids) in enumerate(groups.items()):
        for i, article in enumerate(ids):
            ts, streak = NOW - 89 * DAY + (2 * j + i) * MINUTE, 1
            # Start each card with one successful study session. There is
            # no elapsed interval to score until its first subsequent review.
            events.append((ts, article, topic, 0, 0, True))
            while True:
                gap = MIN_GAPS[streak] + rng.choice((0, 0, 0, 0.5, 1, 2))
                ts += int(gap * DAY)
                if ts > NOW:
                    break
                # Hyperbolic forgetting with quadratic practice benefits.
                # No model predictions or fitted parameters drive the answers.
                scale = reader_factor * scales[topic] * (1 + max(0, streak - 1) ** 2)
                answer = rng.random() < scale / (scale + gap)
                events.append((ts, article, topic, streak, gap, answer))
                streak = min(5, streak + 1) if answer else 0
    return sorted(events)


def forecast_check(cards):
    """Score paired, pre-update forecasts. Each scored review has equal weight."""
    Memory = runpy.run_path(str(APP / "memory_model.py"))["Memory"]
    groups = defaultdict(list)
    for card in cards:
        groups[card["topic"]].append(card["id"])
    # Two cards per topic with replicated articles. Avoid over-sampling RF.
    groups = {topic: ids[:2] for topic, ids in sorted(groups.items()) if len(ids) >= 2}
    if len(groups) < 3:
        raise ValueError("Expected at least three starter topics with two or more cards each")
    rng = Random(SEED)
    results = {}
    for label, days in (("short", (1, 1, 1)), ("medium", (3, 3, 3)),
                        ("long", (9, 9, 9)), ("by_topic", (1, 3, 9))):
        fixed_loss = learned_loss = 0.
        n = late = 0
        for reader in range(PROFILES):
            scales = {topic: days[(j + reader) % 3] for j, topic in enumerate(groups)}
            fixed, learned = Memory(), Memory()
            for ts, article, topic, streak, gap, answer in synthetic_attempts(groups, scales, rng):
                if gap:
                    # The frozen model gets the same observed streak and gap.
                    # Neither model has seen this answer when predicting it.
                    p = fixed.estimate(topic, streak, gap)
                    q = learned.estimate(topic, streak, gap)
                    if not (0 <= p <= 1 and 0 <= q <= 1):
                        raise ValueError("Forecast outside [0, 1]")
                    fixed_loss += (p - answer) ** 2
                    learned_loss += (q - answer) ** 2
                    n += 1
                    late += gap > MIN_GAPS[streak]
                learned.observe(article, topic, ts, "yes" if answer else "no")
        results[label] = dict(forecasts=n, delayed=late, fixed_brier=fixed_loss / n,
                              learned_brier=learned_loss / n, gain=(fixed_loss - learned_loss) / n)
    return dict(seed=SEED, profiles_per_scenario=PROFILES, horizon_days=89,
                topics=list(groups), cards_per_topic=2, scenarios=results,
                comparison="Pre-update binary Brier score per review, excluding initial study. "
                           "Gain is untrained candidate minus learned candidate.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed", type=Path, default=APP / "default-feed.json",
                        help="Use one shared starter feed for all policies and forecasts")
    parser.add_argument("--baseline", type=Path, help="Trusted 1.2.0 ranking.py")
    parser.add_argument("--baseline-only", action="store_true", help="Run without the candidate")
    parser.add_argument("--json", action="store_true", help="Print machine-readable metrics")
    opts = parser.parse_args()
    if opts.baseline_only and not opts.baseline:
        parser.error("--baseline-only requires --baseline")
    raw = opts.feed.read_bytes()
    cards = starter(raw)
    runs = {}
    if opts.baseline:
        runs["baseline"] = (opts.baseline.resolve(), False)
    if not opts.baseline_only:
        runs["candidate"] = (APP / "ranking.py", True)
    digests = {name: sha256(path.read_bytes()).hexdigest() for name, (path, _) in runs.items()}
    helpers = {name: {file: sha256(path.with_name(file).read_bytes()).hexdigest()
                      for file in ("memory_model.py", "metadata.py") if path.with_name(file).exists()}
               for name, (path, _) in runs.items()}
    metrics = {name: evaluate(path, cards, timed) for name, (path, timed) in runs.items()}
    forecasts = None if opts.baseline_only else forecast_check(cards)
    rf = sum(card["topic"] == "RF" for card in cards)
    note = (f"Synthetic histories on {len(cards)} starter cards ({rf} RF, {len(cards) - rf} other). "
            "No estimate of user satisfaction or learning gains.")
    if opts.json:
        print(json.dumps(dict(note=note, now_ms=NOW, feed_sha256=sha256(raw).hexdigest(),
                              ranking_sha256=digests, helper_sha256=helpers, metrics=metrics,
                              forecast_check=forecasts), indent=2))
        return
    print(note)
    print("Ranks start at 1. A lower rank number means earlier placement.")
    print("Feed SHA-256", sha256(raw).hexdigest())
    for name, digest in digests.items():
        print(name, "ranking.py SHA-256", digest)
        for module, checksum in helpers[name].items():
            print(name, module, "SHA-256", checksum)
    print(f"{'Metric':<60}", *(f"{name:>12}" for name in metrics))
    for label in next(iter(metrics.values())):
        print(f"{label:<60}", *(f"{result[label]:12.2f}" for result in metrics.values()))
    if forecasts:
        print(f"\nSynthetic recall forecasts, {PROFILES} profiles per scenario, seed {SEED}.")
        print("Brier score before each update. Lower is better. Gain = frozen minus learned.")
        print("The frozen predictor is the untrained candidate. Initial study sessions are excluded.")
        print(f"{'Retention':<12} {'Forecasts':>10} {'Delayed':>10} {'Frozen':>10} {'Learned':>10} {'Gain':>10}")
        for label, row in forecasts["scenarios"].items():
            print(f"{label:<12} {row['forecasts']:10d} {row['delayed']:10d} "
                  f"{row['fixed_brier']:10.5f} {row['learned_brier']:10.5f} {row['gain']:+10.5f}")


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()
