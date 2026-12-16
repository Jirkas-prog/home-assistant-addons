"""Read-only Immich video queue, encoder process and completion probes."""
import datetime
import json
import os
import re
import selectors
import subprocess
import sys
import time
import uuid
from collections import Counter
from pathlib import Path, PurePosixPath

SERVICE = "/run/service/svc-microservices"
PREFIX = "immich_bull:videoConversion:"
# Include the paused list while draining. Never treat a partial scan as idle.
LUA = """
local p=KEYS[1]
local jobs={}
for _,id in ipairs(redis.call('LRANGE',p..'active',0,127)) do
  local h=redis.call('HMGET',p..id,'name','processedOn','data','progress','haImmichRetriedOnce')
  jobs[#jobs+1]={id,h[1],h[2],h[3],h[4],redis.call('PTTL',p..id..':lock'),h[5]}
end
return {redis.call('HEXISTS',p..'meta','paused'),
 redis.call('LLEN',p..'wait')+redis.call('LLEN',p..'paused')+redis.call('ZCARD',p..'prioritized'),
 redis.call('LLEN',p..'active'),jobs}
"""


def _worker():
    status = subprocess.check_output(
        ["s6-svstat", "-o", "up,wantedup,pid", SERVICE], timeout=3, text=True).split()
    if len(status) != 3 or status[:2] != ["true", "true"] or int(status[2]) <= 0:
        raise ValueError("Worker unavailable")
    return int(status[2])


def _encoders(proc=Path("/proc")):
    """Match staged encoders to their router without counting slot waits as work."""
    assets = set()
    routers = {}
    encoding_parents = set()
    busy = False
    for directory in proc.iterdir():
        if not directory.name.isdigit() or int(directory.name) == os.getpid():
            continue
        try:
            raw = (directory / "cmdline").read_bytes()
            if not raw:
                # A zombie has already released its files. An opaque live process
                # is not evidence that the encoders have drained.
                if (directory / "stat").read_bytes().rsplit(b") ", 1)[-1][:1] != b"Z":
                    raise ValueError("Unreadable process")
                continue
        except (FileNotFoundError, ProcessLookupError):
            continue  # Exited between enumeration and read. Other errors abort.
        argv = os.fsdecode(raw).rstrip("\0").split("\0")
        exe = PurePosixPath(argv[0]).name
        router = exe == "route.py" or (
            exe.startswith("python") and any(PurePosixPath(a).name == "route.py" for a in argv[1:5]))
        out = PurePosixPath(argv[-1])
        direct = "encoded-video" in out.parts and out.suffix.lower() == ".mp4"
        if not (router or exe == "ffmpeg" or (exe == "client" and "-i" in argv)
                or (direct and "-i" in argv and exe != "ffprobe")):
            continue
        # A router alone may be waiting, probing or finalizing. It must block
        # restarts just like a live encoder, even if its UUID cannot be read.
        busy = True
        if direct and "-i" in argv:
            try:
                asset = str(uuid.UUID(out.stem))
            except ValueError:
                pass
            else:
                if router:
                    routers[int(directory.name)] = asset
                else:
                    assets.add(asset)  # Native FFmpeg or a legacy direct encode.
                continue
        # Only the parent retains the asset ID for staged FFmpeg or a tunnel
        # transfer. An ffprobe child does not mean that encoding has begun.
        if exe in ("ffmpeg", "client") and "-i" in argv and out.suffix.lower() == ".mp4":
            try:
                stat = (directory / "stat").read_bytes().rsplit(b") ", 1)[-1].split()
            except (FileNotFoundError, ProcessLookupError):
                continue  # Exited mid-scan. Still block a restart this round.
            if len(stat) < 2:
                raise ValueError("Unreadable encoder parent")
            if stat[0] != b"Z":
                encoding_parents.add(int(stat[1]))
    assets.update(routers[pid] for pid in encoding_parents if pid in routers)
    return busy, assets, set(routers.values()) - assets


