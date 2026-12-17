#!/usr/bin/env python3
"""FFMPEG_PATH entry point. All unsupported operations go straight to local FFmpeg."""
import json
import math
import threading
import os
import re
import signal
import socket
import stat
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
        # A thread option after -i controls the encoder only. Automatic software
        # decoding otherwise keeps many 4K HEVC frames per parallel VA-API job.
        index = converted.index("-i")
        for i in range(index):
            if re.fullmatch(r"-threads(?::v(?::0)?)?", converted[i]):
                converted[i+1] = "1"
                break
        else:
            converted[index:index] = ["-threads", "1"]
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


def media_status(source, dest):
    """Only call a file missing when its parent is still accessible."""
    try:
        info = source.stat()
    except FileNotFoundError:
        try:
            if source.parent.is_dir() and not source.is_symlink():
                return None, "SourceMissing"
        except OSError:
            pass
        return None, "SourceUnavailable"
    except OSError:
        return None, "SourceUnavailable"
    if not stat.S_ISREG(info.st_mode):
        return None, "SourceUnavailable"
    try:
        if dest.parent.is_dir():
            return info.st_size, None
    except OSError:
        pass
    return info.st_size, "DestinationUnavailable"


def io_reason(err, source, dest):
    path = Path(err.filename) if err.filename else None
    if isinstance(err, FileNotFoundError):
        if path == ROOT / "client":
            return "ClientMissing"
        if path == Path(LOCAL):
            return "LocalEncoderMissing"
    _, problem = media_status(source, dest)
    if problem:
        return problem
    if path == source:
        return "SourceUnavailable"
    if path and (path == dest or dest.parent in path.parents):
        return "DestinationUnavailable"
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


class EncoderFailure(str):
    """Keep the original routing reason while attaching a safe diagnostic code."""
    def __new__(cls, reason, detail):
        value = super().__new__(cls, reason)
        value.detail = detail
        return value


# Earlier, specific diagnoses take precedence over FFmpeg's generic final errors.
_DIAGNOSTICS = (
    ("Authentication", (b"authentication failed", b"auth failed", b"invalid auth", b"unauthorized",
                        b"authentication error", b"invalid signature")),
    ("Capacity", (b"at capacity", b"too many concurrent", b"no free slot", b"server busy",
                  b"too many sessions", b"maximum number of sessions", b"too many requests")),
    ("OutOfMemory", (b"out of memory", b"cannot allocate memory", b"out_of_memory")),
    ("Refused", (b"connection refused",)),
    ("Timeout", (b"timed out", b"i/o timeout", b"deadline exceeded", b"connection timeout")),
    ("ConnectionLost", (b"connection reset", b"connection closed", b"unexpected eof",
                        b"broken pipe", b"network is unreachable", b"no route to host")),
    ("VaapiDevice", (b"no va display", b"failed to initialise vaapi", b"failed to initialize vaapi",
                     b"failed to open vaapi", b"failed to create a vaapi", b"libva error",
                     b"cannot open /dev/dri", b"failed to open /dev/dri", b"vaapi_device: permission denied")),
    ("InputOutput", (b"input/output error", b"no space left on device", b"read-only file system",
                     b"permission denied", b"no such file or directory")),
    ("InvalidInput", (b"invalid data found", b"moov atom not found", b"error opening input",
                      b"invalid nal unit", b"error while decoding", b"could not find codec parameters")),
    ("UnsupportedFormat", (b"unsupported format", b"unsupported pixel format", b"unsupported codec",
                           b"not supported by the device", b"no usable encoding", b"unknown encoder",
                           b"unknown decoder", b"incompatible pixel format", b"not divisible by 2")),
    ("FilterFailed", (b"error reinitializing filters", b"error initializing filter", b"error applying filters",
                      b"failed to inject frame", b"failed to configure output pad", b"no such filter",
                      b"impossible to convert between the formats")),
    ("EncoderInit", (b"error while opening encoder", b"error initializing output stream",
                     b"error opening encoder", b"could not open encoder", b"no capable devices",
                     b"device creation failed", b"cannot load libcuda", b"failed to open encode session")),
    ("EncoderFailed", (b"error submitting video frame", b"error encoding", b"encoder failed",
                       b"conversion failed", b"error sending frames to consumers")),
)
_PROGRESS_LINE = re.compile(
    rb"(?:(?:frame|fps|stream_\d+_\d+_q|bitrate|total_size|out_time(?:_us|_ms)?|dup_frames|drop_frames|speed)"
    rb"=(?:N/A| *-?[0-9:.]+(?:kbits/s|x)?)|progress=(?:continue|end))\r?")


