"""Read-only rescue verification using temporary files and no live mounts."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import filecopy as fc
from rescuecheck import check_rescues


A, B = "/media/Photos", "/share/Music"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(path, *rows):
    data = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
    path.write_bytes(data)
    return data


def details(path):
    return {str(p.relative_to(path)): (p.lstat().st_ino, p.lstat().st_mtime_ns, p.lstat().st_ctime_ns,
                                       sha(p.read_bytes()) if p.is_file() else None)
            for p in path.rglob("*")}


@unittest.skipUnless(sys.platform == "linux", "HA OS drive checks require Linux")
class RescueCheckTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.base = self.home / "Zalohy"
        self.recovery = self.base / "Obnova"
        self.recovery.mkdir(parents=True)
        self.scratch = self.home / "scratch"
        self.scratch.mkdir()
        self.enterContext(patch.object(fc, "_SAMPLE_DIR", self.scratch))
        self.logs = []
        self.calls = 0

    def guard(self):
        self.calls += 1

    def check(self, sample=False, expected=None):
        return check_rescues(self.base, self.guard, self.logs.append, sample=sample, expected=expected)

    def primary(self, number=1, sources=(A,), count=1, skipped=None):
        root = self.recovery / f"Zachrana-2026-12-22_152021-{number:08x}"
        root.mkdir()
        archive = root / "Home_Assistant" / f"ha-20261222T142021Z-{number:08x}.tar"
        archive.parent.mkdir()
        archive.write_bytes(b"synthetic system archive")
        records = []
        for source in sources:
            for index in range(count):
                path = f"obr/číslo-{index}.jpg"
                dest = root / "Data" / source.lstrip("/") / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"image")
                records.append(dict(path=path, source=source, mtime_ns=dest.stat().st_mtime_ns,
                                    bytes=5, sha256=sha(b"image")))
        write(root / "Soubory.jsonl", *records)
        write(root / "Chyby.jsonl", *(skipped or []))
        write(root / "Vysledek.json", dict(folder=str(root), type="rescue",
                                          archive=str(archive), archive_sha256=sha(archive.read_bytes()),
                                          skipped=len(skipped or []), files=len(records), bytes=5*len(records)))
        return root

    def extra(self, root, original, number=1):
        output = root / f"Doplnene-20261222-160000-{number:08x}"
        output.mkdir()
        name = "Soubor-00000001.JPG"
        (output / name).write_bytes(b"added")
        mapping = write(output / "Mapovani.jsonl",
                        dict(path=original, file=name, bytes=5, sha256=sha(b"added")))
        write(output / "Chyby.jsonl")
        write(output / "Vysledek.json", dict(files=1, bytes=5, skipped=0, mapping_sha256=sha(mapping)))
        return output

    def test_verification_progress_counts_archive_and_extra_only_once(self):
        from metrics import OperationProgress
        samples = []
        progress = OperationProgress(lambda ctx, value: samples.append(value), target="backup")
        original = "name:with:colon.jpg"
        root = self.primary(count=2, skipped=[dict(source=A, path=original, errno=None, reason="unsupported-name")])
        self.extra(root, original)
        check_rescues(self.base, self.guard, self.logs.append, sample=False, progress=progress)
        total = len(b"synthetic system archive") + 15
        self.assertEqual(samples[-1], ("operation", total, total, None, 4, 4))

    def test_progress_does_not_count_a_corrupt_file_as_verified(self):
        from metrics import OperationProgress
        progress = OperationProgress(lambda *_: None)
        root = self.primary()
        next(root.rglob("*.jpg")).write_bytes(b"other")
        with self.assertRaises(RuntimeError):
            check_rescues(self.base, self.guard, self.logs.append, sample=False, progress=progress)
        self.assertEqual((progress.files, progress.count), (1, 2))

    def test_only_completed_folders_with_expected_marker(self):
        empty = dict(copies=0, files=0, bytes=0, sources=set(), folders=set())
        pending = self.recovery / "Zachrana-2026-12-22_152021-1234adde"
        pending.mkdir()
        (pending / "Soubory.jsonl").write_text("unfinished")
        self.assertEqual(self.check(), empty)
        complete = self.primary()
        self.assertEqual(self.check(expected=str(complete)),
                         dict(copies=1, files=1, bytes=5, sources={A}, folders={str(complete)}))
        for expected in [str(pending), str(pending) + "/../" + complete.name, str(self.home), ""]:
            with self.assertRaisesRegex(RuntimeError, "missing or incomplete"):
                self.check(expected=expected)
        incomplete = complete / "Doplnene-20261222-160000-01234567"
        incomplete.mkdir()
        (incomplete / "Mapovani.jsonl").write_text("unfinished")
        self.assertEqual(self.check()["files"], 1)
        self.assertGreater(self.calls, 0)

    def test_supplements_are_distinct_physical_files_and_opaque_original_names(self):
        labels = [r"original:dir\unportable", "clash", "changing", "rechecked"]
        errors = [dict(source=A, path=name, reason=reason, errno=22 if reason == "recheck" else None)
                  for name, reason in zip(labels, ["unsupported-name", "name-collision", "changed", "recheck"])]
        root = self.primary(sources=(A, B), skipped=errors)
        for index, name in enumerate(labels):
            self.extra(root, name + ("/inner:video.mp4" if not index else ""), index)
        before = details(self.base)
        self.assertEqual(self.check(), dict(copies=1, files=6, bytes=30, sources={A, B}, folders={str(root)}))
        self.assertEqual(self.check(sample=True)["files"], 4)
        self.assertEqual(before, details(self.base))
        self.assertFalse(any(self.scratch.iterdir()))

    def test_sample_spans_copies_but_never_exceeds_three_per_source(self):
        first = self.primary(sources=(A, B), count=7)
        second = self.primary(2, sources=(A,), count=8)
        before = details(self.base)
        opened = []
        temporary = tempfile.TemporaryFile

        def watch(*args, **kwargs):
            self.assertTrue(all(handle.closed for handle in opened))
            stream = temporary(*args, **kwargs)
            self.assertEqual(os.fstat(stream.fileno()).st_nlink, 0)
            opened.append(stream)
            return stream

        with patch("rescuecheck.tempfile.TemporaryFile", watch):
            result = self.check(sample=True)
        self.assertEqual(result, dict(copies=2, files=6, bytes=30, sources={A, B},
                                      folders={str(first), str(second)}))
        self.assertTrue(all(handle.closed for handle in opened))
        self.assertEqual(len(opened), 6)
        self.assertEqual(before, details(self.base))
        self.assertEqual(self.check()["files"], 22)

    def test_bounded_sample_refuses_unavailable_space_or_all_oversize(self):
        self.primary()
        with patch.object(fc, "_SAMPLE_LIMIT", 4), self.assertRaisesRegex(RuntimeError, "No nonempty"):
            self.check(sample=True)
        usage = shutil.disk_usage(self.scratch)
        with patch("rescuecheck.shutil.disk_usage", return_value=usage._replace(free=2)), \
                self.assertRaisesRegex(RuntimeError, "temporary space"):
            self.check(sample=True)

    def test_newest_and_supplement_hashes_and_exact_counters(self):
        root = self.primary(skipped=[dict(source=A, path="bad?", reason="unsupported-name", errno=None)])
        extra = self.extra(root, "bad?")
        report = root / "Vysledek.json"
        summary = json.loads(report.read_bytes())
        for patch_fields in ({"files": True}, {"files": 2}, {"bytes": 6}, {"skipped": 0},
                             {"type": "backup"}, {"archive_sha256": "0"*64},
                             {"archive": str(self.home / "outside.tar")}, {"folder": str(self.home)}):
            with self.subTest(patch_fields=patch_fields), self.assertRaises(RuntimeError):
                write(report, summary | patch_fields)
                self.check()
        write(report, summary)
        path = extra / "Vysledek.json"
        stats = json.loads(path.read_bytes())
        for patch_fields in ({"files": 2}, {"bytes": 4}, {"skipped": 2}, {"mapping_sha256": "0"*64}):
            with self.subTest(patch_fields=patch_fields), self.assertRaises(RuntimeError):
                write(path, stats | patch_fields)
                self.check()
        write(path, stats)
        self.assertEqual(self.check()["files"], 2)

    def test_modified_bytes_rejected_in_primary_archive_and_supplement(self):
        root = self.primary(skipped=[dict(source=A, path="bad?", reason="unsupported-name", errno=None)])
        extra = self.extra(root, "bad?")
        data, = root.rglob("*.jpg")
        tar, = root.rglob("*.tar")
        for path in (data, tar, extra / "Soubor-00000001.JPG"):
            original = path.read_bytes()
            path.write_bytes(b"x" * len(original))
            with self.subTest(path=path), self.assertRaisesRegex(RuntimeError, "verification failed"):
                self.check()
            if path != tar:
                with self.assertRaisesRegex(RuntimeError, "verification failed"):
                    self.check(sample=True)
            path.write_bytes(original)
        self.assertFalse(any(self.scratch.iterdir()))

    def test_malformed_duplicate_and_ambiguous_mappings_cannot_redirect_reads(self):
        bad = "bad:filename"
        root = self.primary(skipped=[dict(source=A, path=bad, reason="unsupported-name", errno=None)])
        extra = self.extra(root, bad)
        path = extra / "Mapovani.jsonl"
        report = extra / "Vysledek.json"
        mapping = json.loads(path.read_bytes())
        summary = json.loads(report.read_bytes())
        for edits in ({"file": "../escape"}, {"file": "/dev/null"}, {"file": "not-generated.jpg"},
                      {"path": "../bad"}, {"path": "unlisted"}, {"bytes": True}, {"sha256": "invalid"}):
            write(report, summary | {"mapping_sha256": sha(write(path, mapping | edits))})
            with self.subTest(edits=edits), self.assertRaises(RuntimeError):
                self.check()
        write(report, summary | {"mapping_sha256": sha(write(path, mapping))})
        rows = [dict(source=src, path=bad, reason="unsupported-name", errno=None) for src in (A, B)]
        write(root / "Chyby.jsonl", *rows)
        stats = json.loads((root / "Vysledek.json").read_bytes())
        write(root / "Vysledek.json", stats | {"skipped": 2})
        with self.assertRaises(RuntimeError):
            self.check()

    def test_reject_duplicate_count_padding_unsafe_paths_and_invalid_json(self):
        root = self.primary()
        path = root / "Soubory.jsonl"
        item = json.loads(path.read_bytes())
        for edits in ({"path": "../outside"}, {"path": "/absolute"}, {"path": "a\\b"},
                      {"source": "/other/disk"}, {"source": "/media/folder/../Photos"},
                      {"mtime_ns": False}, {"bytes": -1}):
            write(path, item | edits)
            with self.subTest(edits=edits), self.assertRaises(RuntimeError):
                self.check(sample=True)
        write(path, item, item)
        report = root / "Vysledek.json"
        write(report, json.loads(report.read_bytes()) | {"files": 2, "bytes": 10})
        with self.assertRaises(RuntimeError):
            self.check()
        path.write_text('{"path":"unsafe","path":"other"}\n')
        with self.assertRaises(RuntimeError):
            self.check()
        path.write_bytes(b"{")
        with self.assertRaises(RuntimeError):
            self.check()

    def test_symlinks_hardlinks_mounts_and_renamed_metadata_fail_closed(self):
        root = self.primary()
        path, = root.rglob("*.jpg")
        outsider = self.home / "unrelated"
        path.rename(outsider)
        path.symlink_to(outsider)
        with self.assertRaises(RuntimeError):
            self.check()
        path.unlink()
        os.link(outsider, path)
        with self.assertRaises(RuntimeError):
            self.check()
        path.unlink()
        outsider.rename(path)
        original = fc._Tree.__init__

        def mount(tree, base):
            original(tree, base)
            tree.mounts.add(str(path.parent.relative_to(self.base)))

        with patch.object(fc._Tree, "__init__", mount), self.assertRaises(RuntimeError):
            self.check()
        report = root / "Vysledek.json"
        report.rename(outsider)
        report.symlink_to(outsider)
        with self.assertRaises(RuntimeError):
            self.check()
        self.assertFalse(any("unrelated" in str(line) for line in self.logs))