def _parse(sample, pid, busy, assets, routing=()):
    paused, waiting, total, raw = sample
    if paused not in (0, 1) or waiting < 0 or total < len(raw):
        raise ValueError("Invalid queue snapshot")
    rows = []
    for item in raw:
        try:
            job, name, started, data, progress, ttl, marker = item
            if (name != "AssetEncodeVideo" or marker == "skipped"
                    or not re.fullmatch(r"[0-9]+", job) or int(started) <= 0):
                continue
            asset = str(uuid.UUID(json.loads(data)["id"]))
            rows.append(dict(id=job, asset=asset, started=int(started), progress=str(progress or ""),
                             locked=ttl > 0, matched=asset in assets, routing=asset in routing))
        except (KeyError, AttributeError, ValueError, TypeError):
            continue
    ids = Counter(r["id"] for r in rows)
    copies = Counter(r["asset"] for r in rows)
    rows = [r for r in rows if ids[r["id"]] == copies[r["asset"]] == 1]
    return dict(pid=pid, paused=bool(paused), waiting=waiting, rows=rows,
                busy=busy, unknown=total-len(rows))


def _inside():
    pid = _worker()
    sample = json.loads(subprocess.check_output(
        ["redis-cli", "--json", "EVAL_RO", LUA, "1", PREFIX], timeout=5))
    busy, assets, routing = _encoders()
    if _worker() != pid:
        raise ValueError("Worker changed during snapshot")
    return _parse(sample, pid, busy, assets, routing)


def snapshot(immich):
    # A single transient, isolated interpreter. Original paths and process
    # arguments are discarded inside Immich and never appear in telemetry.
    return json.loads(subprocess.run(
        ["docker", "exec", "-i", immich, "python3", "-I", "-B", "-", "--sample"],
        input=Path(__file__).read_bytes(), capture_output=True, check=True, timeout=16).stdout)


_ANSI = re.compile(rb"\x1b\[[0-9;]*m")
_SUCCESS = re.compile(
    rb"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\.(\d{3})\d*Z .*?"
    rb"\[Microservices:MediaService\]\s+Successfully encoded "
    rb"([0-9a-fA-F-]{36})(?=\s|$)")


def _proof(line):
    if b"Successfully encoded" not in line:
        return None
    match = _SUCCESS.match(_ANSI.sub(b"", line))
    if not match:
        return None
    try:
        stamp = datetime.datetime.fromisoformat(match[1].decode() + "+00:00")
        return str(uuid.UUID(match[3].decode())), int(stamp.timestamp())*1000 + int(match[2])
    except ValueError:
        return None


def _logs(immich, since):
    """Bound elapsed time and bytes without retaining general application logs."""
    command = ["docker", "logs", "--timestamps", "--since", str(since), immich]
    deadline = time.monotonic() + 12
    remaining = 32 * 1024 * 1024
    partial = b""
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while remaining and time.monotonic() < deadline:
                    if not selector.select(max(0, deadline - time.monotonic())):
                        break
                    chunk = os.read(proc.stdout.fileno(), min(65536, remaining))
                    if not chunk:
                        if proc.wait(timeout=2):
                            raise ValueError("Immich log read failed")
                        return
                    remaining -= len(chunk)
                    lines = (partial + chunk).split(b"\n")
                    partial = lines.pop()[-4096:]
                    for line in lines:
                        if b"Successfully encoded" in line:
                            yield line
        finally:
            if proc.poll() is None:
                proc.kill()  # Stop only this short-lived local docker logs reader.


def success_ids(immich, rows):
    """Positive evidence only. Missing, truncated or rotated logs prove nothing."""
    by_asset = {r["asset"]: r for r in rows}
    if not by_asset or len(by_asset) != len(rows):
        return set()
    successes = set()
    since = min(r["started"] for r in rows) // 1000
    logs = _logs(immich, since)
    try:
        for line in logs:
            proof = _proof(line)
            if proof:
                asset, stamp = proof
                row = by_asset.get(asset)
                if row and row["started"] < stamp <= int(time.time()*1000) + 1000:
                    successes.add(row["id"])
                    if len(successes) == len(by_asset):
                        break
    finally:
        logs.close()
    return successes


if __name__ == "__main__" and sys.argv[1:] == ["--sample"]:
    print(json.dumps(_inside()))
