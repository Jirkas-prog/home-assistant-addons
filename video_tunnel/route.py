#!/usr/bin/env python3
"""FFMPEG_PATH entry point. All unsupported operations go straight to local FFmpeg."""
import json
import math
import threading
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from contextlib import contextmanager, closing, nullcontext

sys.dont_write_bytecode = True
try:
    import activity
    import monitor
except ImportError:
    activity = None  # Encoding also works on Python builds without SQLite.

ROOT = Path(__file__).resolve().parent
LOCAL = "/usr/bin/ffmpeg"
PRESETS = dict(zip("ultrafast superfast veryfast faster fast medium slow slower veryslow".split(),
                   "p1 p1 p2 p3 p4 p4 p5 p6 p7".split()))

def remote_args(args, codec="nvenc"):
    if not args or args.count("-i") != 1 or "-c:v" not in args:
        return None
    output = Path(args[-1])
    if output.suffix.lower() != ".mp4" or "encoded-video" not in output.parts:
        return None
    pos = args.index("-c:v") + 1
    if args[pos] not in ("h264", "libx264"):
        return None
    converted = list(args)
    if codec == "x264":
        converted[pos] = "libx264"
        return converted
    if codec == "vaapi":
        converted[pos] = "h264_vaapi"
        if "-filter_complex" in converted:
            return None
        # VA-API takes hardware frames. Preserve Immich's scaling and orientation filters.
        if "-vf" in converted:
            f = converted.index("-vf") + 1
            converted[f] += ",format=nv12,hwupload"
        else:
            converted[-1:-1] = ["-vf","format=nv12,hwupload"]
        for flag in ("-preset","-crf","-x264-params","-pix_fmt"):
            if flag in converted:
                i = converted.index(flag)
                del converted[i:i+2]
        if "-maxrate" in args:
            if "-b:v" not in converted:
                converted[-1:-1] = ["-b:v",args[args.index("-maxrate")+1]]
        elif "-b:v" not in converted and "-crf" in args:
            converted[-1:-1] = ["-qp",args[args.index("-crf")+1]]
        return ["-vaapi_device","/dev/dri/renderD128",*converted]
    if codec != "nvenc":
        return None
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

def file_size(path):
    try:
        return path.stat().st_size
    except OSError:
        return None


@contextmanager
def original_location(source):
    """Keep the original inode identifiable if it is renamed during a long transfer."""
    fd = None
    try:
        if hasattr(os, "O_PATH"):
            try:
                fd = os.open(source, os.O_PATH | os.O_CLOEXEC)
            except OSError:
                pass

        def current():
            try:
                if fd is None:
                    return str(source.resolve(strict=True))
                if os.fstat(fd).st_nlink == 0:
                    return None
                return os.readlink(f"/proc/self/fd/{fd}")
            except (OSError,RuntimeError):
                return None

        yield current
    finally:
        if fd is not None:
            os.close(fd)


class Skipped(Exception):
    """A user intentionally ended this transfer, including its fallback chain."""


def check_skip(recording, finish=False):
    if recording and recording.skipped(finish):
        raise Skipped()


def skip_result(dest):
    # The retry watchdog ignores jobs carrying this field. Match the exact active
    # AssetEncodeVideo, even when multiple videos are processing concurrently.
    if re.fullmatch(r"[a-f0-9-]{36}", dest.stem):
        script = """
        local ids=redis.call('LRANGE',KEYS[1]..'active',0,-1)
        local matches={}
        for _,id in ipairs(ids) do
          local job=KEYS[1]..id
          local meta=redis.call('HMGET',job,'name','data')
          if meta[1]=='AssetEncodeVideo' and meta[2] and cjson.decode(meta[2]).id==ARGV[1] then
            table.insert(matches,job)
          end
        end
        if #matches==1 then redis.call('HSET',matches[1],'haImmichRetriedOnce','skipped') end
        """
        try:
            subprocess.run(["redis-cli","--raw","EVAL",script,"1","immich_bull:videoConversion:",dest.stem],
                           capture_output=True,timeout=3,check=True)
        except (OSError,subprocess.SubprocessError) as err:
            print("Skip retry marker:",err,file=sys.stderr)
    print("IMMICH_EXPANDER_SKIPPED", file=sys.stderr)
    return 125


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

