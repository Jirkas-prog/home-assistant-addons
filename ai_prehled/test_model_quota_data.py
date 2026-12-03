import json
import sqlite3
import unittest
from datetime import datetime, timedelta, timezone

import model_quotas as quotas
import telemetry


class ModelQuotaTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(telemetry.SCHEMA + quotas.SCHEMA)
        self.now = datetime(2026, 12, 3, 10, 0, 0, tzinfo=timezone.utc)
        self.accounts = []
        self.catalog = []
        self.sequence = 0
        telemetry.remember(self.db, "updated", quotas.iso(self.now))

    def account(self, provider, aid, *, group=None, active=1):
        self.db.execute("INSERT INTO accounts VALUES (?,?,?,?)", (aid,provider,provider,active))
        self.db.execute("INSERT INTO quota_account_meta VALUES (?,?,NULL)", (aid,group))
        account = dict(id=aid,provider=provider,active=active,quota=[])
        self.accounts.append(account)
        return account

    def fact(self, provider, model, aid, seconds_ago, *, tin=10, ok=1):
        stamp = quotas.iso(self.now - timedelta(seconds=seconds_ago))
        self.sequence += 1
        self.db.execute("INSERT INTO facts VALUES (?,?,?,?,?,NULL,'unknown',?,1,?,'','')",
                        (self.sequence,stamp,provider,model,aid,tin,ok))

    def add_gemini(self, aid="g", group=None):
        account = self.account("gemini",aid,group=group)
        account["project_limits"] = [dict(model="Gemini 3 Flash", observed="2026-12-01",
                                          rpm=5,input_tpm=250,rpd=20)]
        return account

    def result(self):
        result = quotas.report(self.db,self.accounts,self.catalog,self.now)
        self.models = {(m["provider"],m["model"]):m for m in result["models"]}
        self.limits = result["limits"]
        return result

    def refs(self, provider, model, aid):
        member = next(m for m in self.models[provider,model]["accounts"] if m["id"]==aid)
        return {self.limits[i]["kind"]:i for i in member["limit_ids"]}

    def metrics(self, provider, model, aid):
        return {k:self.limits[i] for k,i in self.refs(provider,model,aid).items()}

    def test_empty_store_before_first_successful_collection(self):
        self.db.execute("DELETE FROM meta")
        self.assertEqual(self.result(),dict(models=[],limits={}))

    def test_zero_use_today_matches_preview_and_counts_only_a_fresh_covered_window(self):
        self.add_gemini()
        model = "gemini-3-flash-preview"
        self.fact("gemini",model,"g",86400)
        self.result()
        data = self.metrics("gemini",model,"g")
        self.assertEqual(set(data),{"rpm","input_tpm","rpd"})
        for reading in data.values():
            self.assertEqual((reading["state"],reading["used"],reading["remaining_pct"]),
                             ("estimated",0,100))
        self.assertEqual(data["rpd"]["reset"],"2026-12-04T08:00:00.000Z")
        self.assertIsNone(data["rpm"]["reset"])
        self.assertEqual(data["rpd"]["observed"],quotas.iso(self.now))
        telemetry.remember(self.db,"updated",quotas.iso(self.now-timedelta(minutes=6)))
        self.result()
        self.assertEqual(self.metrics("gemini",model,"g")["rpd"]["state"],"ceiling")
        self.assertIsNone(self.metrics("gemini",model,"g")["rpd"]["remaining_pct"])

    def test_ambiguous_projects_missing_usage_and_exact_zero(self):
        model = "gemini-3-flash-preview"
        self.add_gemini()
        self.fact("gemini",model,"g",86400)
        self.fact("gemini",model,"g",3,tin=None)
        self.result()
        data = self.metrics("gemini",model,"g")
        self.assertEqual(data["rpm"]["remaining"],4)
        self.assertEqual(data["input_tpm"]["state"],"ceiling")
        self.fact("gemini",model,"g",4,tin=240)
        self.account("gemini","other")
        self.result()
        self.assertIsNone(self.metrics("gemini",model,"g")["rpd"]["remaining"])
        self.db.execute("UPDATE quota_account_meta SET project_group='same'")
        self.fact("gemini",model,"other",2,tin=10)
        self.db.execute("UPDATE facts SET tin=1 WHERE tin IS NULL")
        self.result()
        first = self.metrics("gemini",model,"g")
        self.assertEqual((first["input_tpm"]["remaining"],first["input_tpm"]["remaining_pct"]),(0,0))
        self.assertEqual(first["rpd"]["used"],3)
        self.assertEqual(self.refs("gemini",model,"g"),self.refs("gemini",model,"other"))

    def test_unknown_account_prevents_estimates_but_keeps_exact_ceilings(self):
        model = "gemini-3-flash-preview"
        self.add_gemini()
        self.fact("gemini",model,"g",86400)
        self.fact("gemini",model,"",3)
        self.result()
        reading = self.metrics("gemini",model,"g")["rpd"]
        self.assertEqual((reading["state"],reading["limit"],reading["remaining_pct"]),("ceiling",20,None))

    def test_explicit_zero_quota_stays_zero_even_with_fresh_usage(self):
        account = self.add_gemini()
        account["project_limits"][0]["rpm"] = 0
        model = "gemini-3-flash-preview"
        self.fact("gemini",model,"g",86400)
        self.result()
        reading = self.metrics("gemini",model,"g")["rpm"]
        self.assertEqual((reading["state"],reading["source"],reading["limit"],reading["remaining"],
                          reading["remaining_pct"]),("ceiling","configuration",0,0,None))

    def test_synced_membership_does_not_add_global_capabilities_or_failed_or_removed_models(self):
        self.account("groq","a")
        self.account("groq","b",active=0)
        self.db.executemany("INSERT INTO caps VALUES ('groq',?,1)",[("global-model",),("groq/compound",)])
        self.db.execute("INSERT INTO quota_members VALUES ('groq','groq/compound','a','Compound',NULL,NULL)")
        self.fact("groq","former","a",86400)
        self.fact("groq","not-available","a",1,ok=0)
        self.fact("groq","disabled","b",2)
        self.catalog = [dict(id="groq/other",name="Other",tools=False)]
        self.result()
        self.assertEqual(set(self.models),{("groq","groq/compound")})
        row = self.models["groq","groq/compound"]
        self.assertEqual((row["tools"],row["accounts"][0]["evidence"]),(1,"account"))
        self.assertEqual(row["accounts"][0]["limit_ids"],[])

    def test_free_limits_shared_only_across_free_models_and_restart_does_not_hide_spend(self):
        account = self.account("openrouter","or")
        observed = quotas.iso(self.now-timedelta(seconds=10))
        account["quota"] = [dict(kind="free_daily",pct=0,used_count=0,total_count=50,
                                 observed=observed,reset="2026-12-04T00:00:00Z")]
        self.fact("openrouter","v/a:free","or",86400)
        self.fact("openrouter","v/a:free","or",3)
        self.fact("openrouter","v/paid","or",4)
        self.catalog = [dict(id="openrouter/v/b:free",name="B",tools=False)]
        self.result()
        first = self.metrics("openrouter","v/a:free","or")["free_daily"]
        self.assertEqual((first["state"],first["used"],first["remaining"],first["source"]),
                         ("estimated",1,49,"local_usage"))
        self.assertEqual(self.refs("openrouter","v/a:free","or"),self.refs("openrouter","v/b:free","or"))
        self.assertFalse(self.refs("openrouter","v/paid","or"))

    def test_copilot_keeps_unknown_credits_and_does_not_mix_inline_completions_into_chat(self):
        account = self.account("github","h")
        self.fact("github","m","h",3)
        base = dict(observed=quotas.iso(self.now),reset=None)
        account["quota"] = [dict(kind="chat",pct=100,used_count=10,total_count=10,**base),
                            dict(kind="ai_credits",pct=None,used_count=0,total_count=None,**base),
                            dict(kind="completions",pct=0,used_count=0,total_count=100,**base)]
        self.result()
        data=self.metrics("github","m","h")
        self.assertEqual(set(data),{"chat","ai_credits"})
        self.assertEqual((data["chat"]["state"],data["chat"]["remaining_pct"]),("measured",0))
        self.assertEqual((data["ai_credits"]["state"],data["ai_credits"]["remaining_pct"]),("unknown",None))

    def test_discovery_import_validates_input_and_preserves_scopes(self):
        source=sqlite3.connect(":memory:")
        self.addCleanup(source.close)
        source.executescript("""
            CREATE TABLE provider_connections(id TEXT,provider TEXT,project_id TEXT,provider_specific_data TEXT);
            CREATE TABLE key_value(namespace TEXT,key TEXT,value TEXT);
            INSERT INTO provider_connections VALUES ('a','groq',NULL,'{}'),('b','groq',NULL,'{}');
        """)
        source.executemany("INSERT INTO key_value VALUES (?,?,?)",[
            ("syncedAvailableModels","groq:a",json.dumps([{"id":"x","name":"X","supportsTools":True},
                {"id":"disabled","supportedInApi":False},{"id":"unconfirmed","catalogOrigin":"registry"}])),
            ("syncedAvailableModels","groq:b","malformed"),
            ("customModels","groq",json.dumps(["custom"])),
            ("providerLimitsCache","a",json.dumps(dict(fetchedAt=quotas.iso(self.now),modelQuotas={
                "x":dict(remainingPercentage=0),"unrelated":dict(remainingPercentage=100)}))),
        ])
        self.account("groq","a")
        self.account("groq","b")
        quotas.sync_source(source,self.db)
        self.result()
        self.assertEqual(set(self.models),{("groq","x"),("groq","custom")})
        self.assertEqual(self.models["groq","x"]["tools"],1)
        self.assertEqual([x["id"] for x in self.models["groq","custom"]["accounts"]],["b"])
        self.assertEqual(self.metrics("groq","x","a")["model_quota"]["remaining_pct"],0)
        source.execute("UPDATE key_value SET value='[]' WHERE namespace='syncedAvailableModels' AND key='groq:a'")
        quotas.sync_source(source,self.db)
        self.result()
        self.assertEqual(set(self.models),{("groq","custom")})
