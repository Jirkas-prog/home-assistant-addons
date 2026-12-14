#!/usr/bin/env python3
"""FFMPEG_PATH entry point. All unsupported operations go straight to local FFmpeg."""
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
LOCAL = "/usr/bin/ffmpeg"
PRESETS = dict(zip("ultrafast superfast veryfast faster fast medium slow slower veryslow".split(),
                   "p1 p1 p2 p3 p4 p4 p5 p6 p7".split()))

def remote_args(args):
    if not args or args.count("-i") != 1 or "-c:v" not in args:
        return None
    output = Path(args[-1])
    if output.suffix.lower() != ".mp4" or "encoded-video" not in output.parts:
        return None
    pos = args.index("-c:v") + 1
    if args[pos] not in ("h264", "libx264"):
        return None
    converted = list(args)
    converted[pos] = "h264_nvenc"
    if "-preset" in converted:
        pos = converted.index("-preset") + 1
        if converted[pos] not in PRESETS:
            return None
        converted[pos] = PRESETS[converted[pos]]
    if "-crf" in converted:
        pos = converted.index("-crf")
        converted[pos:pos+2] = ["-rc", "vbr", "-cq", converted[pos+1]]
    if "-x264-params" in converted:
        pos = converted.index("-x264-params")
        if converted[pos+1] != "frame-threads=1:pools=none":
            return None
        del converted[pos:pos+2]
    return converted

def local(args):
    os.execv(LOCAL, [LOCAL, *args])

def report(where, started, reason):
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, delete=False) as out:
            json.dump(dict(engine=where, seconds=round(time.monotonic()-started, 2),
                           reason=reason, at=int(time.time())), out)
        os.replace(out.name, ROOT / "last.json")
    except OSError:
        pass

def main(args):
    translated = remote_args(args)
    if not translated:
        local(args)
    started = time.monotonic()
    stage = None
    process = None
    def cancel(signum, frame):
        if process and process.poll() is None:
            process.kill()
            process.wait()
        raise SystemExit(128+signum)
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, cancel)
    reason = "Tunel vypnut"
    try:
        config = json.loads((ROOT / "peer.json").read_text())
        if config.get("enabled"):
            host, port = config["address"].rsplit(":", 1)
            with socket.create_connection((host, int(port)), timeout=1.5):
                pass
            from isolation import restrict
            dest = Path(args[-1])
            source = Path(args[args.index("-i")+1]).resolve(strict=True)
            with tempfile.NamedTemporaryFile(dir=dest.parent, suffix=".mp4", prefix=".video-tunnel-", delete=False) as out:
                stage = Path(out.name)
            translated[translated.index("-i")+1] = str(source)
            translated[-1] = str(stage.resolve())
            binary = ROOT / "client"
            env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent",
                   "FFMPEG_OVER_IP_CLIENT_ADDRESS":config["address"],
                   "FFMPEG_OVER_IP_CLIENT_AUTH_SECRET":config["secret"]}
            # Grant read only to the clip and runtime libraries. No /config, /media or directory write grants.
            reads = [(source,4),(binary,5),("/lib",13),("/usr/lib",13),
                     ("/etc/ld.so.cache",4),("/dev/urandom",4),("/dev/null",4)]
            process = subprocess.Popen([binary, *translated], env=env,
                                       preexec_fn=lambda: restrict(reads, stage))
            lost = 0
            while True:
                try:
                    code = process.wait(timeout=15)
                    break
                except subprocess.TimeoutExpired:
                    try:
                        with socket.create_connection((host, int(port)), timeout=2):
                            lost = 0
                    except OSError:
                        lost += 1
                        if lost >= 2:
                            process.kill()
                            code = process.wait()
                            break
            if code == 0 and stage.stat().st_size > 32:
                with stage.open("rb") as stream:
                    valid = stream.read(8)[4:] == b"ftyp"
                if valid:
                    os.replace(stage, dest)
                    report("Notebook", started, "NVENC")
                    return
            reason = f"Vzdálený kodér ukončen ({code})"
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        reason = type(error).__name__
    finally:
        if stage:
            stage.unlink(missing_ok=True)
    report("Raspberry", started, reason)
    local(args)

if __name__ == "__main__":
    main(sys.argv[1:])
