import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import bridge
import studio
import webui
import server

class Expander(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        change=patch.object(studio,"ROOT",Path(temp.name))
        change.start()
        self.addCleanup(change.stop)

    def test_onboarding_and_independent_policies_survive_reload(self):
        self.assertIsNone(studio.config()["language"])
        studio.change("language",{"language":"cs"})
        studio.change("guard",{"id":"retry","enabled":True,"minutes":7})
        studio.change("language",{"language":"en"})
        self.assertEqual(studio.config()["guards"]["retry"],{"enabled":True,"minutes":7})
        self.assertFalse(studio.config()["guards"]["recovery"]["enabled"])
        with self.assertRaises(ValueError):
            studio.change("guard",{"id":"recovery","minutes":0})
        self.assertEqual(studio.config()["language"],"en")

    def test_reports_keep_state_transitions_and_last_heartbeat(self):
        for state in ("normal","normal","observing"):
            bridge.report("recovery",{"state":state,"mode":"on","private":"excluded"})
        report=studio.read("agent-recovery",{})
        self.assertNotIn("private",report)
        self.assertEqual(len(report["events"]),2)
        self.assertGreater(report["seen"],0)

    def test_video_upgrade_and_scoped_event_history(self):
        old = {"language":"cs","guards":{"recovery":{"enabled":True,"minutes":21}},
               "scripts":{"keep":{"enabled":True}}}
        studio.write("settings", old)
        self.assertEqual(studio.config()["guards"]["video"], {"enabled":False,"minutes":15})
        studio.change("guard", {"id":"video","enabled":True,"minutes":12})
        cfg = studio.config()
        self.assertEqual(cfg["guards"]["recovery"], old["guards"]["recovery"])
        self.assertEqual(cfg["scripts"], old["scripts"])
        studio.change("guard", {"id":"video","minutes":1})
        self.assertEqual(studio.config()["guards"]["video"]["minutes"], 1)
        for minutes in (True,0,121):
            with self.assertRaises(ValueError):
                studio.change("guard", {"id":"video","minutes":minutes})
        for ids in ("7","7","7,9","private-path"):
            bridge.report("video", dict(state="observing",jobs=ids,matched=1,suspects=2))
        st=studio.read("agent-video",{})
        self.assertEqual([e["jobs"] for e in st["events"]], ["7","7,9",None])
        self.assertNotIn("private-path", json.dumps(st))

    def test_script_roundtrip(self):
        item=dict(name="Queue",description="Queue status",code="return params.x",params={"x":3},interval=3)
        key=studio.change("save",item)
        self.assertFalse(studio.config()["scripts"][key]["enabled"])
        studio.change("toggle",{"id":key,"enabled":True})
        studio.change("save",dict(item,id=key,code="return 0"))
        self.assertTrue(studio.config()["scripts"][key]["enabled"])
        with self.assertRaises(ValueError):
            studio.change("save",dict(item,params={"invalid":[]}))
        studio.write("results",{key:{"ok":True}})
        studio.change("delete",{"id":key})
        self.assertEqual(studio.config()["scripts"],{})
        self.assertEqual(studio.read("results",{}),{})

    def test_public_status_excludes_secrets(self):
        root=studio.ROOT
        (root/"peer.json").write_text(json.dumps({"address":"example","secret":"private-token","enabled":True}))
        with patch.object(server,"targets",return_value=["example_immich"]),patch.object(server,"managed",return_value=root):
            result=webui.state(server)
            self.assertTrue(result["encoders"][0]["paired"])
            self.assertNotIn("private-token",json.dumps(result))

    def test_lua_source_is_encoded_as_bytes(self):
        self.assertEqual(studio.lua_literal('"\n'),'"\\034\\010"')
        self.assertNotIn('print',studio.lua_literal('"; print("test")'))
