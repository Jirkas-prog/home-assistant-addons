"""Reconcile unfinished jobs after encoding or a PostgreSQL restart."""
import argparse
import json
import os
import secrets
import selectors
import subprocess
import tempfile
import time
from pathlib import Path

from peer import container, policy, report
from video_probe import PREFIX, SERVICE, snapshot, success_ids
from video_output import outputs, interrupted

ROOT = Path(__file__).resolve().parent
RECEIPT = ROOT / "video-recovery-receipt.json"
POLL = 60
DRAIN_POLL = 15
MAX_DRAIN = 30 * 60
MAX_TOTAL_DRAIN = 2 * 60 * 60
COOLDOWN = 60 * 60
ERRORS = (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError)


def save(receipt):
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, delete=False) as out:
        json.dump(receipt, out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, RECEIPT)
    if hasattr(os, "O_DIRECTORY"):
        fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def run(*cmd):
    return subprocess.check_output(cmd, timeout=12, text=True, stderr=subprocess.PIPE).strip()


def backup_running():
    jobs = json.loads(run("ha", "jobs", "info", "--raw-json"))["data"]["jobs"]
    if not isinstance(jobs, list):
        raise ValueError("Missing backup status")
    return any("backup" in job["name"].lower() and job.get("done") is not True for job in jobs)


def command(immich, operation, token):
    return ["docker", "exec", "-i", "-w", "/app/immich/server", immich, "node",
            "-e", (ROOT / "video-drain.cjs").read_text(), operation, token]


class Drain:
    """The companion restores only its own pause on EOF or missing heartbeats."""
    def __init__(self, immich, token):
        self.process = subprocess.Popen(command(immich, "hold", token), stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)

    def reply(self):
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            if not selector.select(12):
                raise TimeoutError("Video drain handshake")
        return self.process.stdout.readline(32).strip()

    def check(self):
        self.process.stdin.write(b"check\n")
        return self.reply() == b"held"

    def close(self):
        try:
            self.process.stdin.close()
            self.process.wait(timeout=12)
        finally:
            self.process.stdout.close()


def attempt(s, row):
    return (s["pid"], row["id"], row["asset"], row["started"], row["progress"])


def unattended(row):
    # A live router protects its attempt throughout slot waits, health probes,
    # encoder startup, retries and finalization, even with no child process.
    return row["locked"] and not row["matched"] and not row.get("routing")


def idle(s, expected):
    return (s["paused"] and not s["busy"] and not s["unknown"] and bool(expected)
            and all(unattended(r) for r in s["rows"])
            and {attempt(s, r) for r in s["rows"]} == expected)


def verified(immich, s, receipt):
    if s["pid"] == receipt["pid"] or s["unknown"]:
        return False
    old = set(map(tuple, receipt["attempts"]))
    if any((r["id"], r["started"]) in old for r in s["rows"]):
        return False
    events = json.loads(run("docker", "exec", immich, "redis-cli", "--json", "XREVRANGE",
                            PREFIX+"events", "+", str(receipt["at"]), "COUNT", "500"))
    # A new worker with a completed video or an entirely drained queue.
    return (not s["waiting"] and not s["rows"]) or any(
        dict(zip(fields[::2], fields[1::2])).get("event") == "completed" for _, fields in events)


def restart(immich, pid, count):
    # The owned pause prevents intake. Check the process and active count one last
    # time in the same container as s6 before requesting a worker replacement.
    run("docker", "exec", immich, "sh", "-ec",
        'test "$(s6-svstat -o up,wantedup,pid "$1")" = "true true $2"; '
        'test "$(redis-cli --raw HEXISTS immich_bull:videoConversion:meta paused)" = 1; '
        'test "$(redis-cli --raw LLEN immich_bull:videoConversion:active)" = "$3"; '
        'exec s6-svc -r "$1"', "video-guard", SERVICE, str(pid), str(count))


