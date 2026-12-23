"""Interpretable per-reader recommendation from the current authorized collection."""
from collections import Counter, defaultdict, deque
import math
import hashlib
import time

from memory_model import DAY, HOUR, train
from metadata import key

HEAD = 60
SKILL_WEIGHT = 0.32


def terms(card, field):
    return card.get("learning", {}).get(field, [])


def features(card):
    # A tag repeated as a learning objective counts once. Aliases are for search only.
    labels = {key(t) for t in card.get("tags", [])}
    objectives = {key(t) for t in terms(card, "concepts")}
    labels |= objectives
    vector = {"topic/" + key(card["topic"]): 0.84,
              "folder/" + key(card.get("folder", "")): 0.16}
    study = card.get("learning", {})
    if study.get("skill"):
        vector["skill/" + study["skill"]] = SKILL_WEIGHT
    for term in sorted(labels):
        vector["term/" + term] = (2.1 if term in objectives else 1.65) / math.sqrt(len(labels))
    return vector


def probability(weights, vector):
    score = sum(weights.get(k, 0.) * v for k, v in vector.items())
    return 1 / (1 + math.exp(-max(-24., min(24., score))))


def summarize(topics, events, now):
    # Only current, authorized signals enter either model. SQLite already
    # supplies (timestamp, sequence) order, including late offline uploads.
    votes, vote_times, hearts, seen, recalls = {}, {}, set(), {}, []
    for e in events:
        i = e["article"]
        if e["scope"] != "account" or i not in topics:
            continue
        ts = e.get("ts", now)
        if ts > now:
            continue
        action, value = e["kind"], e["tag"]
        if action == "visit":
            seen[i] = ts
        elif action == "vote":
            if value == "undo":
                votes.pop(i, None)
                vote_times.pop(i, None)
            elif value in ("kp", "kn", "np", "nn"):
                votes[i], vote_times[i] = value, ts
        elif action == "heart":
            if value == "on":
                hearts.add(i)
            elif value == "off":
                hearts.discard(i)
        elif action == "recall" and value in ("yes", "no"):
            recalls.append((ts, i, value))
            seen[i] = ts
    strengths = {i: 0.25 + 0.75 * 2 ** (-((now - ts) // DAY) / 30)
                 for i, ts in vote_times.items()}
    return votes, strengths, hearts, seen, train(topics, recalls)


def fit(vectors, votes, hearts, strengths):
    # Logistic regression with a bounded contribution per article. "Already
    # knew it" informs the level model, without vetoing an entire subject.
    samples = []
    for i in sorted(votes.keys() | hearts):
        vote = votes.get(i)
        if i in hearts:
            samples.append((i, 1., 1.7))
        elif vote in ("kp", "np", "nn"):
            strength = strengths[i] * (1.2 if vote == "np" else 1.)
            samples.append((i, float(vote != "nn"), strength))
    weights = {}
    for epoch in range(5):
        rate = 0.32 / math.sqrt(epoch + 1)
        for i, label, strength in samples:
            vector = vectors[i]
            error = (label - probability(weights, vector)) * strength
            for name, value in vector.items():
                w = weights.get(name, 0.)
                weights[name] = w + rate * (error * value - 0.04 * w)
    return weights


def learning_state(cards, votes, attempts):
    # Signed, shrunk evidence, not a probability of mastery. A recall result
    # supersedes self-reported familiarity. The newest attempt has most weight.
    evidence = Counter()
    practice = {}
    for i in sorted(votes.keys() | attempts.keys()):
        card = cards[i]
        study = card.get("learning")
        if not study:
            continue
        if i in attempts:
            history = attempts[i].outcomes
            signal = sum((1 if outcome == "yes" else -1) * 0.4 ** n
                         for n, outcome in enumerate(reversed(history)))
            if history[-1] == "no":
                for term in map(key, study["prerequisites"]):
                    practice[term] = max(practice.get(term, 0), attempts[i].last)
        else:
            signal = {"kn": 1., "kp": 0.6, "np": 0., "nn": 0.}[votes[i]]
        for term in study["concepts"]:
            evidence["term/" + key(term)] += signal
        evidence[(key(card["topic"]), study["level"])] += signal
    return {k: v / (1. + abs(v)) for k, v in evidence.items()}, practice


def score_card(card, vector, weights, knowledge, practice):
    """Return a score and a reason whose label belongs to this card."""
    score = probability(weights, vector)
    study = card.get("learning", {})
    topic = key(card["topic"])
    label = ""
    reason = "mix"
    positives = [(weights.get("term/" + key(t), 0.) * vector["term/" + key(t)], t)
                 for t in [*terms(card, "concepts"), *card.get("tags", [])]]
    contribution, term = max(positives, default=(0., ""))
    if contribution <= 0.01:
        contribution = weights.get("topic/" + topic, 0.) * vector["topic/" + topic]
        term = card["topic"]
    if score > 0.51 and contribution > 0.01:
        reason, label = "interest", term
    if study:
        level = study["level"]
        previous = knowledge.get((topic, level - 1), 0.)
        regular = knowledge.get((topic, level), 0.)
        if previous > 0:
            score += 0.32 * previous
            reason, label = "advance", card["topic"]
        # Repeated familiar concepts lose priority, even for an interesting topic.
        familiar = max((knowledge.get("term/" + key(t), 0.) for t in study["concepts"]), default=0.)
        score -= 0.22 * max(familiar, 0.) + 0.06 * max(regular, 0.)
        readiness, requirement = max(((knowledge.get("term/" + key(t), 0.), t)
                                      for t in study["prerequisites"]), default=(0., ""))
        if readiness > 0:
            score += 0.44 * readiness
            reason, label = "advance", requirement
        # A failed question is a reason to offer a foundation, not a dislike.
        for term in study["concepts"]:
            if key(term) in practice and knowledge.get("term/" + key(term), 0.) <= 0:
                score += 0.23
                reason, label = "practice", term
                break
    return score, reason, label


def attention(cards, events, now):
    """Weak topic evidence. One card can contribute at most one observation.

    Use an active visit with depth or a source click as a small positive.
    A skipped card gives a weak negative only in the absence of deeper activity.
    Dwell time alone, idle screens and taps on the carousel carry no reward.
    """
    seen, explored, passed = {}, set(), set()
    for e in events:
        i = e["article"]
        if e["scope"] != "account" or i not in cards or e["ts"] > now:
            continue
        if e["kind"] == "visit":
            seen[i] = e["ts"]
        elif e["kind"] in ("source", "detail") or (e.get("active", 0) >= 12000 and e.get("depth", 0) >= 60):
            explored.add(i)
        elif e["kind"] == "skip":
            passed.add(i)
    numerator, denominator = Counter(), Counter()
    for i, ts in seen.items():
        topic = key(cards[i]["topic"])
        strength = 2 ** (-(now - ts) / (14 * DAY))
        signal = 1 if i in explored else -0.5 if i in passed else 0
        numerator[topic] += signal * strength
        denominator[topic] += strength
    return {t: 0.09 * n / (2 + denominator[t]) for t, n in numerator.items()}


def ordered(cards, events, now_ms=None, *, cycle=None):
    now = time.time_ns() // 1_000_000 if now_ms is None else now_ms
    by_id = {c["id"]: c for c in cards}
    topics = {i: key(c["topic"]) for i, c in by_id.items()}
    votes, strengths, hearts, seen, memory = summarize(topics, events, now)
    vectors = {i: features(card) for i, card in by_id.items()}
    weights = fit(vectors, votes, hearts, strengths)
    knowledge, practice = learning_state(by_id, votes, memory.traces)
    predictions = {i: score_card(c, vectors[i], weights, knowledge, practice) for i, c in by_id.items()}
    if cycle is not None:
        # Keep the explicit model dominant. Explore close alternatives on later
        # days without shuffling the library on each refresh or leaking IDs.
        weak = attention(by_id, events, now)
        for i, (score, reason, label) in predictions.items():
            seed = hashlib.sha256((cycle + "/" + i).encode()).digest()
            variation = 0.025 * int.from_bytes(seed[:2], "big") / 65535
            age = now - by_id[i].get("createdAt", 0)
            fresh = 0.04 * (1 - age / (7 * DAY)) if 0 <= age < 7 * DAY else 0.
            predictions[i] = (score + weak.get(topics[i], 0.) + variation + fresh, reason, label)
    folders = {i: c.get("folder", "") for i, c in by_id.items()}
    totals = Counter(folders.values())
    tags = {i: frozenset(t for t in vector if t.startswith("term/")) for i, vector in vectors.items()}
    # Only use dependencies that actually occur in this reader's library.
    teaches = {i: {key(t) for t in terms(c, "concepts")} for i, c in by_id.items()}
    available = set().union(*teaches.values())
    covered = {t for i in seen for t in teaches[i]}
    needs = {i: {key(t) for t in terms(c, "prerequisites")
                 if key(t) in available and knowledge.get("term/" + key(t), 0.) <= 0}
             for i, c in by_id.items()}
    due, revisit, foundation = {}, {}, {}
    for i, last in seen.items():
        age = now - last
        rejected = votes.get(i) in ("kn", "nn")
        urgency = 0.
        if not rejected and age >= 6 * HOUR:
            urgency = memory.review_priority(i, topics[i], now)
            # A previously read foundation may help after a later miss.
            # Do not keep inserting it after the reader has returned to it.
            for term in terms(by_id[i], "concepts"):
                if practice.get(key(term), -1) > last and knowledge.get("term/" + key(term), 0.) <= 0:
                    foundation[i] = term
                    urgency = max(urgency, 0.65)
                    break
        if urgency:
            due[i] = urgency
        # Rotate a fully visited library, including several refreshes in one
        # session. A recent visit is not a new successful recall attempt.
        # Within a recent session, rotate by exact visit time. Further back,
        # group visits by day so interests and topic variety still matter.
        revisit[i] = (not rejected, bool(urgency), age >= 6 * HOUR,
                      age if age < 6 * HOUR else min(age // DAY, 30))

    def order_key(i, score, review_slot=False):
        if review_slot and i in due:
            return (2, due[i], score)
        if i not in seen:
            return (1, score)
        return (0, *revisit[i], score + due.get(i, 0.), -seen[i])

    def explanation(i, discovery=False):
        if i in foundation:
            return "practice", foundation[i]
        if i in seen:
            return "review", ""
        if discovery and not counts[topics[i]]:
            return "discover", ""
        return predictions[i][1:]

    supplied, counts = Counter(), Counter()
    remaining = dict.fromkeys(by_id)
    recent = deque(maxlen=3)
    # Limit the more expensive diversity pass to the first screenfuls.
    for position in range(min(HEAD, len(cards))):
        discovery = position % 4 == 3
        review_slot = position % 6 == 2
        balance = {f: max(-1., min(1., position * n / len(cards) - supplied[f])) for f, n in totals.items()}

        def priority(i):
            score = predictions[i][0]
            # This is a soft constraint, so even cyclic prerequisites remain readable.
            if not needs[i].issubset(covered):
                score -= 0.32
            redundancy = 0.
            for j in recent:
                overlap = len(tags[i] & tags[j])
                if overlap:
                    redundancy = max(redundancy, overlap / (len(tags[i]) + len(tags[j]) - overlap))
            score += 0.12 * balance[folders[i]] - 0.14 * redundancy
            score -= 0.16 * bool(recent and topics[recent[-1]] == topics[i])
            if discovery:
                score -= 0.36 * min(counts[topics[i]], 3)
            # Keep five of every six positions for new material while it lasts.
            return order_key(i, score, review_slot)

        choice = max(remaining, key=priority)
        remaining.pop(choice)
        covered.update(teaches[choice])
        yield by_id[choice], *explanation(choice, discovery)
        supplied[folders[choice]] += 1
        counts[topics[choice]] += 1
        recent.append(choice)

    for i in sorted(remaining, key=lambda i: order_key(i, predictions[i][0]), reverse=True):
        yield by_id[i], *explanation(i)


def rank(cards, events, now_ms=None):
    return [card for card, _, _ in ordered(cards, events, now_ms)]


def recommend(cards, events, now_ms=None):
    return [dict(card, recommendation={"reason": reason, "label": label})
            for card, reason, label in ordered(cards, events, now_ms)]
