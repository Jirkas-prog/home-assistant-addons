import base64
import json
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import ANY, patch
import computers
import route
import server
import studio
import webui

def code(ip):
    raw=base64.b64encode(secrets.token_bytes(32))
    return "VT1."+base64.b64encode(ip.encode()+b":5050|"+raw).decode()

class Pairing(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        self.slug="example_immich"
        (root/"apps"/self.slug).mkdir(parents=True)
        for file in ("route.py","activity.py","monitor.py","capacity.py","client"): (root/file).write_text(file)
        for obj,key,value in ((server,"APPS",root/"apps"),(server,"BUNDLE",root),(studio,"ROOT",root/"data")):
            ctx=patch.object(obj,key,value);ctx.start();self.addCleanup(ctx.stop)
    def change(self,op,**kwargs):
        return computers.change(server,dict(action=op,**kwargs))

    def computers(self, count):
        for i in range(count):
            self.change("pair", name=f"Computer {i}", code=code(f"10.0.0.{i+2}"))
        return list(computers.registry()["peers"])

    def runtime(self, slug=None):
        return json.loads((server.managed(slug or self.slug)/"peer.json").read_text())

    def test_video_guard_opt_in_propagates_without_editing_routing(self):
        keys = self.computers(2)
        self.change("routing", slug=self.slug, order=keys, enabled=True, solo=[], localPosition=0)
        before = self.runtime()
        self.assertFalse(before.pop("videoGuard")["retryStalled"])
        def update(**kw):
            webui.handle(server,dict(action="guard", id="video", **kw))
        update(enabled=True, minutes=1, retryStalled=True)
        self.assertEqual(self.runtime(),dict(before,videoGuard=dict(enabled=True,minutes=1,retryStalled=True)))
        with self.assertRaises(ValueError):
            update(retryStalled="false")
        update(enabled=False)
        computers.initialize(server)
        self.assertEqual(self.runtime(),dict(before,videoGuard=dict(enabled=False,minutes=1,retryStalled=True)))
        update(retryStalled=False)
        self.assertFalse(self.runtime()["videoGuard"]["retryStalled"])

    def test_group_upgrade_keeps_legacy_priority_and_installs_new_router(self):
        keys = self.computers(2)
        book = computers.registry()
        for position, expected in ((0, ["@local"]), (1, []), (2, [])):
            with self.subTest(position=position):
                book["plans"][self.slug] = dict(order=keys, enabled=True, localPosition=position)
                studio.write("computers", book)
                (server.BUNDLE/"route.py").write_text(f"upgraded {position}")
                computers.initialize(server)
                cfg = self.runtime()
                self.assertEqual((cfg["solo"], cfg["policy"], cfg["localPosition"]),
                                 (expected, "overflow", position))
                self.assertEqual(webui.encoders(server)[0]["solo"], expected)
                self.assertEqual((server.managed(self.slug)/"route.py").read_text(), f"upgraded {position}")
        self.change("routing", slug=self.slug, order=keys, enabled=True, solo=[], localPosition=0)
        computers.initialize(server)
        self.assertEqual(self.runtime()["solo"], [])

    def test_group_state_and_filtered_runtime_remain_consistent(self):
        a,b,c = self.computers(3)
        request = dict(action="routing", slug=self.slug, order=[a,b,c], enabled=True,
                       localLimit=2, localPosition=3, solo=["@local",c], policy="outage",
                       disabled=[a], limits={a:5,b:4,c:3})
        webui.handle(server, request)
        self.change("setDrain", id=c, drain=True)
        self.change("pair", id=b, name="New name", code=code("10.0.0.20"))
        computers.initialize(server)
        row = webui.state(server)["encoders"][0]
        self.assertEqual((row["order"], row["disabled"], row["localPosition"], row["totalLimit"]),
                         ([a,b,c], [a], 3, 9))
        self.assertEqual((row["solo"], row["policy"]), (["@local",c], "outage"))
        self.assertNotIn("secret", json.dumps(row))
        cfg = self.runtime()
        self.assertEqual((cfg["version"], cfg["localPosition"], cfg["policy"], cfg["solo"]),
                         (3, 2, "outage", ["@local",c]))
        self.assertEqual([(peer["id"], peer["limit"]) for peer in cfg["peers"]], [(b,4),(c,3)])
        self.assertEqual(cfg["address"], "10.0.0.20:5050")
        self.assertTrue(cfg["peers"][1]["drain"])
        self.assertNotIn(computers.registry()["peers"][a]["secret"], json.dumps(cfg))
        # A legacy edit retains both groups, pruning an unassigned member.
        self.change("routing", slug=self.slug, order=[a,b], enabled=True, localLimit=0)
        self.change("forgetPeer", id=c)
        row = webui.encoders(server)[0]
        self.assertEqual((row["policy"], row["solo"], row["disabled"], row["savedLocalLimit"]),
                         ("outage", ["@local"], [a], 2))
        self.assertEqual((self.runtime()["solo"], self.runtime()["localLimit"]), ([], 0))
        with self.assertRaisesRegex(ValueError, "peerInUse"):
            self.change("forgetPeer", id=a)

    def test_all_remotes_disabled_retains_pairings_and_adjusts_position(self):
        a,b = self.computers(2)
        request = dict(slug=self.slug, order=[a,b], localLimit=2, localPosition=2, solo=[b],
                       disabled=[b], enabled=True)
        self.change("routing", **request)
        self.assertEqual(self.runtime()["localPosition"], 0)
        self.change("routing", **dict(request, disabled=[a,b], enabled=False))
        cfg = self.runtime()
        self.assertFalse(cfg["enabled"])
        self.assertNotIn("secret", cfg)
        self.assertEqual(cfg["peers"], [])
        row = webui.encoders(server)[0]
        self.assertTrue(row["paired"])
        self.assertEqual((row["order"], row["disabled"], row["totalLimit"]), ([a,b], [a,b], 2))
        self.change("routing", **dict(request, disabled=[], localLimit=0, savedLocalLimit=4))
        row = webui.encoders(server)[0]
        self.assertEqual((row["localPosition"], row["totalLimit"], row["savedLocalLimit"]), (2,2,4))
        self.assertEqual(self.runtime()["solo"], [b])

    def test_invalid_group_changes_never_modify_registry_or_installed_plan(self):
        a,b,unassigned = self.computers(3)
        original = dict(slug=self.slug, order=[a,b], enabled=True, localLimit=1,
                        solo=[b], policy="outage", disabled=[], limits={a:2,b:2})
        self.change("routing", **original)
        before = computers.registry(), self.runtime()
        bad = [dict(disabled=[a,b]), dict(enabled=False, disabled=[b]),
               dict(enabled=False, disabled=[a,b], localLimit=0), dict(policy="always"),
               dict(policy=[]), dict(disabled=["@local"]), dict(disabled=[unassigned]),
               dict(disabled=[a,a]), dict(solo=[b,b]), dict(solo=[unassigned]), dict(solo=[{}]),
               dict(solo="all"), dict(limits=None), dict(limits={unassigned:3}),
               dict(limits={a:2,b:9}), dict(limits={a:True}), dict(savedLocalLimit=0)]
        for change in bad:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.change("routing", **dict(original, **change))
            self.assertEqual((computers.registry(), self.runtime()), before)

    def test_global_limit_updates_all_assignments_but_group_rules_remain_local(self):
        a,b = self.computers(2)
        other = "another_immich"
        (server.APPS/other).mkdir()
        self.change("routing", slug=other, order=[b,a], enabled=True, solo=[a], disabled=[], policy="outage")
        self.change("routing", slug=self.slug, order=[a,b], enabled=True, limits={a:6},
                    solo=["@local"], disabled=[b], policy="overflow")
        self.assertEqual(self.runtime(other)["peers"][1]["limit"], 6)
        self.assertEqual((self.runtime(other)["policy"], self.runtime(other)["solo"]), ("outage",[a]))
        self.assertEqual({row["slug"]:row["totalLimit"] for row in webui.encoders(server)},
                         {self.slug:7, other:8})

    def test_existing_pair_imports_once_and_retains_pause(self):
        server.action(dict(action="setup",slug=self.slug,code=code("10.0.0.2")))
        server.action(dict(action="disable",slug=self.slug))
        path=server.managed(self.slug)/"peer.json"
        previous=json.loads(path.read_text())
        computers.initialize(server)
        computers.initialize(server)
        cfg=json.loads(path.read_text())
        self.assertEqual(len(cfg["peers"]),1)
        self.assertEqual(cfg["localPosition"],0)
        self.assertEqual(cfg["peers"][0]["secret"],previous["secret"])
        self.assertFalse(cfg["enabled"])
        self.assertEqual(len(computers.registry()["peers"]),1)

    def test_order_and_credentials_are_per_task(self):
        for i in range(2):
            self.change("pair",name="PC "+str(i),code=code("10.0.0."+str(i+3)))
        keys=list(computers.registry()["peers"])
        order=keys[::-1]
        self.change("routing",slug=self.slug,order=order,enabled=True)
        path=server.managed(self.slug)/"peer.json"
        self.assertEqual([p["id"] for p in json.loads(path.read_text())["peers"]],order)
        with self.assertRaisesRegex(ValueError,"peerInUse"): self.change("forgetPeer",id=keys[0])
        self.change("renamePeer",id=keys[0],name="Second encoder")
        self.assertEqual(json.loads(path.read_text())["peers"][1]["name"],"Second encoder")
        self.change("routing",slug=self.slug,order=[keys[1]],enabled=True)
        self.change("forgetPeer",id=keys[0])
        self.assertNotIn(keys[0],computers.registry()["peers"])
        self.assertNotIn("secret",json.dumps(computers.public(computers.registry())))

    def test_local_position_round_trips_and_old_clients_retain_it(self):
        for i in range(2):
            self.change("pair",name="PC "+str(i),code=code("10.0.0."+str(i+3)))
        order=list(computers.registry()["peers"])
        def save(**fields):
            self.change("routing",slug=self.slug,**{"order":order,"enabled":True,**fields})
        save()
        path=server.managed(self.slug)/"peer.json"
        def expect(n):
            self.assertEqual(webui.encoders(server)[0]["localPosition"],n)
            self.assertEqual(json.loads(path.read_text())["localPosition"],n)
        # A registry written by a version without local priority must stay remote-first.
        original=computers.registry()
        original["plans"][self.slug].pop("localPosition")
        studio.write("computers",original)
        computers.initialize(server)
        expect(0)
        save(localPosition=2)
        self.change("setDrain",id=order[1],drain=True)
        save(localLimit=0)
        computers.initialize(server)
        expect(2)
        self.assertEqual(json.loads(path.read_text())["localLimit"],0)
        for bad in (-1,3,True,False,None,1.0,"1",[],{}):
            with self.subTest(position=bad), self.assertRaisesRegex(ValueError,"invalid"):
                save(localPosition=bad)
        expect(2)
        save(localLimit=1,order=order[:1])
        expect(0)
        save(localPosition=1)
        save(enabled=False)
        expect(1)
        save(order=[],enabled=False)
        expect(0)

    def test_no_duplicates_or_unassigned_routes(self):
        self.change("pair",name="A",code=code("10.0.0.2"))
        with self.assertRaisesRegex(ValueError,"peerDuplicate"):
            self.change("pair",name="B",code=code("10.0.0.2"))
        for order in ([],["unknown"]):
            with self.assertRaises(ValueError):self.change("routing",slug=self.slug,order=order,enabled=True)

    def test_linux_pairing_preserves_the_encoder_and_validates_the_address(self):
        secret=base64.b64encode(secrets.token_bytes(32)).decode()
        def linux(host,kind):
            return "VT3."+base64.b64encode(f"{host}:5050|{secret}|{kind}".encode()).decode()
        self.change("pair",name="Linux",code=linux("10.0.0.3","vaapi"))
        book=computers.registry()
        key=next(iter(book["peers"]))
        self.change("routing",slug=self.slug,order=[key],enabled=True)
        peer=json.loads((server.managed(self.slug)/"peer.json").read_text())["peers"][0]
        self.assertEqual(peer["codec"],"vaapi")
        for invalid in [linux("8.8.8.8","vaapi"),linux("10.0.0.4","unknown")]:
            with self.assertRaises(ValueError): self.change("pair",name="Linux",code=invalid)

class Failover(unittest.TestCase):
    def route_case(self,outcomes,enabled=True,**overrides):
        peers=[{"name":"PC "+str(i+1),"id":str(i+1)} for i in range(3)]
        with tempfile.TemporaryDirectory() as temp,patch.object(route,"ROOT",Path(temp)), \
             patch.object(route,"encode_peer",side_effect=outcomes) as encode,patch.object(route,"local_video",return_value=0) as local:
            source=Path(temp)/"original.mp4"
            source.write_bytes(b"input")
            output=Path(temp)/"encoded-video"/"out.mp4"
            output.parent.mkdir()
            args=["-i",str(source),"-c:v","h264",str(output)]
            (Path(temp)/"peer.json").write_text(json.dumps(dict(enabled=enabled,peers=peers,**overrides)))
            route.main(args)
            result=json.loads((Path(temp)/"last.json").read_text())
            self.assertTrue(all(c.args[2]==args for c in encode.call_args_list))
            if local.called:local.assert_called_once_with(args,source,ANY,set())
            return [c.args[0]["id"] for c in encode.call_args_list],local.called,result

    def test_first_wins(self):
        calls,local,result=self.route_case([None])
        self.assertEqual((calls,local,result["peer_name"]),(["1"],False,"PC 1"))

    def test_second_wins_after_unreachable_first(self):
        calls,local,result=self.route_case([TimeoutError(),None])
        self.assertEqual((calls,local,result["peer_id"]),(["1","2"],False,"2"))
        self.assertEqual(result["attempts"][0]["reason"],"TimeoutError")

    def test_local_position_between_computers_preserves_failover_reason(self):
        calls,local,result=self.route_case(["Offline"],localPosition=2)
        self.assertEqual((calls,local,result["engine"]),(["1"],True,"Raspberry"))
        self.assertEqual(result["attempts"][0]["reason"],"Offline")
        calls,local,_=self.route_case(["Offline",None],localPosition=2,localLimit=0)
        self.assertEqual((calls,local),(["1","2"],False))

    def test_third_wins_after_interrupted_encode(self):
        calls,local,result=self.route_case(["ConnectionLost","InvalidOutput",None])
        self.assertEqual((calls,local,result["peer_id"]),(["1","2","3"],False,"3"))

    def test_all_fail_or_task_disabled(self):
        calls,local,result=self.route_case([TimeoutError(),ConnectionResetError(),"EncoderExit:1"])
        self.assertEqual((len(calls),local,result["engine"]),(3,True,"Raspberry"))
        calls,local,_=self.route_case([],False)
        self.assertEqual((calls,local),([],True))
