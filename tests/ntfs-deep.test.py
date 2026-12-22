"""Exercise the read-only scanner on real NTFS images in a private Docker tmpfs.

Run from the repository root with an already built add-on image:

docker run --rm --network none --read-only --cap-drop=ALL \
  --security-opt=no-new-privileges --tmpfs /tmp:rw,noexec,nosuid,nodev,size=160m \
  --mount type=bind,source="$PWD/tests",target=/tests,readonly \
  --entrypoint python3 ntfs-repair:service-amd64 -B /tests/ntfs-deep.test.py

Append --fixtures-only to check image construction without the scanner.
Append --check-only to exercise the scanner without the repair program.
"""

import ctypes as ct
import hashlib
import json
import mmap
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import tempfile
import unittest


CHECKER = "/usr/local/bin/ntfs-deep-check"
REPAIR = "/usr/local/bin/ntfs-repair-link"
FIXTURES_ONLY = "--fixtures-only" in sys.argv
if FIXTURES_ONLY:
    sys.argv.remove("--fixtures-only")
CHECK_ONLY = "--check-only" in sys.argv
if CHECK_ONLY:
    sys.argv.remove("--check-only")


def run_tool(*args):
    result = subprocess.run(args, capture_output=True, timeout=30)
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed: {result.stderr.decode(errors='replace')}")
    return result.stdout


def make_directory(image, name, parent=5):
    """Create a real empty directory. Alpine's ntfs-3g-progs has no mkdir utility."""
    lib = ct.CDLL(str(next(Path("/usr/lib").glob("libntfs-3g.so.*"))), use_errno=True)
    ptr = ct.c_void_p
    lib.ntfs_mount.argtypes, lib.ntfs_mount.restype = [ct.c_char_p, ct.c_ulong], ptr
    lib.ntfs_inode_open.argtypes, lib.ntfs_inode_open.restype = [ptr, ct.c_uint64], ptr
    lib.ntfs_create.argtypes = [ptr, ct.c_uint32, ct.c_char_p, ct.c_uint8, ct.c_uint32]
    lib.ntfs_create.restype = ptr
    lib.ntfs_inode_close.argtypes = [ptr]
    lib.ntfs_umount.argtypes = [ptr, ct.c_int]
    # libntfs opens the private image in userspace, with no kernel mount.
    volume = lib.ntfs_mount(bytes(image), 0)
    if not volume:
        raise OSError(ct.get_errno(), "Cannot open the fixture")
    try:
        directory = lib.ntfs_inode_open(volume, parent)
        if not directory:
            raise OSError(ct.get_errno(), "Cannot open the parent directory")
        try:
            node = lib.ntfs_create(directory, 0, name.encode("utf-16le"), len(name), stat.S_IFDIR)
            if not node:
                raise OSError(ct.get_errno(), "Cannot create the test directory")
            if lib.ntfs_inode_close(node):
                raise OSError(ct.get_errno(), "Cannot close the test directory")
        finally:
            lib.ntfs_inode_close(directory)
    finally:
        if lib.ntfs_umount(volume, 0):
            raise OSError(ct.get_errno(), "Cannot close the fixture")