def _notify(stream, data):
    # Small, best-effort writes only. A stalled Immich log reader must never
    # stop us draining either subprocess pipe or block cancellation.
    import select
    try:
        fd = stream.fileno()
        if select.select([], [fd], [], 0)[1]:
            os.write(fd, data)
    except (AttributeError, OSError, ValueError):
        pass


class Progress:
    def __init__(self, args):
        self.position = 0.
        self.frames = 0
        self.written = 0
        self.ended = False
        self.reader = None
        self.error_reader = None
        self.diagnosis = len(_DIAGNOSTICS)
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

    def start(self, process, remote=False):
        if self.stream and not (remote and self.stream == "stderr"):
            self.reader = threading.Thread(target=self.read,
                                           args=(getattr(process, self.stream), remote, False), daemon=True)
            self.reader.start()
        if remote:
            # One reader owns stderr even when FFmpeg multiplexes -progress pipe:2.
            self.error_reader = threading.Thread(target=self.read, args=(process.stderr, True, True), daemon=True)
            self.error_reader.start()

    def read(self, stream, remote=False, diagnostic=False):
        partial = b""
        overlap = b""
        with stream:
            while chunk := stream.read1(8192):
                if diagnostic:
                    block = overlap + chunk.lower()
                    overlap = block[-96:]
                    for index, (_, patterns) in enumerate(_DIAGNOSTICS[:self.diagnosis]):
                        if any(pattern in block for pattern in patterns):
                            self.diagnosis = index
                            break
                    if self.stream != "stderr":
                        continue
                if self.forward and not remote:
                    try:
                        self.forward.write(chunk)
                        self.forward.flush()
                    except OSError:
                        self.forward = None
                lines = (partial + chunk).split(b"\n")
                partial = lines.pop()[-256:]
                for line in lines:
                    if remote and self.forward and len(line) <= 256 and _PROGRESS_LINE.fullmatch(line):
                        _notify(self.forward, line + b"\n")
                    if line.rstrip() == b"progress=end":
                        self.ended = True
                    elif line.startswith(b"total_size="):
                        try:
                            self.written = max(self.written, int(line[11:]))
                        except ValueError:
                            pass
                    elif line.startswith(b"frame="):
                        try:
                            self.frames = max(self.frames, int(line[6:]))
                        except ValueError:
                            pass
                    if line.startswith(b"out_time_us="):
                        try:
                            self.position = max(self.position, int(line[12:]) / 1_000_000)
                        except (ValueError, OverflowError):
                            pass

    def failure(self, reason):
        if self.error_reader:
            self.error_reader.join(timeout=2)
        detail = reason if reason in ("InvalidOutput", "ConnectionLost", "TransferStalled") else "NoDiagnostic"
        if self.diagnosis < len(_DIAGNOSTICS) and reason not in ("ConnectionLost", "TransferStalled"):
            detail = _DIAGNOSTICS[self.diagnosis][0]
        _notify(sys.stderr, f"Immich Expander: {reason} ({detail})\n".encode())
        return EncoderFailure(reason, detail)


