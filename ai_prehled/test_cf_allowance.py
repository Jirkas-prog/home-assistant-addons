import sqlite3
import unittest
from datetime import datetime, timedelta, timezone

from cf_allowance import cloudflare_allowance
from telemetry import SCHEMA, iso, remember


class WorkersAIAllowanceTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(SCHEMA)
        self.now = datetime(2026, 1, 2, 0, 5, tzinfo=timezone.utc)
        self.account = "connection-a"
        self.model = "@cf/meta/llama-3.2-3b-instruct"
        self.db.execute("INSERT INTO accounts VALUES (?, 'cloudflare-ai', 'Example', 1)", (self.account,))
        remember(self.db, "updated", iso(self.now))
        self.add(self.now - timedelta(days=1), self.model, 1000000, 1000000)

    def add(self, when, model, tin, tout, account=None, ok=1):
        self.db.execute("""INSERT INTO facts VALUES (
            (SELECT COUNT(*)+1 FROM facts),?,'cloudflare-ai',?,?,NULL,'unknown',?,?,?,'','')""",
                        (iso(when), model, self.account if account is None else account, tin, tout, ok))

    def reading(self):
        return cloudflare_allowance(self.db, self.account, self.now)

    def test_shared_daily_allowance_uses_per_model_prices(self):
        self.add(self.now - timedelta(minutes=5), self.model, 10000, 2000)
        self.add(self.now, "@cf/meta/llama-3.3-70b-instruct-fp8-fast", 10000, 1000, ok=0)
        expected = 46.25 + 60.95 + 266.68 + 204.805
        result = self.reading()
        self.assertAlmostEqual(result["used"], expected)
        self.assertAlmostEqual(result["remaining_pct"], 100 - expected / 100)
        self.assertEqual(result["reset"], "2026-01-03T00:00:00.000Z")

    def test_known_empty_day_and_depleted_day(self):
        self.assertEqual(self.reading()["remaining_pct"], 100)
        self.add(self.now, self.model, 100, 1000000)
        self.assertEqual(self.reading()["remaining_pct"], 0)

    def test_cannot_infer_when_pricing_or_attribution_is_missing(self):
        for model, tin, tout, account in ((self.model, 0, 0, self.account),
                                          (self.model, None, 2, self.account),
                                          (self.model, 2, -1, self.account),
                                          ("unpriced-model", 1, 2, self.account),
                                          (self.model, 1, 2, "")):
            with self.subTest(model=model, tin=tin, tout=tout, account=account):
                self.db.execute("SAVEPOINT item")
                self.add(self.now, model, tin, tout, account)
                self.assertIsNone(self.reading())
                self.db.execute("ROLLBACK TO item")
                self.db.execute("RELEASE item")

    def test_requires_fresh_sync_and_history_covering_day(self):
        remember(self.db, "updated", iso(self.now - timedelta(minutes=6)))
        self.assertIsNone(self.reading())
        remember(self.db, "updated", iso(self.now))
        self.db.execute("DELETE FROM facts")
        self.add(self.now, self.model, 1, 2)
        self.assertIsNone(self.reading())

    def test_other_connections_or_future_events_make_estimate_unreliable(self):
        self.add(self.now + timedelta(seconds=2), self.model, 1, 1)
        self.assertIsNone(self.reading())
        self.db.execute("DELETE FROM facts WHERE stamp>?", (iso(self.now),))
        self.db.execute("INSERT INTO accounts VALUES ('second','cloudflare-ai','Example',1)")
        self.assertIsNone(self.reading())
