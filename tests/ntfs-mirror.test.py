"""Reproduce an interrupted NTFS3 mirror update on a disposable regular file.

Run from the project root using an image with the add-on installed:

docker run --rm --pull=never --network none --read-only --cap-drop=ALL \
  --security-opt=no-new-privileges --user 65534:65534 \
  --tmpfs /tmp:rw,noexec,nosuid,nodev,size=384m,mode=1777 \
  --mount type=bind,source="$PWD/tests/ntfs-mirror.test.py",target=/test.py,readonly \
  --entrypoint python3 ntfs-repair:service-amd64 -B /test.py

Use --fixtures-only to exercise the real tools without the add-on validator.
No path or device argument is accepted.
"""

import base64
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SIZE = 128 * 1024**2
RECORD = 1024
FIXTURES_ONLY = "--fixtures-only" in sys.argv
if FIXTURES_ONLY:
    sys.argv.remove("--fixtures-only")


def tool(*args, expected=0):
    result = subprocess.run(args, capture_output=True, timeout=60, env={**os.environ, "LC_ALL": "C"})
    if result.returncode != expected:
        raise AssertionError(f"{args[0]} exited {result.returncode}: {result.stdout[:1024]!r} {result.stderr[:1024]!r}")
    return result


def digest(image):
    with image.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def attribute(record, kind):
    """Locate a short attribute in a known 1 KiB mkntfs fixture."""
    pos, = struct.unpack_from("<H", record, 20)
    while pos + 24 <= RECORD:
        attr, size = struct.unpack_from("<II", record, pos)
        if attr == 0xffffffff or size < 24 or pos + size > RECORD:
            break
        if attr == kind:
            return pos
        pos += size
    raise AssertionError(f"Fixture lacks attribute {kind:#x}")


def sizes(record, kind):
    pos = attribute(record, kind)
    if record[pos + 8] != 1:
        raise AssertionError("Expected a non-resident attribute")
    return struct.unpack_from("<QQQ", record, pos + 40)