class TransferHealth:
    """Treat progress on the actual job as stronger evidence than a new TCP connection."""
    def __init__(self, address, timeout):
        self.address = address
        self.timeout = timeout
        self.position = self.size = self.frames = self.missed = 0

    def advanced(self, progress, stage):
        position = progress.position
        size = file_size(stage) or 0
        frames = getattr(progress, "frames", 0)
        moved = position > self.position or size > self.size or frames > self.frames
        self.frames = max(self.frames, frames)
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


def file_id(info):
    return info.st_dev, info.st_ino


def transfer_sample(process, paths, identities, progress, proc=Path("/proc")):
    """Track every actual open of both files, not just the inherited descriptors.

    The Go client reopens /proc/self/fd/N. The new descriptors can advance
    while the inherited pair stays at zero. Socket keepalives are not media IO.
    """
    if process.poll() is not None or progress.ended:
        return None
    source, stage = (p.stat() for p in paths)
    observed = file_id(source), file_id(stage)
    if (observed[0] != identities[0] or (identities[1] is not None and observed[1] != identities[1])
            or observed[0] == observed[1] or not source.st_size or not source.st_nlink or not stage.st_nlink):
        return None
    directory = proc / str(process.pid)
    # A stopped, traced or uninterruptible process is not proof of a stalled encode.
    if (directory / "stat").read_text().rsplit(") ", 1)[-1].partition(" ")[0] not in ("S", "R"):
        return None
    offsets = []
    for fd in (directory / "fd").iterdir():
        identity = file_id(fd.stat())
        if identity not in observed:
            continue
        info = (directory / "fdinfo" / fd.name).read_text()
        match = re.search(r"^pos:\s*(\d+)$", info, re.M)
        if not match or file_id(fd.stat()) != identity:
            return None
        offsets.append((observed.index(identity), int(fd.name), int(match[1])))
    read_input = any(k == 0 and (pos > 0 or progress.frames or progress.position) for k, _, pos in offsets)
    if not read_input or not any(k == 1 for k, _, _ in offsets):
        return None
    if process.poll() is not None or progress.ended:
        return None
    # Faststart can seek back and rewrite an existing MP4 without increasing its size.
    return (observed, tuple(sorted(offsets)), source.st_size, source.st_mtime_ns,
            stage.st_size, stage.st_mtime_ns, progress.frames, progress.position, progress.written)


def alternative_available(args, excluded):
    # Closing another handle to capacity.lock in this process would release
    # its POSIX locks. Probe the real scheduler once in an isolated process.
    result = subprocess.run([sys.executable, "-B", __file__, "--probe-alternative"],
                            input=json.dumps([args, sorted(excluded)]).encode(),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=14)
    return result.returncode == 0


class TransferGuard:
    """Track one attempt for its entire encode, up to FFmpeg's end marker."""
    def __init__(self, peer, paths, identities, excluded):
        self.peer = peer
        self.paths = paths
        self.identities = identities
        self.excluded = set(excluded) | {peer["id"] if peer else "@local"}
        self.previous = None
        self.waiting = None

    def status(self):
        if self.peer is None:
            return "ready"
        reading = monitor.poll(self.peer)
        if (reading.get("state") != "connected" or reading.get("localDrain")
                or reading.get("remoteDrain")):
            return None
        if reading.get("ready") is True:
            return "ready"
        # A full PC can keep accumulating evidence but cannot trigger recovery.
        if reading.get("jobs", 0) >= self.peer.get("limit", 1):
            return "full"
        return None

    def stalled(self, process, progress, args):
        self.waiting = None
        previous, self.previous = self.previous, None
        try:
            now = time.monotonic()
            raw = (ROOT / "peer.json").read_bytes()
            cfg = json.loads(raw)
            policy = cfg.get("videoGuard", {})
            minutes = policy.get("minutes")
            if (policy.get("enabled") is not True or policy.get("retryStalled") is not True
                    or type(minutes) is not int or minutes <= 0 or cfg.get("version") != 3
                    or not cfg.get("enabled") or not cfg.get("peers")):
                return False
            if self.peer is None:
                if not cfg.get("localLimit", 1):
                    return False
            elif self.peer not in cfg["peers"] or self.peer.get("drain"):
                return False
            sample = transfer_sample(process, self.paths, self.identities, progress)
            if sample is None:
                return False
            evidence = raw, sample
            if previous != evidence or not 0 <= now - self.last <= 40:
                self.since = now
                self.previous, self.last = evidence, now
                return False  # Healthy movement needs no extra PC connection.
            status = self.status()
            if not status or time.monotonic() - now > 15:
                return False
            self.previous, self.last = evidence, now
            if now - self.since < max(5, minutes) * 60:
                return False
            local = cfg.get("localLimit", 1) and "@local" not in self.excluded
            remote = any(p["id"] not in self.excluded and not p.get("drain") for p in cfg["peers"])
            if not (local or remote):
                return False
            if status != "ready":
                self.waiting = "VerifyEncoder"
                return False
            if not alternative_available(args, self.excluded):
                self.waiting = "NeedAlternative"
                return False
            self.previous = None
            # Recheck the live plan and every descriptor after both network
            # probes. A policy edit, pause or single new byte cancels recovery.
            return (self.status() == "ready" and (ROOT / "peer.json").read_bytes() == raw
                    and transfer_sample(process, self.paths, self.identities, progress) == sample
                    and time.monotonic() - now <= 40)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError):
            self.previous = None
            return False


