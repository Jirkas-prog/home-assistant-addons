"""Fixed local interface for watchdogs running in the terminal add-on."""
import json
import re
import sys
import time
import studio

def report(key, data):
    allowed = ("state","at","active","waiting","concurrency","worker","video_busy","paused","db_start",
               "observed_seconds","last_attempt","verified_at","mode","error","count","minutes","poll_seconds",
               "matched","routing","suspects","unknown","via_output","via_database")
    status = {k:v for k,v in data.items() if k in allowed and type(v) in (str,int,bool,type(None))}
    if not isinstance(status.get("state"),str):
        raise ValueError("state")
    if key == "video" and re.fullmatch(r"[0-9,]{0,1024}", str(data.get("jobs", ""))):
        status["jobs"] = str(data.get("jobs", ""))
    old = studio.read("agent-"+key,{})
    history = old.get("events",[])
    event = {k:status.get(k) for k in ("state","mode","last_attempt","error","jobs")}
    if not history or any(history[-1].get(k)!=v for k,v in event.items()) or status.get("count"):
        history = (history + [dict(event, at=int(time.time()),count=status.get("count"))])[-40:]
    studio.write("agent-"+key,dict(status,seen=int(time.time()),events=history))

if __name__=="__main__":
    operation, key = sys.argv[1:]
    if key not in studio.GUARDS:
        sys.exit(2)
    if operation=="policy":
        print(json.dumps(studio.config()["guards"][key]))
    elif operation=="report":
        report(key,json.loads(sys.stdin.buffer.read(8193)))
    else:
        sys.exit(2)