class Watch:
    def __init__(self, immich, receipt):
        self.immich = immich
        self.receipt = receipt
        self.previous = None
        self.tracked = {}
        self.drain = None
        self.expected = set()
        self.blocked_until = 0

    def release(self):
        if self.drain:
            drain, self.drain = self.drain, None
            drain.close()
        if "owner" in self.receipt:
            result = run(*command(self.immich, "cleanup", self.receipt["owner"]))
            if result not in ("released", "lost"):
                raise ValueError("Queue release needs review")
            self.receipt.pop("owner")
            save(self.receipt)
        self.expected.clear()

    def observe(self, s, now):
        if self.previous is None or not 0 <= now-self.previous <= 2.5*POLL:
            self.tracked.clear()
        self.previous = now
        absent = {attempt(s, r):r for r in s["rows"] if unattended(r)}
        # Keep evidence only while this exact attempt stays unchanged. A lost
        # connection, fresh lock alone or the age of a long video is not proof.
        self.tracked = {k:self.tracked.get(k, {"since":now,"proof":False,"next":now})
                        for k in absent}
        # While an output supplies evidence, revalidate it below instead of
        # repeatedly scanning old logs and resetting a valid observation.
        check = [absent[k] for k,v in self.tracked.items()
                 if not v["proof"] and not v.get("file") and not v.get("db") and now >= v["next"]]
        if check:
            proven = success_ids(self.immich, check)
            for row in check:
                observation = self.tracked[attempt(s, row)]
                observation["next"] = now+300
                if row["id"] in proven:
                    observation.update(proof=True, since=now)
        # A rotated log can be replaced only by independent evidence. Recheck
        # the file every sample and start the timer over on any file change.
        files = [absent[k] for k,v in self.tracked.items() if not v["proof"] and
                 int(time.time()*1000) - absent[k]["started"] >= 60000]
        evidence = outputs(self.immich, files) if files else {}
        # A database restart can strand jobs before the encoder even starts.
        # Require a narrow start window and stable, readable source metadata.
        candidates = [r for r in files if r["id"] not in evidence]
        database = interrupted(self.immich, candidates) if candidates else {}
        for key, entry in self.tracked.items():
            fingerprint = evidence.get(key[1])
            source = database.get(key[1])
            if entry.get("file") != fingerprint or entry.get("db") != source:
                entry.update(file=fingerprint, db=source, since=now)
        return {k:int(now-v["since"]) for k,v in self.tracked.items()
                if v["proof"] or v.get("file") or v.get("db")}

    def recover(self, s, ready, setting, now):
        if not self.drain:
            if s["paused"] or s["unknown"] or backup_running():
                return "paused" if s["paused"] else "video-busy" if s["unknown"] else "backup-running"
            # A partial diagnosis cannot pass idle(). Keep dispatching work
            # instead of repeatedly holding the queue for the entire drain.
            if any(not r["matched"] and not r.get("routing") and attempt(s, r) not in ready
                   for r in s["rows"]):
                return "awaiting-evidence"
            if policy("video") != setting:
                return "changed"
            self.expected = set(ready)
            self.deadline = now + MAX_DRAIN
            self.hard_deadline = now + MAX_TOTAL_DRAIN
            self.remaining = len(s["rows"])
            self.receipt["owner"] = secrets.token_hex(16)
            save(self.receipt)
            self.drain = Drain(self.immich, self.receipt["owner"])
            if self.drain.reply() != b"held":
                return "changed"
            return "draining"
        if (not self.expected.issubset(ready) or not s["paused"] or s["unknown"]
                or not self.drain.check()):
            return "changed"
        # Only a net decrease during our own pause earns more time.
        if len(s["rows"]) < self.remaining:
            self.remaining = len(s["rows"])
            self.deadline = min(now + MAX_DRAIN, self.hard_deadline)
        if now >= self.deadline:
            self.blocked_until = now+COOLDOWN
            return "cooldown"
        if backup_running():
            return "backup-running"
        # A second locked attempt may reach its own threshold while we wait.
        self.expected.update(ready)
        if not idle(s, self.expected):
            return "draining"
        fresh = snapshot(self.immich)
        if (not idle(fresh, self.expected) or policy("video") != setting
                or backup_running() or not self.drain.check()):
            return "changed"
        self.receipt.update(at=int(time.time()*1000), pid=s["pid"],
                            attempts=sorted([[k[1],k[3]] for k in self.expected]))
        save(self.receipt)
        print("Recovering stalled video attempts", self.receipt["attempts"], flush=True)
        restart(self.immich, s["pid"], len(self.expected))
        # Never resume into the old worker during its graceful shutdown. A
        # bounded wait still restores intake if s6 fails to replace the worker.
        for _ in range(12):
            time.sleep(2)
            state = run("docker","exec",self.immich,"s6-svstat","-o","up,wantedup,pid",SERVICE).split()
            if state[:2]==["true","true"] and int(state[2]) != s["pid"]:
                break
        return "verifying"

    def decide(self, s, setting, now, proven):
        receipt = self.receipt
        ms = int(time.time()*1000)
        if receipt.get("at", 0) > receipt.get("verified_at", 0):
            if verified(self.immich, s, receipt):
                receipt["verified_at"] = ms
                save(receipt)
                return "recovered"
            return "check-worker" if ms-receipt["at"]>=900000 else "verifying"
        if not setting["enabled"]:
            return "monitor-only"
        if s["paused"] and not self.drain:
            return "paused"
        ready = {k for k,seconds in proven.items() if seconds >= setting["minutes"]*60}
        if self.drain and not self.expected.issubset(ready):
            return "changed"
        if not ready:
            return "observing" if proven else "normal"
        if now<self.blocked_until or ms-receipt.get("at",0) < COOLDOWN*1000:
            return "cooldown"
        return self.recover(s, ready, setting, now)

    def tick(self):
        if not self.drain and "owner" in self.receipt:
            self.release()  # Repair an interrupted hold, including a container restart.
        setting = policy("video")
        if not 1<=setting["minutes"]<=120:
            raise ValueError("Invalid observation period")
        s = snapshot(self.immich)
        now = time.monotonic()
        if s["paused"] and not self.drain:
            self.tracked.clear()
            proven = {}
        else:
            proven = self.observe(s, now)
        state = self.decide(s, setting, now, proven)
        if state != "draining":
            self.release()
        result = stats(s, proven)
        result["via_output"] = sum(bool(self.tracked[k].get("file")) for k in proven)
        result["via_database"] = sum(bool(self.tracked[k].get("db")) for k in proven)
        result.update(state=state, mode="on" if setting["enabled"] else "off", minutes=setting["minutes"],
                      last_attempt=self.receipt.get("at"), verified_at=self.receipt.get("verified_at"),
                      poll_seconds=DRAIN_POLL if self.drain else POLL)
        report("video", result)
        return result

    def reset(self):
        self.tracked.clear()
        self.release()