def poll_encoder(peer):
    status = monitor.poll(peer)
    if activity and hasattr(activity, "mark_offline"):
        if status["state"] == "offline":
            activity.mark_offline(ROOT, peer)
        elif status["state"] == "connected":
            activity.clear_offline(ROOT, peer)
    return status


def encode_peer(peer, translated, args, location, excluded=(), waiting=None):
    if peer.get("drain"):
        return "Draining"
    legacy = not activity
    if activity:
        status = poll_encoder(peer)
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
    if waiting:
        waiting.clear()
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
            guard = None
            if not legacy and peer.get("id") and sys.platform == "linux":
                guard = TransferGuard(peer, (source, stage), tuple(file_id(os.fstat(fd)) for fd in fds), excluded)
            env.update(VIDEO_TUNNEL_INPUT_FD=str(fds[0]),VIDEO_TUNNEL_OUTPUT_FD=str(fds[1]))
            pipes={progress.stream:subprocess.PIPE} if progress.stream else {}
            pipes["stderr"]=subprocess.PIPE
            process=subprocess.Popen([ROOT/"client",*argv],env=env,pass_fds=fds,**pipes)
        progress.start(process, remote=True)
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
                failure = None
                if health.disconnected(progress, stage):
                    failure = "ConnectionLost"
                elif guard:
                    if guard.stalled(process, progress, args):
                        failure = "TransferStalled"
                    elif recording:
                        recording.handoff(guard.waiting)
                if failure:
                    check_skip(recording)
                    code = process.poll()
                    if code is not None:
                        break
                    if progress.ended and failure == "TransferStalled":
                        continue
                    process.kill()
                    process.wait()
                    return progress.failure(failure)
        check_skip(recording, finish=True)
        if code!=0: return progress.failure("EncoderExit:"+str(code))
        if stage.stat().st_size>32:
            with stage.open("rb") as stream:
                valid=stream.read(8)[4:]==b"ftyp"
            if valid:
                os.replace(stage,dest)
                outcome="done"
                return None
        return progress.failure("InvalidOutput")
    finally:
        if process and process.poll() is None:
            process.kill()
            process.wait()
        if progress and progress.reader: progress.reader.join(timeout=2)
        if progress and progress.error_reader: progress.error_reader.join(timeout=2)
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

class LocalTransferStalled(Exception):
    """Unwind the temporary directory and local slot before selecting a PC."""


def local_video(args, recording_source, location, excluded=()):
    dest = Path(args[-1])
    if "-n" in args and dest.exists():
        return 1
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".video-tunnel-") as tmp:
        staged = Path(tmp) / "output.mp4"
        return local_staged([*args[:-1], str(staged)], recording_source, location, dest, excluded)


