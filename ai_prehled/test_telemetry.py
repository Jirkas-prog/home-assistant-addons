import sqlite3
import json
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import telemetry as t
from server import attach_project_limits

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        self.store=root/"dashboard.db"; self.source=root/"source.db"; self.journal=root/"modes.tsv"
        t.init(self.store)
        with closing(sqlite3.connect(self.source)) as db, db:
            db.executescript("""
              CREATE TABLE usage_history(id INTEGER,timestamp TEXT,provider TEXT,model TEXT,connection_id TEXT,
               agent_session_id TEXT,tokens_input INTEGER,tokens_output INTEGER,success INTEGER);
              CREATE TABLE provider_connections(id TEXT,provider TEXT,name TEXT,is_active INTEGER);
              CREATE TABLE agent_sessions(id TEXT,client_session_id TEXT);
              INSERT INTO agent_sessions VALUES ('s','s');
              CREATE TABLE quota_snapshots(id INTEGER,connection_id TEXT,window_key TEXT,remaining_percentage REAL,
               next_reset_at TEXT,created_at TEXT,raw_data TEXT);
              CREATE TABLE key_value(namespace TEXT,key TEXT,value TEXT);
              CREATE TABLE provider_quota_state(connection_id TEXT,model TEXT,tokens_used INTEGER,token_limit INTEGER,
               window_reset TEXT,updated_at TEXT);
              CREATE TABLE model_capabilities(provider TEXT,model_id TEXT,tool_call INTEGER);
              INSERT INTO provider_connections VALUES ('a','g','Gemini',1),('b','r','OpenRouter',1);
              INSERT INTO model_capabilities VALUES ('g','m',1),('r','m2',0);
              INSERT INTO quota_snapshots VALUES (1,'b','credits',100,null,'2026-11-30T23:15:00Z',null),
               (2,'b','free_daily',75,'2026-12-01T00:00:00Z','2026-11-30T23:15:00Z',null);
              INSERT INTO usage_history VALUES
               (1,'2026-11-29T22:59:00Z','g','m','a','s',4,1,1),
               (2,'2026-11-30T22:58:00Z','g','m','a','s',8,2,1),
               (3,'2026-11-30T23:10:00Z','r','m2','b','s',50,10,1),
               (4,'2026-11-30T23:11:00Z','r','m2','b',null,0,0,0);
            """)
        self.journal.write_text("2026-11-30T22:56:00Z\ts\tagent\n2026-11-30T23:01:00Z\ts\ttext\n",encoding="utf-8")
        self.now=datetime(2026,12,1,0,45,tzinfo=timezone.utc)
    def sync(self):
        t.sync(self.store,t.source_uri(self.source),self.journal,self.now)
    def test_existing_quota_store_upgrades_without_losing_history(self):
        self.sync()
        with closing(sqlite3.connect(self.store)) as db, db:
            db.execute("ALTER TABLE limits_live DROP COLUMN used_count")
            db.execute("ALTER TABLE limits_live DROP COLUMN total_count")
            facts = db.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
        t.init(self.store)
        t.init(self.store)
        with closing(sqlite3.connect(self.store)) as db:
            quota = db.execute("SELECT pct,used_count,total_count FROM limits_live WHERE kind='free_daily'").fetchone()
            self.assertEqual(quota, (25,None,None))
            self.assertGreater(facts, 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM facts").fetchone()[0], facts)

    def test_copilot_quota_counts_and_unknown_credit_percentage(self):
        reset = "2026-12-01T00:00:00Z"
        observed = "2026-11-30T22:00:00Z"
        later = "2026-11-30T23:00:00Z"
        cached = {
            "fetchedAt": observed,
            "quotas": {
                "chat": {"used": 0, "total": 12, "remainingPercentage": 100, "resetAt": reset},
                "completions": {"used": 6, "total": 24, "remainingPercentage": 75, "resetAt": reset},
                "ai_credits": {"creditsUsed": 0, "used": 0, "total": 0, "fractionReported": False, "resetAt": reset},
            },
        }
        with closing(sqlite3.connect(self.source)) as src, src:
            src.execute("INSERT INTO provider_connections VALUES ('c','github','Example',1)")
            src.execute("INSERT INTO key_value VALUES (?,?,?)", ("providerLimitsCache","c",json.dumps(cached)))
            src.execute("INSERT INTO key_value VALUES ('unrelated','c','invalid json')")
            src.executemany("INSERT INTO quota_snapshots VALUES (?,'c',?,?,?, ?,?)", [
                (3,"chat",100,reset,later,None),
                (4,"ai_credits",0,reset,later,'{"fractionReported":false}'),
                (5,"retired_window",75,reset,observed,None),
                (6,"retired_window",None,None,later,'{"retired":true}'),
                (7,"exhausted",0,reset,later,None),
            ])
        def quotas():
            self.sync()
            account = next(a for a in t.dashboard(self.store,now=self.now)["accounts"] if a["id"]=="c")
            return {q["kind"]: q for q in account["quota"]}
        q = quotas()
        self.assertEqual((q["chat"]["used_count"],q["chat"]["total_count"],q["chat"]["pct"]),(0,12,0))
        self.assertEqual((q["completions"]["used_count"],q["completions"]["total_count"],q["completions"]["pct"]),(6,24,25))
        self.assertEqual((q["ai_credits"]["used_count"],q["ai_credits"]["total_count"],q["ai_credits"]["pct"],q["ai_credits"]["reset"]),(0,None,None,reset))
        self.assertNotIn("retired_window",q)
        self.assertEqual(q["exhausted"]["pct"],100)
        with closing(sqlite3.connect(self.source)) as src, src:
            src.execute("INSERT INTO quota_snapshots VALUES (8,'c','chat',null,null,?,?)",
                        (later,'{"retired":true}'))
            src.execute("INSERT INTO quota_snapshots VALUES (9,'c','completions',50,?,?,null)",(reset,later))
        q = quotas()
        self.assertNotIn("chat",q)
        self.assertEqual((q["completions"]["pct"],q["completions"]["used_count"]),(50,None))
    def test_project_limits_are_account_specific_and_follow_pacific_dst(self):
        options = self.store.with_name("options.json")
        options.write_text(json.dumps({"gemini_limits": [
            {"connection_id": "a", "model": "example", "observed_on": "2026-03-07",
             "rpm": 4, "input_tpm": 1000, "rpd": 50}]}), encoding="utf-8")
        accounts = [{"id": "a", "provider": "gemini"}, {"id": "b", "provider": "gemini"}]
        attach_project_limits(accounts, options, datetime(2026, 3, 8, 12, tzinfo=timezone.utc))
        self.assertEqual(accounts[0]["project_daily_reset"], "2026-03-09T00:00:00-07:00")
        self.assertEqual(accounts[0]["project_limits"][0]["rpd"], 50)
        self.assertNotIn("project_limits", accounts[1])
    def test_calendar_filters_and_quota(self):
        self.sync(); self.sync()
        data=t.dashboard(self.store,"all",now=self.now)
        token=lambda k:data["totals"][k]["input"]+data["totals"][k]["output"]
        self.assertEqual([token(k) for k in ("day","week","month","year","all")],[60,70,60,75,75])
        self.assertEqual(data["totals"]["all"]["requests"],4)
        self.assertEqual([q["pct"] for q in data["accounts"][1]["quota"]],[25])
        self.assertEqual(data["totals"]["day"]["errors"],1)
        self.assertEqual(len(data["models"]),4)
        for group,expected in [("agent",8),("text",50),("unknown",4)]:
            self.assertEqual(t.dashboard(self.store,mode=group,now=self.now)["totals"]["all"]["input"],expected)
        self.assertEqual(t.dashboard(self.store,account="a",now=self.now)["totals"]["all"]["input"],12)
        self.assertEqual(len(data["recent"]),4)
    def test_source_retention_and_updates(self):
        self.sync()
        with closing(sqlite3.connect(self.source)) as src, src:
            src.execute("DELETE FROM usage_history WHERE id=2")
            src.execute("UPDATE usage_history SET tokens_input=55 WHERE id=3")
        self.sync()
        data=t.dashboard(self.store,"all",now=self.now)
        self.assertEqual(data["totals"]["all"]["input"],67)
        self.assertEqual(data["totals"]["all"]["requests"],4)
        self.assertEqual(t.dashboard(self.store,"all",page=1,now=self.now)["recent"],[])
    def test_non_numeric_filters(self):
        self.sync()
        with self.assertRaises(ValueError): t.dashboard(self.store,"invalid")
        with self.assertRaises(ValueError): t.dashboard(self.store,"day",mode="bogus")
    def test_chart_includes_both_dst_hours(self):
        now=datetime(2026,10,25,3,10,tzinfo=timezone.utc)
        rows=t.chart_buckets("day",[{"period":"2026-10-25 02 +0200","input":9,"output":1}],
                             "2026-10-24T20:00:00Z",now)
        self.assertIn("2026-10-25 02 +0200",[r["period"] for r in rows])
        self.assertIn("2026-10-25 02 +0100",[r["period"] for r in rows])
        self.assertEqual(sum(r["input"] for r in rows),9)
    def test_past_day_excludes_later_history(self):
        self.sync()
        data=t.dashboard(self.store,"week",now=self.now,asof="2026-11-30")
        self.assertEqual(data["totals"]["all"]["input"],12)
        self.assertEqual(data["totals"]["day"]["input"],8)
        self.assertEqual(len(data["recent"]),1)
        with self.assertRaises(ValueError): t.dashboard(self.store,now=self.now,asof="2027-01-01")
if __name__=="__main__": unittest.main()
