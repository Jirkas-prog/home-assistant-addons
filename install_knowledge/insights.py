"""Read-only dashboard for a reader's currently authorized library."""
from collections import Counter, defaultdict
from itertools import islice

from analytics_db import RETENTION_MS
from metadata import key
import ranking

LIMIT = 8


def _terms(card, field):
    return card.get("tags", []) if field == "tags" else ranking.terms(card, field)


def _distinct(cards, field):
    return {key(term) for card in cards for term in _terms(card, field)}


def _common(cards, field, exclude=()):
    """Keep the original spelling, counting each normalized term once per card."""
    counts, names = Counter(), {}
    for card in cards:
        terms = {key(text): text for text in _terms(card, field)}
        for name, text in terms.items():
            if name not in exclude:
                names.setdefault(name, text)
                counts[name] += 1
    return [{"term": names[name], "cards": n} for name, n in counts.most_common(LIMIT)]


def _coverage(cards, taught):
    # A prerequisite may be taught in another folder this reader can access.
    # Validated metadata does not allow a card to require its own objective.
    required = _distinct(cards, "prerequisites")
    structured = sum("learning" in card for card in cards)
    return {
        "cards": len(cards), "withLearning": structured, "withoutLearning": len(cards) - structured,
        "topics": len({key(card["topic"]) for card in cards}),
        "tags": len(_distinct(cards, "tags")), "withoutTags": sum(not card.get("tags") for card in cards),
        "concepts": len(_distinct(cards, "concepts")), "prerequisites": len(required),
        "covered": len(required & taught), "unresolved": len(required - taught),
    }


def build(cards, events, now_ms):
    """Use Accounts.cards(uid) and analytics_db.history(path, uid) for the same reader.

    The history is already in timestamp and sequence order. A grant may have
    changed since a visit, so filter before computing any totals or predictions.
    """
    topics = {card["id"]: key(card["topic"]) for card in cards}
    recent = [e for e in events if e["scope"] == "account" and e["article"] in topics
              and now_ms - RETENTION_MS <= e["ts"] <= now_ms]
    votes, _, hearts, _, memory = ranking.summarize(topics, recent, now_ms)
    # Count the recorded answers for progress. The memory model separately
    # collapses corrections and needs two spaced answers to learn one interval.
    answers = Counter(e["tag"] for e in recent if e["kind"] == "recall")
    progress = {
        "opened": len({e["article"] for e in recent if e["kind"] == "visit"}),
        "rated": len(votes), "hearts": len(hearts),
        "correct": answers["yes"], "attempts": answers["yes"] + answers["no"],
    }
    folders = defaultdict(list)
    for card in cards:
        folders[card["folder"]].append(card)
    taught = _distinct(cards, "concepts")
    preview = [
        {"title": card["title"], "topic": card["topic"], "folder": card["folder"],
         "reason": reason, "label": label}
        for card, reason, label in islice(ranking.ordered(cards, recent, now_ms), LIMIT)
    ]
    return {
        "library": _coverage(cards, taught),
        "folders": [{"name": name, **_coverage(group, taught)} for name, group in folders.items()],
        "topTags": _common(cards, "tags"),
        "tips": _common(cards, "prerequisites", exclude=taught),
        "progress": progress, "model": {"samples": memory.samples}, "preview": preview,
    }