def local_staged(args, recording_source, location, dest, excluded=()):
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
        guard = None
        if sys.platform == "linux" and progress.stream:
            # FFmpeg creates its own staging file. Its identity is included in
            # each observation, so replacing it restarts the entire interval.
            guard = TransferGuard(None, (recording_source, Path(args[-1])),
                                  (file_id(recording_source.stat()), None), excluded)
        next_check = time.monotonic() + 15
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
                if guard and time.monotonic() >= next_check:
                    next_check = time.monotonic() + 15
                    if guard.stalled(process, progress, [*args[:-1], str(dest)]):
                        check_skip(rec)
                        if process.poll() is None and not progress.ended:
                            raise LocalTransferStalled()
                    else:
                        rec.handoff(guard.waiting)
        check_skip(rec, finish=True)
        if code == 0:
            # Count a local conversion only once the final MP4 is in place.
            os.replace(args[-1], dest)
            outcome = "done"
        else:
            outcome = "failed"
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


# The Linux service can take 15 s to restart. Don't burn the one extra
# encoding attempt during that interval. Busy/offline probes are not attempts.
ENCODER_RETRY_SECONDS = 20
MEDIA_RECHECK_SECONDS = 15


class RoutingUnavailable(RuntimeError):
    def __init__(self, message, reason=None):
        super().__init__(message)
        self.reason = reason or message


def slots(args, retry_after, full_until=None, waiting=None, failures=None, source=None, once=False):
    """Keep the reservation until the caller finishes or abandons this attempt."""
    if full_until is None:
        full_until = {}
    if failures is None:
        failures = []
    # Waiting for capacity is not an encoding failure. Keep the same job
    # while an eligible encoder can return, re-reading the plan every pass.
    next_check = time.monotonic() + MEDIA_RECHECK_SECONDS
    def check_media():
        _, problem = media_status(source, Path(args[-1]))
        if problem:
            raise RoutingUnavailable(problem)
        return time.monotonic() + MEDIA_RECHECK_SECONDS

    recheck_on_admission = False
    while True:
        if source is not None and time.monotonic() >= next_check:
            next_check = check_media()
            recheck_on_admission = False
        try:
            cfg=json.loads((ROOT/"peer.json").read_text())
        except FileNotFoundError:
            if (ROOT/"capacity.lock").exists():
                raise
            cfg={}
        managed=cfg.get("version",1)>=3
        policy = cfg.get("videoGuard") or {}
        if (managed and not once and waiting and policy.get("enabled") is True
                and not any(f.get("tries") for f in failures)
                and policy.get("retryStalled") is True and waiting.give_priority()):
            waiting.update("RecoveryPriority", failures)
            recheck_on_admission = True
            time.sleep(1)
            continue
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
        reload_plan=False
        blocked, target = "AtCapacity", None
        for peer in peers:
            key="@local" if peer is None else peer.get("id","legacy")
            exclusive=key in solo
            if exclusive and parallel_full and cfg.get("policy")=="outage":
                blocked, target = "OutageOnly", None
                break
            command=None if peer is None else remote_args(args,peer.get("codec","nvenc"))
            if retry_after.get(key)==math.inf or (peer is not None and not command):
                continue
            can_retry=True
            if peer is not None and peer.get("drain"):
                if not any(item["id"] == key for item in failures):
                    failures.append(dict(id=key, name=peer.get("name", "Computer"), reason="Draining"))
                if not parallel_full:
                    blocked, target = "Draining", key
                continue
            if peer is not None and retry_after.get(key,0)>time.monotonic():
                if parallel_full:
                    continue
                last = next((f["reason"] for f in failures if f["id"]==key), None)
                blocked = last if last in ("Offline","NotAccepting","Draining") else "Retrying"
                target = key
                continue
            # Skip a recently unreachable PC before taking any reservation.
            # This is not a full parallel device: outage fallback is allowed.
            if (peer is not None and activity and hasattr(activity, "offline_seconds")
                    and activity.offline_seconds(ROOT, peer) > 0):
                if not parallel_full:
                    blocked, target = "Offline", key
                continue
            election=elect_solo(ROOT/"solo.lock",key) if exclusive else nullcontext(True)
            with election as selected:
                if selected is None:  # Another solo encoder is still running.
                    blocked, target = "SoloBusy", None
                    continue
                if not selected:  # An election is in progress or all seats are full.
                    blocked, target = "SoloBusy", None
                    break
                limit=local_limit if peer is None else peer.get("limit",1)
                if full_until.get(key,0)<=time.monotonic():
                    with claim(key,limit) as available:
                        if available:
                            # The source can disappear during a wait shorter than
                            # the periodic check or while another device is probed.
                            if source is not None and recheck_on_admission:
                                next_check = check_media()
                            if waiting and peer is None:
                                waiting.clear()
                            previous = failures[-1] if failures else None
                            yield peer,command
                            recheck_on_admission = True
                            if retry_after.get(key) == math.inf:
                                # Drop exhausted devices immediately. A verified
                                # handoff also belongs to the current plan.
                                reload_plan = True
                                break
                            if peer is None:
                                return
                            # The attempted peer failed or declined the job.
                            if full_until.get(key,0)<=time.monotonic():
                                if failures and failures[-1] is not previous and not parallel_full:
                                    target = key
                                    reason = failures[-1]["reason"]
                                    blocked = reason if reason in PROBE_ERRORS else "Retrying"
                                continue
                # Show what will unblock the job. Keep the offline PC in the
                # diagnostic list instead of showing it as the selected target.
                blocked, target = "AtCapacity", key
                if exclusive:
                    break  # Never spill from a full solo encoder to the next.
                parallel_full=True
        if reload_plan:
            continue
        if once:
            return
        if not can_retry:
            raise RoutingUnavailable("No compatible encoder: local encoding has zero slots",
                                     failures[-1]["reason"] if failures else "Unsupported")
        if waiting:
            waiting.update(blocked, failures, target)
        recheck_on_admission = True
        time.sleep(1)


