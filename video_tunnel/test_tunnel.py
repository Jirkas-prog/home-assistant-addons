import base64
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import route
import server

class Wizard(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.apps = root / "apps"
        (self.apps/"example_immich").mkdir(parents=True)
        for name in ("client","route.py","isolation.py","activity.py","monitor.py"):
            (root/name).write_text("test")
        for key,value in (("APPS",self.apps),("BUNDLE",root)):
            mock = patch.object(server,key,value)
            mock.start()
            self.addCleanup(mock.stop)
        self.code = "VT1."+base64.b64encode(("10.0.0.5:5050|"+"a"*44).encode()).decode()

    def call(self,action,**kw):
        return server.action(dict(slug="example_immich",action=action,**kw))

    def test_roundtrip(self):
        sibling = self.apps/"example_immich"/"script.sh"
        sibling.write_bytes(b"existing")
        self.call("setup",code=self.code)
        self.call("setup",code=self.code)
        target = server.managed("example_immich")
        self.assertTrue(json.loads((target/"peer.json").read_text())["enabled"])
        with self.assertRaises(ValueError):
            self.call("remove",restored="yes")
        self.call("disable")
        paused=json.loads((target/"peer.json").read_text())
        self.assertFalse(paused["enabled"])
        self.call("resume")
        self.assertEqual(json.loads((target/"peer.json").read_text())["secret"],paused["secret"])
        self.call("disable")
        self.call("remove",restored="yes")
        self.assertFalse(target.exists())
        self.assertEqual(sibling.read_bytes(),b"existing")

    def test_foreign_directory(self):
        (self.apps/"example_immich"/server.NAME).mkdir()
        with self.assertRaises(ValueError):
            self.call("setup",code=self.code)

    def test_prepare_local_preserves_paired_notebook(self):
        self.call("setup",code=self.code)
        path=server.managed("example_immich")/"peer.json"
        original=json.loads(path.read_text())
        self.call("local")
        self.assertFalse(json.loads(path.read_text())["enabled"])
        self.call("resume")
        self.assertEqual(json.loads(path.read_text()),original)

    def test_unknown_files_survive(self):
        self.call("setup",code=self.code)
        (server.managed("example_immich")/"custom").touch()
        self.call("disable")
        with self.assertRaises(ValueError):
            self.call("remove",restored="yes")

    def test_invalid_peer(self):
        with self.assertRaises(ValueError):
            self.call("setup",code="VT1."+base64.b64encode(b"8.8.8.8:5050|"+b"a"*44).decode())

    def test_tail_pair(self):
        key=base64.b64encode(os.urandom(32))
        def code(host):
            return "VT2."+base64.b64encode(host+b":5050|"+key).decode()
        self.call("setup",code=code(b"100.64.0.12"))
        with patch("server.socket.create_connection",side_effect=TimeoutError):
            self.assertIn("neodpovídá",self.call("probe"))
        for invalid in (b"192.168.0.5", b"100.128.0.1", b"127.0.0.1"):
            with self.assertRaises(ValueError):
                self.call("setup", code=code(invalid))

class Router(unittest.TestCase):
    def test_vaapi_preserves_size_and_rate(self):
        argv = ["-i","video.mp4","-c:v","h264","-vf","scale=-2:720","-preset","veryfast",
                "-crf","23","-maxrate","2500k","-bufsize","5000k","/media/encoded-video/out.mp4"]
        va = route.remote_args(argv,"vaapi")
        self.assertIn("scale=-2:720,format=nv12,hwupload",va)
        self.assertEqual(va[va.index("-b:v")+1],"2500k")
        self.assertIn("h264_vaapi",va)
        self.assertNotIn("-crf",va)
        self.assertIn("libx264",route.remote_args(argv,"x264"))
        self.assertIn("h264_nvenc",route.remote_args(argv))

    def test_conversion(self):
        args = ["-i","video.mp4","-c:v","h264","-preset","veryfast","-crf","23","-maxrate","2500k",
                "-x264-params","frame-threads=1:pools=none","/media/encoded-video/file.mp4"]
        converted = route.remote_args(args)
        self.assertIn("h264_nvenc",converted)
        self.assertIn("2500k",converted)
        self.assertIn("p2",converted)
        self.assertNotIn("-x264-params",converted)
        self.assertIn("-crf",args)
        self.assertIsNone(route.remote_args(args[:-1]+["/media/thumbs/thumb.jpg"]))
        self.assertIsNone(route.remote_args(["-version"]))

if __name__ == "__main__":
    unittest.main()
