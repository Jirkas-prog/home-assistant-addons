"""Exercise the built-in collection with scripted actions. No account or event database is used."""
import json
from itertools import groupby
from pathlib import Path
from statistics import median
import sys

APP = Path(__file__).resolve().parents[1] / "install_knowledge"
sys.path.insert(0, str(APP))
from metadata import key
from ranking import rank


def scenarios(cards):
    objectives = {}
    for card in cards:
        for term in card.get("learning", {}).get("concepts", []):
            objectives.setdefault(key(term), []).append(card["id"])
    for card in cards:
        for term in card.get("learning", {}).get("prerequisites", []):
            for source in objectives.get(key(term), []):
                yield source, card["id"], term


def position(cards, studied, outcome, expected):
    signals = [dict(scope="account", article=studied, kind="visit", tag=""),
               dict(scope="account", article=studied, kind="recall", tag=outcome)]
    result = rank(cards, signals)
    return next(i for i, card in enumerate(result, 1) if card["id"] == expected)


def evaluate():
    original = json.loads((APP / "default-feed.json").read_bytes())["articles"]
    cards = sorted([dict(c, folder="a" if c["topic"] == "RF" else "b") for c in original],
                   key=lambda c: c["folder"])
    first = rank(cards, [])
    order = {c["id"]: i for i, c in enumerate(first)}
    assert len(first) == len(order) == len(cards) and set(order) == {c["id"] for c in cards}
    rf = sum(c["topic"] == "RF" for c in cards)
    print(f"Starter collection: {len(cards)} cards, {len({c['topic'] for c in cards})} topics, "
          f"{rf} RF and {len(cards) - rf} other cards")
    print("Topics in first 12", len({c["topic"] for c in first[:12]}))
    print("Longest topic run", max(len(list(g)) for _, g in groupby(first, key=lambda a: a["topic"])))
    correct_order, follow_up, foundation = 0, [], []
    for source, target, term in scenarios(cards):
        correct_order += int(order[source] < order[target])
        follow_up.append(position(cards, source, "yes", target))
        foundation.append(position(cards, target, "no", source))
        print(f"{source} -> {target} ({term})  follow-up #{follow_up[-1]}  foundation #{foundation[-1]}")
    if follow_up:
        print("Prerequisites first", correct_order, "of", len(follow_up))
        for name, results in (("After success", follow_up), ("After difficulty", foundation)):
            print(name, "median rank", median(results), "in top three", sum(n <= 3 for n in results), "of", len(results))
    print("These scenarios test ordering rules. They do not measure user satisfaction or learning gains.")


if __name__ == "__main__":
    evaluate()
