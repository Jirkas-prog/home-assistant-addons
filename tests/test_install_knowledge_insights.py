"""Run with python -B -m unittest -v test_insights from home-assistant."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ADDON = Path(__file__).resolve().parents[1] / "install_knowledge"
sys.path.insert(0, str(ADDON))
from accounts import Accounts
from insights import build
from memory_model import DAY, SESSION
import ranking

NOW = 1000 * DAY


def event(article, age, kind="visit", tag="", scope="account"):
    return {"scope": scope, "ts": NOW - age, "article": article, "kind": kind, "tag": tag}


def card(name, folder="course", *, requires=(), tags=()):
    return {
        "id": "internal-" + name, "title": name, "topic": "Optics", "folder": folder,
        "tags": list(tags), "learning": {"level": 2, "skill": "interpret", "concepts": [name],
                                        "prerequisites": list(requires), "aliases": ["Alias only"]},
    }


class InsightTests(unittest.TestCase):
    def test_empty_access_never_discloses_history(self):
        report = build([], [event("revoked", DAY, "heart", "on")], NOW)
        self.assertFalse(any(report["library"].values()))
        self.assertFalse(any(report["progress"].values()))
        self.assertEqual(report["model"], {"samples": 0})
        for field in ("preview", "folders", "tips", "topTags"):
            self.assertEqual(report[field], [])

    def test_revocation_foreign_scopes_and_expired_events_leave_no_trace(self):
        # Exercise the actual namespacing of the starter subsets even on non-Linux hosts.
        users = Accounts({"accounts": [{"id": "reader", "token": "x" * 32,
                                         "folders": "starter-rf,starter-world"}]},
                         ADDON, ADDON / "default-feed.json", json.loads)
        before = users.cards("reader")
        # Both grants must partition the entire current starter deck, including new topics.
        users.grants["reader"] = ["starter"]
        full = users.cards("reader")
        self.assertCountEqual([c["id"] for c in before], [c["id"] for c in full])
        for folder, rf in (("starter-rf", True), ("starter-world", False)):
            self.assertCountEqual([c["id"] for c in before if c["folder"] == folder],
                                  [c["id"] for c in full if (c["topic"] == "RF") == rf])
        removed = next(c["id"] for c in before if c["folder"] == "starter-world")
        users.grants["reader"] = ["starter-rf"]
        allowed = users.cards("reader")
        visible = allowed[0]["id"]
        signals = [event(visible, 90 * DAY), event(visible, 0, "vote", "np")]
        baseline = build(allowed, signals, NOW)
        self.assertEqual([row["name"] for row in baseline["folders"]], ["starter-rf"])
        self.assertEqual(baseline["progress"]["opened"], 1)
        self.assertEqual(baseline["progress"]["rated"], 1)
        for article, scope, age in [(removed, "account", DAY), (visible, "bundled", DAY),
                                    (visible, "a" * 64, DAY), (visible, "account", 90 * DAY + 1),
                                    (visible, "account", -1)]:
            with self.subTest(article=article, scope=scope, age=age):
                ignored = [event(article, age, kind, value, scope) for kind, value in
                           [("visit", ""), ("vote", "undo"), ("heart", "on"), ("recall", "no")]]
                ignored.append(event(article, age + (DAY if age >= 0 else -DAY), "recall", "yes", scope))
                history = sorted(signals + ignored, key=lambda e: e["ts"])
                self.assertEqual(build(allowed, history, NOW), baseline)

    def test_prerequisites_span_only_granted_folders_and_keep_display_spelling(self):
        basic = card("Optical path", "basics", tags=["Waves"])
        lesson = card("Phase", requires=["OPTICAL PATH", "Sampling"], tags=["waves", "Sampling"])
        extra = card("Diffraction", requires=["sampling", "Alias only"], tags=["WAVES"])
        old = {"id": "legacy", "folder": "course", "title": "Printed notes", "topic": "History"}
        report = build([basic, lesson, extra, old], [], NOW)
        self.assertEqual(report["library"], {
            "cards": 4, "withLearning": 3, "withoutLearning": 1, "topics": 2,
            "tags": 2, "withoutTags": 1, "concepts": 3, "prerequisites": 3,
            "covered": 1, "unresolved": 2,
        })
        folder = next(row for row in report["folders"] if row["name"] == "course")
        self.assertEqual((folder["cards"], folder["covered"], folder["unresolved"]), (3, 1, 2))
        self.assertEqual(report["tips"], [{"term": "Sampling", "cards": 2},
                                          {"term": "Alias only", "cards": 1}])
        self.assertEqual(report["topTags"][0], {"term": "Waves", "cards": 3})
        restricted = build([lesson, extra, old], [], NOW)
        self.assertEqual(restricted["library"]["covered"], 0)
        self.assertIn({"term": "OPTICAL PATH", "cards": 1}, restricted["tips"])

    def test_progress_uses_current_reactions_and_the_actual_spacing_model(self):
        a, b = card("A"), card("B")
        first, second = a["id"], b["id"]
        events = [
            event(first, 9 * DAY), event(first, 8 * DAY), event(second, 8 * DAY),
            event(first, 7 * DAY, "vote", "kn"), event(first, 7 * DAY, "vote", "undo"),
            event(second, 6 * DAY, "vote", "kp"), event(second, 5 * DAY, "vote", "nn"),
            event(first, 5 * DAY, "heart", "on"), event(first, 4 * DAY, "heart", "off"),
            event(second, 3 * DAY, "heart", "on"), event(first, DAY + 1, "recall", "no"),
            event(first, DAY, "recall", "yes"), event(second, DAY, "recall", "no"),
            event(first, DAY - SESSION, "recall", "yes"), event(first, 0, "recall", "no"),
        ]
        report = build([a, b], events, NOW)
        self.assertEqual(report["progress"], {"opened": 2, "rated": 1, "hearts": 1,
                                              "correct": 2, "attempts": 5})
        # The correction one millisecond later cannot train an interval.
        # The six-hour boundary counts, as does the later attempt on A.
        self.assertEqual(report["model"], {"samples": 2})

    def test_preview_matches_feed_and_omits_raw_text_signals_and_identifiers(self):
        cards = [card(f"Case {i}", requires=[f"Background {i}"], tags=[f"Tag {i}"]) for i in range(12)]
        for item in cards:
            item.update(body="private body", answer="private answer", summary="private summary",
                        question="private question", sources=[{"url": "private source"}],
                        recommendation={"reason": "forged", "label": "private label"})
        history = [event(cards[-1]["id"], 2 * DAY, "recall", "no"),
                   event(cards[2]["id"], DAY, "visit", "private signal")]
        snapshot = deepcopy((cards, history))
        report = build(cards, history, NOW)
        expected = [{"title": c["title"], "topic": c["topic"], "folder": c["folder"],
                     **c["recommendation"]} for c in ranking.recommend(cards, history, NOW)[:8]]
        self.assertEqual(report["preview"], expected)
        self.assertEqual(report["library"]["unresolved"], 12)
        for field in ("preview", "tips", "topTags"):
            self.assertEqual(len(report[field]), 8)
        serialized = json.dumps(report, allow_nan=False)
        for hidden in ("private", "internal-", "forged", "Alias only"):
            self.assertNotIn(hidden, serialized)
        self.assertEqual((cards, history), snapshot)


if __name__ == "__main__":
    unittest.main()