def probe_alternative(args, excluded):
    """Test one pass with the same priority, solo election and capacity locks."""
    full = {}
    with closing(slots(args, dict.fromkeys(excluded, math.inf), full, once=True)) as candidates:
        for peer, _ in candidates:
            if peer is None:
                return os.path.isfile(LOCAL) and os.access(LOCAL, os.X_OK)
            status = poll_encoder(peer)
            if status["state"] != "connected":
                continue
            jobs = status["jobs"]
            if jobs >= peer.get("limit", 1) or (jobs and not status["ready"]):
                full[peer["id"]] = time.monotonic() + 3
            elif status["ready"] is True and not status.get("localDrain") and not status.get("remoteDrain"):
                return True
    return False


PROBE_ERRORS = {"Offline", "NotAccepting", "Draining", "TimeoutError",
                "ConnectionRefusedError", "ConnectionResetError", "ConnectionAbortedError"}


def route_video(args, source, location):
    dest=Path(args[-1])
    original_size, problem = media_status(source, dest)
    started=time.monotonic()
    failures=[]
    retry_after={}
    full_until={}
    attempts={}
    def failed(result):
        if activity:
            activity.save_result(ROOT,source.name,"Immich Expander",None,started,
                                 original_size,None,result,failures,location())
        report("Immich Expander",started,result,attempts=failures)
        print("Immich Expander:",result,file=sys.stderr)
        # Release this job to Immich's normal retry policy. No lock or queue edits.
        return 75

    if problem:
        return failed(problem)
    status = activity.Waiting(ROOT, source.name) if activity and hasattr(activity, "Waiting") else nullcontext()
    with status as waiting, closing(slots(args,retry_after,full_until,waiting,failures,source)) as candidates:
        while True:
            try:
                peer,command = next(candidates)
            except RoutingUnavailable as error:
                return failed(error.reason)
            excluded = {key for key, until in retry_after.items() if until == math.inf}
            if peer is None:
                reason=failures[-1]["reason"] if failures else "Local"
                try:
                    return finish_local(args,source,location,started,original_size,failures,reason,excluded)
                except LocalTransferStalled:
                    retry_after["@local"] = math.inf
                    failures.append(dict(id="@local", name="Raspberry Pi", reason="TransferStalled",
                                         detail="TransferStalled", tries=1))
                    continue
            peer_id=peer.get("id","legacy")
            name=peer.get("name","Notebook")
            try:
                reason=encode_peer(peer,command,args,location,excluded,waiting)
            except Skipped:
                if activity: activity.save_result(ROOT,source.name,name,peer_id,started,original_size,None,"Skipped",failures,location())
                return skip_result(dest)
            except SystemExit:
                if activity: activity.save_result(ROOT,source.name,name,peer_id,started,original_size,None,"Cancelled",failures,location())
                raise
            except (OSError,ValueError,KeyError,subprocess.SubprocessError) as err:
                if isinstance(err, OSError):
                    problem = io_reason(err, source, dest)
                    if problem:
                        return failed(problem)
                reason=type(err).__name__
            if reason is None:
                if activity: activity.save_result(ROOT,source.name,name,peer_id,started,original_size,file_size(dest),"Done",failures,location())
                report("Notebook",started,peer.get("codec","nvenc").upper(),peer_id,name,failures)
                return
            if reason=="AtCapacity":
                full_until[peer_id]=time.monotonic()+3
                continue
            entry = {"id":peer_id,"name":name,"reason":str(reason)}
            if reason in PROBE_ERRORS:
                retry_after[peer_id] = time.monotonic()+10
                # A failed health probe must not erase the actual encoder error.
                if peer_id in attempts:
                    continue
            elif reason == "TransferStalled":
                # Never repeat a stalled transfer on the same PC for this job.
                entry.update(tries=attempts.get(peer_id, 0) + 1, detail=reason)
                retry_after[peer_id] = math.inf
            elif reason.startswith("EncoderExit:") or reason in ("ConnectionLost","InvalidOutput"):
                attempts[peer_id] = attempts.get(peer_id,0)+1
                entry.update(tries=attempts[peer_id], detail=getattr(reason,"detail","NoDiagnostic"))
                retry_after[peer_id] = (time.monotonic()+ENCODER_RETRY_SECONDS
                                        if attempts[peer_id]<2 else math.inf)
            else:
                retry_after[peer_id] = math.inf
            failures[:]=[item for item in failures if item["id"]!=peer_id]
            failures.append(entry)


