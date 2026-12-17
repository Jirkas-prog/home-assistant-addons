"""Validate completed outputs and attempts interrupted by a database restart."""
import json
import math
import os
import stat
import subprocess
import sys
import time
import uuid
from pathlib import Path, PurePosixPath


def output_path(asset, owner, preview):
    # Only derive the final MP4 from Immich's own generated preview layout.
    # Do not accept original paths, glob, search the disk, or follow a file link.
    src = PurePosixPath(preview)
    suffix = ("thumbs", owner, asset[:2], asset[2:4])
    if (not src.is_absolute() or ".." in src.parts or src.parts[-5:-1] != suffix
            or src.stem != asset+"_preview"):
        return None
    return str(src.parents[4].joinpath("encoded-video", *suffix[1:], asset+".mp4"))


def signature(path, started, duration):
    def identity():
        meta = os.lstat(path)
        if not stat.S_ISREG(meta.st_mode) or meta.st_size < 1024:
            raise ValueError("Invalid output")
        return [meta.st_dev, meta.st_ino, meta.st_size, meta.st_mtime_ns]
    before = identity()
    if not started < before[3]//1000000 <= time.time()*1000-60000:
        return None
    info = json.loads(subprocess.check_output(
        ["ffprobe","-v","error","-hide_banner","-protocol_whitelist","file",
         "-f","mov","-select_streams","v:0","-show_entries","stream=width,height,duration:format=duration,size",
         "-of","json",path], stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4))
    stream = info["streams"][0]
    if (int(info["format"]["size"]) != before[2] or min(int(stream["width"]),int(stream["height"])) <= 0
            or not math.isfinite(duration) or duration <= 0):
        return None
    # Match both the video track and overall duration. A container with only
    # audio, incomplete video, or a stale output from an earlier attempt fails.
    tolerance = min(1.0, max(0.15, duration*0.01))
    if any(not abs(float(track["duration"])-duration) <= tolerance for track in (stream,info["format"])):
        return None
    return before if identity()==before else None


def inspect_files(checks):
    found = {}
    for job, path, started, duration in checks:
        try:
            proof = signature(path, started, duration)
            if proof:
                found[job] = proof
        except (OSError,ValueError,TypeError,KeyError,IndexError,subprocess.SubprocessError):
            continue
    return found


def outputs(immich, rows):
    if not rows:
        return {}
    from peer import container
    refs = {str(uuid.UUID(r["asset"])):r for r in rows}
    keys = ",".join("'"+k+"'::uuid" for k in refs)
    query = """SELECT coalesce(json_agg(json_build_array(a.id, a."ownerId", a.duration, f.path)), '[]')
        FROM asset a JOIN asset_file f ON a.id=f."assetId" AND f.type='preview'
        WHERE a.type='VIDEO' AND NOT a."isOffline" AND a."deletedAt" IS NULL AND a.id IN (""" + keys + ")"
    metadata = json.loads(subprocess.check_output(
        ["docker","exec",container("_postgres_latest"),"psql","-XqAt","-v","ON_ERROR_STOP=1",
         "-U","postgres","-d","immich","-c",query], timeout=8, stderr=subprocess.DEVNULL))
    checks = []
    for asset, owner, duration, preview in metadata:
        dest = output_path(asset, str(uuid.UUID(owner)), preview)
        if dest and asset in refs and duration and str(duration).isdigit():
            checks.append([refs[asset]["id"], dest, refs[asset]["started"], int(duration)/1000])
    if not checks:
        return {}
    command = ["docker","exec","-i","-u","abc",immich,"python3","-I","-B","-","--probe",json.dumps(checks)]
    return json.loads(subprocess.run(command,input=Path(__file__).read_bytes(),capture_output=True,
                                     timeout=15,check=True).stdout)


def readable_sources(checks):
    """Check only file metadata as the Immich user. Never return media paths."""
    found = {}
    for job, epoch, path in checks:
        try:
            src = PurePosixPath(path)
            if not src.is_absolute() or ".." in src.parts:
                continue
            meta = os.lstat(path)
            if stat.S_ISREG(meta.st_mode) and meta.st_size > 0 and os.access(path, os.R_OK):
                found[job] = [epoch, meta.st_dev, meta.st_ino, meta.st_size, meta.st_mtime_ns]
        except (OSError, ValueError, TypeError):
            continue
    return found


def interrupted(immich, rows):
    """Require a confirmed PostgreSQL start just after the attempt began."""
    if not rows:
        return {}
    from peer import container
    refs = {str(uuid.UUID(r["asset"])): r for r in rows}
    keys = ",".join("'"+k+"'::uuid" for k in refs)
    query = """SELECT coalesce(json_agg(json_build_array(id,
        floor(extract(epoch from pg_postmaster_start_time())*1000)::bigint, "originalPath")), '[]')
        FROM asset WHERE type='VIDEO' AND NOT "isOffline" AND "deletedAt" IS NULL AND id IN (""" + keys + ")"
    records = json.loads(subprocess.check_output(
        ["docker","exec",container("_postgres_latest"),"psql","-XqAt","-v","ON_ERROR_STOP=1",
         "-U","postgres","-d","immich","-c",query], timeout=8, stderr=subprocess.DEVNULL))
    checks = []
    now = int(time.time()*1000)
    for asset, epoch, path in records:
        row = refs.get(asset)
        if row and 0 < epoch - row["started"] <= 90_000 and epoch <= now:
            checks.append([row["id"], epoch, path])
    if not checks:
        return {}
    # Keep original paths out of process arguments, log messages and reports.
    command = ["docker","exec","-i","-u","abc",immich,"python3","-I","-B","-c",
               Path(__file__).read_text(),"--sources"]
    return json.loads(subprocess.run(command,input=json.dumps(checks).encode(),capture_output=True,
                                     timeout=10,check=True).stdout)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--probe"]:
        print(json.dumps(inspect_files(json.loads(sys.argv[2]))))
    elif sys.argv[1:2] == ["--sources"]:
        print(json.dumps(readable_sources(json.load(sys.stdin))))
