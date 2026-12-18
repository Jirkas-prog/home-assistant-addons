"""Ingress-only web service. All operations on a repository run serially."""
from __future__ import annotations

import json
import mimetypes
import os
import re
import shutil
import subprocess
import threading
import time
from copy import copy
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from engine import DEFAULTS, DISK, DISK_ERRORS, Engine, job_list, validate_settings
from storage import list_mounts, read_json, save, validate_pair

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "config.yaml" if (HERE / "config.yaml").exists() else HERE.parent / "config.yaml"
VERSION = re.search(r'^version:\s*"([^"]+)"', MANIFEST.read_text(), re.M)[1]
FILES = {"/": "index.html", "/app.js": "app.js", "/styles.css": "styles.css",
         "/expander.js": "expander.js", "/wizard.js": "wizard.js", "/drives.js": "drives.js"}
INGRESS = "172.30.32.2"


def idle():
    return dict(action="idle", status="idle", running=False, started=None,
                message="", logs=[], progress=None)


class Controller:
    def __init__(self, data):
        data.mkdir(exist_ok=True, parents=True)
        self.lock = threading.RLock()
        self.engine = Engine(data, lambda *_: None)
        self._initial_source()
        self.engine.log = self.log
        self.last_job = data / "last-job.json"
        self.last_run = data / "last-schedule.json"
        self.job = read_json(self.last_job) if self.last_job.exists() else idle()
        if self.job["running"]:
            self.job.update(running=False, status="error", message="Previous job was interrupted.")
            # A native HA archive contains the job while it was running. Never
            # rotate backups before the user has checked the replacement disks.
            if self.job["action"] in ("backup", "setup", "manage") and self.engine.config["enabled"]:
                config = self.engine.config
                self.engine.set_schedule(False, config["schedule"], config["reserve_gb"])
                self.job["message"] = "Backup schedule paused after recovery. Review the drives and re-enable it in Settings."
            save(self.last_job, self.job)
        self.scheduled = read_json(self.last_run)["day"] if self.last_run.exists() else ""
        self.version = subprocess.check_output(["restic", "version"], text=True, timeout=10).split(" compiled")[0].strip()

    def _initial_source(self):
        """A Supervisor option may preselect one local disk. It grants no consent."""
        try:
            mounts = list_mounts()
        except OSError:
            mounts = {}
        options = self.engine.data / "options.json"
        if not self.engine.settings.exists() and options.exists():
            try:
                options = read_json(options)
                path = options.get("initial_source") if isinstance(options, dict) else None
                if isinstance(path, str) and path in mounts:
                    job = dict(source=path, target="", enabled=False)
                    self.engine.manage(dict(jobs=[job], accepted=False, enabled=False,
                                            schedule=DEFAULTS["schedule"], reserve_gb=DEFAULTS["reserve_gb"]),
                                       {path: mounts[path]["dev"]})
            except DISK_ERRORS:
                print("Initial source unavailable. Choose a drive in the setup wizard.", flush=True)
        sources = {j["source"] for j in job_list(self.engine.config)}
        usage = shutil.disk_usage(self.engine.data)
        print(f"Configured sources: {len(sources)}, available: {len(sources.intersection(mounts))}. "
              f"System data: {usage.free} of {usage.total} bytes free.", flush=True)

    def log(self, message, percent=None):
        with self.lock:
            if self.job["message"] != message:
                self.job["logs"] = (self.job["logs"] + [str(message)[:512]])[-40:]
                print(message, flush=True)
            self.job.update(message=message, progress=percent)

    def state(self):
        with self.lock:
            job = {**self.job, "logs": list(self.job["logs"])}
            engine = copy(self.engine)
            config = engine.config
            scheduled = self.scheduled
        jobs = job_list(config)
        targets = engine.target_status()
        setup = engine.setup_status(targets)
        volume = shutil.disk_usage(engine.data)
        mounts = list_mounts()
        history, warning, ready = [], "", False
        active = {j["target"] for j in jobs if j["enabled"]}
        for target, status in targets.items():
            issues = []
            history.extend(engine.history(issues=issues, target=target))
            if issues and not warning:
                warning = issues[0] if status == "offline" else f"Rotation blocked. Damaged backup metadata: {issues[0]}"
            if status == "ready" and target in active and not issues:
                ready = True
        history.sort(key=lambda r: (datetime.fromisoformat(r["time"]).timestamp(), r["id"]), reverse=True)
        return dict(config=config, jobs=jobs, targets=targets, mounts=list(mounts.values()), ready=ready, history=history,
                    setup=setup, system=dict(total=volume.total, free=volume.free),
                    now=datetime.now().astimezone().isoformat(), scheduled=scheduled,
                    job=job, warning=warning, version=VERSION, restic=self.version)

    def _defer_elapsed_slot(self, config, now):
        # A newly enabled plan starts at the next future slot. It must not
        # silently start moving or expiring data when the wizard finishes.
        day = now.date().isoformat()
        if config["enabled"] and now.strftime("%H:%M") >= config["schedule"] and self.scheduled < day:
            save(self.last_run, {"day": day})
            self.scheduled = day

    def _work(self, action, payload):
        try:
            if action in ("setup", "manage"):
                prepare = self.engine.setup if action == "setup" else self.engine.manage
                prepare(payload["config"], devices=payload["devices"])
                with self.lock:
                    self._defer_elapsed_slot(self.engine.config, datetime.now().astimezone())
            elif action == "backup":
                self.engine.backup(**payload)
            elif action == "check":
                self.engine.check(**payload)
            elif action == "restore":
                self.engine.restore(**payload)
            status = "success"
        except Exception as error:
            status = "error"
            self.log(str(error)[:512] or type(error).__name__)
        with self.lock:
            self.job.update(running=False, status=status, finished=datetime.now().astimezone().isoformat())
            save(self.last_job, self.job)

    def start(self, action, payload):
        with self.lock:
            if self.job["running"]:
                raise RuntimeError("Wait for the current job to finish.")
            if not isinstance(payload, dict):
                raise ValueError("Invalid request")
            current = self.engine.config
            jobs = job_list(current)
            targets = {j["target"] for j in jobs if j["target"]}
            active = {j["target"] for j in jobs if j["target"] and j["enabled"]}
            if action == "setup":
                if (set(payload) != {"config", "devices"} or type(payload["devices"]) is not list
                        or len(payload["devices"]) != 2 or not all(type(d) is int for d in payload["devices"])):
                    raise ValueError("Invalid disk selection")
                config = payload["config"]
                validate_settings(config)
                if "jobs" in config or ("jobs" in current and jobs and (
                        len(jobs) > 1 or targets or config["source"] != current["source"])):
                    raise ValueError("Use drive management to change configured jobs.")
                mounts = list_mounts()
                validate_pair(mounts, config["source"], config["target"])
                if payload["devices"] != [mounts[config[k]]["dev"] for k in ("source", "target")]:
                    raise ValueError("A disk changed during setup. Check both drives.")
            elif action == "manage":
                if set(payload) != {"config", "devices"}:
                    raise ValueError("Invalid drive management request")
                self.engine.plan_management(payload["config"], payload["devices"])
            elif action == "config":
                validate_settings(payload)
                if set(payload) != set(current) or any(
                        payload[k] != current[k] for k in current.keys() - {"enabled", "schedule", "reserve_gb"}):
                    raise ValueError("Use setup to change drives.")
                if payload["enabled"] and (not active or self.engine.setup_status() != "ready"):
                    raise RuntimeError("Finish setup first.")
                self._defer_elapsed_slot(payload, datetime.now().astimezone())
                self.engine.set_schedule(payload["enabled"], payload["schedule"], payload["reserve_gb"])
                return
            elif action not in ("backup", "check", "restore"):
                raise ValueError("Invalid action")
            elif not current["accepted"] or not targets:
                raise ValueError("Finish setup first.")
            elif "target" in payload and (not isinstance(payload["target"], str) or payload["target"] not in targets):
                raise ValueError("Unknown backup destination.")
            elif action == "restore":
                required = {"id", "destination", "empty_root", "expected_device"}
                if (not required <= set(payload) <= required | {"source", "target"}
                        or type(payload.get("expected_device")) is not int
                        or type(payload.get("empty_root", False)) is not bool
                        or not all(isinstance(payload[k], str) for k in ("id", "destination"))
                        or not DISK.fullmatch(payload["destination"])
                        or ("source" in payload and (not isinstance(payload["source"], str)
                                                     or not DISK.fullmatch(payload["source"])))
                        or not re.fullmatch("[a-f0-9]{32}", payload["id"])):
                    raise ValueError("Invalid restore request")
            elif set(payload) - {"target"}:
                raise ValueError("Unexpected parameters")
            elif action == "backup":
                selected = {payload["target"]} if "target" in payload else active
                states = self.engine.target_status()
                if not any(states[t] == "ready" for t in selected & active):
                    raise ValueError("Finish setup first.")
            job = dict(idle(), action=action, status="running", running=True,
                       started=datetime.now().astimezone().isoformat())
            save(self.last_job, job)
            self.job = job
            threading.Thread(target=self._work, args=(action, payload), daemon=True).start()

    def tick(self, now):
        with self.lock:
            cfg = self.engine.config
            day = now.date().isoformat()
            if (not cfg["enabled"] or self.scheduled >= day or self.job["running"]
                    or now.strftime("%H:%M") < cfg["schedule"]):
                return
            # A local calendar day runs once even on a restart or at the DST fallback.
            save(self.last_run, {"day": day})
            self.scheduled = day
            self.start("backup", {})

    def scheduler(self):
        while True:
            time.sleep(20)
            try:
                self.tick(datetime.now().astimezone())
            except Exception as error:
                print(f"Scheduler error: {error}", flush=True)


