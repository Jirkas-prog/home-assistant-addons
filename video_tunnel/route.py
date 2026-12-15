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

def report(where, started, reason, peer_id=None, peer_name=None, attempts=None):
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, delete=False) as out:
            json.dump(dict(engine=where, seconds=round(time.monotonic()-started, 2),
                           reason=reason, at=int(time.time()),peer_id=peer_id,peer_name=peer_name,attempts=attempts or []), out)
        os.replace(out.name, ROOT / "last.json")
    except OSError:
        pass

def encode_peer(peer, translated, args):
    host,port=peer["address"].rsplit(":",1)
    with socket.create_connection((host,int(port)), timeout=1.5):
        pass
    dest=Path(args[-1])
    source=Path(args[args.index("-i")+1]).resolve(strict=True)
    stage=None
    process=None
    def cancel(signum, frame):
        if process and process.poll() is None:
            process.kill()
            process.wait()
        raise SystemExit(128+signum)
    handlers={sig:signal.signal(sig,cancel) for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP)}
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent,suffix=".mp4",prefix=".video-tunnel-",delete=False) as out:
            stage=Path(out.name)
        argv=list(translated)
        argv[argv.index("-i")+1]="/input.mp4"
        argv[-1]="/output.mp4"
        env={"PATH":"/usr/bin:/bin","HOME":"/nonexistent","FFMPEG_OVER_IP_CLIENT_ADDRESS":peer["address"],
             "FFMPEG_OVER_IP_CLIENT_AUTH_SECRET":peer["secret"]}
        with source.open("rb") as input_file,stage.open("r+b") as output_file:
            fds=(input_file.fileno(),output_file.fileno())
            env.update(VIDEO_TUNNEL_INPUT_FD=str(fds[0]),VIDEO_TUNNEL_OUTPUT_FD=str(fds[1]))
            process=subprocess.Popen([ROOT/"client",*argv],env=env,pass_fds=fds)
        lost=0
        while True:
            try:
                code=process.wait(timeout=15)
                break
            except subprocess.TimeoutExpired:
                try:
                    with socket.create_connection((host,int(port)),timeout=2):
                        lost=0
                except OSError:
                    lost+=1
                    if lost>=2:
                        process.kill()
                        process.wait()
                        return "ConnectionLost"
        if code!=0: return "EncoderExit:"+str(code)
        if stage.stat().st_size>32:
            with stage.open("rb") as stream:
                valid=stream.read(8)[4:]==b"ftyp"
            if valid:
                os.replace(stage,dest)
                return None
        return "InvalidOutput"
    finally:
        if process and process.poll() is None:
            process.kill()
            process.wait()
        if stage: stage.unlink(missing_ok=True)
        for sig,handler in handlers.items(): signal.signal(sig,handler)

def main(args):
    translated=remote_args(args)
    if not translated: return local(args)
    started=time.monotonic()
    failures=[]
    reason="Disabled"
    try:
        cfg=json.loads((ROOT/"peer.json").read_text())
        if cfg.get("enabled"):
            reason="NoPeers"
            for peer in cfg.get("peers",[cfg]):
                try:
                    reason=encode_peer(peer,translated,args)
                except (OSError,ValueError,KeyError,subprocess.SubprocessError) as err:
                    reason=type(err).__name__
                if reason is None:
                    report("Notebook",started,"NVENC",peer.get("id"),peer.get("name","Notebook"),failures)
                    return
                failures.append({"name":peer.get("name","Notebook"),"reason":reason})
    except (OSError,ValueError,KeyError,TypeError) as err:
        reason=type(err).__name__
    report("Raspberry",started,reason,None,None,failures)
    return local(args)

if __name__ == "__main__":
    main(sys.argv[1:])
