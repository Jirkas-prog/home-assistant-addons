"""Narrow recovery of a stale NTFS 3.1 mirror after MFT growth.

Only the installed ntfsfix can change the volume. This module reads the on-disk
layout independently and rejects ambiguous cases before enabling that tool.
"""
import base64
import hashlib
import json
import os
import secrets
import subprocess

CLUSTER = 4096
RECORD = 1024
DIRTY = 1


def require(test):
    if not test:
        raise ValueError("Unverified NTFS mirror")


def read(fd, pos, size):
    data = os.pread(fd, size, pos)
    require(len(data) == size)
    return data


def num(data, off, width=2):
    require(0 <= off and off + width <= len(data))
    return int.from_bytes(data[off:off + width], "little")


def record(raw, index, *, extension=False):
    # Check the multi-sector transfer protection before undoing either fixup.
    usa = num(raw, 4)
    # NTFS3 also creates short FILE headers with the update sequence at
    # byte 42. Those have no record-number field at 44. System records
    # used to choose the authoritative mirror must carry the long header.
    require(len(raw) == RECORD and raw[:4] == b"FILE" and num(raw, 6) == 3
            and num(raw, 28, 4) == RECORD and num(raw, 22) & 1
            and ((usa == 48 and num(raw, 44, 4) == index and num(raw, 20) == 56)
                 or (extension and usa == 42 and num(raw, 20) == 48)))
    data = bytearray(raw)
    for sector in (1, 2):
        end = sector * 512
        require(data[end - 2:end] == data[usa:usa+2])
        data[end - 2:end] = data[usa + 2 * sector:usa + 2 * sector + 2]
    data[usa:usa+6] = bytes(6)
    used = num(data, 24, 4)
    require(num(data, 20) < used <= RECORD and used % 8 == 0)
    return bytes(data[:used])


def attrs(data):
    pos = num(data, 20)
    result = {}
    while num(data, pos, 4) != 0xffffffff:
        kind, length = num(data, pos, 4), num(data, pos + 4, 4)
        require(length >= 24 and not length % 8 and pos + length <= len(data))
        part = data[pos:pos + length]
        require(part[8] in (0, 1) and not part[9] and not num(part, 12) and kind not in result)
        if not part[8]:
            require(24 <= num(part, 20) and num(part, 20) + num(part, 16, 4) <= length)
        result[kind] = part
        pos += length
    require(pos + 8 == len(data))
    return result


def stream(attr, clusters):
    require(len(attr) >= 64 and attr[8] == 1 and not num(attr, 16, 8))
    allocated, size, initialized = (num(attr, p, 8) for p in (40, 48, 56))
    require(0 < initialized == size <= allocated <= clusters * CLUSTER)
    cursor = num(attr, 32)
    require(64 <= cursor < len(attr))
    runs = []
    start = count = 0
    while cursor < len(attr) and attr[cursor]:
        a, b = attr[cursor] & 15, attr[cursor] >> 4
        require(0 < a <= 8 and 0 < b <= 8 and cursor + 1 + a + b <= len(attr))
        cursor += 1
        length = num(attr, cursor, a)
        cursor += a
        start += int.from_bytes(attr[cursor:cursor + b], "little", signed=True)
        cursor += b
        require(length and 0 < start < start + length <= clusters)
        runs.append((start, length))
        count += length
    require(cursor < len(attr) and count * CLUSTER == allocated and count == num(attr, 24, 8) + 1)
    return runs, size


def grew(old, new):
    # A shorter valid mirror may end part-way through an extended run.
    old_runs, old_size = old
    new_runs, new_size = new
    require(old_size <= new_size and len(old_runs) <= len(new_runs))
    for i, (start, length) in enumerate(old_runs):
        nstart, nlength = new_runs[i]
        require(start == nstart and (length == nlength or i == len(old_runs) - 1 and length < nlength))


