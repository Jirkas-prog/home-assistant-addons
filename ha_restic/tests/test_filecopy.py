"""Plain-file backup tests. All payloads live in a private temporary directory."""
from contextlib import contextmanager
import errno
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import filecopy
from filecopy import FileCopy, _Tree


class PowerLoss(BaseException):
    """Simulate abrupt process exit, bypassing ordinary exception cleanup."""


def run_id(n):
    return f"{n:032x}"


def stamp(n):
    return f"2026-12-01_120000-{n:08x}"


@unittest.skipUnless(sys.platform == "linux", "HA OS file operations require Linux")
class FileCopyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.source = self.base / "source"
        self.root = self.base / "Data_Disk"
        self.source.mkdir()
        self.root.mkdir()
        self.current = self.root / "Aktualni"
        self.key = b"x" * 32
        self.committed = set()
        self.logs = []
        self.backup = self.fresh()

    def fresh(self):
        return FileCopy(self.root, self.source, lambda: None,
                        lambda msg, percent=None: self.logs.append(msg), self.key)

    def put(self, rel, value):
        path = self.source / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
        return path

    def commit(self, n):
        self.committed.add(run_id(n))
        self.fresh().recover(self.committed)

    def save(self, n):
        result = self.backup.prepare(run_id(n), stamp(n))
        self.backup.apply()
        self.commit(n)
        self.fresh().verify(run_id(n))
        return result

    def restored(self, n):
        out = self.base / ("restored-" + str(n))
        out.mkdir()
        self.fresh().restore(run_id(n), out)
        return out

    def test_catalog_time_boundaries_and_malformed_values(self):
        low, high = -(1 << 63), (1 << 63) - 1
        for ns in (low - 1, low, -1, 0, high, high + 1):
            with self.subTest(ns=ns):
                encoded = filecopy._db_time(ns)
                self.assertEqual(encoded, ns if low <= ns <= high else f"ns:{ns}")
                self.assertIs(type(filecopy._read_time(encoded)), int)
                self.assertEqual(filecopy._read_time(encoded), ns)
        for bad in (None, True, 1.5, str(high + 1), f"ms:{high + 1}", "ns:abc", "ns:1",
                    f"ns:0{high + 1}", f"ns:{low - 1}\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                filecopy._read_time(bad)

    def test_wide_time_retries_only_on_range_errors(self):
        low, high = -(1 << 63), (1 << 63) - 1
        for ns, limit, error in ((low - 1, low, OverflowError()),
                                 (high + 1, high, OSError(errno.EOVERFLOW, "range")),
                                 (low - 1, low, OSError(errno.EINVAL, "range"))):
            with self.subTest(error=error), patch("filecopy.os.utime", side_effect=[error, None]) as write:
                filecopy._set_mtime(42, ns)
                self.assertEqual([c.kwargs["ns"] for c in write.call_args_list],
                                 [(ns, ns), (limit, limit)])
        for ns, code in ((high + 1, errno.EIO), (high, errno.EINVAL)):
            with self.subTest(code=code), patch("filecopy.os.utime", side_effect=OSError(code, "failed")) as write:
                with self.assertRaises(OSError):
                    filecopy._set_mtime(42, ns)
                write.assert_called_once()

    def test_wide_source_times_are_exact_through_rescan_history_and_restore(self):
        path = self.put("photos/item", b"data")
        future = 15_021_158_400_000_000_000  # 2446-01-01 UTC
        past = -11_644_473_600_000_000_000  # 1601-01-01 UTC
        inode = path.stat().st_ino
        mtimes = {inode: future, path.parent.stat().st_ino: future + 17}
        original_meta = filecopy._meta

        def wide_meta(st):
            meta = original_meta(st)
            if st.st_ino in mtimes:
                return (*meta[:2], mtimes[st.st_ino], past, *meta[4:])
            return meta

        # The test filesystem need not support these dates. Only the source
        # reports them, and the backup keeps its real destination fingerprint.
        with patch("filecopy._meta", wide_meta), patch("filecopy.os.utime") as write:
            self.backup.prepare(run_id(1), stamp(1))
            self.backup.preflight_read()
            self.backup.apply()
            self.commit(1)
            self.assertEqual(write.call_args.kwargs["ns"], (future, future))
            self.assertEqual(self.save(2)["unchanged"], 1)
            self.backup.prepare(run_id(3), stamp(3))
            mtimes[inode] += 1
            with self.assertRaisesRegex(RuntimeError, "Source changed"):
                self.backup.preflight_read()
            self.fresh().recover(self.committed)
            self.assertEqual(self.save(3)["changed"], 1)

        self.source.rename(self.base / "offline")
        for n, file_time in ((1, future), (2, future), (3, future + 1)):
            reader = self.fresh()
            reader.verify(run_id(n))
            with reader._open(run_id(n)) as (db, seq):
                rows = {r["path"]: r for r in reader._rows(db, seq)}
                for name, ns in (("photos", future + 17), ("photos/item", file_time)):
                    row = rows[name]
                    self.assertEqual((row["mtime"], row["ctime"]), (f"ns:{ns}", f"ns:{past}"))
                    self.assertEqual(filecopy._row_meta(row)[2:4], (ns, past))
            with patch("filecopy._SAMPLE_DIR", self.base), patch("filecopy.os.utime") as write:
                self.assertEqual(reader.sample(run_id(n)), {"files": 1, "bytes": 4})
                out = self.restored(n)
                self.assertEqual((out / "photos/item").read_bytes(), b"data")
                self.assertEqual([c.kwargs["ns"] for c in write.call_args_list],
                                 [(file_time, file_time)] * 2 + [(future + 17, future + 17)])

    def test_legacy_c1_names_round_trip_without_rewriting(self):
        names = [f"Legacy\u009b/{chr(i)}-item.bin" for i in range(0x80, 0xa0)]
        for i, path in enumerate(names):
            self.put(path, bytes([i]))
        self.save(1)
        self.put(names[0], b"changed")
        self.save(2)
        original = self.restored(1)
        updated = self.restored(2)
        for i, path in enumerate(names):
            self.assertEqual((original / path).read_bytes(), bytes([i]))
            expected = bytes([i]) if i else b"changed"
            self.assertEqual((self.current / path).read_bytes(), expected)
            self.assertEqual((updated / path).read_bytes(), expected)

    def test_c1_does_not_override_other_name_checks(self):
        from filecopy import _safe_name
        for bad in ["\x00", "\x1b", "\x1f", "\x7f", "\u202e", "\udcff", "/", "\\", ":", "?", " ", "."]:
            with self.subTest(char=ord(bad)), self.assertRaises(RuntimeError):
                _safe_name("file\u009b" + bad)

    def test_history_without_source_and_capacity(self):
        path = self.put("České fotky/řeka.jpg", b"v1")
        os.chmod(path, 0o640)
        original = path.stat()
        (self.source / "empty").mkdir()
        deleted = self.put("document", b"abc")
        self.put("unchanged", b"same")
        first = self.save(1)
        self.assertEqual((first["bytes"], first["files"], first["added"]), (9, 3, 3))
        self.assertGreaterEqual(first["required"], first["bytes"])
        self.assertEqual(self.backup.estimate(run_id(1), 4096),
                         dict(bytes=9, allocated=5 * 4096, items=5, largest=4))
        path.write_bytes(b"v2!")
        deleted.unlink()
        (self.source / "empty").rmdir()
        self.put("new", b"new")
        second = self.save(2)
        for key in ("added", "deleted", "unchanged", "changed"):
            self.assertEqual(second[key], 1)
        history = self.root / "Historie" / stamp(2)
        self.assertEqual((history / "Zmenene/České fotky/řeka.jpg").read_bytes(), b"v1")
        self.assertEqual((history / "Smazane/document").read_bytes(), b"abc")
        self.assertEqual((self.current / "České fotky/řeka.jpg").read_bytes(), b"v2!")
        shutil.rmtree(self.source)
        self.fresh().verify(run_id(1))
        old = self.restored(1)
        file = old / "České fotky/řeka.jpg"
        self.assertEqual(file.read_bytes(), b"v1")
        self.assertEqual(file.stat().st_mtime_ns, original.st_mtime_ns)
        self.assertEqual(file.stat().st_mode & 0o777, 0o640)
        self.assertTrue((old / "empty").is_dir())
        self.assertFalse((old / "new").exists())
        self.assertEqual((old / "document").read_bytes(), b"abc")
        new = self.restored(2)
        self.assertFalse((new / "document").exists())
        self.assertEqual((new / "new").read_bytes(), b"new")

    def test_switch_files_and_directories_then_abort_or_commit(self):
        self.put("old/file", b"old")
        self.put("new", b"content")
        self.save(1)
        shutil.rmtree(self.source / "old")
        (self.source / "new").unlink()
        self.put("old", b"changed")
        self.put("new/empty/inside", b"")
        self.backup.prepare(run_id(2), stamp(2))
        self.backup.apply()
        self.fresh().verify(run_id(1))
        self.fresh().verify(run_id(2))
        self.fresh().recover(self.committed)
        self.fresh().recover(self.committed)
        self.assertEqual((self.current / "new").read_bytes(), b"content")
        self.assertEqual((self.current / "old/file").read_bytes(), b"old")
        self.save(2)
        self.assertEqual((self.restored(1) / "new").read_bytes(), b"content")
        self.assertEqual((self.restored(2) / "new/empty/inside").read_bytes(), b"")

    def test_retire_shared_revisions_during_preflight(self):
        self.put("a", b"v1")
        self.save(1)
        self.assertEqual(self.save(2)["unchanged"], 1)
        self.put("a", b"v3")
        self.save(3)
        self.put("a", b"v4")
        self.backup.prepare(run_id(4), stamp(4))
        keep = {run_id(1), run_id(3)}
        with self.assertRaises(RuntimeError):
            self.backup.retire(run_id(3), set())
        with self.assertRaises(RuntimeError):
            self.backup.retire(run_id(1), keep)
        self.backup.retire(run_id(2), keep)
        self.committed.remove(run_id(2))
        self.backup.verify(run_id(1))
        self.backup.apply()
        self.commit(4)
        self.assertEqual((self.restored(1) / "a").read_bytes(), b"v1")
        self.assertEqual((self.restored(3) / "a").read_bytes(), b"v3")
        with self.assertRaises(RuntimeError):
            self.backup.verify_catalog(run_id(2))
        self.committed.remove(run_id(1))
        old = self.root / "Historie" / stamp(3) / "Zmenene"
        (old / "foreign").write_bytes(b"leave me")
        self.backup.retire(run_id(1), self.committed)
        self.backup.retire(run_id(1), self.committed)
        self.assertFalse((old / "a").exists())
        self.assertEqual((old / "foreign").read_bytes(), b"leave me")
        self.backup.verify(run_id(3))
        self.backup.verify(run_id(4))

    def test_crash_and_retry_every_move(self):
        self.put("a", b"old")
        self.put("b", b"delete")
        self.save(1)
        self.put("a", b"new")
        (self.source / "b").unlink()
        self.put("sub/c", b"added")
        original = _Tree.move
        for fail_at in range(1, 5):
            n = 0

            def move(obj, *args, **kwargs):
                nonlocal n
                original(obj, *args, **kwargs)
                n += 1
                if n == fail_at:
                    raise PowerLoss()

            with self.subTest(fail_at=fail_at), patch.object(_Tree, "move", move):
                self.backup.prepare(run_id(2), stamp(2))
                with self.assertRaises(PowerLoss):
                    self.backup.apply()
            self.fresh().recover(self.committed)
            self.fresh().verify(run_id(1))
            self.assertEqual((self.current / "a").read_bytes(), b"old")
            self.assertEqual((self.current / "b").read_bytes(), b"delete")
            self.assertFalse((self.current / "sub").exists())
        self.save(2)

    def test_failure_after_switching_commit_pointer_is_cleanup_only(self):
        self.put("file", b"old")
        self.save(1)
        self.put("file", b"new")
        self.backup.prepare(run_id(2), stamp(2))
        self.backup.apply()
        self.committed.add(run_id(2))
        with patch.object(FileCopy, "_cleanup_work", side_effect=PowerLoss):
            with self.assertRaises(PowerLoss):
                self.fresh().recover(self.committed)
        self.fresh().recover(set())
        self.assertEqual((self.current / "file").read_bytes(), b"new")
        self.backup.verify(run_id(1))
        self.backup.verify(run_id(2))

    def test_incomplete_copy_or_source_scan_preserves_current(self):
        self.put("a", b"v1")
        self.put("b", b"old")
        self.save(1)
        self.put("a", b"v2")
        (self.source / "b").unlink()
        self.put("broken", b"unreadable")
        original = _Tree.file

        @contextmanager
        def unreadable(tree, rel, *args, **kwargs):
            if tree.path == self.source and rel == "broken":
                raise OSError(errno.EINVAL, "NTFS read error")
            with original(tree, rel, *args, **kwargs) as stream:
                yield stream

        self.backup.prepare(run_id(2), stamp(2))
        with patch.object(_Tree, "file", unreadable), self.assertRaises(OSError) as exc:
            self.backup.apply()
        self.assertEqual(exc.exception.errno, errno.EINVAL)
        self.assertEqual(exc.exception.filename, str(self.source / "broken"))
        self.assertFalse(any((self.root / "Katalog").glob("*.stage")))
        self.assertEqual((self.current / "b").read_bytes(), b"old")
        self.assertEqual((self.current / "a").read_bytes(), b"v1")
        self.backup.prepare(run_id(2), stamp(2))
        self.put("arrived-during-backup", b"new")
        with self.assertRaisesRegex(RuntimeError, "Source changed"):
            self.backup.apply()
        self.backup.verify(run_id(1))
        self.assertFalse(any((self.root / "Historie").iterdir()))

    def test_no_deletion_when_source_is_empty_or_inaccessible(self):
        file = self.put("only", b"still safe")
        self.save(1)
        file.unlink()
        (self.source / "empty").mkdir()
        with self.assertRaisesRegex(RuntimeError, "empty"):
            self.backup.prepare(run_id(2), stamp(2))
        shutil.rmtree(self.source)
        with self.assertRaises(FileNotFoundError):
            self.backup.prepare(run_id(2), stamp(2))
        self.assertEqual((self.current / "only").read_bytes(), b"still safe")

    def test_excludes_and_checksum_are_bound_to_actual_changes(self):
        self.put("a", b"v1")
        self.save(1)
        self.put("a", b"v2")
        self.put("ignore/private", b"do not copy")
        self.put("ignore2/okay", b"copy")
        exclude = (self.source / "ignore",)
        first = self.backup.prepare(run_id(2), stamp(2), exclude)
        self.fresh().recover(self.committed)
        second = self.backup.prepare(run_id(3), stamp(3), exclude)
        self.assertRegex(first["changeset"], r"^[a-f0-9]{64}$")
        self.assertEqual(first["changeset"], second["changeset"])
        self.assertEqual((second["changed"], second["added"], second["previous_files"]), (1, 1, 1))
        self.fresh().recover(self.committed)
        self.put("a", b"v3-changed")
        third = self.backup.prepare(run_id(4), stamp(4), exclude)
        self.assertNotEqual(second["changeset"], third["changeset"])
        self.backup.apply()
        self.commit(4)
        self.assertFalse((self.current / "ignore").exists())
        self.assertEqual((self.current / "ignore2/okay").read_bytes(), b"copy")

    def test_reject_links_special_files_and_portability_collisions(self):
        self.put("keep", b"safe")
        self.save(1)
        sensitive = self.base / "sensitive"
        sensitive.write_bytes(b"untouched")
        bad = self.source / "alias"
        bad.symlink_to(sensitive)
        with self.assertRaisesRegex(RuntimeError, "Unsafe"):
            self.backup.prepare(run_id(2), stamp(2))
        bad.unlink()
        os.mkfifo(bad)
        with self.assertRaisesRegex(RuntimeError, "Unsafe"):
            self.backup.prepare(run_id(2), stamp(2))
        bad.unlink()
        for name in ("con.txt", "dot.", "space ", "file:stream", "KEEP", "x?", "a\\b", "LPT1"):
            with self.subTest(name=name):
                path = self.put(name, b"not portable")
                with self.assertRaises(RuntimeError):
                    self.backup.prepare(run_id(2), stamp(2))
                path.unlink()
        self.put("É", b"one")
        self.put("e\u0301", b"two")
        with self.assertRaisesRegex(RuntimeError, "collision"):
            self.backup.prepare(run_id(2), stamp(2))
        self.assertEqual(sensitive.read_bytes(), b"untouched")
        self.backup.verify(run_id(1))

    def test_refuse_tampering_with_state_catalog_or_payload(self):
        self.put("doc", b"contents")
        self.save(1)
        state = self.root / "Katalog/stav.json"
        saved = state.read_bytes()
        envelope = json.loads(saved)
        token = envelope["state"]["active"]["token"]
        envelope["state"]["active"]["token"] = "0" * 32
        state.write_text(json.dumps(envelope))
        with self.assertRaises(RuntimeError):
            self.backup.verify_catalog(run_id(1))
        state.write_bytes(saved)
        with self.assertRaises(RuntimeError):
            FileCopy(self.root, self.source, lambda: None, print, b"bad").recover(set())
        db = state.parent / (token + ".sqlite")
        catalog = db.read_bytes()
        db.write_bytes(catalog + b"x")
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.backup.verify_catalog(run_id(1))
        db.write_bytes(catalog)
        (self.current / "doc").write_bytes(b"tampered")
        self.backup.verify_catalog(run_id(1))
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.backup.verify(run_id(1))
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.restored(1)

    def test_refuse_symlinked_destination_and_unowned_payloads(self):
        self.put("a/file", b"hello")
        self.save(1)
        foreign = self.base / "foreign"
        foreign.mkdir()
        (foreign / "file").write_bytes(b"other")
        (self.current / "new").write_bytes(b"leave this")
        with self.assertRaises(RuntimeError):
            self.backup.prepare(run_id(2), stamp(2))
        (self.current / "new").unlink()
        (self.current / "a").rename(self.current / "renamed")
        (self.current / "a").symlink_to(foreign, target_is_directory=True)
        with self.assertRaises((RuntimeError, OSError)):
            self.backup.verify(run_id(1))
        with self.assertRaises((RuntimeError, OSError)):
            self.backup.prepare(run_id(2), stamp(2))
        with self.assertRaises(RuntimeError):
            self.backup.restore(run_id(1), foreign)
        self.assertEqual((foreign / "file").read_bytes(), b"other")

    def test_interrupted_retirement_never_deletes_latest_or_foreign_data(self):
        self.put("a", b"first")
        self.save(1)
        self.put("a", b"second")
        self.save(2)
        original = _Tree.remove

        def remove(obj, rel, **kwargs):
            original(obj, rel, **kwargs)
            if rel.startswith("Historie/") and rel.endswith("/a"):
                raise PowerLoss()

        self.committed.remove(run_id(1))
        with patch.object(_Tree, "remove", remove), self.assertRaises(PowerLoss):
            self.fresh().retire(run_id(1), self.committed)
        self.fresh().recover(self.committed)
        self.fresh().verify(run_id(2))
        self.assertEqual((self.current / "a").read_bytes(), b"second")
        with self.assertRaises(RuntimeError):
            self.fresh().verify_catalog(run_id(1))

    def test_empty_lost_found_and_copy_do_not_need_a_source(self):
        self.put("doc", b"backup")
        self.save(1)
        shutil.rmtree(self.source)
        out = self.base / "replacement"
        (out / "lost+found").mkdir(parents=True)
        self.backup.restore(run_id(1), out)
        self.assertEqual((out / "doc").read_bytes(), b"backup")
        with self.assertRaisesRegex(RuntimeError, "empty"):
            self.backup.restore(run_id(1), out)
        self.assertEqual((out / "doc").read_bytes(), b"backup")

    def test_validate_kept_in_prepared_phase_stat_each_revision_once(self):
        self.put("a", b"v1")
        self.put("unchanged", b"same")
        self.save(1)
        self.save(2)
        self.put("a", b"v3")
        self.save(3)
        self.backup.prepare(run_id(4), stamp(4))
        with patch.object(self.backup.tree, "info", wraps=self.backup.tree.info) as info:
            self.backup.validate_kept(self.committed)
            payloads = [call.args[0] for call in info.call_args_list
                        if call.args[0].startswith(("Aktualni/", "Historie/"))]
            self.assertEqual(len(payloads), 3)
        with self.assertRaises(RuntimeError):
            self.backup.validate_kept({run_id(99)})
        damaged = self.root / "Historie" / stamp(3) / "Zmenene/a"
        damaged.write_bytes(b"truncated")
        self.backup.validate_kept({run_id(3)})
        with self.assertRaisesRegex(RuntimeError, "size"):
            self.backup.validate_kept({run_id(2), run_id(3)})
        self.fresh().recover(self.committed)

    def test_preflight_reads_only_changed_files_and_writes_nothing(self):
        self.put("unchanged", b"v1")
        self.put("doc", b"v1")
        self.save(1)
        self.put("doc", b"v2")
        self.backup.prepare(run_id(2), stamp(2))
        before = {p: p.stat().st_mtime_ns for p in self.root.rglob("*")}
        original = _Tree.file
        reads = []

        @contextmanager
        def track(tree, path, *args, **kwargs):
            if tree.path == self.source:
                reads.append(path)
            with original(tree, path, *args, **kwargs) as stream:
                yield stream

        with patch.object(_Tree, "file", track):
            self.backup.preflight_read()
        self.assertEqual(reads, ["doc"])
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.root.rglob("*")})
        self.backup.log = Mock()
        self.backup.apply()
        self.backup.log.measure.assert_called_with("processed", 2, 2, files_done=1, total_files=1, force=True)
        self.commit(2)
        self.put("doc", b"v3")
        self.backup.prepare(run_id(3), stamp(3))
        (self.source / "doc").unlink()
        with self.assertRaises(FileNotFoundError) as exc:
            self.backup.preflight_read()
        self.assertEqual(exc.exception.filename, str(self.source / "doc"))
        self.fresh().recover(self.committed)
        self.backup.verify(run_id(2))

    def test_preflight_failure_reports_original_errno_even_when_cleanup_fails(self):
        self.put("a", b"v1")
        self.save(1)
        failure = OSError(errno.EINVAL, "NTFS read error", str(self.source / "bad"))
        with patch.object(self.backup, "_plan_stats", side_effect=failure), \
                patch.object(self.backup, "recover", side_effect=RuntimeError("Drive disconnected")):
            with self.assertRaises(OSError) as exc:
                self.backup.prepare(run_id(2), stamp(2))
        self.assertIs(exc.exception, failure)
        self.assertIn("Drive disconnected", exc.exception.__notes__[0])
        self.fresh().recover(self.committed)
        self.backup.verify(run_id(1))
