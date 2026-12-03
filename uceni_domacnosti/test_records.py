import copy
import json
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from email.message import Message
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import records
from core import catalog_from
from learning import Learning
from rules import TeachingError, compile_automation
from server import Handler
from test_learning import MockCore, example_options


def voice_rule(phrase="čtení v pracovně",name="Čtení",on="light_1"):
    return {"phrase":phrase,"name":name,"on":[on],"off":[]}


class RecordsTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"learning.sqlite"
        self.core=MockCore()
        self.app=Learning(self.path,example_options(),self.core)

    def base(self):
        state=self.app.state()
        return {"base_revision":state["revision"],"proposal_id":(state["proposal"] or {}).get("id")}

    def edit(self,op,record):
        return self.app.edit_record({**self.base(),"operation":op,"record":record},True)["proposal"]

    def import_doc(self,doc):
        return self.app.import_document({**self.base(),"document":doc},True)["proposal"]

    def confirm(self,p):
        return self.app.confirm({"base_revision":p["base_revision"],"proposal_id":p["id"]})

    def test_create_rename_change_phrase_targets_delete_and_restore(self):
        first=self.edit("create",voice_rule())
        initial=first["rules"][0]
        self.assertRegex(initial["id"],r"^[a-f0-9]{32}$")
        self.assertEqual(self.app.state()["records"],[])
        self.assertEqual(self.app.export()["records"],[])
        self.assertFalse(self.app.preview(initial["phrase"],True)["matched"])
        self.assertEqual(self.core.writes,[])
        self.confirm(first)
        changed={**initial,"name":"Tiché čtení","phrase":"kniha v pracovně","on":["light_3","light_2"],"off":["light_6"]}
        p=self.edit("update",changed)
        self.assertEqual(self.app.state()["records"],[initial])
        self.assertEqual(self.confirm(p)["records"],[changed])
        with closing(self.app.connect()) as db:
            row=db.execute("SELECT id,name,room,phrase FROM learned_records").fetchone()
            self.assertEqual(row,(initial["id"],changed["name"],"Pracovna",changed["phrase"]))
            self.assertEqual(db.execute("SELECT action,role FROM record_lights ORDER BY action,position").fetchall(),
                             [("off","light_6"),("on","light_3"),("on","light_2")])
        self.assertFalse(self.app.preview(initial["phrase"],True)["matched"])
        self.assertEqual(self.app.preview("kniha pracovně",True)["on"],["light_3","light_2"])
        seq=self.core.live["actions"][0]["choose"][0]["sequence"]
        self.assertEqual(seq[:2],[{"action":"light.turn_on","target":{"entity_id":["light.example_3","light.example_2"]}},
                                  {"action":"light.turn_off","target":{"entity_id":["light.example_6"]}}])
        p=self.edit("delete",{"id":initial["id"]})
        self.assertEqual(self.app.state()["records"],[changed])
        self.assertEqual(self.confirm(p)["records"],[])
        self.assertIsNone(self.core.live)
        p=self.app.restore({**self.base(),"revision":1},True)["proposal"]
        self.assertEqual(self.confirm(p)["records"],[initial])
        self.assertEqual(self.app.state()["active"]["restored_from"],1)

    def test_followup_with_multiple_records_keeps_chosen_id_and_custom_name(self):
        self.confirm(self.edit("create",voice_rule()))
        p=self.edit("create",voice_rule("ticho v pracovně","Vlastní název","light_2"))
        selected=p["rule"]
        p=self.app.chat({**self.base(),"text":"Ne, raději rozsviť hlavní světlo."},True)["proposal"]
        self.assertEqual([r["id"] for r in p["rules"]],[self.app.state()["records"][0]["id"],selected["id"]])
        self.assertEqual((p["rule"]["id"],p["rule"]["name"],p["rule"]["on"]),(selected["id"],"Vlastní název",["light_5"]))
        self.confirm(p)
        p=self.app.chat({**self.base(),"text":"Když řeknu ticho pracovně, zhasni lampičku."},False)["proposal"]
        self.assertEqual((p["rule"]["id"],p["rule"]["name"],p["rule"]["off"]),(selected["id"],"Vlastní název",["light_1"]))

    def test_stale_simultaneous_edit_is_rejected_before_it_replaces_the_draft(self):
        apps=[self.app,Learning(self.path,example_options(),self.core)]
        body={**self.base(),"operation":"create","record":voice_rule()}
        ready=threading.Barrier(2)
        def editor(app):
            ready.wait(timeout=5)
            try:
                return app.edit_record(body,True)["proposal"]["id"]
            except TeachingError as exc:
                return exc.status
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(editor,apps))
        p=self.app.state()["proposal"]
        self.assertCountEqual(results,[p["id"],409])
        for operation,call in (("chat",lambda:self.app.chat({**body,"text":"Invalid"},True)),
                               ("restore",lambda:self.app.restore({**body,"revision":0},True)),
                               ("import",lambda:self.app.import_document({**body,"document":self.app.export()},True))):
            with self.subTest(operation=operation),self.assertRaises(TeachingError) as caught:
                call()
            self.assertEqual(caught.exception.status,409)
        self.assertEqual(self.app.state()["proposal"]["id"],p["id"])
        self.confirm(p)
        with self.assertRaises(TeachingError):
            self.app.edit_record(body,True)

    def test_export_import_roundtrip_empty_set_and_invalid_documents(self):
        self.confirm(self.edit("create",voice_rule()))
        doc=self.app.export()
        self.assertEqual(set(doc),{"format","version","room","bindings","records"})
        self.assertEqual(doc["format"],records.EXPORT_FORMAT)
        self.assertEqual(len(doc["bindings"]),6)
        self.app=Learning(self.path.with_name("another.sqlite"),example_options(),MockCore())
        p=self.import_doc(json.loads(json.dumps(doc)))
        self.assertEqual(self.app.state()["records"],[])
        self.assertEqual(p["rules"],doc["records"])
        different=copy.deepcopy(doc)
        different["bindings"]["light_1"]="light.foreign"
        original=doc["records"][0]
        invalid_docs=[different,{**doc,"room":"Jiná"},{**doc,"version":True},{**doc,"version":2},
                      {**doc,"records":[{**original,"room":"Jiná"}]},
                      {**doc,"records":[original,original]},
                      {**doc,"records":[original,{**original,"id":"a"*32,"phrase":"čtení pracovně"}]},
                      {**doc,"records":[{**original,"off":["light_1"]}]},
                      {**doc,"records":[{**original,"on":["light.foreign"]}]},
                      {**doc,"records":[{**original,"on":[]}]},
                      {**doc,"records":[{**original,"id":"not-an-id"}]},
                      {**doc,"records":[{**original,"name":"a\nb"}]},
                      {**doc,"records":[{**original,"name":"x"*121}]},
                      {**doc,"records":[{**original,"phrase":"čtení v jiné místnosti"}]},
                      {**doc,"records":101*[original]}]
        for i,bad in enumerate(invalid_docs):
            with self.subTest(index=i),self.assertRaises(TeachingError):
                self.import_doc(bad)
        self.assertEqual(self.app.state()["proposal"]["id"],p["id"])
        self.assertEqual(self.confirm(p)["records"],doc["records"])
        self.assertEqual(self.app.export(),doc)
        empty=self.import_doc({**doc,"records":[]})
        self.assertEqual(self.app.export(),doc)
        self.assertEqual(self.confirm(empty)["records"],[])

    def test_rebound_configuration_cannot_redirect_draft_or_historical_targets(self):
        p=self.edit("create",voice_rule())
        opts=example_options()
        opts["lights"][0]["entity_id"]="light.different_fixture"
        changed=Learning(self.path,opts,self.core)
        with self.assertRaises(TeachingError) as error:
            changed.confirm({"proposal_id":p["id"],"base_revision":0})
        self.assertEqual(error.exception.status,409)
        self.assertEqual(self.core.writes,[])
        self.confirm(p)
        with self.assertRaises(TeachingError):
            changed.restore({"base_revision":1,"revision":1},True)
        with self.assertRaises(TeachingError):
            changed.export()
        # A legacy database without the global binding still has signed-off physical targets in its old document.
        with self.app.transaction(write=True) as db:
            db.execute("DELETE FROM singleton WHERE k='bound_entities'")
        with self.assertRaises(TeachingError):
            changed.restore({"base_revision":1,"revision":1},True)
        self.assertEqual(self.core.writes,["POST"])

    def test_interrupted_materialization_rolls_back_revision_and_resumes_once(self):
        first=self.confirm(self.edit("create",voice_rule()))["records"][0]
        second={**first,"on":["light_2"]}
        p=self.edit("update",second)
        original=records.replace_active
        def partial_write(db,rules):
            original(db,rules)
            raise sqlite3.OperationalError("simulated storage interruption")
        with patch("learning.records.replace_active",side_effect=partial_write),self.assertRaises(sqlite3.OperationalError):
            self.confirm(p)
        state=self.app.state()
        self.assertEqual((state["revision"],state["pending"],state["records"]),(1,True,[first]))
        self.assertEqual(self.core.live["actions"][0]["choose"][0]["sequence"][0]["target"]["entity_id"],["light.example_2"])
        reopened=Learning(self.path,example_options(),self.core)
        reopened.finish()
        state=reopened.state()
        self.assertEqual((state["revision"],state["pending"],state["records"]),(2,False,[second]))
        self.assertEqual(self.core.writes,["POST","POST"])

    def test_migration_of_history_draft_and_interrupted_publication(self):
        path=self.path.with_name("legacy.sqlite")
        cat=catalog_from(example_options())
        def legacy_rule(phrase,role):
            return {"phrase":phrase,"room":cat["name"],"on":[role],"off":[]}
        def version(n,rule):
            return {"rule":rule,"rules":[rule],"summary":"Old","restored_from":None,
                    "revision":n,"created_at":"2020-01-01","confirmation_id":"old-"+str(n)}
        versions=[version(1,legacy_rule("čtení v pracovně","light_1")),version(2,legacy_rule("čtení pracovně","light_2"))]
        next_version=version(3,legacy_rule("čtení v pracovně","light_3"))
        documents=[compile_automation(v["rules"],cat,"uceni_domacnosti/r"+str(v["revision"])) for v in [*versions,next_version]]
        old_draft={"id":"old-3","base_revision":2,"created_at":"2020-01-01",
                   **{k:next_version[k] for k in ("rule","rules","summary","restored_from")}}
        pending={"version":next_version,"before":documents[1],"document":documents[2],
                 "proposal_id":"old-3","base_revision":2,"entities":cat["entities"]}
        with closing(sqlite3.connect(path)) as db,db:
            db.executescript("CREATE TABLE versions(rev INTEGER PRIMARY KEY,data TEXT NOT NULL,document TEXT NOT NULL);"
                             "CREATE TABLE singleton(k TEXT PRIMARY KEY,data TEXT NOT NULL);"
                             "CREATE TABLE messages(id INTEGER PRIMARY KEY,text TEXT,reply TEXT,created_at TEXT);")
            for v,doc in zip(versions,documents):
                db.execute("INSERT INTO versions VALUES(?,?,?)",(v["revision"],json.dumps(v),json.dumps(doc)))
            for k,val in (("draft",old_draft),("pending",pending),("bound_entities",cat["entities"])):
                db.execute("INSERT INTO singleton VALUES(?,?)",(k,json.dumps(val)))
            db.execute("INSERT INTO messages VALUES(1,'old question','old reply','old time')")
        self.core.live=copy.deepcopy(documents[2])
        migrated=Learning(path,example_options(),self.core)
        state=migrated.state()
        self.assertEqual(state["records"],state["active"]["rules"])
        self.assertTrue(state["pending"])
        self.assertEqual(state["proposal"]["id"],"old-3")
        active=state["records"][0]
        self.assertEqual(active["on"],["light_2"])
        self.assertEqual(state["proposal"]["rule"]["on"],["light_3"])
        for snap in [*state["history"],state["proposal"]]:
            self.assertEqual((snap["rule"]["id"],snap["rule"]["name"]),(active["id"],"Čtení v pracovně"))
        self.assertEqual(state["messages"][0]["text"],"old question")
        with migrated.transaction() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(),(1,))
            self.assertEqual(db.execute("SELECT document FROM versions ORDER BY rev").fetchall(),[(json.dumps(d),) for d in documents[:2]])
            self.assertEqual(migrated.one(db,"pending")["before"],documents[1])
        migrated.finish()
        self.assertEqual(self.core.writes,[])
        state=Learning(path,example_options(),self.core).state()
        self.assertEqual((state["revision"],state["pending"],state["proposal"]),(3,False,None))
        self.assertEqual(state["records"][0]["id"],active["id"])
        self.assertEqual(state["records"][0]["on"],["light_3"])
        with migrated.transaction() as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(),("ok",))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_http_json_attachment_ingress_and_public_catalog(self):
        def dispatch(method,path,raw=b"",ip="172.30.32.2"):
            handler=Handler.__new__(Handler)
            handler.client_address=(ip,1)
            handler.path=path
            handler.headers=Message()
            handler.headers["Content-Type"]="application/json"
            handler.headers["Content-Length"]=str(len(raw))
            handler.rfile,handler.wfile=BytesIO(raw),BytesIO()
            handler.server=SimpleNamespace(learning=self.app)
            handler.send_response,handler.send_header,handler.end_headers=Mock(),Mock(),Mock()
            handler.dispatch(method)
            return handler
        resp=dispatch("GET","/api/export")
        resp.send_response.assert_called_once_with(200)
        resp.send_header.assert_any_call("Content-Disposition",'attachment; filename="learned-home-records.json"')
        self.assertEqual(json.loads(resp.wfile.getvalue())["records"],[])
        state=json.loads(dispatch("GET","/api/state").wfile.getvalue())
        self.assertEqual(state["lights"][0]["entity_id"],"light.example_1")
        self.assertIn("aliases",state["lights"][0])
        dispatch("GET","/api/export",ip="127.0.0.1").send_response.assert_called_once_with(403)
        dispatch("POST","/api/import",b'{"document":{},"document":{}}').send_response.assert_called_once_with(400)
        args={**self.base(),"operation":"create","record":voice_rule()}
        edited=dispatch("POST","/api/record",json.dumps(args).encode())
        edited.send_response.assert_called_once_with(200)
        self.assertEqual(json.loads(edited.wfile.getvalue())["proposal"]["rule"]["name"],"Čtení")


if __name__=="__main__":
    unittest.main()
