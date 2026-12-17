"""Persistent add-on preferences, watchdog policy and local script scheduling."""
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path("/data/expander")
GUARDS = {"recovery": (15, 5, 120), "video": (15, 1, 120), "retry": (5, 1, 120)}
LOCK = threading.RLock()
RUN_LOCK = threading.Lock()
BUNDLE = Path(__file__).resolve().parent

def read(name, default):
    try:
        return json.loads((ROOT / (name + ".json")).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default

def write(name, value):
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=ROOT, mode="w", encoding="utf-8", delete=False) as out:
        path = Path(out.name)
        try:
            json.dump(value, out, ensure_ascii=False, allow_nan=False)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            path.unlink(missing_ok=True)
            raise
    try:
        os.replace(path, ROOT / (name + ".json"))
    finally:
        path.unlink(missing_ok=True)

def config():
    defaults = {"language": None, "guards": {k: {"enabled": False, "minutes": v[0]} for k,v in GUARDS.items()}, "scripts": {}}
    cfg = read("settings", defaults)
    # Existing installations may predate a guard. Never turn it on during migration.
    for key, preset in defaults["guards"].items():
        cfg.setdefault("guards", {}).setdefault(key, preset)
    return cfg

def boolean(value):
    if type(value) is not bool:
        raise ValueError("invalid")
    return value

def number(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("invalid")
    return value

def field(data, key, limit, required=True):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value.encode()) > limit or (required and not value.strip()):
        raise ValueError("invalid")
    return value

def change(action, data):
    with LOCK:
        cfg = config()
        if action == "language" and data.get("language") in ("en", "cs"):
            # Existing installations have already chosen a language. Updating
            # or switching languages must not restart onboarding for everyone.
            if not cfg.get("language") and "guideStep" not in cfg:
                cfg["guideStep"] = 0
            cfg["language"] = data["language"]
        elif action == "guideStep" and "step" in data and cfg.get("language"):
            step = data["step"]
            cfg["guideStep"] = None if step is None else number(step, 0, 4)
        elif action == "guard" and data.get("id") in GUARDS:
            key = data["id"]
            _, low, high = GUARDS[key]
            if "enabled" in data:
                cfg["guards"][key]["enabled"] = boolean(data["enabled"])
            if "minutes" in data:
                cfg["guards"][key]["minutes"] = number(data["minutes"], low, high)
            if key == "video" and "retryStalled" in data:
                cfg["guards"][key]["retryStalled"] = boolean(data["retryStalled"])
        elif action == "save":
            scripts = cfg["scripts"]
            key = data.get("id") or secrets.token_hex(8)
            if data.get("id") and key not in scripts or key not in scripts and len(scripts) >= 50:
                raise ValueError("invalid")
            params = data.get("params")
            if not isinstance(params, dict) or len(json.dumps(params, allow_nan=False)) > 4096:
                raise ValueError("params")
            # Script inputs are flat JSON scalars; keys are always strings.
            if any(type(x) not in (str,int,float,bool,type(None)) for x in params.values()):
                raise ValueError("params")
            scripts[key] = dict(name=field(data,"name",120), description=field(data,"description",4000,False),
                                code=field(data,"code",32000), params=params, interval=number(data.get("interval"),1,1440),
                                enabled=scripts.get(key,{}).get("enabled",False))
        elif action in ("toggle","delete") and data.get("id") in cfg["scripts"]:
            key = data["id"]
            if action == "toggle":
                cfg["scripts"][key]["enabled"] = boolean(data["enabled"])
            else:
                del cfg["scripts"][key]
        else:
            raise ValueError("invalid")
        write("settings", cfg)
        if action == "delete":
            results = read("results", {})
            results.pop(key,None)
            write("results",results)
        return key if action == "save" else None

def lua_literal(value):
    if value is None: return "nil"
    if isinstance(value,bool): return "true" if value else "false"
    if isinstance(value,(int,float)): return json.dumps(value, allow_nan=False)
    if isinstance(value,str):
        return '"' + ''.join('\\%03d' % b for b in value.encode()) + '"'
    if isinstance(value,dict):
        return "{" + ",".join("["+lua_literal(k)+"]="+lua_literal(v) for k,v in value.items()) + "}"
    if isinstance(value,list):
        return "{" + ",".join(lua_literal(v) for v in value) + "}"
    raise ValueError("invalid")

def execute(key, snapshot):
    if not RUN_LOCK.acquire(blocking=False):
        raise ValueError("busy")
    try:
        with LOCK:
            script = config()["scripts"].get(key)
        if not script:
            raise ValueError("invalid")
        context = snapshot()
        source = "return " + ",".join(lua_literal(x) for x in (script["params"],context,script["code"]))
        try:
            p = subprocess.run([sys.executable, "-I", str(BUNDLE/"lua_runner.py")], input=source.encode(),
                               capture_output=True, timeout=4, env={"PATH":"/usr/bin:/bin"}, cwd="/")
            result = {"ok": p.returncode==0, "output": (p.stdout or p.stderr)[:4096].decode(errors="replace")}
            if not result["ok"] and not result["output"]:
                result["output"] = "Runtime limit"
        except (OSError,subprocess.TimeoutExpired):
            result = {"ok": False, "output": "Runtime unavailable or timed out"}
        result["at"] = int(time.time())
        with LOCK:
            if key in config()["scripts"]:
                results = read("results", {})
                results[key] = result
                write("results",results)
        return result
    finally:
        RUN_LOCK.release()

def scheduler(snapshot):
    while True:
        try:
            with LOCK:
                scripts = config()["scripts"]
                results = read("results",{})
            now = time.time()
            for key, script in scripts.items():
                if script["enabled"] and now - results.get(key,{}).get("at",0) >= script["interval"]*60:
                    with LOCK:
                        if not config()["scripts"].get(key,{}).get("enabled"):
                            continue
                    execute(key,snapshot)
        except (OSError,ValueError,KeyError) as err:
            print("Script scheduler:",type(err).__name__,flush=True)
        time.sleep(10)
