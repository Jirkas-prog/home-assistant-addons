"""Access only the installed Expander's fixed policy and telemetry commands."""
import json
import re
import subprocess
from functools import lru_cache

@lru_cache(maxsize=3)
def container(suffix):
    names=subprocess.check_output(["docker","ps","-a","--format","{{.Names}}"],text=True,timeout=10).splitlines()
    matches=[n for n in names if re.fullmatch(r"(?:app|addon)_[a-z0-9_]+",n) and n.endswith(suffix)]
    if len(matches)!=1:
        raise ValueError("Expected one matching add-on: "+suffix)
    return matches[0]

def call(op,key,data=None):
    cmd=["docker","exec","-i",container("_video_tunnel"),"python","/app/bridge.py",op,key]
    return subprocess.run(cmd,input=data,capture_output=True,check=True,text=True,timeout=10).stdout

def policy(key):
    value=json.loads(call("policy",key))
    if type(value["enabled"]) is not bool or type(value["minutes"]) is not int or not 1<=value["minutes"]<=120:
        raise ValueError("Invalid policy")
    return value

def report(key,status):
    call("report",key,json.dumps(status))