def video_duration(path, args):
    # For clipped or retimed sources the container duration is not the output duration.
    if any(flag in args for flag in ("-t", "-to", "-ss", "-sseof", "-shortest")) or any("setpts" in arg for arg in args):
        return None
    try:
        value = subprocess.check_output(
            ["/usr/bin/ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)], timeout=5, stderr=subprocess.DEVNULL)
        duration = float(value)
        return duration if math.isfinite(duration) and duration > 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


class Progress:
    def __init__(self, args):
        self.position = 0.
        self.reader = None
        self.forward = None
        self.stream = "stdout"
        if "-progress" in args:
            destination = args[args.index("-progress") + 1]
            if destination not in ("pipe:1", "pipe:", "pipe:2", "-"):
                self.stream = None
            else:
                self.stream = "stderr" if destination == "pipe:2" else "stdout"
                self.forward = getattr(sys, self.stream).buffer
        else:
            args[:0] = ["-progress", "pipe:1"]

    def start(self, process):
        if self.stream:
            self.reader = threading.Thread(target=self.read, args=(getattr(process, self.stream),), daemon=True)
            self.reader.start()

    def read(self, stream):
        partial = b""
        with stream:
            while chunk := stream.read1(8192):
                if self.forward:
                    try:
                        self.forward.write(chunk)
                        self.forward.flush()
                    except OSError:
                        self.forward = None
                lines = (partial + chunk).split(b"\n")
                partial = lines.pop()[-256:]
                for line in lines:
                    if line.startswith(b"out_time_us="):
                        try:
                            self.position = max(self.position, int(line[12:]) / 1_000_000)
                        except (ValueError, OverflowError):
                            pass


class TransferHealth:
    """Treat progress on the actual job as stronger evidence than a new TCP connection."""
    def __init__(self, address, timeout):
        self.address = address
        self.timeout = timeout
        self.position = self.size = self.missed = 0

    def advanced(self, progress, stage):
        position = progress.position
        size = file_size(stage) or 0
        moved = position > self.position or size > self.size
        self.position = max(self.position, position)
        self.size = max(self.size, size)
        return moved

    def disconnected(self, progress, stage):
        if self.advanced(progress, stage):
            self.missed = 0
            return False
        try:
            with socket.create_connection(self.address, timeout=self.timeout):
                self.missed = 0
        except OSError:
            # The encoder may have produced new frames while the probe was blocked.
            self.missed = 0 if self.advanced(progress, stage) else self.missed + 1
        return self.missed >= 2


def encode_peer(peer, translated, args, location):
    if peer.get("drain"):
        return "Draining"
    legacy = not activity
    if activity:
        status = monitor.poll(peer)
        if status["state"] == "offline":
            return "Offline"
        if status["state"] == "connected":
            # A PC may impose a tighter limit than the router. A full PC is
            # still available for the outage policy and keeps its solo rank.
            jobs = status.get("jobs", 0)
            if jobs >= peer.get("limit", 8) or (jobs and not status["ready"]):
                return "AtCapacity"
            if not status["ready"]:
                return "NotAccepting"
        if status["state"] not in ("connected", "unsupported"):
            return "AuthenticationFailed"
        legacy = status["state"] == "unsupported"
    host,port=peer["address"].rsplit(":",1)
    address = (host, int(port))
    timeout = monitor.budgets(host)[0] if activity else 1.5
    if legacy:
        with socket.create_connection(address, timeout=timeout):
            pass
    dest=Path(args[-1])
    source=Path(args[args.index("-i")+1]).resolve(strict=True)
    stage=None
    process=None
    recording=None
    progress=None
    outcome="aborted"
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
        progress=Progress(argv)
        duration=video_duration(source,args) if activity else None
        with source.open("rb") as input_file,stage.open("r+b") as output_file:
            fds=(input_file.fileno(),output_file.fileno())
            env.update(VIDEO_TUNNEL_INPUT_FD=str(fds[0]),VIDEO_TUNNEL_OUTPUT_FD=str(fds[1]))
            pipes={progress.stream:subprocess.PIPE} if progress.stream else {}
            process=subprocess.Popen([ROOT/"client",*argv],env=env,pass_fds=fds,**pipes)
        progress.start(process)
        if activity:
            recording=activity.Recording(ROOT,peer.get("id",""),source.name,duration,location)
        next_check=time.monotonic()+15
        health = TransferHealth(address, timeout)
        while True:
            try:
                code=process.wait(timeout=2)
                break
            except subprocess.TimeoutExpired:
                check_skip(recording)
                if recording: recording.update(progress.position)
                if time.monotonic()<next_check: continue
                next_check=time.monotonic()+15
                if health.disconnected(progress, stage):
                    check_skip(recording)
                    code = process.poll()
                    if code is not None:
                        break
                    process.kill()
                    process.wait()
                    return "ConnectionLost"
        check_skip(recording, finish=True)
        if code!=0: return "EncoderExit:"+str(code)
        if stage.stat().st_size>32:
            with stage.open("rb") as stream:
                valid=stream.read(8)[4:]==b"ftyp"
            if valid:
                os.replace(stage,dest)
                outcome="done"
                return None
        return "InvalidOutput"
    finally:
        if process and process.poll() is None:
            process.kill()
            process.wait()
        if progress and progress.reader: progress.reader.join(timeout=2)
        try:
            if recording:
                try:
                    check_skip(recording, finish=True)
                finally:
                    recording.update(progress.position,outcome)
                    recording.close()
        finally:
            if stage: stage.unlink(missing_ok=True)
            for sig,handler in handlers.items(): signal.signal(sig,handler)

def local_video(args, recording_source, location):
    dest = Path(args[-1])
    if "-n" in args and dest.exists():
        return 1
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".video-tunnel-") as tmp:
        staged = Path(tmp) / "output.mp4"
        code = local_staged([*args[:-1], str(staged)], recording_source, location)
        if code == 0:
            os.replace(staged, dest)
        return code


def local_staged(args, recording_source, location):
    argv = list(args)
    progress = Progress(argv)
    pipes = {progress.stream: subprocess.PIPE} if progress.stream else {}
    rec = activity.Recording(ROOT, "@local", recording_source.name, video_duration(recording_source, args),location)
    process = None
    outcome = "aborted"
    handlers = {}
    def cancel(signum, frame):
        if process and process.poll() is None:
            process.send_signal(signum)
        raise SystemExit(128+signum)
    try:
        process = subprocess.Popen([LOCAL, *argv], close_fds=False, **pipes)
        for sig in (signal.SIGTERM,signal.SIGINT) + ((signal.SIGHUP,) if hasattr(signal,"SIGHUP") else ()):
            handlers[sig] = signal.signal(sig,cancel)
        progress.start(process)
        while True:
            try:
                code = process.wait(2)
                break
            except subprocess.TimeoutExpired:
                check_skip(rec)
                rec.update(progress.position)
        check_skip(rec, finish=True)
        outcome = "done" if code == 0 else "failed"
        return code
    finally:
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        if progress.reader:
            progress.reader.join(timeout=2)
        rec.update(progress.position,outcome)
        rec.close()
        for sig, previous in handlers.items():
            signal.signal(sig,previous)


def main(args):
    is_video = args and args.count("-i")==1 and "-c:v" in args and Path(args[-1]).suffix.lower()==".mp4" and "encoded-video" in Path(args[-1]).parts
    if not is_video: return local(args)
    source=Path(args[args.index("-i")+1])
    with original_location(source) as location:
        return route_video(args, source, location)


def slots(args, retry_after, full_until=None):
    """Keep the reservation until the caller finishes or abandons this attempt."""
    if full_until is None:
        full_until = {}
    while True:
        try:
            cfg=json.loads((ROOT/"peer.json").read_text())
        except FileNotFoundError:
            if (ROOT/"capacity.lock").exists():
                raise
            cfg={}
        managed=cfg.get("version",1)>=3
        if managed:
            from capacity import reserve
        def claim(key, limit):
            return reserve(ROOT/"capacity.lock",key,limit) if managed else nullcontext(True)

        supported=args[args.index("-c:v")+1] in ("h264","libx264")
        peers=list(cfg.get("peers",[cfg])) if cfg.get("enabled") and supported else []
        local_limit=cfg.get("localLimit",1)
        if local_limit>0:
            # Position is one-based. Old configurations and zero keep local
            # encoding after all computers. A busy Pi yields to the next PC.
            position=cfg.get("localPosition",0)
            peers.insert(position-1 if position else len(peers),None)
        # A legacy plan is a single parallel list, with unchanged local priority.
        solo=set(cfg.get("solo", ())) if managed else set()
        if solo:
            from capacity import elect_solo
            peers.sort(key=lambda peer: ("@local" if peer is None else peer["id"]) in solo)
        can_retry=False
        parallel_full=False
        for peer in peers:
            key="@local" if peer is None else peer.get("id","legacy")
            exclusive=key in solo
            if exclusive and parallel_full and cfg.get("policy")=="outage":
                break
            command=None if peer is None else remote_args(args,peer.get("codec","nvenc"))
            if peer is not None and (not command or retry_after.get(key)==float("inf")):
                continue
            can_retry=True
            if peer is not None and (peer.get("drain") or retry_after.get(key,0)>time.monotonic()):
                continue
            election=elect_solo(ROOT/"solo.lock",key) if exclusive else nullcontext(True)
            with election as selected:
                if selected is None:  # Another solo encoder is still running.
                    continue
                if not selected:  # An election is in progress or all seats are full.
                    break
                limit=local_limit if peer is None else peer.get("limit",1)
                if full_until.get(key,0)<=time.monotonic():
                    with claim(key,limit) as available:
                        if available:
                            yield peer,command
                            if peer is None:
                                return
                            # The attempted peer failed or declined the job.
                            if full_until.get(key,0)<=time.monotonic():
                                continue
                if exclusive:
                    break  # Never spill from a full solo encoder to the next.
                parallel_full=True
        if not can_retry:
            raise RuntimeError("No compatible encoder: local encoding has zero slots")
        time.sleep(1)


def route_video(args, source, location):
    dest=Path(args[-1])
    original_size=file_size(source)
    started=time.monotonic()
    failures=[]
    retry_after={}
    full_until={}
    with closing(slots(args,retry_after,full_until)) as candidates:
        for peer,command in candidates:
            if peer is None:
                reason=failures[-1]["reason"] if failures else "Local"
                return finish_local(args,source,location,started,original_size,failures,reason)
            peer_id=peer.get("id")
            name=peer.get("name","Notebook")
            try:
                reason=encode_peer(peer,command,args,location)
            except Skipped:
                if activity: activity.save_result(ROOT,source.name,name,peer_id,started,original_size,None,"Skipped",failures,location())
                return skip_result(dest)
            except SystemExit:
                if activity: activity.save_result(ROOT,source.name,name,peer_id,started,original_size,None,"Cancelled",failures,location())
                raise
            except (OSError,ValueError,KeyError,subprocess.SubprocessError) as err:
                reason=type(err).__name__
            if reason is None:
                if activity: activity.save_result(ROOT,source.name,name,peer_id,started,original_size,file_size(dest),"Done",failures,location())
                report("Notebook",started,peer.get("codec","nvenc").upper(),peer_id,name,failures)
                return
            if reason=="AtCapacity":
                full_until[peer.get("id","legacy")]=time.monotonic()+3
                continue
            failures[:]=[entry for entry in failures if entry["id"]!=peer_id]
            failures.append({"id":peer_id,"name":name,"reason":reason})
            retry_after[peer.get("id","legacy")]=(time.monotonic()+10 if reason in (
                "Offline","NotAccepting","Draining","TimeoutError","ConnectionRefusedError","ConnectionLost"
            ) else float("inf"))


def finish_local(args,source,location,started,original_size,failures,reason):
    dest=Path(args[-1])
    report("Raspberry",started,reason,None,None,failures)
    if not activity: return subprocess.call([LOCAL,*args])
    attempts=failures or [{"name":"Immich","reason":reason}]
    result="Cancelled"
    try:
        code=local_video(args,source,location)
        result="Done" if code == 0 else "EncoderExit:"+str(code)
        return code if code>=0 else 128-code
    except Skipped:
        result="Skipped"
        return skip_result(dest)
    except OSError as err:
        result=type(err).__name__
        raise
    finally:
        activity.save_result(ROOT,source.name,"Raspberry Pi","@local",started,original_size,
                             file_size(dest) if result=="Done" else None,result,attempts,location())

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
