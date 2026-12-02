import copy
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import Core, catalog_from
from learning import Learning
from rules import TeachingError
from server import optional_paraphrase


def example_options():
    names=["Lampička","Žlutá lampa","Bílá lampa","Modrá lampa","Hlavní světlo","Bodovka"]
    return {"room_name":"Pracovna","room_forms":["pracovně"],
            "lights":[{"role":f"light_{i}","entity_id":f"light.example_{i}","name":name,
                       "aliases":["lampičku"] if i==1 else []} for i,name in enumerate(names,1)]}


class MockCore(Core):
    def __init__(self):
        self.live=None
        self.writes=[]
        self.fail=False
        self.fail_after=False

    def validate_exposure(self,entities):
        if self.fail:
            raise TeachingError("Odepřeno.","Denied.",503)

    def resource(self,method="GET",data=None):
        if method!="GET":
            self.writes.append(method)
            self.live=copy.deepcopy(data)
            if self.fail_after:
                self.fail_after=False
                raise TeachingError("Timeout.","Timeout.",503)
        return self.live

    def sentences(self):
        return {p for trigger in (self.live or {}).get("triggers",[]) for p in trigger["command"]}

    def recognized(self,phrases):
        return phrases<=self.sentences()


class RulesTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"db"
        self.core=MockCore()
        self.app=Learning(self.path,example_options(),self.core)

    def chat(self,text,rev=0):
        return self.app.chat({"text":text,"base_revision":rev},False)

    def confirm(self,p):
        return self.app.confirm({"proposal_id":p["id"],"base_revision":p["base_revision"]})

    def test_multi_rule_teaching_restoration_and_no_execution(self):
        initial=self.app.state()
        self.assertEqual((initial["revision"],initial["active"],initial["history"]),(0,None,[]))
        p=self.chat("Když řeknu rozsviť v pracovně, chci jen hlavní světlo. Všech šest zapni, až když řeknu rozsviť všechno v pracovně.")["proposal"]
        self.assertEqual([r["on"] for r in p["rules"]],[["light_5"],[f"light_{i}" for i in range(1,7)]])
        self.assertFalse(self.app.preview("rozsviť v pracovně",False)["matched"])
        self.assertEqual(self.core.writes,[])
        active=self.confirm(p)
        self.assertEqual(len(active["active"]["rules"]),2)
        self.assertTrue(self.app.preview("rozsvit pracovne",False)["matched"])
        self.assertFalse(self.app.preview("rozsviť v kuchyni",False)["matched"])
        self.assertFalse(self.app.preview("rozsviť",False)["matched"])
        self.assertEqual(self.confirm(p)["revision"],1)
        self.assertEqual(self.core.writes,["POST"])
        self.assertNotIn("{",repr(self.core.live["triggers"][0]["command"]))
        self.assertEqual(self.core.live["actions"][0]["choose"][0]["sequence"][0]["target"]["entity_id"],["light.example_5"])
        p=self.app.restore({"revision":0,"base_revision":1},True)["proposal"]
        self.assertEqual(p["rules"],[])
        self.assertTrue(self.app.preview("rozsviť v pracovně",False)["matched"])
        self.confirm(p)
        self.assertFalse(self.app.preview("rozsviť v pracovně",False)["matched"])
        reopened=Learning(self.path,example_options(),self.core)
        self.assertEqual((reopened.state()["revision"],len(reopened.state()["history"]),len(reopened.state()["messages"])),(2,2,1))
        p=reopened.restore({"revision":1,"base_revision":2},False)["proposal"]
        self.assertEqual(p["restored_from"],1)
        self.assertEqual(self.confirm(p)["revision"],3)

    def test_incomplete_corrections_never_activate_a_partial_or_old_proposal(self):
        for text in ["Když řeknu večer v pracovně, rozsviť lampičku. Pak zapni kotel.",
                     "Když řeknu večer v pracovně, rozsviť hlavní světlo a neznámou lampu.",
                     "Když řeknu cokoliv, rozsviť lampičku.",
                     "Když řeknu kouzlo v kuchyni a v pracovně, rozsviť lampičku.",
                     "Když řeknu [vše] v pracovně, rozsviť lampičku."]:
            with self.subTest(text=text):
                p=self.chat(self.app.state()["example"])["proposal"]
                self.assertIsNone(self.chat(text)["proposal"])
                with self.assertRaises(TeachingError):
                    self.confirm(p)
        self.assertEqual(self.core.writes,[])

    def test_followup_off_does_not_invert_or_expand_the_other_lights(self):
        initial=self.chat("Až příště řeknu čtení v pracovně tak rozsviť mi prosím lampičku.")
        self.assertEqual(initial["proposal"]["rule"]["on"],["light_1"])
        p=self.chat("Ne, raději rozsviť hlavní světlo a ostatní zhasni.")["proposal"]
        rule=p["rule"]
        self.assertEqual(rule["on"],["light_5"])
        self.assertEqual(set(rule["off"]),{f"light_{i}" for i in (1,2,3,4,6)})

    def test_foreign_automation_is_preserved_and_uncertain_commit_recovers(self):
        p=self.chat(self.app.state()["example"])["proposal"]
        self.core.live={"description":"belongs to another automation"}
        with self.assertRaises(TeachingError):
            self.confirm(p)
        self.assertEqual(self.core.writes,[])
        self.core.live=None
        self.core.fail_after=True
        with self.assertRaises(TeachingError):
            self.confirm(p)
        reopened=Learning(self.path,example_options(),self.core)
        reopened.finish()
        self.assertEqual(reopened.state()["revision"],1)
        self.assertEqual(self.core.writes,["POST"])

    def test_permission_failure_is_recoverable_and_no_unexposed_light_is_written(self):
        p=self.chat(self.app.state()["example"])["proposal"]
        self.core.fail=True
        with self.assertRaises(TeachingError):
            self.confirm(p)
        self.assertEqual(self.core.writes,[])
        self.assertEqual(self.app.discard({"proposal_id":p["id"],"base_revision":0})["proposal"],None)
        self.assertFalse(self.app.state()["pending"])

    def test_configuration_rejects_duplicate_or_unsafe_bindings(self):
        for entity in ("switch.example","light.boiler","light.example_1"):
            options=example_options()
            options["lights"][1]["entity_id"]=entity
            self.assertIsNone(catalog_from(options))
        self.assertIsNone(catalog_from({"lights":[]}))
        options=example_options()
        options["lights"][1]["aliases"]=["Lampička"]
        self.assertIsNone(catalog_from(options))

    def test_stale_draft_and_revision_rejected(self):
        first=self.chat(self.app.state()["example"])["proposal"]
        second=self.chat("Když řeknu nové čtení v pracovně, rozsviť lampičku.")["proposal"]
        with self.assertRaises(TeachingError):
            self.confirm(first)
        self.confirm(second)
        with self.assertRaises(TeachingError):
            self.chat("Oprava.",0)
        self.assertEqual(self.app.state()["revision"],1)

    def test_optional_model_only_proposes_and_cannot_drop_a_compound_correction(self):
        requests=[]
        def reform(text,catalog,existing):
            requests.append(text)
            return "Když řeknu tiché čtení v pracovně, rozsviť lampičku."
        self.app.paraphrase=reform
        self.assertIsNone(self.chat("Nauč příkaz tiché čtení v pracovně. Pak uprav neznámou roletu.")["proposal"])
        self.assertEqual(requests,[])
        self.assertIsNone(self.chat("Nauč jiné povídání v pracovně")["proposal"])
        self.assertIsNotNone(self.chat("Nauč příkaz tiché čtení v pracovně pro lampičku")["proposal"])
        self.assertEqual(self.core.writes,[])
        self.assertIsNone(optional_paraphrase({}))
        with self.assertRaises(ValueError):
            optional_paraphrase({"llm_model":"test","llm_base_url":"https://example.org/v1"})

    def test_chat_and_confirmation_use_the_newest_reviewed_draft(self):
        p=self.chat(self.app.state()["example"])["proposal"]
        second=Learning(self.path,example_options(),self.core)
        self.assertEqual(second.state()["proposal"]["id"],p["id"])
        second.discard({"proposal_id":p["id"],"base_revision":0})
        with self.assertRaises(TeachingError):
            self.confirm(p)

    def test_internal_model_requests_use_either_configured_api_path(self):
        catalog=catalog_from(example_options())
        for path in ("/v1","/api/v1","/api/v1/"):
            with self.subTest(path=path), patch("server.request.build_opener") as create_opener:
                opener=create_opener.return_value
                opener.open.return_value=BytesIO(b'{"choices":[{"message":{"content":"example"}}]}')
                base="http://example-omniroute:8080"+path
                paraphrase=optional_paraphrase({"llm_model":"test","llm_base_url":base})
                self.assertEqual(paraphrase("example",catalog,[]),"example")
                sent=opener.open.call_args.args[0]
                self.assertEqual(sent.full_url,base.rstrip("/")+"/chat/completions")
                self.assertEqual(sent.get_method(),"POST")
        for url in ("http://example-omniroute/api","http://example-omniroute/api/v1?redirect=x",
                    "http://example-omniroute/api/v1#x","https://example.org/api/v1"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                optional_paraphrase({"llm_model":"test","llm_base_url":url})