def stats(s, proven):
    return dict(active=len(s["rows"])+s["unknown"], unknown=s["unknown"], waiting=s["waiting"],
                matched=sum(r["matched"] for r in s["rows"]), paused=s["paused"], worker=s["pid"],
                routing=sum(bool(r.get("routing")) for r in s["rows"]),
                suspects=len(proven), jobs=",".join(sorted(k[1] for k in proven)),
                observed_seconds=max(proven.values(), default=0))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inspect",action="store_true")
    parser.add_argument("--test-drain",action="store_true")
    args = parser.parse_args()
    if args.test_drain:
        print(run(*command(container("_immich"), "test", secrets.token_hex(16))))
        return
    if args.inspect:
        immich = container("_immich")
        s = snapshot(immich)
        print(json.dumps(dict(stats(s, Watch(immich, {}).observe(s, time.monotonic())),
                              backup=backup_running(), busy=s["busy"])))
        return
    import fcntl
    with open("/tmp/immich-video-recovery.lock","w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        watch = None
        while True:
            try:
                if watch is None:
                    watch = Watch(container("_immich"), json.loads(RECEIPT.read_text()) if RECEIPT.exists() else {})
                state = watch.tick()
                time.sleep(state["poll_seconds"])
            except ERRORS as err:
                print("Video guard:", type(err).__name__, flush=True)
                try:
                    if watch:
                        watch.reset()
                    report("video", dict(state="probe-error", error=type(err).__name__, poll_seconds=POLL))
                except ERRORS as failure:
                    print("Video guard recovery:", type(failure).__name__, flush=True)
                time.sleep(POLL)


if __name__=="__main__":
    main()
