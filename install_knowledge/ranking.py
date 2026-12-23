"""Interpretable per-reader recommendation from the current authorized collection."""
from collections import Counter, defaultdict, deque
import math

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


def summarize(ids, events):
    # The database streams events in (timestamp, sequence) order. Unknown actions
    # cannot undo a real rating. Keep at most three recall outcomes per article.
    votes, hearts, seen = {}, set(), set()
    attempts = defaultdict(lambda: deque(maxlen=3))
    for e in events:
        i = e["article"]
        if e["scope"] != "account" or i not in ids:
            continue
        action, value = e["kind"], e["tag"]
        if action == "visit":
            seen.add(i)
        elif action == "vote":
            if value == "undo":
                votes.pop(i, None)
            elif value in ("kp", "kn", "np", "nn"):
                votes[i] = value
        elif action == "heart":
            if value == "on":
                hearts.add(i)
            elif value == "off":
                hearts.discard(i)
        elif action == "recall" and value in ("yes", "no"):
            attempts[i].append(value)
    return votes, hearts, seen, attempts


def fit(vectors, votes, hearts):
    # Logistic regression with a bounded contribution per article. "Already
    # knew it" informs the level model, without vetoing an entire subject.
    samples = []
    for i in sorted(votes.keys() | hearts):
        vote = votes.get(i)
        if i in hearts:
            samples.append((i, 1., 1.7))
        elif vote in ("kp", "np", "nn"):
            samples.append((i, float(vote != "nn"), 1.2 if vote == "np" else 1.))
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
    practice = set()
    for i in sorted(votes.keys() | attempts.keys()):
        card = cards[i]
        study = card.get("learning")
        if not study:
            continue
        if i in attempts:
            history = attempts[i]
            signal = sum((1 if outcome == "yes" else -1) * 0.4 ** n
                         for n, outcome in enumerate(reversed(history)))
            if history[-1] == "no":
                practice.update(map(key, study["prerequisites"]))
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


def ordered(cards, events):
    by_id = {c["id"]: c for c in cards}
    votes, hearts, seen, attempts = summarize(by_id, events)
    vectors = {i: features(card) for i, card in by_id.items()}
    weights = fit(vectors, votes, hearts)
    knowledge, practice = learning_state(by_id, votes, attempts)
    predictions = {i: score_card(c, vectors[i], weights, knowledge, practice) for i, c in by_id.items()}
    topics = {i: key(c["topic"]) for i, c in by_id.items()}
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
    supplied, counts = Counter(), Counter()
    remaining = dict.fromkeys(by_id)
    recent = deque(maxlen=3)
    # Limit the more expensive diversity pass to the first screenfuls.
    for position in range(min(HEAD, len(cards))):
        discovery = position % 4 == 3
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
            return (i not in seen, score)

        choice = max(remaining, key=priority)
        remaining.pop(choice)
        covered.update(teaches[choice])
        _, reason, label = predictions[choice]
        if choice in seen:
            reason, label = "review", ""
        elif discovery and counts[topics[choice]] == 0:
            reason, label = "discover", ""
        yield by_id[choice], reason, label
        supplied[folders[choice]] += 1
        counts[topics[choice]] += 1
        recent.append(choice)
    for i in sorted(remaining, key=lambda x: (x in seen, -predictions[x][0])):
        _, reason, label = predictions[i]
        yield by_id[i], "review" if i in seen else reason, "" if i in seen else label


def rank(cards, events):
    return [card for card, _, _ in ordered(cards, events)]


def recommend(cards, events):
    return [dict(card, recommendation={"reason": reason, "label": label})
            for card, reason, label in ordered(cards, events)]
