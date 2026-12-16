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
        args=["-i","original.mp4","-c:v","h264","/data/encoded-video/out.mp4"]
        peers=[{"name":"PC "+str(i+1),"id":str(i+1)} for i in range(3)]
        with tempfile.TemporaryDirectory() as temp,patch.object(route,"ROOT",Path(temp)), \
             patch.object(route,"encode_peer",side_effect=outcomes) as encode,patch.object(route,"local_video",return_value=0) as local:
            (Path(temp)/"peer.json").write_text(json.dumps(dict(enabled=enabled,peers=peers,**overrides)))
            route.main(args)
            result=json.loads((Path(temp)/"last.json").read_text())
            self.assertTrue(all(c.args[2]==args for c in encode.call_args_list))
            if local.called:local.assert_called_once_with(args,Path("original.mp4"),ANY)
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
