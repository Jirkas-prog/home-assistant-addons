import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import video_output as out


class OutputProof(unittest.TestCase):
    def test_database_restart_window_and_in_container_source_check(self):
        uid = "12345678-9abc-4def-b012-3456789abcde"
        row = dict(id="14", asset=uid, started=100000)
        run = subprocess.run
        def verify(command, **kwargs):
            self.assertNotIn(str(source), " ".join(command))
            return run([sys.executable, *command[command.index("-I"):]], **kwargs)
        with tempfile.TemporaryDirectory() as tmp, patch("peer.container", return_value="pg"), \
             patch.object(out.subprocess,"check_output") as sql, \
             patch.object(out.subprocess,"run",side_effect=verify) as probe, \
             patch.object(out.time,"time",return_value=200):
            source = Path(tmp)/"source.mp4"
            source.write_bytes(b"test")
            for epoch in (99999,100000,190001,200001):
                sql.return_value = json.dumps([[uid,epoch,str(source)]])
                self.assertEqual(out.interrupted("immich",[row]),{})
            probe.assert_not_called()
            sql.return_value = json.dumps([[uid,190000,str(source)]])
            self.assertEqual(out.interrupted("immich",[row])["14"][0],190000)
            source.write_bytes(b"")
            self.assertEqual(out.interrupted("immich",[row]),{})
            source.unlink()
            self.assertEqual(out.interrupted("immich",[row]),{})
            self.assertEqual(out.readable_sources([["1",1,tmp],["2",1,"relative.mp4"]]),{})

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
