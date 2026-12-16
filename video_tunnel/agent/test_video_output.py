import json
import stat
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import video_output as out


class OutputProof(unittest.TestCase):
    def test_strict_generated_layout(self):
        uid = "12345678-9abc-4def-b012-3456789abcde"
        owner = "87654321-abcd-4ef0-8321-fedcba987654"
        prefix = f"/data/thumbs/{owner}/12/34/"
        source = prefix+uid+"_preview.jpeg"
        self.assertEqual(out.output_path(uid, owner, source),f"/data/encoded-video/{owner}/12/34/{uid}.mp4")
        for invalid in [source.replace("thumbs","external"), source[1:], prefix+"other.jpeg",
                        source.replace(owner,uid), source.replace("/12/","/21/"), "/test/../"+source]:
            self.assertIsNone(out.output_path(uid, owner, invalid))

    def test_video_track_timestamp_and_stability(self):
        def meta(t=100, inode=2, mode=stat.S_IFREG):
            return SimpleNamespace(st_mode=mode,st_dev=1,st_ino=inode,st_size=4321,st_mtime_ns=t*10**9)
        def info(duration="10.02"):
            return json.dumps(dict(format=dict(size="4321", duration="10.02"),
                                   streams=[dict(width=640,height=360,duration=duration)])).encode()
        with patch.object(out.os,"lstat",return_value=meta()) as ls, \
             patch.object(out.subprocess,"check_output",return_value=info()) as probe, \
             patch.object(out.time,"time",return_value=200):
            checks = [["11","test.mp4",95000,10]]
            self.assertEqual(out.inspect_files(checks),{"11":[1,2,4321,100*10**9]})
            for invalid in [meta(95),meta(164),meta(mode=stat.S_IFLNK)]:
                ls.return_value=invalid
                self.assertEqual(out.inspect_files(checks),{})
            ls.return_value=meta()
            for data in [info("5.1"),info("nan"),b'{"streams":[]}',b"bad json"]:
                probe.return_value=data
                self.assertEqual(out.inspect_files(checks),{})
            probe.return_value=info()
            ls.side_effect=[meta(),meta(inode=3)]
            self.assertEqual(out.inspect_files(checks),{})
