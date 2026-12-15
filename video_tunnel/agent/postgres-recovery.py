"""Recover the Immich thumbnail worker after a PostgreSQL restart on this HA installation."""
import argparse
import json
import os
import subprocess
import tempfile
import time
import uuid
import urllib.request
from pathlib import Path

from peer import container, policy, report

PG = IMMICH = None
SERVICE = "/run/service/svc-microservices"
ROOT = Path(__file__).resolve().parent
RECEIPT = ROOT / "postgres-recovery-receipt.json"
STATUS = Path("/tmp/immich-postgres-recovery.status")
POLL = 60
QUIET = 15 * 60
GRACE_MS = 90_000
SQL = """SELECT floor(extract(epoch from pg_postmaster_start_time())*1000)::bigint,
(value->'job'->'thumbnailGeneration'->>'concurrency')::int
FROM system_metadata WHERE key='system-config'"""
# One atomic read of the queue, including each attempt's identity and progress.
LUA = """
local k,v=KEYS[1],KEYS[2]
local active=redis.call('LRANGE',k..'active',0,128)
local jobs={}
for _,id in ipairs(active) do
  local h=redis.call('HMGET',k..id,'name','processedOn','data','progress')
  jobs[#jobs+1]={id,h[1],h[2],h[3],h[4],redis.call('PTTL',k..id..':lock')}
end
return {redis.call('HEXISTS',k..'meta','paused'),redis.call('LLEN',k..'wait')+redis.call('ZCARD',k..'prioritized'),jobs,
redis.call('LLEN',v..'active'),redis.call('HEXISTS',v..'meta','paused'),redis.call('LLEN',v..'wait')+redis.call('ZCARD',v..'prioritized')}
"""

def run(*command, timeout=10):
    result = subprocess.run(command, capture_output=True, timeout=timeout, check=True, text=True)
    return result.stdout.strip()

def psql(query):
    return run("docker","exec",PG,"psql","-XqAt","-v","ON_ERROR_STOP=1","-U","postgres","-d","immich","-c",query)

def redis(*args):
    return json.loads(run("docker","exec",IMMICH,"redis-cli","--json",*args))

def snapshot():
    epoch, limit = psql(SQL).split("|")
    up, wanted, pid = run("docker","exec",IMMICH,"s6-svstat","-o","up,wantedup,pid",SERVICE).split()
    paused, waiting, rows, videos, video_paused, video_wait = redis("EVAL_RO",LUA,"2","immich_bull:thumbnailGeneration:","immich_bull:videoConversion:")
    return dict(epoch=int(epoch),limit=int(limit or 0),pid=int(pid),up=(up==wanted=="true"),
                paused=bool(paused),waiting=waiting,rows=rows,video_busy=bool(videos or (video_wait and not video_paused)))

def signature(s):
    if not s["up"] or s["paused"] or not s["waiting"] or not s["rows"] or (s["limit"] and len(s["rows"])!=s["limit"]):
        return None
    attempts=[]
    for job,name,started,data,progress,ttl in s["rows"]:
        if name!="AssetGenerateThumbnails" or not started or int(started)>s["epoch"]+GRACE_MS or ttl<=0:
            return None
        asset=str(uuid.UUID(json.loads(data)["id"]))
        attempts.append((job,started,asset,progress))
    return (s["epoch"],s["pid"],tuple(sorted(attempts)))

class Watch:
    def __init__(self):
        self.reset()

    def reset(self):
        self.key=None
        self.since=self.previous=0

    def observe(self,s,now):
        key=signature(s)
        if key is None:
            self.reset()
            return "normal"
        if key!=self.key or now-self.previous>POLL*2.5:
            self.key,self.since=key,now
        self.previous=now
        if now-self.since<QUIET:
            return "observing"
        return "video-busy" if s["video_busy"] else "candidate"

def safe_sources(s):
    ids=set(row[2] for row in signature(s)[2])
    literals=",".join("'"+i+"'::uuid" for i in sorted(ids))
    paths=json.loads(psql("""SELECT coalesce(json_agg("originalPath"),'[]') FROM asset
        WHERE id IN ("""+literals+""") AND type='IMAGE' AND lower("originalPath") ~ '\\.(jpe?g|png|webp)$'"""))
    if len(paths)!=len(ids):
        return False
    check="import sys\nfor p in sys.argv[1:]:\n with open(p,'rb') as f:\n  if not f.read(1): sys.exit(1)"
    run("docker","exec","-u","abc","-w","/app/immich/server",IMMICH,"python3","-c",check,*paths)
    return True

def backup_running():
    jobs=json.loads(run("ha","jobs","info","--raw-json"))["data"]["jobs"]
    return any("backup" in job["name"] and job["done"] is not True for job in jobs)

def atomic_json(path, obj):
    with tempfile.NamedTemporaryFile(mode="w",dir=path.parent,delete=False) as f:
        name=f.name
        try:
            json.dump(obj,f)
            f.write("\n")
            f.flush()
            if path==RECEIPT:
                os.fsync(f.fileno())
        except BaseException:
            os.unlink(name)
            raise
    try:
        os.replace(name,path)
        if path==RECEIPT and hasattr(os,"O_DIRECTORY"):
            fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
            try: os.fsync(fd)
            finally: os.close(fd)
    finally:
        Path(name).unlink(missing_ok=True)

