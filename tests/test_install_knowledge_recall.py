"""Tests for chronological training and interactions with the learning path."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "install_knowledge"))
from memory_model import DAY, HOUR, Memory, train
from ranking import recommend


def signal(article, ts, kind, value=""):
    return dict(article=article, ts=ts, scope="account", kind=kind, tag=value)


def card(article, topic="optics", requires=()):
    return {"id": article, "topic": topic, "tags": [topic],
            "learning": {"level": 1, "concepts": [article],
                         "prerequisites": list(requires), "aliases": [], "skill": "interpret"}}


class RecallTests(unittest.TestCase):
    def test_only_spaced_outcomes_train_and_corrections_replace_original(self):
        topics = {"a": "RF", "b": "art"}
        prefix = [(DAY, "a", "yes"), (DAY, "b", "no")]
        fixed = [(2 * DAY, "b", "yes"), (2 * DAY + 1, "a", "yes")]
        bad = [(2 * DAY - 1, "a", "no")] * 100
        expected, actual = train(topics, prefix + fixed), train(topics, prefix + bad + fixed)
        self.assertEqual(expected.traces, actual.traces)
        self.assertEqual(actual.samples, 2)
        self.assertEqual(actual.reader, expected.reader)
        self.assertEqual(actual.subject, expected.subject)
        self.assertEqual(train(topics, prefix + [(DAY + HOUR, "a", "yes")]).samples, 0)

    def test_elapsed_time_outcome_and_subject_change_the_estimate(self):
        def learned(days, outcome):
            model = train({"a": "RF"}, [(DAY, "a", "yes"), ((1 + days) * DAY, "a", outcome)])
            return model.estimate("RF", 1, 1), model.estimate("art", 1, 1)
        prior = Memory().estimate("RF", 1, 1)
        self.assertGreater(learned(4, "yes")[0], learned(1, "yes")[0])
        self.assertGreater(learned(1, "yes")[0], learned(1, "yes")[1])
        self.assertGreater(learned(1, "yes")[1], prior)
        self.assertLess(learned(1, "no")[0], learned(4, "no")[0])
        self.assertLess(learned(1, "no")[1], prior)

    def test_fitted_timing_changes_real_rank_for_an_identical_probe(self):
        cards = [card(str(i)) for i in range(12)]
        def top(outcome, count):
            # Other cards supply evidence while the probe's own history stays fixed.
            events = [signal(str(i), DAY, "recall", "yes") for i in range(2, 2 + count)]
            events += [signal(str(i), 4 * DAY, "recall", outcome) for i in range(2, 2 + count)]
            events += [signal(str(i), 4 * DAY, "vote", "nn") for i in range(2, 2 + count)]
            events.append(signal("1", 5 * DAY, "recall", "yes"))
            return [c["id"] for c in recommend(cards, events, now_ms=6 * DAY)[:6]]
        self.assertIn("1", top("no", 4))
        self.assertIn("1", top("yes", 1))
        self.assertNotIn("1", top("yes", 4))

    def test_multiple_readers_do_not_share_fitted_state_or_future_answers(self):
        cards = [card(str(i)) for i in range(12)]
        history = [signal("1", DAY, "recall", "yes")]
        expected = recommend(cards, history, now_ms=2 * DAY)
        future = [signal("1", 3 * DAY, "recall", "yes"), signal("4", 3 * DAY, "heart", "on")]
        self.assertEqual(expected, recommend(cards, history + future, now_ms=2 * DAY))
        recommend(cards, history + future, now_ms=4 * DAY)
        self.assertEqual(expected, recommend(cards, history, now_ms=2 * DAY))

    def test_no_early_or_indefinitely_delayed_review(self):
        model = Memory()
        now = DAY
        for wait in [1, 3, 7, 14, 30, 30]:
            model.observe("x", "RF", now, "yes")
            self.assertEqual(model.review_priority("x", "RF", now + wait * DAY - 1), 0)
            self.assertGreater(model.review_priority("x", "RF", now + 2 * wait * DAY), 0)
            now += wait * DAY
        model.observe("x", "RF", now, "no")
        self.assertEqual(model.traces["x"].streak, 0)
        self.assertGreater(model.review_priority("x", "RF", now + DAY), 0)

    def test_seen_foundation_can_return_once_after_a_later_miss(self):
        cards = [card("base"), card("target", requires=["base"])] + [card(str(i)) for i in range(12)]
        events = [signal("base", DAY, "visit"), signal("target", 2 * DAY, "recall", "no")]
        predicted = recommend(cards, events, now_ms=2 * DAY + HOUR)
        self.assertEqual(predicted[2]["id"], "base")
        self.assertEqual(predicted[2]["recommendation"], {"reason": "practice", "label": "base"})
        for correction in [signal("base", 2 * DAY + HOUR, "visit"),
                           signal("target", 2 * DAY + 1, "recall", "yes"),
                           signal("base", 2 * DAY + 1, "vote", "kn")]:
            result = recommend(cards, events + [correction], now_ms=2 * DAY + 10 * HOUR)
            self.assertNotIn("base", [c["id"] for c in result[:6]])

    def test_freshness_changes_interest_but_hearts_are_stable(self):
        cards = [card(str(i), ["optics", "art"][i % 2]) for i in range(14)]
        def first(old, new, kind, tag):
            visits = [signal(str(i), DAY, "visit") for i in range(2)]
            events = visits + [signal(old, DAY, kind, tag), signal(new, 60 * DAY, kind, tag)]
            return recommend(cards, events, now_ms=61 * DAY)[0]["topic"]
        self.assertEqual(first("0", "1", "vote", "np"), "art")
        self.assertEqual(first("1", "0", "vote", "np"), "optics")
        self.assertEqual(first("1", "0", "heart", "on"), first("0", "1", "heart", "on"))

    def test_fully_recent_deck_rotates_even_with_a_heart(self):
        cards = [card(str(i), str(i)) for i in range(12)]
        history = [signal(str(i), DAY + i, "visit") for i in range(12)]
        history.append(signal("0", DAY + 20, "heart", "on"))
        picks = []
        for n in range(12):
            now = DAY + 30 + n * 60_000
            picks.append(recommend(cards, history, now_ms=now)[0]["id"])
            history.append(signal(picks[-1], now, "visit"))
        self.assertEqual(len(set(picks)), 12)


if __name__ == "__main__":
    unittest.main()
