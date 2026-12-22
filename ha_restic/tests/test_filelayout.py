"""Temporary, synthetic backup layouts only. No Supervisor, mount or Restic access."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import filelayout as layout


KEY = b"ab" * 32 + b"\n"
OTHER = b"01" * 32 + b"\n"
A, B = "/media/DATA_LOCAL", "/share/Second"
REJECTED = (OSError, ValueError, RuntimeError)


class FileLayoutTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        if os.name == "nt":
            self.enterContext(patch("storage.sync_dir"))
        self.target = root / "backup"
        self.target.mkdir()
        self.old = self.target / "ResticBackup"
        self.old.mkdir()
        (self.old / "recovery.key").write_bytes(OTHER)
        self.base = self.target / "Zalohy"
        self.recovery = self.base / "Obnova"
        self.catalog = self.recovery / "Katalog"
        self.fingerprint = "d" * 64

    def tearDown(self):
        self.assertEqual(list(self.old.iterdir()), [self.old / "recovery.key"])
        self.assertEqual((self.old / "recovery.key").read_bytes(), OTHER)

    def start(self):
        return layout.initialize(self.target, KEY, self.fingerprint)

    def row(self, index=1, sources=None):
        sources = sources or [A, B]
        folders = layout.folders(self.base, KEY, sources, create=True)
        run = uuid4().hex
        archive = f"Home_Assistant/ha-202601{index:02}T001500Z-{index:08x}.tar"
        contents = f"synthetic archive {index}".encode()
        (self.base / archive).write_bytes(contents)
        return dict(id=run, snapshot=run, format="files", time=f"2026-01-{index:02}T00:15:00+00:00",
                    source=sources[0], sources=sources, folders=folders, archive=archive,
                    sha256=hashlib.sha256(contents).hexdigest(), size=len(contents), files=31, bytes=825)

    def manifest(self, row):
        return self.catalog / (row["id"] + ".json")

    def test_new_and_migrated_layouts_have_independent_stable_bindings(self):
        self.assertEqual(self.start(), self.fingerprint)
        self.assertEqual(layout.initialize(self.target, KEY), self.fingerprint)
        self.assertEqual(layout.identity(self.target), self.fingerprint)
        self.assertEqual(layout.open_layout(self.target, KEY, self.fingerprint), self.base)
        self.assertEqual(layout.key_path(self.target), self.recovery / "recovery.key")
        self.assertEqual(layout.key_path(self.target).read_bytes(), KEY)
        self.assertTrue(self.catalog.is_dir())
        self.assertTrue((self.base / "Home_Assistant").is_dir())
        guide = (self.recovery / "Postup.txt").read_text(encoding="utf-8")
        self.assertIn("Obnova souborů", guide)
        self.assertIn("File and Home Assistant recovery", guide)
        self.assertNotIn(KEY.decode().strip(), guide)
        separate = self.target.parent / "another"
        separate.mkdir()
        new = layout.initialize(separate, KEY)
        self.assertRegex(new, r"^[0-9a-f]{64}$")
        self.assertNotEqual(new, self.fingerprint)
        self.assertEqual(layout.initialize(separate, KEY), new)
        for key, fingerprint in ((OTHER, new), (KEY, self.fingerprint)):
            with self.assertRaises(RuntimeError):
                layout.initialize(separate, key, fingerprint)
        self.assertEqual(layout.identity(separate), new)

    def test_no_partial_publication_or_replacement_of_foreign_data(self):
        for key, fingerprint in ((KEY[:-1], None), (None, None), (KEY, "not-a-fingerprint")):
            with self.assertRaises(RuntimeError):
                layout.initialize(self.target, key, fingerprint)
        with patch("direct.publish", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                self.start()
        self.assertEqual(list(self.target.iterdir()), [self.old])
        with self.assertRaises(RuntimeError):
            layout.initialize(self.old, KEY)
        self.base.mkdir()
        foreign = self.base / "untouched.txt"
        foreign.write_bytes(b"belongs to someone else")
        with self.assertRaises(REJECTED):
            self.start()
        self.assertEqual(list(self.base.iterdir()), [foreign])
        self.assertEqual(foreign.read_bytes(), b"belongs to someone else")

    def test_source_roots_are_stable_case_insensitive_and_never_adopted(self):
        self.start()
        sources = [A, B, "/share/data_local", "/media/Obnova", "/media/Home_Assistant",
                   "/share/NUL", "/media/LPT1", "/media/ResticBackup"]
        with self.assertRaises(RuntimeError):
            layout.folders(self.base, KEY, sources)
        assigned = layout.folders(self.base, KEY, sources, create=True)
        self.assertEqual(assigned[A], "DATA_LOCAL")
        self.assertEqual(len({name.casefold() for name in assigned.values()}), len(sources))
        for name in assigned.values():
            self.assertFalse(layout._reserved(name))
            self.assertEqual(list((self.base / name).iterdir()), [])
        self.assertEqual(layout.folders(self.base, KEY, list(reversed(sources))), assigned)
        self.assertEqual(layout.folders(self.base, KEY, [A]), {A: assigned[A]})
        self.assertEqual(layout.identity(self.target), self.fingerprint)
        for invalid in ([], [A, A], ["/media/../ResticBackup"], ["/media/a/b"], ["../other"]):
            with self.assertRaises(RuntimeError):
                layout.folders(self.base, KEY, invalid, create=True)
        (self.base / "Foreign").mkdir()
        with self.assertRaises(RuntimeError):
            layout.folders(self.base, KEY, ["/media/Foreign"], create=True)
        (self.base / assigned[A]).rmdir()
        with self.assertRaises(REJECTED):
            layout.folders(self.base, KEY, [A], create=True)
        self.assertFalse((self.base / assigned[A]).exists())

    def test_signed_metadata_and_key_are_required_on_reopen(self):
        self.start()
        layout.folders(self.base, KEY, [A], create=True)
        identity = self.recovery / "identita.json"
        original = identity.read_bytes()
        mutated = json.loads(original)
        mutated["sources"][A]["folder"] = "ResticBackup"
        identity.write_text(json.dumps(mutated))
        with self.assertRaisesRegex(RuntimeError, "signature"):
            layout.open_layout(self.target, KEY)
        with self.assertRaises(RuntimeError):
            self.start()
        identity.write_bytes(original)
        layout.key_path(self.target).write_bytes(OTHER)
        with self.assertRaises(RuntimeError):
            layout.open_layout(self.target, KEY)
        with self.assertRaises(RuntimeError):
            layout.identity(self.target)

    @unittest.skipIf(os.name == "nt", "requires POSIX links")
    def test_links_cannot_redirect_a_publication_to_legacy_data(self):
        self.base.symlink_to(self.old)
        with self.assertRaises(REJECTED):
            self.start()
        self.base.unlink()
        self.start()
        row = self.row()
        archive = self.base / row["archive"]
        archive.unlink()
        os.link(self.old / "recovery.key", archive)
        with self.assertRaises(REJECTED):
            layout.commit(self.base, KEY, dict(row, size=len(OTHER)))
        archive.unlink()
        self.catalog.rmdir()
        self.catalog.symlink_to(self.old)
        with self.assertRaises(REJECTED):
            layout.commit(self.base, KEY, row)
        with self.assertRaises(REJECTED):
            layout.initialize(self.target, KEY)

    def test_commit_validates_shape_and_rejects_duplicate_references(self):
        self.start()
        row = self.row()
        for bad in (dict(id="0" * 32), dict(snapshot=uuid4().hex), dict(format="restic"),
                    dict(time="2026-01-01T04:00:00+02:00"), dict(time="2026-01-01"),
                    dict(source=B), dict(sources=[A, A]), dict(folders={A: "Other", B: "Second"}),
                    dict(archive="../ResticBackup/recovery.key"), dict(sha256="invalid"),
                    dict(size=1), dict(files=True), dict(bytes=-1), dict(extra=1)):
            with self.subTest(bad=bad), self.assertRaises(REJECTED):
                layout.commit(self.base, KEY, row | bad)
        self.assertEqual(list(self.catalog.iterdir()), [])
        layout.commit(self.base, KEY, row)
        saved = self.manifest(row).read_bytes()
        run = uuid4().hex
        for duplicate in (row, dict(row, id=run, snapshot=run)):
            with self.assertRaises(RuntimeError):
                layout.commit(self.base, KEY, duplicate)
        self.assertEqual(self.manifest(row).read_bytes(), saved)
        self.assertEqual(layout.records(self.base, KEY), [row])

    def test_foreign_catalog_and_modified_archives_fail_closed_but_can_be_reported(self):
        self.start()
        first, second = self.row(), self.row(2)
        for row in (first, second):
            layout.commit(self.base, KEY, row)
        self.assertEqual(layout.records(self.base, KEY), [second, first])
        other = self.target.parent / "test"
        other.mkdir()
        layout.initialize(other, KEY)
        base = layout.open_layout(other, KEY)
        layout.folders(base, KEY, [A, B], create=True)
        shutil.copyfile(self.manifest(first), base / "Obnova" / "Katalog" / self.manifest(first).name)
        shutil.copyfile(self.base / first["archive"], base / first["archive"])
        with self.assertRaisesRegex(RuntimeError, "signature"):
            layout.records(base, KEY)
        (self.base / first["archive"]).write_bytes(b"truncated")
        with self.assertRaises(RuntimeError):
            layout.records(self.base, KEY)
        issues = []
        self.assertEqual(layout.records(self.base, KEY, issues=issues), [second])
        self.assertEqual(len(issues), 1)

    def test_retirement_requires_an_authenticated_transition_and_survives_restart(self):
        self.start()
        old, keep = self.row(), self.row(2)
        for row in (old, keep):
            layout.commit(self.base, KEY, row)
        path = self.manifest(old)
        saved = path.read_bytes()
        path.write_text(json.dumps(dict(json.loads(saved), retiring=True)))
        with self.assertRaisesRegex(RuntimeError, "signature"):
            layout.retiring(self.base, KEY)
        path.write_bytes(saved)
        with self.assertRaises(RuntimeError):
            layout.finish_retire(self.base, KEY, old)
        with self.assertRaises(RuntimeError):
            layout.retire(self.base, KEY, dict(old, bytes=1))
        with patch("storage.atomic", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                layout.retire(self.base, KEY, old)
        self.assertEqual(path.read_bytes(), saved)
        layout.retire(self.base, KEY, old)
        self.assertEqual(layout.records(self.base, KEY), [keep])
        self.assertTrue((self.base / old["archive"]).is_file())
        with self.assertRaises(RuntimeError):
            layout.commit(self.base, KEY, old)
        (self.base / old["archive"]).unlink()
        reopened = layout.open_layout(self.target, KEY, self.fingerprint)
        self.assertEqual(layout.retiring(reopened, KEY), [old])
        with self.assertRaises(RuntimeError):
            layout.finish_retire(reopened, KEY, dict(old, archive=keep["archive"]))
        layout.finish_retire(reopened, KEY, old)
        self.assertEqual(layout.retiring(self.base, KEY), [])
        self.assertEqual(layout.records(self.base, KEY), [keep])

    def test_file_recovery_respects_signed_commits_even_if_an_archive_is_missing(self):
        self.start()
        older, newer = self.row(), self.row(2)
        for row in (older, newer):
            layout.commit(self.base, KEY, row)
        # An absent HA archive does not roll back an already committed file copy.
        (self.base / newer["archive"]).unlink()
        self.assertEqual(layout.records(self.base, KEY, verify_archives=False), [newer, older])
        self.assertEqual(layout.records(self.base, KEY, issues=[]), [older])
        with self.assertRaises(REJECTED):
            layout.retire(self.base, KEY, older)
        with self.assertRaises(REJECTED):
            layout.commit(self.base, KEY, self.row(3))
        signed = json.loads(self.manifest(newer).read_bytes())
        self.manifest(newer).write_text(json.dumps(dict(signed, files=0)))
        with self.assertRaisesRegex(RuntimeError, "signature"):
            layout.records(self.base, KEY, verify_archives=False)