def finish_local(args,source,location,started,original_size,failures,reason,excluded=()):
    dest=Path(args[-1])
    report("Raspberry",started,reason,None,None,failures)
    if not activity: return subprocess.call([LOCAL,*args])
    attempts=failures or [{"name":"Immich","reason":reason}]
    result="Cancelled"
    try:
        code=local_video(args,source,location,excluded)
        result="Done" if code == 0 else (media_status(source, dest)[1] or "EncoderExit:"+str(code))
        return code if code>=0 else 128-code
    except LocalTransferStalled:
        result = None  # The next attempt publishes a single combined history entry.
        raise
    except Skipped:
        result="Skipped"
        return skip_result(dest)
    except OSError as err:
        problem = io_reason(err, source, dest)
        result = problem or type(err).__name__
        report("Raspberry", started, result, attempts=failures)
        if problem:
            return 75
        raise
    finally:
        if result is not None:
            activity.save_result(ROOT,source.name,"Raspberry Pi","@local",started,original_size,
                                 file_size(dest) if result=="Done" else None,result,attempts,location())

if __name__ == "__main__":
    if sys.argv[1:] == ["--probe-alternative"]:
        sys.exit(0 if probe_alternative(*json.load(sys.stdin)) else 1)
    sys.exit(main(sys.argv[1:]))
