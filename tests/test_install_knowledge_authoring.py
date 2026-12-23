"""Integration checks for the Ingress editor, private storage and inherited folder grants."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "install_knowledge"))
from accounts import Accounts
import analytics_db
import authoring
import panel
import server

HEADERS = {"X-Remote-User-Id": "a" * 32, "X-Remote-User-Groups": "system-admin"}
PAIR = {"question": "Jaká je jednotka síly?", "answer": "Newton"}
ARTICLE = {**PAIR, "topic": "Fyzika", "title": "Síla", "summary": "Váha v kufru",
           "body": "Údaj v newtonech.", "tags": ["mechanika"],
           "learning": {"level": 1, "skill": "interpret", "concepts": ["síla"],
                        "prerequisites": [], "aliases": ["force"]},
           "sources": [{"title": "Příklad", "url": "https://example.org/force"}]}


def commit_form(preview):
    return {"op": "commit", **{k: preview[k] for k in ("folder", "preview", "revision")}}


class AuthoringTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.share = self.root / "share"
        self.share.mkdir()
        self.db = self.root / "qa.sqlite"
        analytics_db.transaction(self.db, "init")
        self.directory = self.root / "accounts.sqlite3"
        self.users = Accounts({"accounts": [{"id": uid, "folders": "starter"} for uid in ("anna", "ivo")]},
                              self.share, server.DEFAULT_FEED, server.validate, db_path=self.directory)
        self.enterContext(patch.object(panel, "SUPERVISOR_IP", "127.0.0.1"))
        self.client = TestClient(TestServer(panel.create_panel(self.users, self.db, "b" * 64)))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def api(self, path="", data=None, status=200, headers=HEADERS):
        res = await self.client.request("GET" if data is None else "POST", "/api/studio" + path,
                                        json=data, headers=headers)
        self.assertEqual(res.status, status, path)
        self.assertIn("no-store", res.headers["Cache-Control"])
        return await res.json()

    async def folder(self, name="Slovíčka", parent="", kind="study"):
        result = await self.api("/folders", {"op": "create", "name": name, "parent": parent, "kind": kind})
        return result["id"]

    async def grants(self, uid, folders):
        return await self.api("/users", {"op": "update", "id": uid, "name": uid, "folders": folders})

    async def preview(self, folder, text, fmt="auto", status=200):
        return await self.api("/import", {"op": "preview", "folder": folder, "format": fmt, "text": text},
                              status)

    async def listing(self, folder):
        return await self.api("/cards", {"op": "list", "folder": folder})

    async def rename(self, uid, name, revision=0, status=200):
        result = await self.api("/folders", {"op": "rename", "id": uid, "name": name,
                                             "revision": revision}, status)
        if status != 200:
            return result["reason"]
        self.assertEqual(result["id"], uid)
        return next(f for f in result["folders"] if f["id"] == uid)

    async def test_starter_aliases_survive_restart_and_reset_without_changing_grants(self):
        await self.grants("ivo", ["starter-rf"])
        before = self.users.cards("anna")
        users = self.users.list_users()
        revisions = {uid: self.users.revision(uid) for uid in ("anna", "ivo")}
        aliases = {"starter": "Moje knihovna", "starter-rf": "Rádio", "starter-world": "Svět kolem nás"}
        for uid, alias in aliases.items():
            folder = await self.rename(uid, " " + alias + " ")
            self.assertEqual((folder["name"], folder["alias"], folder["revision"]), (alias, alias, 1))
            self.assertEqual(folder["parent"], "" if uid == "starter" else "starter")
            self.assertFalse(folder["editable"])
        again = Accounts({}, self.share, server.DEFAULT_FEED, server.validate, db_path=self.directory)
        self.assertEqual(again.list_users(), users)
        self.assertEqual({uid: again.revision(uid) for uid in revisions}, revisions)
        self.assertEqual(again.cards("anna"), before)
        self.assertEqual([f["id"] for f in again.folders_for("ivo")], ["starter-rf"])
        parts = json.loads(again.feed("anna", self.db))["personalization"]["folders"]
        self.assertEqual({f["id"]: f["name"] for f in parts}, {i: aliases[i] for i in authoring.STARTER_PARTS})
        for part in parts:
            self.assertEqual(part["alias"], part["name"])
            self.assertNotIn("revision", part)
        for uid in aliases:
            result = await self.rename(uid, "", 1)
            self.assertEqual((result["name"], result["alias"], result["revision"]), (uid, "", 2))
            self.assertEqual(await self.rename(uid, "Stale", 0, 409), "stale")
        self.assertEqual(again.folders_for("ivo")[0]["alias"], "")

    async def test_shared_aliases_do_not_redirect_sources_or_grant_access(self):
        paths = {"root": self.share / "feed.json", "books": self.share / "books" / "feed.json"}
        for uid, file in paths.items():
            file.parent.mkdir(exist_ok=True)
            file.write_text(json.dumps({"version": 1, "articles": [dict(ARTICLE, id=uid)]}), encoding="utf-8")
        await self.grants("anna", ["books"])
        await self.grants("ivo", ["root"])
        previous = {u: self.users.cards(u) for u in self.users.grants}
        content = {path: path.read_bytes() for path in paths.values()}
        for uid, alias in (("root", "Pracovna"), ("books", "Knihy")):
            folder = await self.rename(uid, alias)
            self.assertEqual((folder["id"], folder["alias"], folder["count"], folder["issue"]),
                             (uid, alias, 1, ""))
            await self.api("/cards", {"op": "create", "revision": 1, "folder": uid, "card": PAIR}, 403)
            await self.preview(uid, "Q,A", status=403)
        self.assertEqual({path: path.read_bytes() for path in paths.values()}, content)
        self.assertEqual(set(self.share.rglob("*")), {*paths.values(), self.share / "books"})
        self.assertEqual({u: self.users.cards(u) for u in self.users.grants}, previous)
        plan = await self.api("/plan", {"account": "anna"})
        self.assertEqual(plan["folders"], [{"id": "books", "name": "Knihy", "alias": "Knihy",
                                            "kind": "fun", "parent": ""}])
        self.assertEqual(self.users.folders_for("ivo")[0]["name"], "Pracovna")
        await self.api("/users", {"op": "update", "id": "ivo", "name": "ivo", "folders": ["knihy"]}, 400)
        self.assertEqual(self.users.grants["ivo"], ["root"])
        self.assertEqual((await self.rename("books", "   ", 1))["name"], "books")

    async def test_alias_validation_conflicts_and_concurrent_writers(self):
        local = await self.folder("Fyzika")
        self.assertEqual(await self.rename(local, "Jiné", 1, 403), "read_only")
        self.assertEqual(await self.rename("missing", "Jiné", 0, 404), "missing")
        for invalid in (None, 42, False, "../data", "c\\d", "\u202eabc", "x\nx", "x" * 65):
            self.assertEqual(await self.rename("starter", invalid, 0, 400), "invalid")
        for invalid in (None, False, -1, 1.5, "0"):
            self.assertEqual(await self.rename("starter", "Pokus", invalid, 400), "invalid")
        self.assertEqual(await self.rename("starter", "FYZIKA", 0, 409), "duplicate")
        await self.rename("starter-rf", "Výpočty")
        self.assertEqual(await self.rename("starter-world", "Vy\u0301počty", 0, 409), "duplicate")
        self.assertEqual(await self.rename("starter-world", "starter-rf", 0, 409), "duplicate")
        body = {"op": "rename", "id": "starter", "revision": 0}
        await self.api("/folders", dict(body, name="Pokus", parent="root"), 400)
        await self.api("/folders", dict(body, name="Pokus"), 403,
                       {**HEADERS, "X-Remote-User-Groups": "system-users"})
        responses = await asyncio.gather(*(self.client.post("/api/studio/folders", headers=HEADERS,
                                          json=dict(body, name=name)) for name in ("První", "Druhý")))
        self.assertCountEqual([r.status for r in responses], [200, 409])
        winner = next(f for f in (await self.api())["folders"] if f["id"] == "starter")
        self.assertIn(winner["name"], ("První", "Druhý"))
        self.assertEqual(winner["revision"], 1)
        await self.api("/folders", {"op": "create", "kind": "study", "name": winner["alias"],
                                    "parent": ""}, 409)
        await self.api("/folders", {"op": "update", "id": local, "kind": "study", "revision": 1,
                                    "name": winner["name"], "parent": ""}, 409)

    async def test_alias_schema_upgrade_does_not_reimport_options_or_reset_local_cards(self):
        local = await self.folder()
        await self.grants("anna", [local])
        await self.api("/cards", {"op": "create", "folder": local, "revision": 1, "card": PAIR})
        cards = self.users.cards("anna")
        users = self.users.list_users()
        with self.users.connect(write=True) as db:
            db.execute("DROP TABLE studio_aliases")  # Recreate the previous release in this temporary database.
        old_options = {"accounts": [{"id": "unexpected", "folders": "starter"}]}
        upgraded = Accounts(old_options, self.share, server.DEFAULT_FEED, server.validate, db_path=self.directory)
        self.assertEqual(upgraded.list_users(), users)
        self.assertEqual(upgraded.cards("anna"), cards)
        self.assertEqual((await self.rename("starter", "První kroky"))["revision"], 1)
        self.assertEqual(upgraded.cards("anna"), cards)

    async def test_admin_only_readonly_sources_and_no_share_writes(self):
        for path in ("/cards", "/folders", "/import", "/plan"):
            await self.api(path, {}, 403, {**HEADERS, "X-Remote-User-Groups": "system-users"})
            await self.api(path, {}, 403, {**HEADERS, "Sec-Fetch-Site": "cross-site"})
        raw = json.dumps({"version": 1, "articles": [dict(ARTICLE, id="t")]})
        (self.share / "feed.json").write_text(raw, encoding="utf-8")
        folders = {f["id"]: f for f in (await self.api())["folders"]}
        self.assertEqual(folders["starter-rf"]["parent"], "starter")
        self.assertEqual(folders["starter-world"]["parent"], "starter")
        self.assertEqual(folders["starter"]["count"],
                         folders["starter-rf"]["count"] + folders["starter-world"]["count"])
        for f in ("root", "starter", "starter-world", "starter-rf"):
            self.assertFalse(folders[f]["editable"])
            await self.api("/cards", {"op": "create", "folder": f, "revision": 1, "card": PAIR}, 403)
            await self.preview(f, raw, status=403)
            await self.api("/folders", {"op": "remove", "id": f, "revision": 1}, 403)
        target = await self.folder()
        await self.api("/cards", {"op": "create", "folder": target, "revision": 1, "card": PAIR})
        self.assertEqual(list(self.share.iterdir()), [self.share / "feed.json"])
        self.assertEqual((self.share / "feed.json").read_text(encoding="utf-8"), raw)

    async def test_grants_follow_tree_and_revoke_only_access_lost_by_move(self):
        first, second = await self.folder("První"), await self.folder("Druhá")
        middle = await self.folder("Podřízená", first, "fun")
        leaf = await self.folder("Úlohy", middle)
        await self.api("/cards", {"op": "create", "folder": leaf, "revision": 1, "card": PAIR})
        await self.grants("anna", [first])
        await self.grants("ivo", [middle, leaf])
        self.assertEqual(len(self.users.cards("ivo")), 1)
        self.assertEqual(self.users.cards("anna"), self.users.cards("ivo"))
        subset = {f["id"]: f for f in self.users.folders_for("ivo")}
        self.assertEqual(set(subset), {middle, leaf})
        self.assertEqual((subset[middle]["parent"], subset[leaf]["parent"]), ("", middle))
        old = {u: self.users.revision(u) for u in ("anna", "ivo")}
        session = await self.api("/select", {"account": "anna", "invisible": False})
        await self.api("/folders", {"op": "update", "id": middle, "revision": 1,
                                    "parent": second, "kind": "fun", "name": "Přesun"})
        self.assertEqual(self.users.cards("anna"), [])
        self.assertGreater(self.users.revision("anna"), old["anna"])
        self.assertEqual(self.users.revision("ivo"), old["ivo"])
        self.assertEqual(self.users.cards("ivo")[0]["folder"], leaf)
        result = await self.client.post("/api/reader", headers=HEADERS,
                                        json={"account": "anna", "mode": "session", "session": session["session"]})
        self.assertEqual(result.status, 401)
        await self.grants("ivo", [leaf])
        self.assertEqual(self.users.folders_for("ivo")[0]["parent"], "")
        await self.grants("anna", [])
        with self.assertRaises(PermissionError):
            self.users.cards("anna")

    async def test_no_cycles_duplicate_siblings_or_deleting_used_folders(self):
        one = await self.folder()
        child = await self.folder("Podřízená", one)
        base = {"op": "create", "kind": "fun", "name": " SLOVÍČKA ", "parent": ""}
        await self.api("/folders", base, 409)
        for parent in ("starter", "root", "../", 0):
            await self.api("/folders", dict(base, parent=parent), 400)
        for name in ("", "a" * 65, "../hesla", "..", "p\\q", "x\u202ef"):
            await self.api("/folders", dict(base, name=name), 400)
        for parent in (one, child):
            await self.api("/folders", dict(base, op="update", id=one, revision=1, parent=parent), 400)
        remove = {"op": "remove", "revision": 1, "id": one}
        await self.api("/folders", remove, 409)
        await self.grants("anna", [child])
        await self.api("/folders", dict(remove, id=child), 409)
        await self.grants("anna", [one])
        await self.api("/folders", dict(remove, id=child))
        self.assertEqual(self.users.cards("anna"), [])
        await self.grants("anna", [])
        await self.api("/folders", remove)
        await self.api("/folders", remove, 404)

    async def test_manual_card_ids_timestamps_metadata_and_stale_edits(self):
        uid = await self.folder("Čtení", kind="fun")
        await self.grants("anna", [uid])
        create = {"op": "create", "folder": uid, "revision": 1, "card": ARTICLE}
        await self.api("/cards", dict(create, card=PAIR), 400)
        result = await self.api("/cards", create)
        before, = self.users.cards("anna")
        self.assertEqual(before["type"], "article")
        self.assertGreater(before["createdAt"], 0)
        edit = {"op": "update", "id": result["id"], "folder": uid, "revision": result["revision"],
                "card": {k: ARTICLE[k] for k in authoring.FIELDS}}
        edit["card"]["body"] = "Doplněný výklad"
        await self.api("/cards", edit)
        await self.api("/cards", edit, 409)
        await self.api("/cards", dict(create, revision=3), 409)
        after, = Accounts({}, self.share, server.DEFAULT_FEED, server.validate,
                          db_path=self.directory).cards("anna")
        self.assertEqual(after, dict(before, body="Doplněný výklad"))
        await self.api("/folders", {"op": "remove", "id": uid, "revision": 3}, 409)
        await self.api("/cards", {"op": "remove", "folder": uid, "revision": 3, "id": result["id"]})
        self.assertEqual(self.users.cards("anna"), [])

    async def test_managed_study_card_validation_and_answer_concealment(self):
        uid = await self.folder()
        await self.grants("anna", [uid])
        create = {"op": "create", "folder": uid, "revision": 1}
        for change in ({"question": " "}, {"answer": "😀" * 1001}, {"topic": "a" * 65},
                       {"question": "a" * 601}, {"answer": None}, {"tags": ["x", "X"]},
                       {"learning": {}}, {"type": "study"}, {"id": "custom"},
                       {"sources": [{"title": "x", "url": "javascript:alert(1)"}]},
                       {"sources": [{"title": "x", "url": "https://bad@example.org"}]}):
            await self.api("/cards", dict(create, card={**PAIR, **change}), 400)
        result = await self.api("/cards", dict(create, card=PAIR))
        card, = self.users.cards("anna")
        self.assertEqual((card["type"], card["sources"]), ("study", []))
        for key in ("title", "body", "summary"):
            self.assertEqual(card[key], PAIR["question"])
        edited = dict(result["cards"][0], question="Jiná otázka?", body="Vlastní kontext")
        identifier = edited.pop("id")
        update = await self.api("/cards", {"op": "update", "id": identifier, "folder": uid,
                                            "revision": 2, "card": edited})
        fresh, = update["cards"]
        self.assertEqual((fresh["title"], fresh["summary"], fresh["body"]),
                         ("Jiná otázka?", "Jiná otázka?", "Vlastní kontext"))
        raw = json.dumps({"version": 1, "articles": result["cards"]}).encode()
        with self.assertRaises(ValueError):
            server.validate(raw)
        server.validate(raw, managed=True)
        (self.share / "feed.json").write_bytes(raw)
        await self.grants("ivo", ["root"])
        with self.assertRaises(ValueError):
            self.users.cards("ivo")

    async def test_two_phase_notebook_import_is_scoped_idempotent_and_atomic(self):
        uid, other = await self.folder(), await self.folder("Jiné")
        text = '\ufeffFront,Back\r\n"Co je, když?","Řádek 1\r\nŘádek 2"\r\n'
        text += 'Další,"Text ""v uvozovkách"""\r\nDalší,"Text ""v uvozovkách"""\r\n'
        preview = await self.preview(uid, text)
        self.assertEqual((preview["count"], preview["duplicates"]), (2, 1))
        self.assertEqual(preview["items"][0]["answer"], "Řádek 1\nŘádek 2")
        self.assertEqual((await self.listing(uid))["cards"], [])
        commit = commit_form(preview)
        await self.api("/import", commit, 409, {**HEADERS, "X-Remote-User-Id": "c" * 32})
        await self.api("/import", dict(commit, folder=other), 409)
        await self.api("/import", dict(commit, revision=2), 409)
        await self.api("/import", dict(commit, text="changed"), 400)
        with self.users.connect(write=True) as db:
            db.execute("""CREATE TRIGGER fail_second BEFORE INSERT ON studio_cards WHEN NEW.question='další'
                          BEGIN SELECT RAISE(ABORT,'write failure'); END""")
        await self.api("/import", commit, 503)
        self.assertEqual(await self.listing(uid), {"folder": uid, "revision": 1, "cards": []})
        with self.users.connect(write=True) as db:
            db.execute("DROP TRIGGER fail_second")
        saved = await self.api("/import", commit)
        self.assertEqual((saved["added"], saved["revision"]), (2, 2))
        self.assertEqual(saved["cards"], preview["items"])
        await self.api("/import", commit, 409)
        again = await self.preview(uid, text)
        self.assertEqual((again["count"], again["duplicates"], again["preview"]), (0, 3, ""))
        await self.preview(uid, "Další\tjiný výklad", "tsv", 409)

    async def test_csv_tsv_headers_limits_and_malformed_files(self):
        folder = await self.folder()
        for header, fmt, sep in (("Otázka;Odpověď", "csv", ";"), ("Pojem\tDefinice", "tsv", "\t"),
                                 ("Question,Answer", "auto", ","), ("", "auto", "\t")):
            item, = (await self.preview(folder, f"{header}\nSlovo{sep}Význam\n", fmt))["items"]
            self.assertEqual((item["question"], item["answer"]), ("Slovo", "Význam"))
        for bad in ("", "Question,Answer", "a,b,c", "a\t", 'a,"bad', "x,y\nthird", "x,y;z"):
            await self.preview(folder, bad, status=400)
        with self.assertRaises(authoring.Problem) as oversized:
            authoring.parse_import("X" * (authoring.IMPORT_BYTES + 1), "csv", {"kind": "study"})
        self.assertEqual(oversized.exception.status, 413)
        await self.preview(folder, "Front,Back\n" + "x,y\n" * 1001, status=413)
        large = await self.preview(folder, "Front,Back\n" + "".join(f"{i},y\n" for i in range(1000)))
        self.assertEqual((large["count"], len(large["items"])), (1000, 12))
        self.assertEqual((await self.listing(folder))["cards"], [])

    async def test_canonical_json_and_duplicate_ids_reject_ambiguous_documents(self):
        folder = await self.folder(kind="fun")
        await self.preview(folder, "a,b", "csv", 400)
        for bad in ('{"version":1,"version":1,"articles":[]}', '{"version":true,"articles":[{}]}',
                    '{"version":1,"articles":[{"id":"x"}]}', '{"version":1,"articles":[null]}'):
            await self.preview(folder, bad, "json", 400)
        one = dict(ARTICLE, id="cmd-01")
        doc = {"version": 1, "articles": [one]}
        preview = await self.preview(folder, json.dumps(doc))
        await self.api("/import", commit_form(preview))
        self.assertEqual((await self.listing(folder))["cards"], [one])
        for card in (dict(one, question="Jiná otázka"), dict(one, id="new", answer="Jiná odpověď")):
            await self.preview(folder, json.dumps(dict(doc, articles=[card])), status=409)
        conflict = [dict(one, id="alias"), dict(one, id="alias", question="Opět jiná otázka")]
        await self.preview(folder, json.dumps(dict(doc, articles=conflict)), status=409)
        self.assertEqual((await self.listing(folder))["cards"], [one])

    async def test_expired_preview_and_competing_writers(self):
        uid = await self.folder()
        registry = authoring.Imports()
        with patch.object(authoring.time, "monotonic", return_value=0):
            preview = registry.handle(self.users, {"op": "preview", "folder": uid, "text": "q,a",
                                                   "format": "csv"}, "first")
        with patch.object(authoring.time, "monotonic", return_value=600), self.assertRaises(authoring.Problem):
            registry.handle(self.users, commit_form(preview), "first")
        preview = await self.preview(uid, "q,a")
        async def submit(question):
            form = {"op": "create", "folder": uid, "revision": 1, "card": dict(PAIR, question=question)}
            return await self.client.post("/api/studio/cards", json=form, headers=HEADERS)
        responses = await asyncio.gather(submit("Q1"), submit("Q2"))
        self.assertCountEqual([r.status for r in responses], [200, 409])
        await self.api("/import", commit_form(preview), 409)
        listing = await self.listing(uid)
        self.assertEqual((listing["revision"], len(listing["cards"])), (2, 1))

    async def test_plan_uses_supplied_database_and_keeps_study_card_type(self):
        uid = await self.folder()
        await self.grants("anna", [uid])
        await self.api("/cards", {"op": "create", "folder": uid, "revision": 1, "card": PAIR})
        await self.api("/plan", {"account": "unknown"}, 404)
        await self.api("/plan", {"account": "anna", "rebuild": False}, 400)
        plan = await self.api("/plan", {"account": "anna"})
        settings = dict(plan["settings"], roles={uid: "fun"})
        await self.api("/plan", {"account": "anna", "settings": settings})
        rebuilt = await self.api("/plan", {"account": "anna", "rebuild": True})
        card, = json.loads(self.users.feed("anna", self.db))["articles"]
        self.assertEqual((card["type"], rebuilt["order"]), ("study", [card["id"]]))
        self.assertFalse((self.root / "analytics.sqlite3").exists())


if __name__ == "__main__":
    unittest.main()