def completion_after(ms):
    # The worker may finish many other thumbnails before the next one-minute poll.
    rows=redis("XREVRANGE","immich_bull:thumbnailGeneration:events","+",str(ms),"COUNT","1000")
    return any(dict(zip(values[::2],values[1::2])).get("event")=="completed" for _,values in rows)

def quiet_history(ms):
    key="immich_bull:thumbnailGeneration:events"
    first=redis("XRANGE",key,"-","+","COUNT","1")
    if not first or int(first[0][0].split("-")[0])>ms:
        return False
    lower=str(ms)
    while True:
        rows=redis("XRANGE",key,lower,"+","COUNT","256")
        for _,fields in rows:
            if dict(zip(fields[::2],fields[1::2])).get("event") in ("completed","failed","active","progress","stalled"):
                return False
        if len(rows)<256:
            return True
        lower="("+rows[-1][0]

def control_mode():
    global QUIET
    try:
        setting=policy("recovery")
        QUIET=setting["minutes"]*60
        return "on" if setting["enabled"] else "off"
    except (OSError,ValueError,KeyError,subprocess.SubprocessError):
        return "unavailable"

def publish(status,receipt,mode):
    report("recovery",dict(status,mode=mode,minutes=QUIET//60,poll_seconds=POLL,
                           last_attempt=receipt.get("at"),verified_at=receipt.get("verified_at")))

def tick(watch,receipt,mode):
    s=snapshot()
    now=int(time.time()*1000)
    state=watch.observe(s,time.monotonic())
    if receipt.get("epoch")==s["epoch"]:
        if not receipt.get("verified"):
            if s["pid"]!=receipt["pid"] and completion_after(receipt["at"]):
                receipt=dict(receipt,verified=True,verified_at=now)
                atomic_json(RECEIPT,receipt)
                print("Verified worker replacement and completed thumbnails",flush=True)
            state="recovered" if receipt.get("verified") else ("check-worker" if now-receipt["at"]>QUIET*1000 else "verifying")
        else:
            state="recovered"
    elif mode!="on":
        watch.reset()
        state="monitor-only" if mode=="off" else "control-unavailable"
    elif state=="candidate":
        if not quiet_history(now-QUIET*1000):
            watch.reset()
            state="queue-progress-or-history-gap"
        elif backup_running():
            state="backup-running"
        elif not safe_sources(s):
            state="check-input"
        else:
            # Re-read after the file and backup checks to avoid acting on an old queue snapshot.
            fresh=snapshot()
            if signature(fresh)!=watch.key or fresh["video_busy"] or backup_running() or control_mode()!="on":
                watch.reset()
                state="changed"
            else:
                receipt=dict(epoch=s["epoch"],pid=s["pid"],at=now,verified=False)
                atomic_json(RECEIPT,receipt)  # reserve this database start before requesting a restart
                print("Recovering thumbnail workers after database start",s["epoch"],flush=True)
                try:
                    run("docker","exec",IMMICH,"sh","-ec",
                        'test "$(s6-svstat -o up,wantedup,pid "$1")" = "true true $2" || exit 20; '
                        'test "$(redis-cli --raw LLEN immich_bull:videoConversion:active)" = 0 || exit 20; '
                        'test "$(redis-cli --raw HEXISTS immich_bull:thumbnailGeneration:meta paused)" = 0 || exit 20; '
                        'exec s6-svc -r "$1"', "guard",SERVICE,str(s["pid"]))
                    state="verifying"
                except subprocess.CalledProcessError as err:
                    if err.returncode!=20:
                        raise
                    RECEIPT.unlink()
                    receipt={}
                    state="changed"
    atomic_json(STATUS,dict(at=now,state=state,db_start=s["epoch"],active=len(s["rows"]),waiting=s["waiting"],
                            concurrency=s["limit"],paused=s["paused"],video_busy=s["video_busy"],worker=s["pid"],
                            observed_seconds=int(time.monotonic()-watch.since) if watch.key else 0))
    return receipt

def main():
    global IMMICH, PG
    IMMICH = container("_immich")
    PG = container("_postgres_latest")
    parser=argparse.ArgumentParser()
    parser.add_argument("--inspect",action="store_true")
    args=parser.parse_args()
    if args.inspect:
        s=snapshot()
        print(json.dumps(dict(db_start=s["epoch"],worker=s["pid"],active=len(s["rows"]),waiting=s["waiting"],
                              concurrency=s["limit"],old_locked_batch=bool(signature(s)),backup=backup_running(),video_busy=s["video_busy"])))
        return
    import fcntl
    with open("/tmp/immich-postgres-recovery.lock","w") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return
        watch=Watch()
        while True:
            mode=control_mode()
            receipt={}
            try:
                # A crash after saving the receipt or a failed restart must never cause a restart loop.
                receipt=json.loads(RECEIPT.read_text()) if RECEIPT.exists() else {}
                receipt=tick(watch,receipt,mode)
            except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as err:
                watch.reset()
                atomic_json(STATUS,dict(at=int(time.time()*1000),state="probe-error",error=type(err).__name__))
            try:
                publish(json.loads(STATUS.read_text()),receipt,mode)
            except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as err:
                print("Expander status unavailable:",type(err).__name__,flush=True)
            time.sleep(POLL)

if __name__=="__main__":
    main()