class MirrorTest(unittest.TestCase):
    def recover_copy(self, copy, before, plan):
        import deep
        import disks
        import mirror

        data = copy.parent / "app-data"
        data.mkdir()
        uuid = tool("blkid", "-p", "-s", "UUID", "-o", "value", copy).stdout.decode().strip()
        self.assertTrue(uuid)
        row = dict(device=str(copy), uuid=uuid, size=SIZE, number="0:0", generation="1")
        started = []

        def mark_started(name):
            # The archive must already contain the actual preimage, before any write.
            self.assertEqual(digest(copy), before)
            self.assertRegex(name, r"^[0-9a-f]{64}-[0-9a-f]{8}\.json$")
            archive = data / "mirror-recovery" / name
            self.assertEqual(stat.S_IMODE(archive.stat().st_mode), 0o600)
            raw = archive.read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), name[:64])
            metadata = json.loads(raw)
            self.assertEqual((metadata["device"], metadata["uuid"], metadata["size"]),
                             (str(copy), uuid, SIZE))
            self.assertEqual(metadata["offsets"], [0, *plan["offsets"]])
            self.assertEqual([base64.b64decode(b, validate=True) for b in metadata["originals"]],
                             [plan["boot"], *plan["blocks"]])
            started.append(name)

        with copy.open("r+b") as stream:
            fd = stream.fileno()
            self.assertTrue(stat.S_ISREG(os.fstat(fd).st_mode))
            probe = mirror.tool(fd, "ntfs-3g.probe", "--readwrite")
            preview = mirror.tool(fd, "ntfsfix", "-n")
            self.assertTrue(disks.confirmed_mirror_difference(None, probe, extended=True, preview=preview))
            self.assertFalse(disks.confirmed_mirror_difference(None, probe, preview=preview))
            # Only substitute the two kernel block-device checks for this regular file.
            with patch.object(deep, "_exclusive", return_value=nullcontext(fd)) as exclusive, \
                    patch.object(deep, "_verified", return_value=False) as verified:
                self.assertEqual(mirror.recover(row, data, mark_started), "mirror_unsafe")
                exclusive.assert_called_once_with(row, True)
                verified.assert_called_once_with(fd, row)
                self.assertFalse(started)
                self.assertEqual(digest(copy), before)
                verified.return_value = True
                self.assertEqual(mirror.recover(row, data, mark_started), "mirror_restored")
                self.assertEqual(len(started), 1)

    def test_stale_mft_and_volume_mirrors(self):
        mounts = Path("/proc/self/mountinfo").read_text().splitlines()
        self.assertTrue(Path("/.dockerenv").exists() and os.geteuid() != 0 and
                        any(m.split()[4] == "/tmp" and " - tmpfs " in m for m in mounts),
                        "Run unprivileged in Docker with a private /tmp tmpfs")
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp", prefix="mirror-")))
        image, copy = root / "synthetic.img", root / "repair.img"
        with image.open("xb") as stream:
            self.assertTrue(stat.S_ISREG(os.fstat(stream.fileno()).st_mode))
            stream.truncate(SIZE)
        tool("mkntfs", "-F", "-Q", "-q", "-s", "512", "-c", "4096", image)
        sample = root / "sample"
        sample.write_bytes(b"synthetic NTFS payload\n" * 256)
        tool("ntfscp", image, sample, "/sample.bin")
        with image.open("rb") as stream:
            boot = stream.read(512)
            self.assertEqual(boot[3:11], b"NTFS    ")
            self.assertEqual(struct.unpack_from("<HB", boot, 11), (512, 8))
            self.assertEqual(struct.unpack_from("<b", boot, 64), (-10,))
            primary, mirror_offset = (lcn * 4096 for lcn in struct.unpack_from("<QQ", boot, 48))
            self.assertTrue(0 < primary < mirror_offset < SIZE - 4 * RECORD)
            stream.seek(mirror_offset)
            old = stream.read(RECORD)
            self.assertEqual(old[:4], b"FILE")

        # Let libntfs allocate the records, clusters and bitmap itself.
        empty = root / "empty"
        empty.touch()
        for index in range(96):
            tool("ntfscp", image, empty, f"/item-{index:03d}")
        tool("ntfs-3g.probe", "--readwrite", image)
        self.assertEqual(tool("ntfscat", "-i", "2", image).stdout[:8192], b"\xff" * 8192)
        with image.open("r+b") as stream:
            stream.seek(primary)
            records = stream.read(4 * RECORD)
            for i in range(4):
                self.assertEqual(records[i * RECORD:i * RECORD + 4], b"FILE")
            current = records[:RECORD]
            for kind in (0x80, 0xb0):
                self.assertGreater(sizes(current, kind)[1], sizes(old, kind)[1])
            volume = records[3 * RECORD:]
            pos = attribute(volume, 0x70)
            self.assertEqual(volume[pos + 8], 0)
            value = pos + struct.unpack_from("<H", volume, pos + 20)[0]
            self.assertEqual(volume[value + 8:value + 10], b"\x03\x01")
            flags, = struct.unpack_from("<H", volume, value + 10)
            self.assertIn(flags, (0, 0x80))
            self.assertLess(value + 12, 510)
            # Stale record 0, identical 1/2, and only the dirty bit differs in 3.
            flag_offset = 3 * RECORD + value + 10
            stale = bytearray(old + records[RECORD:])
            struct.pack_into("<H", stale, flag_offset, 0x80)
            stream.seek(mirror_offset)
            stream.write(stale)
            stream.seek(primary + flag_offset)
            stream.write(struct.pack("<H", 0x81))

        before = digest(image)
        probe = tool("ntfs-3g.probe", "--readwrite", image, expected=13)
        preview = tool("ntfsfix", "-n", image, expected=1)
        mismatch = b"$MFTMirr does not match $MFT (record 0)."
        self.assertEqual((probe.stdout, probe.stderr.splitlines()), (b"", [mismatch]))
        self.assertEqual([line.strip() for line in preview.stdout.splitlines()], [
            b"Mounting volume... FAILED", b"Attempting to correct errors...",
            b"Processing $MFT and $MFTMirr...", b"Reading $MFT... OK", b"Reading $MFTMirr... OK",
            b"Comparing $MFTMirr to $MFT... FAILED",
            b"Correcting differences in $MFTMirr record 0...OK",
            b"Correcting differences in $MFTMirr record 3...OK",
            b"Processing of $MFT and $MFTMirr completed successfully.",
            b"Setting required flags on partition... OK", b"Going to empty the journal ($LogFile)... OK",
        ])
        self.assertEqual(preview.stderr.splitlines(), [mismatch, mismatch, b"Remount failed: I/O error"])
        if not FIXTURES_ONLY:
            sys.path.insert(0, "/opt/ntfs")
            self.addCleanup(sys.path.pop, 0)
            import mirror
            with image.open("rb") as stream:
                self.assertEqual(os.fstat(stream.fileno()).st_size, SIZE)
                report = mirror.validate(stream.fileno(), SIZE)
                self.assertIsInstance(report, dict)
                self.assertTrue(report)
        self.assertEqual(digest(image), before)

        # The only repair is on a new, ordinary file in this test's tmpfs.
        with image.open("rb") as src, copy.open("xb") as dst:
            self.assertTrue(stat.S_ISREG(os.fstat(dst.fileno()).st_mode))
            shutil.copyfileobj(src, dst)
        self.assertEqual(digest(copy), before)
        if FIXTURES_ONLY:
            tool("ntfsfix", "-d", copy)
        else:
            self.recover_copy(copy, before, report)
        tool("ntfs-3g.probe", "--readwrite", copy)
        # ntfsfix -d may clear other flags as well. Check both raw records.
        with copy.open("rb") as stream:
            if not FIXTURES_ONLY:
                report = mirror.validate(stream.fileno(), SIZE, repaired=True)
                self.assertIsInstance(report, dict)
                self.assertTrue(report)
            repaired = []
            for position in (primary, mirror_offset):
                stream.seek(position)
                self.assertEqual(sizes(stream.read(RECORD), 0x80), sizes(current, 0x80))
                stream.seek(position + flag_offset)
                repaired.append(struct.unpack("<H", stream.read(2))[0])
        self.assertEqual(repaired[0], repaired[1])
        self.assertIn(repaired[0], (0, 0x80))
        self.assertIn(f"Volume Flags: 0x{repaired[0]:04x}".encode(), tool("ntfsinfo", "-m", copy).stdout)
        print(f"Volume flags: 0x81/0x80 -> {repaired[0]:#x}/{repaired[1]:#x}")
        self.assertEqual(tool("ntfscat", copy, "/sample.bin").stdout, sample.read_bytes())
        self.assertEqual(digest(image), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
