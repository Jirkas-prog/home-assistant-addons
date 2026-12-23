"""Regression tests for review scheduling over the real, account-scoped SQLite event path."""
from copy import deepcopy
import json
from pathlib import Path
import secrets
import sys
import tempfile
import time
import unittest
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "install_knowledge"))
from accounts import Accounts
import analytics_db
from ranking import rank
import server


DAY = 86_400_000
MINUTE = 60_000
READER = "reader"
OTHER = "other"


def article(i):
    return {
        "id": f"lesson-{i}", "folder": "course", "topic": "optics",
        "title": f"Case {i}", "summary": "Consider the following result.",
        "body": "Compare the observations.", "question": "What changed?",
        "answer": "The input.", "tags": ["optics", "imaging"],
        "sources": [{"title": "Synthetic example", "url": "https://example.org/case"}],
        "learning": {"level": 2, "skill": "interpret", "concepts": [f"concept-{i}"],
                     "prerequisites": [], "aliases": []},
    }


def ids(articles):
    return [card["id"] for card in articles]


class MemoryIntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "analytics.sqlite3"
        self.now = time.time_ns() // 1_000_000
        self.session = str(uuid.uuid4())
        self.cards = [article(i) for i in range(24)]
        analytics_db.transaction(self.db, "init")

    def record(self, key, age, kind="visit", tag="", scope="account"):
        return {
            "uid": str(uuid.uuid4()), "session": self.session, "ts": self.now - age,
            "scope": scope, "article": key, "kind": kind, "tag": tag, "visible": 0,
            "active": 0, "held": 0, "depth": 0, "position": 0,
        }

    def missed(self, key, age=2 * DAY + MINUTE, scope="account"):
        return [self.record(key, age + MINUTE, scope=scope),
                self.record(key, age, "recall", "no", scope=scope)]

    def submit(self, events, account=READER):
        batch = analytics_db.check_batch({"events": events})
        result = analytics_db.transaction(self.db, "append",
                                          analytics_db.account_digest(account), batch)
        self.assertEqual(result, {"ok": True})

    def order(self, account=READER, now=None, cards=None):
        source = self.cards if cards is None else cards
        events = analytics_db.history(self.db, account)
        ranked = rank(source, events, now_ms=self.now if now is None else now)
        self.assertCountEqual(ids(ranked), ids(source))
        return ids(ranked)

    def test_failed_recall_becomes_due_as_time_passes_without_new_events(self):
        key = self.cards[-1]["id"]
        batch = self.missed(key)
        self.submit(batch)
        just_after_attempt = batch[-1]["ts"] + MINUTE
        self.assertNotIn(key, self.order(now=just_after_attempt)[:6])
        self.assertIn(key, self.order()[:6])
        # The clock is an input. An earlier request must not mutate progress or the event log.
        self.assertNotIn(key, self.order(now=just_after_attempt)[:6])
        self.assertEqual(len(analytics_db.history(self.db, READER)), 2)

    def test_many_due_reviews_leave_room_for_new_material(self):
        due = ids(self.cards[-8:])
        self.submit([event for key in due for event in self.missed(key)])
        top = self.order()[:6]
        self.assertEqual(len(set(top).intersection(due)), 1)
        self.assertEqual(len(set(top).difference(due)), 5)

    def test_explicit_rejections_suppress_automatic_reviews(self):
        refused = ids(self.cards[-2:])
        for key, vote in zip(refused, ("kn", "nn")):
            self.submit(self.missed(key) + [self.record(key, 2 * DAY, "vote", vote)])
        self.assertTrue(set(refused).isdisjoint(self.order()[:6]))
        # A refusal should not block an unrelated, permitted review.
        allowed = self.cards[0]["id"]
        self.submit(self.missed(allowed))
        top = self.order()[:6]
        self.assertIn(allowed, top)
        self.assertTrue(set(refused).isdisjoint(top))

    def test_recently_seen_items_do_not_displace_new_ones(self):
        fresh = ids(self.cards[:4])
        self.submit([self.record(key, MINUTE) for key in fresh])
        self.assertTrue(set(fresh).isdisjoint(self.order()[:6]))
        self.submit([self.record(key, MINUTE // 2, "recall", "no") for key in fresh])
        self.assertTrue(set(fresh).isdisjoint(self.order()[:6]))

    def test_all_read_prioritizes_older_and_needed_items_over_the_last_visit(self):
        newest, oldest, missed = self.cards[0]["id"], self.cards[-1]["id"], self.cards[-2]["id"]
        self.submit([self.record(newest, MINUTE), self.record(oldest, 25 * DAY),
                     *self.missed(missed, 5 * DAY),
                     *(self.record(c["id"], (i + 2) * MINUTE) for i, c in enumerate(self.cards[1:-2]))])
        order = self.order()
        self.assertLess(order.index(oldest), order.index(newest))
        self.assertLess(order.index(missed), order.index(newest))

    def test_late_uploads_retries_and_same_timestamp_keep_the_intended_order(self):
        target = self.cards[-1]["id"]
        failure = self.missed(target)
        recent = self.record(target, MINUTE, "visit")
        answer = self.record(target, MINUTE, "recall", "yes")
        self.submit([recent, answer])
        self.submit(failure)
        self.submit(failure)
        self.submit([recent, answer])
        history = analytics_db.history(self.db, READER)
        self.assertEqual([(row["ts"], row["kind"], row["tag"]) for row in history],
                         [(e["ts"], e["kind"], e["tag"]) for e in failure + [recent, answer]])
        self.assertLess(history[-2]["seq"], history[-1]["seq"])
        self.assertNotIn(target, self.order()[:6])

    def test_foreign_scopes_and_removed_lessons_have_no_effect(self):
        allowed = self.cards[:-1]
        baseline = self.order(cards=allowed)
        for key, scope in [(self.cards[0]["id"], "bundled"),
                           (self.cards[1]["id"], "a" * 64),
                           (self.cards[-1]["id"], "account")]:
            self.submit(self.missed(key, scope=scope) +
                        [self.record(key, DAY, "heart", "on", scope)])
        self.assertEqual(self.order(cards=allowed), baseline)
        self.assertFalse(analytics_db.history(self.db, OTHER))

    def test_account_specific_scheduling_and_erasure_use_real_feed(self):
        starter = self.root / "starter.json"
        starter.write_text(json.dumps({"version": 1, "articles": self.cards}), encoding="utf-8")
        options = {"accounts": [
            {"id": account, "token": secrets.token_hex(32), "folders": "starter"}
            for account in (READER, OTHER)]}
        users = Accounts(options, self.root, starter, server.validate)

        def feed(account):
            return json.loads(users.feed(account, self.db))["articles"]

        original = feed(OTHER)
        self.assertEqual(feed(READER), original)
        target = original[-1]["id"]
        self.submit(self.missed(target))
        self.assertIn(target, ids(feed(READER))[:6])
        self.assertEqual(feed(OTHER), original)
        self.submit(self.missed(original[-2]["id"]), OTHER)
        other_before = feed(OTHER)
        analytics_db.transaction(self.db, "erase", analytics_db.account_digest(READER))
        self.assertEqual(feed(READER), original)
        self.assertEqual(feed(OTHER), other_before)

    def test_expired_history_cannot_trigger_a_review(self):
        baseline = self.order()
        self.submit(self.missed(self.cards[-1]["id"], 95 * DAY))
        self.assertEqual(analytics_db.history(self.db, READER), [])
        self.assertEqual(self.order(), baseline)

    def test_no_metadata_and_no_clock_argument_remain_supported(self):
        legacy = deepcopy(self.cards)
        for item in legacy:
            item.pop("learning")
            item.pop("tags")
        self.submit(self.missed(legacy[-1]["id"]))
        history = analytics_db.history(self.db, READER)
        saved = deepcopy((legacy, history))
        expected = self.order(cards=legacy)
        self.assertEqual(ids(rank(legacy, history)), expected)
        self.assertEqual(self.order(cards=legacy), expected)
        self.assertEqual((legacy, history), saved)
        self.assertEqual(rank([], history, now_ms=self.now), [])
        self.assertEqual(ids(rank(legacy[:1], history, now_ms=self.now)), ids(legacy[:1]))


if __name__ == "__main__":
    unittest.main()
