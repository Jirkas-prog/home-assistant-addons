"""Small per-account content model. Retrain from the current authorized snapshot."""
from collections import Counter
import math
import unicodedata


def norm(text):
    return unicodedata.normalize("NFKC", text).strip().casefold()


def features(article):
    values = {"topic/" + norm(article["topic"]): 1.0,
              "folder/" + article["folder"]: 0.35}
    tags = {norm(tag) for tag in article.get("tags", [])}
    for tag in tags:
        values["tag/" + tag] = 1.25 / math.sqrt(len(tags))
    return values


def probability(weights, vector):
    score = sum(weights.get(k, 0.) * v for k, v in vector.items())
    return 1 / (1 + math.exp(-max(-24., min(24., score))))


def rank(cards, events):
    """Logistic regression on explicit feedback, deterministic mixed ordering."""
    vectors = {a["id"]: features(a) for a in cards}
    signals = {}
    seen = set()
    for event in events:
        key = event["article"]
        if event["scope"] != "account" or key not in vectors:
            continue
        if event["kind"] == "visit":
            seen.add(key)
        elif event["kind"] in ("heart", "vote"):
            signals.setdefault(key, {})[event["kind"]] = event["tag"]
    weights = {}
    observations = []
    for key, feedback in signals.items():
        vote = feedback.get("vote")
        if vote in ("kp", "kn", "np", "nn"):
            observations.append((key, float(vote in ("kp", "np")), 1.25 if vote == "np" else 1.))
        if feedback.get("heart") == "on":
            observations.append((key, 1., 1.75))
    # Each active rating contributes once per epoch. Undo and revoked access remove its influence.
    for epoch in range(5):
        rate = 0.32 / math.sqrt(epoch + 1)
        for key, label, strength in observations:
            vector = vectors[key]
            error = (label - probability(weights, vector)) * strength
            for name, value in vector.items():
                w = weights.get(name, 0.)
                weights[name] = w + rate * (error * value - 0.04 * w)
    if not observations and not seen:
        return cards
    scores = {a["id"]: probability(weights, vectors[a["id"]]) for a in cards}
    available = {a["id"]: a for a in cards}
    result = []
    counts = Counter()
    # Score the first 60 positions with a diversity constraint. Avoid quadratic work on long lists.
    def relevance(key):
        return scores[key] - 0.65 * (key in seen)
    while available and len(result) < 60:
        if len(result) % 4 == 3:
            chosen = min(available, key=lambda k: (k in seen, counts[available[k]["topic"]]))
        else:
            last = result[-1]["topic"] if result else None
            chosen = max(available, key=lambda k: relevance(k) -
                         0.23 * (available[k]["topic"] == last) - 0.035 * counts[available[k]["topic"]])
        card = available.pop(chosen)
        result.append(card)
        counts[card["topic"]] += 1
    result.extend(available[key] for key in sorted(available, key=relevance, reverse=True))
    return result