class Handler(BaseHTTPRequestHandler):
    timeout = 20

    def log_message(self, *args):
        # Do not log request URLs or headers carrying Ingress tokens.
        pass

    def reply(self, status, body, mime="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.client_address[0] != INGRESS:
            return self.reply(403, {"error": "Use Home Assistant Ingress."})
        path = urlsplit(self.path).path
        if path in FILES:
            file = HERE / "static" / FILES[path]
            return self.reply(200, file.read_bytes(), mimetypes.guess_type(file)[0] or "text/plain")
        if path == "/api/state":
            return self.reply(200, self.server.control.state())
        if path == "/restic-license":
            return self.reply(200, (MANIFEST.parent / "licenses/restic.txt").read_bytes(), "text/plain")
        self.reply(404, {"error": "Not found"})

    def do_POST(self):
        if self.client_address[0] != INGRESS or self.headers.get("X-Restic-UI") != "1":
            return self.reply(403, {"error": "Use Home Assistant Ingress."})
        try:
            if self.headers.get_content_type() != "application/json" or "Transfer-Encoding" in self.headers:
                raise ValueError("Expected JSON")
            length = int(self.headers.get("Content-Length", -1))
            limit = 1024 * 1024 if self.path in ("/api/manage", "/api/config") else 8192
            if not 0 < length <= limit:
                raise ValueError("Invalid request length")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict) or not re.fullmatch(r"/api/(setup|manage|config|backup|check|restore)", self.path):
                raise ValueError("Invalid request")
            self.server.control.start(self.path[5:], payload)
        except DISK_ERRORS as error:
            return self.reply(400, {"error": str(error)})
        self.reply(200, {"ok": True})


if __name__ == "__main__":
    os.umask(0o077)
    control = Controller(Path("/data"))
    httpd = ThreadingHTTPServer(("0.0.0.0", 8099), Handler)
    httpd.control = control
    threading.Thread(target=control.scheduler, daemon=True).start()
    print(f"Restic Backup {VERSION} ready for Ingress ({time.tzname[0]})")
    httpd.serve_forever()