class NtfsDeepTest(unittest.TestCase):
    def setUp(self):
        mounts = Path("/proc/self/mountinfo").read_text().splitlines()
        if not Path("/.dockerenv").exists() or not any(
            row.split()[4] == "/tmp" and " - tmpfs " in row for row in mounts
        ):
            self.fail("Use an isolated Docker container with a private /tmp tmpfs")
        temp = tempfile.TemporaryDirectory(dir="/tmp", prefix="deep-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.image = self.base / "fixture.img"
        with self.image.open("xb") as stream:
            stream.truncate(32 * 1024**2)
        run_tool("mkntfs", "-F", "-Q", "-q", "-s", "512", "-c", "4096", self.image)
        self.payload = self.base / "payload"
        self.payload.write_bytes(b"synthetic test payload\n")

    def digest(self):
        with self.image.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").digest()

    def scan(self, status, expected_issue=None, min_entries=0, ambiguous=False):
        if FIXTURES_ONLY:
            return
        before = self.digest()
        try:
            result = subprocess.run([CHECKER, self.image], capture_output=True, timeout=60)
        finally:
            self.assertEqual(self.digest(), before, "Read-only scan changed the image")
        if status == 1:
            self.assertIn(result.returncode, (1, 8), result.stderr[-900:])
        else:
            self.assertEqual(result.returncode, status, result.stderr[-900:])
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        if status == 1:
            return  # An unreadable volume need not have a final summary.
        summaries = [row for row in rows if row["type"] == "summary"]
        self.assertEqual(len(summaries), 1)
        summary = summaries[0]
        issues = [row for row in rows if row["type"] == "issue"]
        if expected_issue:
            self.assertGreaterEqual(summary["errors"], 1)
            match = next((i for i in issues if expected_issue.items() <= i.items()), None)
            print(f"{expected_issue['path']}: key={bool(match and match.get('key'))}, "
                  f"other_errors={summary.get('other_errors')}, errors={summary['errors']}",
                  flush=True)
            self.assertIsNotNone(match, (expected_issue, [
                {k: issue.get(k) for k in expected_issue} for issue in issues[:8]
            ]))
            if ambiguous:
                self.assertFalse(match.get("key"), "Conflicting link must not offer a repair")
            else:
                self.assertTrue(match.get("key"))
                self.assertEqual(summary["other_errors"], 0)
            return match
        self.assertEqual(len(issues), 0)
        self.assertEqual(summary["errors"], 0)
        self.assertGreaterEqual(summary["directories"], 1)
        self.assertGreaterEqual(summary["entries"], min_entries)

    def repair(self, issue, key, status):
        fields = " ".join(str(issue[k]) for k in ("parent", "record", "expected", "actual"))
        before = self.digest()
        result = subprocess.run([REPAIR, self.image], input=f"{fields} {key}\n".encode(),
                                capture_output=True, timeout=60)
        if status:
            self.assertEqual(self.digest(), before, "Rejected repair changed the image")
        self.assertEqual(result.returncode, status, result.stderr[-900:])

    def entry(self, content, name):
        # A FILE_NAME key follows the 16-byte index entry header. Its UTF-16
        # name starts at byte 66.
        encoded = name.encode("utf-16le")
        self.assertEqual(content.count(encoded), 1)
        start = content.index(encoded) - 16 - 66
        self.assertGreater(start, 0)
        ref, entry_size, key_size = struct.unpack_from("<QHH", content, start)
        self.assertEqual(key_size, 66 + len(encoded))
        self.assertGreaterEqual(entry_size, 16 + key_size)
        self.assertGreaterEqual(ref & ((1 << 48) - 1), 16)
        self.assertGreater(ref >> 48, 0)
        return start, ref, content[start + 16:start + 16 + key_size]

    def entry_offset(self, raw, content, start, attribute):
        # Never write an arbitrary name occurrence in the file's own MFT
        # record or a stale copy in the log.
        # A longer prefix can cross a sector fixup even if the reference fits.
        header = content[start:start + 16]
        offset = raw.find(header)
        self.assertGreater(offset, 0)
        self.assertEqual(raw.find(header, offset + 1), -1)
        block = offset - offset % (1024 if attribute == 0x90 else 4096)
        self.assertEqual(raw[block:block + 4], b"FILE" if attribute == 0x90 else b"INDX")
        self.assertLessEqual(offset % 512 + 8, 510, "Avoid sector fixup words")
        return offset

    def exercise(self, folder, count, attribute, ambiguous=False, subdirectory=False):
        make_directory(self.image, folder)
        for i in range(count):
            run_tool("ntfscp", self.image, self.payload, f"/{folder}/sample-{i:04d}.txt")
        name = "videos" if subdirectory else "zz-target.txt"
        path = f"/{folder}/{name}"
        if subdirectory:
            info = run_tool("ntfsinfo", "-F", f"/{folder}", self.image)
            parent_id = int(re.search(rb"Dumping Inode (\d+)", info)[1])
            make_directory(self.image, name, parent_id)
        payload_path = f"{path}/recording.mp4" if subdirectory else path
        run_tool("ntfscp", self.image, self.payload, payload_path)

        def index():
            return run_tool("ntfscat", "-a", str(attribute), "-n", "$I30", self.image, f"/{folder}")

        content = index()
        if attribute == 0xA0:
            self.assertTrue(content.startswith(b"INDX"))
            self.assertGreater(len(content), 4096, "Expected multiple index blocks")
        start, ref, directory_key = self.entry(content, name)
        record, actual = ref & ((1 << 48) - 1), ref >> 48
        meta = run_tool("ntfsinfo", "-i", str(record), self.image)
        inode_key = run_tool("ntfscat", "-a", "48", "-i", str(record), self.image)
        parent = struct.unpack_from("<Q", directory_key)[0] & ((1 << 48) - 1)
        # ntfscp leaves the inode's cached size zero. The index has the correct
        # stream length. Preserve that real-world difference for the scanner.
        self.assertEqual(struct.unpack_from("<Q", inode_key, 48)[0], 0)
        indexed_size = struct.unpack_from("<Q", directory_key, 48)[0]
        self.assertEqual(indexed_size, 0 if subdirectory else self.payload.stat().st_size)
        self.assertTrue(inode_key[:48] + inode_key[56:] == directory_key[:48] + directory_key[56:])
        self.assertEqual(int(re.search(rb"MFT Record Seq\. Numb\.:\s+(\d+)", meta)[1]), actual)
        self.assertEqual(run_tool("ntfscat", self.image, payload_path), self.payload.read_bytes())
        self.scan(0, min_entries=count + 1)

        expected = actual + 1
        with self.image.open("r+b") as stream, mmap.mmap(stream.fileno(), 0) as raw:
            offset = self.entry_offset(raw, content, start, attribute)
            struct.pack_into("<H", raw, offset + 6, expected)
            if ambiguous:
                # The FILE_NAME creation timestamp must agree in both directions.
                self.assertLess((offset + 24) % 512, 510)
                raw[offset + 24] ^= 1

        changed = bytearray(content)
        struct.pack_into("<H", changed, start + 6, expected)
        if ambiguous:
            changed[start + 24] ^= 1
        self.assertTrue(index() == changed)
        self.assertEqual(run_tool("ntfsinfo", "-i", str(record), self.image), meta)
        issue = self.scan(2, {"kind": "sequence", "path": path, "record": record, "parent": parent,
                              "expected": expected, "actual": actual}, ambiguous=ambiguous)
        print(f"{path}: record={record}, directory={expected}, MFT={actual}", flush=True)
        if FIXTURES_ONLY or CHECK_ONLY:
            return
        if ambiguous:
            # Even a direct submission of the on-disk key must be refused.
            self.repair(issue, changed[start + 16:start + 16 + len(directory_key)].hex(), 1)
            return
        wrong_name = bytearray.fromhex(issue["key"])
        wrong_name[66] ^= 1
        self.repair(issue, wrong_name.hex(), 1)
        self.repair(issue, issue["key"], 0)
        self.assertEqual(struct.unpack_from("<Q", index(), start)[0], ref)
        self.assertEqual(run_tool("ntfscat", self.image, payload_path), self.payload.read_bytes())
        self.scan(0, min_entries=count + 1)

    def test_resident_index(self):
        self.exercise("small", 1, 0x90)

    def test_subdirectory_with_video(self):
        self.exercise("library", 1, 0x90, subdirectory=True)

    def test_allocated_index(self):
        self.exercise("large", 80, 0xA0)

    def test_conflicting_creation_time(self):
        self.exercise("conflict", 1, 0x90, ambiguous=True)

    def test_multiple_siblings_through_service_fd(self):
        make_directory(self.image, "batch")
        # This length keeps the sequence fields clear of sector fixup words.
        names = ["part-001.mp4", "part-002.mp4", "part-003.mp4"]
        for name in names:
            run_tool("ntfscp", self.image, self.payload, f"/batch/{name}")

        content = run_tool("ntfscat", "-a", "144", "-n", "$I30", self.image, "/batch")
        entries = [self.entry(content, name) for name in names]
        first_record = entries[0][1] & ((1 << 48) - 1)
        key = run_tool("ntfscat", "-a", "48", "-i", str(first_record), self.image)
        with self.image.open("r+b") as stream, mmap.mmap(stream.fileno(), 0) as raw:
            offsets = [self.entry_offset(raw, content, start, 0x90) for start, _, _ in entries]
            # Seed a consistent generation 3 in the MFT and its sole link. The
            # first file's cached size differs from the index, making its MFT
            # FILE_NAME key unique. Validate the record identity before editing.
            where = raw.find(key)
            self.assertGreater(where, 0)
            self.assertEqual(raw.find(key, where + 1), -1)
            mft = where - where % 1024
            self.assertEqual(raw[mft:mft + 4], b"FILE")
            self.assertEqual(struct.unpack_from("<I", raw, mft + 44)[0], first_record)
            self.assertEqual(struct.unpack_from("<H", raw, mft + 16)[0], entries[0][1] >> 48)
            struct.pack_into("<H", raw, mft + 16, 3)
            struct.pack_into("<H", raw, offsets[0] + 6, 3)
        self.scan(0, min_entries=len(names))

        expected = set()
        with self.image.open("r+b") as stream, mmap.mmap(stream.fileno(), 0) as raw:
            for name, offset in zip(names, offsets):
                ref = struct.unpack_from("<Q", raw, offset)[0]
                actual = ref >> 48
                struct.pack_into("<H", raw, offset + 6, actual + 1)
                expected.add((f"/batch/{name}", ref & ((1 << 48) - 1), actual + 1, actual))
        self.assertIn(("/batch/part-001.mp4", first_record, 4, 3), expected)
        if FIXTURES_ONLY:
            return

        sys.path.insert(0, "/opt/ntfs")
        self.addCleanup(sys.path.pop, 0)
        import deep

        def scan_fd(fd):
            report = {}
            before = self.digest()
            try:
                errors, plan = deep._scan(fd, report.update)
            finally:
                self.assertEqual(self.digest(), before, "Service scan changed the image")
            self.assertEqual(report["errors"], errors)
            return errors, plan, report.get("examples", [])

        with self.image.open("rb") as stream:
            errors, plan, examples = scan_fd(stream.fileno())
        self.assertEqual(errors, len(names))
        self.assertEqual(len(plan), len(names))
        self.assertEqual({(i["path"], i["record"], i["expected"], i["actual"])
                          for i in examples}, expected)
        self.assertTrue(all("key" not in item for item in examples))
        if CHECK_ONLY:
            return
        with self.image.open("r+b") as stream:
            fd = stream.fileno()
            self.assertTrue(scan_fd(fd)[1] == plan)
            for instruction in plan:
                deep._write_link(fd, instruction)
            errors, fresh, _ = scan_fd(fd)
            self.assertEqual((errors, len(fresh)), (0, 0))
        for name in names:
            data = run_tool("ntfscat", self.image, f"/batch/{name}")
            self.assertEqual(data, self.payload.read_bytes())

    @unittest.skipIf(FIXTURES_ONLY, "Requires the scanner")
    def test_incomplete_image(self):
        with self.image.open("r+b") as stream:
            stream.truncate(128)
        self.scan(1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