def contents(fd, layout, offset, length):
    require(0 <= offset <= offset + length <= layout[1] and length <= 16 * 1024**2)
    chunks = []
    for start, count in layout[0]:
        n = count * CLUSTER
        if offset < n:
            step = min(length, n - offset)
            chunks.append(read(fd, start * CLUSTER + offset, step))
            length -= step
            if not length:
                return b"".join(chunks)
            offset = 0
        else:
            offset -= n
    raise ValueError("Missing NTFS extent")


def validate(fd, image_size, *, repaired=False):
    boot = read(fd, 0, 512)
    sectors = num(boot, 40, 8)
    clusters = sectors // 8
    require(boot[3:11] == b"NTFS    " and boot[510:] == b"\x55\xaa"
            and num(boot, 11) == 512 and boot[13] == 8 and boot[64] == 246
            and 0 < image_size - sectors * 512 <= CLUSTER
            and read(fd, sectors * 512, 512) == boot)
    offsets = [num(boot, p, 8) * CLUSTER for p in (48, 56)]
    require(all(0 < p < clusters * CLUSTER for p in offsets) and offsets[0] != offsets[1])
    blocks = [read(fd, p, CLUSTER) for p in offsets]
    first, second = [[record(b[i*RECORD:(i+1)*RECORD], i) for i in range(4)] for b in blocks]
    require([i for i in range(4) if first[i] != second[i]] == ([] if repaired else [0, 3]))
    volume = attrs(first[3])[0x70]
    require(not volume[8] and num(volume, 16, 4) == 12)
    flag = first[3].index(volume) + num(volume, 20) + 10
    require(first[3][flag-2:flag] == b"\x03\x01")
    require(num(first[3], flag) in ((0, 128) if repaired else (1, 129)))
    clean = bytearray(first[3])
    clean[flag] &= ~DIRTY
    require(bytes(clean) == second[3])
    current, old = attrs(first[0]), attrs(second[0])
    require(list(current) == list(old) == [0x10, 0x30, 0x80, 0xb0])
    require(first[0][:24] + first[0][28:56] == second[0][:24] + second[0][28:56])
    require(current[0x10] == old[0x10] and current[0x30] == old[0x30])
    for kind in (0x80, 0xb0):
        a, b = current[kind], old[kind]
        require(a[8:24] == b[8:24] and a[32:40] == b[32:40] and not num(a, 34))
    mft, bits = (stream(current[k], clusters) for k in (0x80, 0xb0))
    prior, old_bits = (stream(old[k], clusters) for k in (0x80, 0xb0))
    grew(prior, mft)
    grew(old_bits, bits)
    require(mft[0][0][0] * CLUSTER == offsets[0] and mft[1] % RECORD == prior[1] % RECORD == 0)
    require(repaired or mft[1] > prior[1])
    for table, bitmap in ((mft, bits), (prior, old_bits)):
        require(16 * RECORD <= table[1] <= bitmap[1] * 8 * RECORD and bitmap[1] <= 16 * 1024**2)
    mirror = stream(attrs(first[1])[0x80], clusters)
    require(mirror == ([(offsets[1] // CLUSTER, 1)], CLUSTER))
    log = stream(attrs(first[2])[0x80], clusters)
    require(8192 <= log[1] <= 256 * 1024**2)
    # No journal replay is attempted. Refuse even a partially populated log.
    for pos in range(0, log[1], 1024**2):
        block = contents(fd, log, pos, min(log[1] - pos, 1024**2))
        require(block.count(255) == len(block))
    allocation = stream(attrs(record(contents(fd, mft, 6 * RECORD, RECORD), 6))[0x80], clusters)
    ranges = sorted((p, p + n) for layout in (mft, bits, mirror, allocation, log) for p, n in layout[0])
    end = 0
    for start, stop in ranges:
        require(start >= end)
        end = stop
        # The independent volume bitmap must own every referenced cluster.
        for lo in range(start, stop, 8 * 1024**2):
            hi = min(stop, lo + 8 * 1024**2)
            chunk = contents(fd, allocation, lo // 8, (hi + 7) // 8 - lo // 8)
            mask = (1 << (hi - lo)) - 1
            require((int.from_bytes(chunk, "little") >> (lo % 8)) & mask == mask)
    used = contents(fd, bits, 0, bits[1])
    count = mft[1] // RECORD
    require(used[0] == 255 and int.from_bytes(used, "little") >> count == 0)
    if not repaired:
        # Validate all live FILE headers in the extension and the old boundary,
        # without opening file contents. Reject torn or misplaced records.
        found = False
        for start in range(prior[1] // RECORD - 1, count, 1024):
            stop = min(start + 1024, count)
            buf = contents(fd, mft, start * RECORD, (stop - start) * RECORD)
            for i in range(start, stop):
                if used[i // 8] & (1 << (i % 8)):
                    p = (i - start) * RECORD
                    record(buf[p:p + RECORD], i, extension=True)
                    found |= i >= prior[1] // RECORD
        require(found)
    # ntfsfix -d may clear both DIRTY and the 0x80 flag. Nothing else
    # may change in any of the four normalized primary records.
    clean[flag] &= ~128
    return dict(boot=boot, offsets=offsets, blocks=blocks, layout=(mft, bits, log, allocation),
                normalized=(*first[:3], bytes(clean)), flags=num(first[3], flag))


def save_metadata(data, row, plan):
    """Keep the original boot and mirror ranges on the local application disk."""
    root = data / "mirror-recovery"
    root.mkdir(mode=0o700, exist_ok=True)
    require(not root.is_symlink() and root.is_dir() and root.stat().st_dev == data.stat().st_dev)
    payload = json.dumps({
        "uuid": row["uuid"], "device": row["device"], "size": row["size"],
        "offsets": [0, *plan["offsets"]],
        "originals": [base64.b64encode(block).decode("ascii") for block in (plan["boot"], *plan["blocks"])]
    }, separators=(",", ":")).encode()
    name = hashlib.sha256(payload).hexdigest() + "-" + secrets.token_hex(4) + ".json"
    path = root / name
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600), "wb") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    for directory in (root, data):
        fd = os.open(directory, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    require(path.read_bytes() == payload)
    return name


def tool(fd, *args):
    # The validated device remains exclusively reserved by the parent across
    # every tool invocation. Never resolve a potentially reassigned by-id link.
    return subprocess.run([*args, f"/proc/self/fd/{fd}"], pass_fds=(fd,), capture_output=True,
                          timeout=180, text=True, errors="replace",
                          env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"})


def recover(row, data, mark_started):
    from deep import _exclusive, _verified
    from disks import confirmed_mirror_difference, parse_flags

    started = False
    try:
        with _exclusive(row, True) as fd:
            require(os.fstat(fd).st_rdev != data.stat().st_dev)
            plan = validate(fd, row["size"])
            probe = tool(fd, "ntfs-3g.probe", "--readwrite")
            require(probe.returncode == 13 and confirmed_mirror_difference(
                None, probe, extended=True, preview=tool(fd, "ntfsfix", "-n")))
            name = save_metadata(data, row, plan)
            require(_verified(fd, row) and read(fd, 0, 512) == plan["boot"])
            require([read(fd, pos, CLUSTER) for pos in plan["offsets"]] == plan["blocks"])
            # Persist the negative gate before the first possible write.
            mark_started(name)
            started = True
            result = tool(fd, "ntfsfix", "-d")
            os.fsync(fd)
            require(result.returncode == 0 and _verified(fd, row))
            after = validate(fd, row["size"], repaired=True)
            require(all(after[k] == plan[k] for k in ("boot", "offsets", "layout", "normalized")))
            require(after["flags"] & ~plan["flags"] == 0)
            require(tool(fd, "ntfs-3g.probe", "--readwrite").returncode == 0)
            require(parse_flags(tool(fd, "ntfsinfo", "-m")) in (0, 128))
            require(_verified(fd, row))
        return "mirror_restored"
    except (ValueError, KeyError, IndexError, OSError, subprocess.SubprocessError):
        return "mirror_interrupted" if started else "mirror_unsafe"
