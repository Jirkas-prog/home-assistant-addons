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
        for name in ("client","route.py","isolation.py"):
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
        self.assertNotIn("secret",json.loads((target/"peer.json").read_text()))
        self.call("remove",restored="yes")
        self.assertFalse(target.exists())
        self.assertEqual(sibling.read_bytes(),b"existing")

    def test_foreign_directory(self):
        (self.apps/"example_immich"/server.NAME).mkdir()
        with self.assertRaises(ValueError):
            self.call("setup",code=self.code)

    def test_unknown_files_survive(self):
        self.call("setup",code=self.code)
        (server.managed("example_immich")/"custom").touch()
        self.call("disable")
        with self.assertRaises(ValueError):
            self.call("remove",restored="yes")

    def test_invalid_peer(self):
        with self.assertRaises(ValueError):
            self.call("setup",code="VT1."+base64.b64encode(b"8.8.8.8:5050|"+b"a"*44).decode())

class Router(unittest.TestCase):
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
