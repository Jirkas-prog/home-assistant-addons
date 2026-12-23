"""Run with python -B tests/test_install_knowledge.py from the repository root."""
from copy import deepcopy
import asyncio
import json
from pathlib import Path
import secrets
import sys
import tempfile
import unittest
from unittest.mock import patch
import time
import uuid

from aiohttp import ClientSession, Fingerprint, ServerFingerprintMismatch, web

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "install_knowledge"))
import server
import analytics_db


ARTICLE = {
    "id": "test-1", "topic": "Test", "title": "Čísla", "summary": "Úvod",
    "body": "Řádek 1\nŘádek 2.", "question": "Kolik?", "answer": "Dva.",
    "sources": [{"title": "Zdroj", "url": "https://example.org/data"}],
}


def feed(*articles):
    return json.dumps({"version": 1, "articles": articles or [ARTICLE]}, ensure_ascii=False).encode()


def event(kind="visit", **changes):
    return {"uid": str(uuid.uuid4()), "ts": time.time_ns() // 1_000_000,
            "scope": "account", "session": str(uuid.uuid4()), "article": "test-1",
            "kind": kind, "tag": "", "visible": 0, "active": 0, "held": 0,
            "depth": 0, "position": 0, **changes}


def feedback(**changes):
    context = {"client": "android", "page": "feed", "view": "quiz", "section": "RF",
               "source": "ha", "articleId": "test-1", "articleTitle": "Čísla", "topic": "Test",
               "position": 1}
    return {"id": uuid.uuid4().hex, "text": "Doplnit názorný graf.", "openedAt": 1_700_000_000_000,
            "context": context, **changes}


class ValidationTests(unittest.TestCase):
    def test_bad_documents(self):
        for data in [b"{}", b"null", b"{", b"\xff", b'{"version":1,"articles":[]}',
                     feed(ARTICLE, ARTICLE), feed({**ARTICLE, "id": "../test"}),
                     feed({**ARTICLE, "title": "\n"}), feed({**ARTICLE, "question": "a" * 601}),
                     feed({**ARTICLE, "body": "🍋" * 6001}), feed({**ARTICLE, "sources": []}),
                     feed({**ARTICLE, "sources": [{"title": "X", "url": "http://example.org"}]}),
                     feed({**ARTICLE, "sources": [{"title": "X", "url": "https://a:b@example.org"}]}),
                     feed() + b" " * server.MAX_BYTES]:
            with self.assertRaises((ValueError, KeyError, TypeError)):
                server.validate(data)
        server.validate(feed() + b" " * (server.MAX_BYTES - len(feed())))

    def test_bad_options(self):
        for token in [None, "", "!" * 32, "x" * 31, "x" * 129]:
            with self.assertRaises(ValueError):
                server.create_app(token)
        for config in [{"keyfile": "key.pem"}, {"keyfile": "../key.pem", "certfile": "cert.pem"}]:
            with self.assertRaises(ValueError):
                server.tls_context(config)

    def test_manual_certificate_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, pin = server.tls_context({}, root)
            self.assertRegex(pin, r"^[a-f0-9]{64}$")
            self.assertEqual(pin, server.tls_context({}, root)[1])
            manual = {"certfile": "identity.pem", "keyfile": "identity.pem"}
            self.assertEqual(pin, server.tls_context(manual, ssl_dir=root)[1])

    @unittest.skipUnless(sys.platform == "linux", "HA runs on Linux")
    def test_no_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "good.json").write_bytes(feed())
            (root / "feed.json").symlink_to(root / "good.json")
            (root / "sub").symlink_to(root)
            for path in [root / "feed.json", root / "sub" / "good.json"]:
                with self.assertRaises(OSError):
                    server.read_feed(path)


class HttpsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.root = root
        self.feed_path = root / "feed.json"
        self.feed_path.write_bytes(feed())
        token = secrets.token_urlsafe(32)
        self.auth = {"Authorization": "Bearer " + token}
        context, fingerprint = server.tls_context({}, root)
        self.pin = Fingerprint(bytes.fromhex(fingerprint))
        self.fallback = root / "default-feed.json"
        self.fallback.write_bytes(feed({**ARTICLE, "id": "default"}))
        app = server.create_app(token, self.feed_path, root, self.fallback)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=context)
        await site.start()
        self.url = f"https://127.0.0.1:{runner.addresses[0][1]}/v1/feed"
        self.client = ClientSession()
        self.addAsyncCleanup(self.client.close)

    async def test_token_pin_and_paths(self):
        with self.assertRaises(ServerFingerprintMismatch):
            await self.client.get(self.url, ssl=Fingerprint(bytes(32)), headers=self.auth)
        for headers in [{}, {"Authorization": "Bearer wrong"},
                        [*self.auth.items(), *self.auth.items()]]:
            async with self.client.get(self.url, headers=headers, ssl=self.pin) as response:
                self.assertEqual(response.status, 401)
                self.assertFalse(await response.read())
        for suffix in ["/", "?token=hidden", "/feed.json"]:
            async with self.client.get(self.url + suffix, ssl=self.pin, headers=self.auth) as response:
                self.assertEqual(response.status, 404)
        async with self.client.post(self.url, ssl=self.pin, headers=self.auth) as response:
            self.assertEqual(response.status, 405)

    async def test_etag_reload_and_unavailable(self):
        async with self.client.get(self.url, headers=self.auth, ssl=self.pin) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(await response.read(), feed())
            self.assertEqual(response.charset, "utf-8")
            self.assertIn("no-store", response.headers["Cache-Control"])
            etag = response.headers["ETag"]
        headers = {**self.auth, "If-None-Match": etag}
        async with self.client.get(self.url, headers=headers, ssl=self.pin) as response:
            self.assertEqual(response.status, 304)
            self.assertFalse(await response.read())
        changed = deepcopy(ARTICLE)
        changed["title"] = "Doplněno"
        self.feed_path.write_bytes(feed(changed))
        async with self.client.get(self.url, headers=headers, ssl=self.pin) as response:
            self.assertEqual(response.status, 200)
            self.assertNotEqual(response.headers["ETag"], etag)
            self.assertEqual(await response.read(), feed(changed))
        self.feed_path.unlink()
        async with self.client.get(self.url, headers=headers, ssl=self.pin) as response:
            self.assertEqual(await response.read(), self.fallback.read_bytes())
        for data in [b"secret not JSON", b"a" * (server.MAX_BYTES + 1)]:
            self.feed_path.write_bytes(data)
            async with self.client.get(self.url, headers=headers, ssl=self.pin) as response:
                self.assertEqual(response.status, 503)
                self.assertEqual(await response.json(), {"error": "feed_unavailable"})

    async def api(self, method, path, status=200, auth=None, **options):
        async with self.client.request(method, self.url[:-4] + path, ssl=self.pin,
                                       headers=self.auth if auth is None else auth, **options) as r:
            self.assertEqual(r.status, status)
            self.assertIn("no-store", r.headers["Cache-Control"])
            if status == 200:
                return await r.json()

    async def test_feedback_is_atomic_idempotent_and_independent_of_learning_events(self):
        item = feedback()
        start = time.time_ns() // 1_000_000
        replies = await asyncio.gather(*(self.api("POST", "feedback", json=item) for _ in range(3)))
        self.assertEqual(replies, [{"ok": True, "id": item["id"]}] * 3)
        first = await self.api("GET", "feedback")
        self.assertEqual(first["account"], "owner")
        row, = first["feedback"]
        self.assertLessEqual(start, row["receivedAt"])
        self.assertLessEqual(row["receivedAt"], time.time_ns() // 1_000_000)
        self.assertEqual(row, dict(item, account="owner", receivedAt=row["receivedAt"]))
        # Reordering object keys is harmless, changing any submitted value is a conflict.
        await self.api("POST", "feedback", json=dict(item, context=dict(reversed(item["context"].items()))))
        for changes in ({"text": "Changed"}, {"openedAt": item["openedAt"] + 1},
                        {"context": dict(item["context"], view="answer")}):
            await self.api("POST", "feedback", 409, json=dict(item, **changes))
        self.assertEqual((await self.api("GET", "summary?scope=account"))["count"], 0)
        self.assertEqual(await self.api("GET", "events?after=0"), {"events": [], "next": 0})
        self.assertEqual(await self.api("GET", "feed"), json.loads(feed()))
        await self.api("DELETE", "events")
        db = self.root / "analytics.sqlite3"
        with patch.object(analytics_db, "RETENTION_MS", -1):
            analytics_db.transaction(db, "prune")
        analytics_db.transaction(db, "init", None, ["owner"])
        self.assertEqual(await self.api("GET", "feedback"), first)
        self.assertNotIn(self.auth["Authorization"][7:].encode(), db.read_bytes())

    async def test_feedback_pages_survive_new_submissions(self):
        items = [feedback() for _ in range(5)]
        for item in items:
            await self.api("POST", "feedback", json=item)
        first = (await self.api("GET", "feedback?limit=2"))["feedback"]
        self.assertEqual([x["id"] for x in first], [items[4]["id"], items[3]["id"]])
        await self.api("POST", "feedback", json=feedback())
        cursor = first[-1]["id"]
        rest = (await self.api("GET", "feedback?before=" + cursor + "&limit=3"))["feedback"]
        self.assertEqual([x["id"] for x in rest], [x["id"] for x in items[2::-1]])
        self.assertEqual((await self.api("GET", "feedback?before=" + rest[-1]["id"]))["feedback"], [])
        for bad in ["", "anything", cursor + "&before=" + cursor]:
            await self.api("GET", "feedback?before=" + bad, 400)

    async def test_feedback_limits_auth_and_exact_snapshot(self):
        item = feedback()
        ctx = item["context"]
        for method in ["GET", "POST"]:
            await self.api(method, "feedback", 401, auth={})
            await self.api(method, "feedback", 401, auth={**self.auth, "X-Knowledge-Account": "other"})
        await self.api("DELETE", "feedback", 405)
        await self.api("POST", "feedback?limit=1", 400, json=item)
        await self.api("POST", "feedback", 415, data=json.dumps(item))
        await self.api("POST", "feedback", 415, json=item,
                       auth={**self.auth, "Content-Encoding": "identity"})
        for suffix in ["limit=0", "limit=-1", "limit=101", "limit=1&limit=2", "account=other", "limit=2.0"]:
            await self.api("GET", "feedback?" + suffix, 400)
        for bad in [[], {}, dict(item, account="other"), dict(item, session="extra"),
                    dict(item, receivedAt=1), dict(item, id="a" * 31), dict(item, id="A" * 32),
                    *(dict(item, openedAt=v) for v in [True, "1", 0, -1, 1.5, 2**53]),
                    *(dict(item, text=v) for v in [None, "", "   ", "a\nb", "\r", "x\u2028y",
                                                    "\x00x", "a" * 1001, "🍋" * 501]),
                    dict(item, context=[]), dict(item, context={}),
                    *(dict(item, context=dict(ctx, **fields)) for fields in [
                        {"token": "extra"}, {"page": "bad"}, {"view": ["main"]}, {"client": "web"},
                        {"position": False}, {"position": 1001}, {"position": -1}, {"source": "url"},
                        {"articleId": "../bad"}, {"articleId": "a" * 97}, {"articleId": ""},
                        {"articleTitle": "x" * 201}, {"topic": "x" * 65}, {"section": "x" * 129},
                        {"section": "bad\nline"}, {"articleTitle": None}])]:
            await self.api("POST", "feedback", 400, json=bad)
        self.assertEqual((await self.api("GET", "feedback"))["feedback"], [])
        headers = {**self.auth, "Content-Type": "application/json"}
        raw = json.dumps(dict(item, text="🍋" * 500)).encode()
        await self.api("POST", "feedback", 413, auth=headers, data=raw.ljust(analytics_db.FEEDBACK_BYTES + 1))
        await self.api("POST", "feedback", auth=headers, data=raw.ljust(analytics_db.FEEDBACK_BYTES))
        await self.api("POST", "feedback", json=feedback(context=dict(ctx, page="stats", view="history", position=0)))
        self.assertEqual(len((await self.api("GET", "feedback"))["feedback"]), 2)

    async def test_feedback_is_scoped_by_principal_and_current_visible_articles(self):
        keys = {secrets.token_hex(32): name for name in ["alice", "bob", "alice", "no_grants"]}
        a, b, rotated, none = [{"Authorization": "Bearer " + key} for key in keys]
        revoked = set()

        def provider(account, db):
            if account == "no_grants":
                raise PermissionError("No accessible collections")
            return feed(dict(ARTICLE, id="replacement")) if account in revoked else feed()

        await self.use_accounts(keys.get, provider)
        item = feedback()
        general = dict(item["context"], page="settings", view="main", section="", position=0,
                       articleId="", articleTitle="", topic="")
        other = feedback(context=general)
        await self.api("POST", "feedback", auth=a, json=other)
        await self.api("POST", "feedback", auth=a, json=item)
        await self.api("POST", "feedback", auth=b, json=dict(item, text="Different author"))
        await self.api("POST", "feedback", 403, auth=none, json=item)
        await self.api("POST", "feedback", auth=none, json=other)
        self.assertEqual([x["id"] for x in (await self.api("GET", "feedback", auth=rotated))["feedback"]],
                         [item["id"], other["id"]])
        self.assertEqual((await self.api("GET", "feedback", auth=b))["feedback"][0]["text"], "Different author")
        self.assertEqual((await self.api("GET", "feedback?before=" + other["id"], auth=b))["feedback"], [])
        revoked.add("alice")
        await self.api("POST", "feedback", 403, auth=a, json=item)
        got = await self.api("GET", "feedback?limit=1", auth=a)
        self.assertEqual([x["id"] for x in got["feedback"]], [other["id"]])
        for source in ["starter", "smb", "github"]:
            await self.api("POST", "feedback", auth=none,
                           json=feedback(context=dict(item["context"], source=source, view="why")))
        self.assertEqual(len((await self.api("GET", "feedback", auth=none))["feedback"]), 4)
        revoked.clear()
        self.assertEqual(len((await self.api("GET", "feedback", auth=rotated))["feedback"]), 2)
        # Reconfiguring grants hides cards. Explicit removal of a principal retires only their feedback.
        db = self.root / "analytics.sqlite3"
        analytics_db.transaction(db, "init", None, ["bob", "no_grants"])
        self.assertEqual((await self.api("GET", "feedback", auth=a))["feedback"], [])
        self.assertEqual(len((await self.api("GET", "feedback", auth=b))["feedback"]), 1)
        self.assertFalse(any(token.encode() in db.read_bytes() for token in keys))

    async def test_validation_auth_atomicity(self):
        for method, path in [("GET", "summary?scope=account"), ("GET", "events?after=0"),
                             ("POST", "events"), ("DELETE", "events")]:
            await self.api(method, path, 401, auth={"X-Install-Key": secrets.token_hex(32)})
        self.assertEqual(await self.api("POST", "events", json={"events": []}), {"ok": True})
        for bad in [{"events": [event(), event(active=-1)]}, {"events": [event(depth=101)]},
                    {"events": [event(uid="invalid")]}, {"events": [event(tag="a" * 161)]},
                    {"events": [event(kind="unrecognized")]}, {"events": [event(key="extra")]},
                    {"events": [event(scope="other")]}, {"events": [event()] * 101}, [], None]:
            await self.api("POST", "events", 400, data=json.dumps(bad).encode(),
                           auth={**self.auth, "Content-Type": "application/json"})
        await self.api("POST", "events", 413, data=b"x" * (server.MAX_BATCH_BYTES + 1),
                       auth={**self.auth, "Content-Type": "application/json"})
        await self.api("POST", "events", 415, data="unexpected")
        for bad in ["events?after=-1", "events?after=0&after=1", "events?after=abc",
                    "summary?scope=invalid", "summary?scope=account&token=unexpected"]:
            await self.api("GET", bad, 400)
        self.assertEqual(await self.api("GET", "events?after=0"), {"events": [], "next": 0})

    async def test_summary_retry_retention_and_history(self):
        visit = event()
        batch = [visit, {**visit, "uid": str(uuid.uuid4())},
                 event("time", visible=1900, active=1400, depth=85),
                 event("hold", held=301, tag="next"), event("hold", held=100, tag="cancel"),
                 event("source"), event("detail"), event("skip"), event("vote", tag="known"),
                 event("heart", tag="yes"), event("recall", tag="yes"), event("recall", tag="no"),
                 event("menu", article="", tag="topics"), event("menu", article="", tag="topics"),
                 event("filter", article="", tag="RF"), event(scope="bundled"), event(ts=1)]
        await asyncio.gather(*(self.api("POST", "events", json={"events": batch}) for _ in range(3)))
        report = await self.api("GET", "summary?scope=account")
        self.assertEqual(report["count"], len(batch) - 1)
        self.assertEqual(report["sessions"], 1)
        self.assertEqual(report["days"], 1)
        self.assertEqual(report["menus"], [["menu", "topics", 2], ["filter", "RF", 1]])
        self.assertEqual(report["rows"], {"test-1": {
            "visits": 2, "visible": 1900, "active": 1400, "held": 401, "holds": 2, "ready": 1,
            "skips": 1, "readyTime": 301, "sources": 1, "depth": 85, "details": 1,
            "attempts": 2, "correct": 1, "last": max(item["ts"] for item in batch[:12])}})
        db = self.root / "analytics.sqlite3"
        signals = analytics_db.history(db, "owner")
        self.assertEqual([x["kind"] for x in signals],
                         ["visit", "visit", "vote", "heart", "recall", "recall", "visit"])
        self.assertFalse(analytics_db.history(db, "other"))
        self.assertNotIn(self.auth["Authorization"][7:].encode(), db.read_bytes())
        analytics_db.transaction(db, "init")
        self.assertEqual(await self.api("GET", "summary?scope=account"), report)
        with patch.object(analytics_db, "MAX_EVENTS", 3):
            await self.api("POST", "events", json={"events": [event()]})
            self.assertEqual((await self.api("GET", "summary?scope=account"))["count"], 3)
        with patch.object(analytics_db, "RETENTION_MS", -1):
            analytics_db.transaction(db, "prune")
        self.assertFalse((await self.api("GET", "events?after=0"))["events"])

    async def test_paginated_export(self):
        batch = [event(position=i) for i in range(251)]
        for i in range(0, len(batch), 100):
            await self.api("POST", "events", json={"events": batch[i:i+100]})
        first = await self.api("GET", "events?after=0")
        second = await self.api("GET", f"events?after={first['next']}")
        self.assertEqual(first["next"], 250)
        self.assertEqual(second["next"], 0)
        all_events = first["events"] + second["events"]
        self.assertEqual([{k:v for k,v in e.items() if k != "seq"} for e in all_events], batch)

    async def test_search_diacritics_limits_and_rejection(self):
        examples = [{**ARTICLE, "id": f"id-{i}", "tags": ["Příjem"], "folder": "Věda"}
                    for i in range(60)]
        self.feed_path.write_bytes(feed(*examples))
        for term in ["cisla", "UVOD", "radek", "test", "prijem", "VĚDA"]:
            hits = await self.api("GET", "search", params={"q": term})
            self.assertEqual(hits, {"version": 1, "articles": examples[:50]})
        for query in ["", "?q=", "?q=++", "?q=x&other=1", "?q=1&q=2", "?q=" + "a" * 129]:
            await self.api("GET", "search" + query, 400)
        self.assertEqual((await self.api("GET", "search?q=absent"))["articles"], [])
        await self.api("GET", "search?q=cisla", 401, auth={})

    async def use_accounts(self, resolve, provider):
        context, _ = server.tls_context({}, self.root)
        app = server.create_app(self.auth["Authorization"][7:], data=self.root, resolve=resolve,
                                feed_provider=provider)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=context)
        await site.start()
        self.url = f"https://127.0.0.1:{runner.addresses[0][1]}/v1/feed"

    @unittest.skipUnless(sys.platform == "linux", "HA uses descriptor-relative Linux file access")
    async def test_real_accounts_ranking_and_revoked_folder(self):
        from accounts import Accounts
        token = secrets.token_hex(32)
        auth = {"Authorization": "Bearer " + token}
        options = {"accounts": [{"id": "reader", "token": token, "folders": "science,arts"}]}
        for folder, title in [("science", "Resonance"), ("arts", "Mosaic")]:
            (self.root / folder).mkdir()
            doc = feed({**ARTICLE, "title": title, "topic": folder, "tags": [title]})
            (self.root / folder / "feed.json").write_bytes(doc)
        users = Accounts(options, self.root, self.fallback, server.validate)
        await self.use_accounts(users.resolve, users.feed)
        before = (await self.api("GET", "feed", auth=auth))["articles"]
        self.assertEqual([x["title"] for x in before], ["Resonance", "Mosaic"])
        self.assertNotEqual(before[0]["id"], before[1]["id"])
        await self.api("POST", "events", auth=auth, json={
            "events": [event("vote", article=before[1]["id"], tag="np")]})
        ranked = (await self.api("GET", "feed", auth=auth))["articles"]
        self.assertEqual(ranked[0]["title"], "Mosaic")
        users.grants["reader"] = ["science"]
        self.assertEqual((await self.api("GET", "search?q=mosaic", auth=auth))["articles"], [])
        self.assertEqual((await self.api("GET", "feed", auth=auth))["articles"], before[:1])
        users.grants["reader"] = []
        await self.api("GET", "feed", 403, auth=auth)
        await self.api("GET", "search?q=test", 403, auth=auth)

    async def test_account_isolation_token_rotation_and_deletion(self):
        keys = {secrets.token_hex(32): name for name in ["alice", "bob", "alice", "blocked"]}
        a, b, same, blocked = [{"Authorization": "Bearer " + k, "X-Install-Key": secrets.token_hex(32)}
                               for k in keys]

        def provider(account, db):
            if account == "blocked":
                raise PermissionError("restricted")
            return feed({**ARTICLE, "id": account, "folder": account})

        await self.use_accounts(keys.get, provider)
        await self.api("GET", "feed", 401)  # No fallback to a bootstrap token.
        await self.api("POST", "events", 401, auth={**a, "X-Knowledge-Account": "bob"},
                       json={"events": [event()]})
        await self.api("GET", "feed", 401, auth=[*a.items(), ("X-Knowledge-Account", "alice"),
                                                ("X-Knowledge-Account", "alice")])
        await self.api("GET", "feed", auth={**a, "X-Knowledge-Account": "alice"})
        await self.api("GET", "feed", 403, auth=blocked)
        await self.api("GET", "search?q=cisla", 403, auth=blocked)
        self.assertEqual((await self.api("GET", "search?q=alice", auth=b))["articles"], [])
        self.assertEqual((await self.api("GET", "search?q=alice", auth=a))["articles"][0]["id"], "alice")
        for auth, account in ((a, "alice"), (same, "alice"), (b, "bob")):
            self.assertEqual((await self.api("GET", "feed", auth=auth))["articles"][0]["id"], account)
        batch = {"events": [event(), event(scope="bundled")]}
        await self.api("POST", "events", auth=a, json=batch)
        await self.api("POST", "events", auth=same, json=batch)
        self.assertEqual((await self.api("GET", "summary?scope=account", auth=same))["count"], 2)
        self.assertEqual((await self.api("GET", "events?after=0", auth=b))["events"], [])
        await self.api("POST", "events", auth=b, json=batch)
        self.assertEqual(await self.api("DELETE", "events", auth=same), {"ok": True})
        for auth, count in ((a, 0), (b, 2)):
            self.assertEqual((await self.api("GET", "summary?scope=account", auth=auth))["count"], count)
        blob = (self.root / "analytics.sqlite3").read_bytes()
        for token in keys:
            self.assertNotIn(token.encode(), blob)
        self.assertNotIn(a["X-Install-Key"].encode(), blob)


if __name__ == "__main__":
    unittest.main()
