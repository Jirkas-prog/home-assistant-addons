"""Ingress-only management with an isolated, authenticated sensor endpoint."""
from __future__ import annotations

import json
import mimetypes
import os
import re
import secrets
import shutil
import signal
import threading
import time
from copy import copy
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from engine import DEFAULTS, DISK, DISK_ERRORS, Engine, job_list, validate_settings
import localfolders
from storage import list_mounts, mounted_paths, read_json, save, validate_pair
from telemetry import Telemetry
from metrics import PhaseMetrics
from native import Native, integration_archive
from discovery import DriveDiscovery
from health import Health
from maintenance import Maintenance, ACTIONS
from rescueissues import last_issues

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "config.yaml" if (HERE / "config.yaml").exists() else HERE.parent / "config.yaml"
VERSION = re.search(r'^version:\s*"([^"]+)"', MANIFEST.read_text(), re.M)[1]
FILES = {"/": "index.html", "/app.js": "app.js", "/styles.css": "styles.css",
         "/plans.js": "plans.js", "/maintenance.js": "maintenance.js",
         "/plan-view.css": "plan-view.css", "/disk-view.css": "disk-view.css",
         "/history-view.css": "history-view.css", "/operation-view.css": "operation-view.css",
         "/disk-view.js": "disk-view.js", "/history-view.js": "history-view.js",
         "/operation-view.js": "operation-view.js",
         "/expander.js": "expander.js", "/wizard.js": "wizard.js", "/drives.js": "drives.js",
         "/dm-sans-latin.woff2": "dm-sans-latin.woff2", "/dm-sans-latin-ext.woff2": "dm-sans-latin-ext.woff2"}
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
        self.engine.phase = self.phase
        self.engine.operation = self.operation
        self._operation_meter = None
        self.engine.on_read_error = self.record_read_errors
        self.engine.on_review = self.record_review
        self._job_started = None
        self._phase_metrics = {}
        self.last_job = data / "last-job.json"
        self.last_run = data / "last-schedule.json"
        self.job = read_json(self.last_job) if self.last_job.exists() else idle()
        self.success_file = data / "last-success.json"
        self.last_success = None
        try:
            if self.success_file.exists():
                timestamp = datetime.fromisoformat(read_json(self.success_file)["time"])
                self.last_success = timestamp.astimezone().isoformat()
        except DISK_ERRORS:
            pass
        if self.job["action"] == "backup" and self.job["status"] == "success":
            self.last_success = self.job.get("finished") or self.last_success
        self.telemetry = Telemetry(data, self.telemetry_state, VERSION)
        self.native = Native(data, self.telemetry_state, VERSION)
        self.discovery = DriveDiscovery()
        self.maintenance = Maintenance(data)
        self.engine.rescues = self.maintenance.rescues
        self.health = Health(data)
        self._checking_smart = False
        self._warm_until = 0
        self._overview = None
        self.mounting = False
        # Confirmation is valid only for the current process and the last plan.
        self.restore_plan = None
        self.job.pop("review", None)
        if self.job.pop("plan", None) is not None:
            self.job = idle()
        if self.job["running"]:
            self.job.update(running=False, status="error", message="Previous job was interrupted.")
            # A native HA archive contains the job while it was running. Never
            # rotate backups before the user has checked the replacement disks.
            if self.job["action"] in ("backup", "setup", "manage") and self.engine.config["enabled"]:
                config = self.engine.config
                self.engine.set_schedule(False, config["schedule"], config["reserve_gb"])
                self.job["message"] = "Backup schedule paused after recovery. Review the drives and re-enable it under Manage backups → Edit schedule."
            save(self.last_job, self.job)
            self._record(self.job["action"], "error")
        self.scheduled = read_json(self.last_run)["day"] if self.last_run.exists() else ""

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
        # A C1 character in a file name must not become a terminal control.
        message = re.sub(r"[\x80-\x9f]", lambda m: f"\\u{ord(m[0]):04x}", str(message))
        with self.lock:
            if self.job["message"] != message:
                self.job["logs"] = (self.job["logs"] + [str(message)[:512]])[-40:]
                print(message, flush=True)
            self.job.update(message=message, progress=percent)

    def record_review(self, review):
        with self.lock:
            self.job["review"] = review

    def record_read_errors(self, target, report):
        # Private Ingress diagnostics for the current job only, never console or sensors.
        with self.lock:
            self.job["read_errors"] = [*self.job.get("read_errors", []), dict(target=target, **report)]

    def phase(self, target, sources, key, status, message, percent, sample=None):
        with self.lock:
            if key is None:
                self.job.pop("phases", None)
                self._phase_metrics.clear()
                self.job["target"] = target
                return
            old = self.job.get("phases") or {
                name: dict(status="waiting", message="", progress=None) for name in ("archive", "data")
            }
            now = time.monotonic()
            if key not in self._phase_metrics:
                self._phase_metrics[key] = PhaseMetrics(key, now)
            meter = self._phase_metrics[key]
            if sample is not None:
                meter.record(sample, now)
            if message is None:
                message = old[key]["message"]
            if status == "running":
                percent = meter.percent()
            value = dict(status=status, message=message, progress=percent)
            if status == "waiting":
                self._phase_metrics.pop(key, None)
            if status in ("success", "error"):
                value["metrics"] = meter.snapshot(now, status=status)
                del self._phase_metrics[key]
            phases = {**old, key: value}
            phases["data"] = dict(phases["data"], sources=list(sources))
            self.job.update(phases=phases, target=target)
            if message != old[key]["message"]:
                self.log(message)
            # A partial backup copies files only after the system archive is verified.
            self.job["progress"] = (percent if self.job["action"] == "rescue"
                                    and key == "data" and status == "running" else None)

    def operation(self, context, sample):
        with self.lock:
            now = time.monotonic()
            if self.job.get("operation") is not context:
                self.job["operation"] = context
                self.job["target"] = context["target"]
                self._operation_meter = PhaseMetrics("operation", now)
            self._operation_meter.record(sample, now)
            self.job["progress"] = self._operation_meter.percent()

    def telemetry_state(self):
        with self.lock:
            job = self.job.copy()
            config = self.engine.config
            jobs = job_list(config)
            replacement = self.engine.replacement
            success = self.last_success
        paths = mounted_paths()
        sources = {j["source"] for j in jobs if j["source"]}
        if sources & localfolders.ROOTS:
            paths = paths.union(localfolders.local_mounts())
        targets = {j["target"] for j in jobs if j["target"]}
        missing = any(j["enabled"] and (j["source"] not in paths or j["target"] not in paths)
                      for j in jobs)
        status = job["status"]
        if not job["running"] and status not in ("error", "partial"):
            if replacement:
                status = "replacement"
            elif not sources:
                status = "waiting_for_source"
            elif not targets:
                status = "waiting_for_target"
            elif missing:
                status = "drive_offline"
        problem = status == "error" or missing or bool(replacement and replacement["status"] == "interrupted")
        return dict(status=status, action=job["action"], progress=job["progress"],
                    last_success=success, running=job["running"], problem=problem,
                    schedule=config["enabled"], sources_connected=bool(sources) and sources <= paths,
                    targets_connected=bool(targets) and targets <= paths,
                    source_count=len(sources), target_count=len(targets), replacement=bool(replacement))

    def state(self, *, rescan=False):
        with self.lock:
            job = {**self.job, "logs": list(self.job["logs"])}
            now = time.monotonic()
            if self._job_started is not None:
                job["elapsed_seconds"] = int(now - self._job_started)
            if self._operation_meter is not None:
                job["metrics"] = self._operation_meter.snapshot(now)
                job["progress"] = self._operation_meter.percent()
            if self._phase_metrics and "phases" in job:
                job["phases"] = job["phases"].copy()
                for key, meter in self._phase_metrics.items():
                    job["phases"][key] = dict(job["phases"][key], metrics=meter.snapshot(now))
            engine = copy(self.engine)
            config = engine.config
            scheduled = self.scheduled
        jobs = job_list(config)
        volume = shutil.disk_usage(engine.data)
        mounts = list_mounts(rescan=True) if rescan else list_mounts()
        # State polling must not reopen the history, archive headers or
        # identity files every few seconds. Jobs always revalidate on disk.
        signature = (id(config), job["action"], job.get("started"), job["status"],
                     tuple((p, m.get("mount_id"), m.get("dev"), m.get("volume"), m.get("writable"))
                           for p, m in sorted(mounts.items())))
        with self.lock:
            cached = self._overview
        if not rescan and cached and cached[0] == signature and now - cached[1] < 60:
            overview = cached[2]
        else:
            overview = self._disk_overview(engine, jobs)
        with self.lock:
            self._overview = (signature, now, overview)
        targets, direct, setup, history, warning, ready = overview
        replacement = engine.replacement_status(mounts)
        public_mounts = [{k: v for k, v in m.items() if k not in ("volume", "mount_id")} for m in mounts.values()]
        # A local folder is an optional backup source. Never offer it as a
        # physical drive, restore destination, or SMART device.
        local = localfolders.local_mounts()
        folders = [{k: v for k, v in m.items() if k not in ("volume", "mount_id")} for m in local.values()]
        paths = {j[k] for j in jobs for k in ("source", "target") if j[k]}
        maintenance = self.maintenance.snapshot()
        maintenance["next_integrity"] = self.maintenance.next_integrity(datetime.now().astimezone())
        maintenance["disks"] = {path: item for path, item in self.health.snapshot(mounts).items()
                                if path == "system" or path in paths or item["entity"]}
        maintenance["suggestions"] = self.health.suggestions()
        rescue_targets = sorted(self.engine.rescues.keys() & self.engine._groups(active=True).keys())
        return dict(maintenance=maintenance, last_rescue=self.maintenance.rescue, rescue_targets=rescue_targets,
                    config=config, jobs=jobs, targets=targets, direct=direct, mounts=public_mounts, history=history,
                    format="files", file_backup_ready=engine.file_backup_ready(),
                    ready=ready and engine.file_backup_ready() and not replacement, replacement=replacement,
                    local_folders=folders, changed_sources=engine.changed_sources({**mounts, **local}),
                    setup=setup, system=dict(total=volume.total, free=volume.free),
                    now=datetime.now().astimezone().isoformat(), scheduled=scheduled,
                    job=job, warning=warning, version=VERSION,
                    native=self.native.info(), telemetry=self.telemetry.info(),
                    discovery=self.discovery.info(mounts))

    @staticmethod
    def _disk_overview(engine, jobs):
        targets = engine.target_status()
        direct = engine.archive_state()
        setup = engine.setup_status(targets)
        history, warning, ready = [], "", False
        active = {j["target"] for j in jobs if j["enabled"]}
        for target, status in targets.items():
            issues = []
            history.extend(engine.history(issues=issues, target=target))
            if issues and not warning:
                warning = issues[0] if status == "offline" else f"Rotation blocked. Damaged backup metadata: {issues[0]}"
            if (status == "ready" and target in active and not issues
                    and direct[target]["mode"] in ("local", "direct")):
                ready = True
        history.sort(key=lambda r: (datetime.fromisoformat(r["time"]).timestamp(), r["id"]), reverse=True)
        return targets, direct, setup, history, warning, ready

    def _claim_elapsed_slot(self, config, now):
        # A local calendar day runs once even on a restart or at the DST fallback.
        # Saving a plan also claims any elapsed slot, without starting a backup.
        day = now.date().isoformat()
        if (not config["enabled"] or now.isoweekday() not in config["policy"]["weekdays"]
                or self.scheduled >= day or now.strftime("%H:%M") < config["schedule"]):
            return False
        save(self.last_run, {"day": day})
        self.scheduled = day
        return True

    def _record(self, action, status, result=None, target=None):
        try:
            self.maintenance.record(action, status, datetime.now().astimezone(), result, target=target)
        except DISK_ERRORS:
            print("Could not save maintenance status.", flush=True)

    def _smart(self):
        disks = self.health.check(list_mounts())
        # A finished poll is not proof of health. Include offline and unmapped
        # drives in the coverage, but never count local folders as extra disks.
        paths = {p for j in job_list(self.engine.config) for p in (j["source"], j["target"])
                 if p and p not in localfolders.ROOTS}
        paths.update(p for p, item in disks.items() if item["entity"])
        paths.add("system")
        states = {disks.get(p, {}).get("status", "unknown") for p in paths}
        if "problem" in states:
            return "problem"
        if states == {"ok"}:
            return "ok"
        return "partial" if "ok" in states else "unknown"

    def _daily_smart(self):
        try:
            status = self._smart()
        except Exception:
            status = "error"
        with self.lock:
            self._checking_smart = False
            self._record("check-smart", status)

    def _work(self, action, payload):
        plan = result = smart = None
        try:
            if action in ("setup", "manage"):
                prepare = self.engine.setup if action == "setup" and "jobs" not in payload["config"] else self.engine.manage
                prepare(payload["config"], devices=payload["devices"])
                with self.lock:
                    self._claim_elapsed_slot(self.engine.config, datetime.now().astimezone())
            elif action == "backup":
                self.engine.backup(**payload)
            elif action == "check":
                self.engine.check(**payload)
            elif action in ("quick-check", "test-restore"):
                sample = action == "test-restore"
                self.log("Testing sample restore" if sample else "Checking backup structure and samples")
                result = self.engine.quick_check(restore=sample, **payload)
                if result["status"] == "partial":
                    self.log("Quick check incomplete", 100)
                else:
                    self.log("Restore test complete" if sample else "Quick check complete", 100)
            elif action == "check-smart":
                smart = self._smart()
                if smart == "problem":
                    raise RuntimeError("SMART reported a drive problem.")
                self.log({"ok": "SMART check complete", "partial": "SMART data incomplete.",
                          "unknown": "SMART data unavailable."}[smart], 100)
            elif action == "rescue":
                self.log("Saving readable files outside backup history")
                result = self.engine.rescue(payload["target"])
                # A rescue never creates a complete pair or changes the success time.
                raise RuntimeError("Rescue copy is incomplete. See the report on the backup drive.")
            elif action == "plan-restore":
                plan = self.engine.plan_restore(**payload)
                plan["token"] = secrets.token_hex(16)
            elif action == "restore" and "plan" in payload:
                self.engine.execute_restore(payload["plan"])
            elif action == "restore":
                self.engine.restore(**payload)
            status = ("partial" if action in ("quick-check", "test-restore")
                      and result["status"] == "partial" else "success")
        except Exception as error:
            status = "error"
            self.log("Quick check failed." if action in ("quick-check", "test-restore")
                     else str(error)[:512] or type(error).__name__)
        with self.lock:
            if action == "check-smart":
                self.job["smart"] = smart or "error"
            if action == "rescue" and result:
                # Preserve the route as it was at launch, even if assignments change later.
                if self.job.get("sources"):
                    result = dict(result, sources=list(self.job["sources"]))
                self.job["rescue"] = result
            if action == "test-restore" and result:
                self.job["sample"] = result
            if action == "quick-check" and result:
                self.job["quick"] = result
            self._record(action, smart or ("ok" if status == "success" else status),
                         result, payload.get("target"))
            if plan is not None and status == "success":
                self.restore_plan = plan
                self.job["plan"] = {k: v for k, v in plan.items() if not k.startswith("_")}
            if self._job_started is not None:
                self.job["elapsed_seconds"] = int(time.monotonic() - self._job_started)
                self._job_started = None
            self._phase_metrics.clear()
            if self._operation_meter is not None:
                self.job["metrics"] = self._operation_meter.snapshot(time.monotonic(), status=status)
                self._operation_meter = None
            self.job.update(running=False, status=status, finished=datetime.now().astimezone().isoformat())
            save(self.last_job, {k: v for k, v in self.job.items() if k not in ("read_errors", "review")})
            if action == "backup" and status == "success":
                # Only a complete run over all active destinations can offer
                # automatic maintenance on those disks. Never persist this window.
                if not payload.get("target") or len(self.engine._groups(active=True)) == 1:
                    self._warm_until = time.monotonic() + 180
                self.last_success = self.job["finished"]
                try:
                    save(self.success_file, {"time": self.last_success})
                except DISK_ERRORS:
                    print("Could not save the last successful backup timestamp.", flush=True)
            self.telemetry.notify()

    def mount_drive(self, payload, *, archive=False):
        with self.lock:
            if self.mounting or self.job["running"] or self.engine.replacement:
                raise RuntimeError("Wait for the current operation to finish.")
            self.mounting = True
        try:
            if archive:
                self.engine.set_archive(payload)
            else:
                self.discovery.mount(payload, list_mounts())
        finally:
            with self.lock:
                self.mounting = False

    def start(self, action, payload, *, scheduled_at=None):
        with self.lock:
            if self.job["running"] or self.mounting:
                raise RuntimeError("Wait for the current job to finish.")
            if not isinstance(payload, dict):
                raise ValueError("Invalid request")
            if action == "maintenance":
                self.maintenance.configure(payload)
                return
            if action in ("smart", "check-smart") and self._checking_smart:
                raise RuntimeError("A backup or maintenance job is running.")
            if action == "smart":
                mounts = list_mounts()
                known = {"system", *(j[k] for j in job_list(self.engine.config)
                                     for k in ("source", "target") if j[k])}
                if payload.get("entity") and payload.get("path") not in known - localfolders.ROOTS:
                    raise ValueError("Choose a configured disk.")
                self.health.configure(payload, mounts)
                return
            if action == "file-mode":
                if set(payload) != {"accepted"} or payload["accepted"] is not True:
                    raise ValueError("Confirm file backup mode first.")
                self.engine.enable_file_mode()
                self.restore_plan = None
                self.job = idle()
                save(self.last_job, self.job)
                self.telemetry.notify()
                return
            if action in ("setup", "manage", "backup") and not self.engine.file_backup_ready():
                raise RuntimeError("Confirm file backup mode first.")
            if action in ("finish-replacement", "cancel-replacement"):
                if set(payload) != {"id"} or not isinstance(payload["id"], str):
                    raise ValueError("Invalid replacement request.")
                self.engine.close_replacement(payload["id"], cancel=action == "cancel-replacement")
                self.job = idle()
                save(self.last_job, self.job)
                self.telemetry.notify()
                return
            if self.engine.replacement and action != "check":
                raise RuntimeError("Finish or cancel the current drive replacement first.")
            current = self.engine.config
            jobs = job_list(current)
            targets = {j["target"] for j in jobs if j["target"]}
            active = {j["target"] for j in jobs if j["target"] and j["enabled"]}
            if action == "setup":
                if (set(payload) - {"local_sources"} != {"config", "devices"} or type(payload["devices"]) is not list
                        or len(payload["devices"]) != 2 or not all(type(d) is int for d in payload["devices"])):
                    raise ValueError("Invalid disk selection")
                config = payload["config"]
                validate_settings(config, current_policy=current["policy"])
                if "jobs" in config or ("jobs" in current and jobs and (
                        len(jobs) > 1 or targets or config["source"] != current["source"])):
                    raise ValueError("Use drive management to change configured jobs.")
                mounts = list_mounts()
                validate_pair(mounts, config["source"], config["target"])
                if payload["devices"] != [mounts[config[k]]["dev"] for k in ("source", "target")]:
                    raise ValueError("A disk changed during setup. Check both drives.")
                local = payload.get("local_sources", {})
                if not isinstance(local, dict) or local.keys() - localfolders.ROOTS:
                    raise ValueError("Invalid local folder selection.")
                if local:
                    if targets:
                        raise ValueError("Use drive management to change configured jobs.")
                    managed = {k: v for k, v in config.items() if k not in ("source", "target")}
                    managed["jobs"] = [dict(source=p, target=config["target"], enabled=True)
                                       for p in (config["source"], *sorted(local))]
                    devices = {config["source"]: payload["devices"][0], config["target"]: payload["devices"][1], **local}
                    self.engine.plan_management(managed, devices)
                    payload = dict(config=managed, devices=devices)
            elif action == "manage":
                if set(payload) != {"config", "devices"}:
                    raise ValueError("Invalid drive management request")
                self.engine.plan_management(payload["config"], payload["devices"])
            elif action == "config":
                # Clients predating configurable retention can still change the timer.
                payload = {"policy": current["policy"], **payload}
                validate_settings(payload)
                fixed = current.keys() - {"enabled", "schedule", "reserve_gb", "policy"}
                if set(payload) != set(current) or any(payload[k] != current[k] for k in fixed):
                    raise ValueError("Use setup to change drives.")
                if payload["enabled"] and (not active or self.engine.setup_status() != "ready"):
                    raise RuntimeError("Finish setup first.")
                self._claim_elapsed_slot(payload, datetime.now().astimezone())
                self.engine.set_schedule(payload["enabled"], payload["schedule"], payload["reserve_gb"],
                                         policy=payload["policy"])
                return
            elif action == "check-smart":
                if payload:
                    raise ValueError("Unexpected parameters")
            elif action not in ("backup", "check", "quick-check", "restore", "plan-restore", "test-restore", "rescue"):
                raise ValueError("Invalid action")
            elif not current["accepted"] or not targets:
                raise ValueError("Finish setup first.")
            elif "target" in payload and (not isinstance(payload["target"], str) or payload["target"] not in targets):
                raise ValueError("Unknown backup destination.")
            elif action == "rescue":
                if (set(payload) != {"target", "accepted"} or payload["accepted"] is not True
                        or payload["target"] not in active or not self.engine.file_backup_ready()
                        or self.engine.target_status()[payload["target"]] != "ready"):
                    raise ValueError("Confirm the rescue destination.")
            elif action == "test-restore":
                if payload or not self.engine.file_backup_ready() or not active:
                    raise ValueError("Select active sources first.")
            elif action == "check":
                if payload.get("full") is not True or set(payload) - {"target", "full"} or scheduled_at:
                    raise ValueError("Confirm the full SHA-256 check first.")
                payload = {k: v for k, v in payload.items() if k != "full"}
            elif action == "restore" and set(payload) == {"token"}:
                plan = self.restore_plan
                if not plan or payload["token"] != plan["token"] or not plan["fits"]:
                    raise ValueError("Review the replacement drive again.")
                payload = {"plan": plan}
            elif action in ("restore", "plan-restore"):
                required = {"id", "destination", "empty_root", "expected_device"}
                if action == "plan-restore":
                    required |= {"source", "target"}
                if (not required <= set(payload) <= required | {"source", "target"}
                        or type(payload.get("expected_device")) is not int
                        or payload.get("empty_root") is not (action == "plan-restore")
                        or not all(isinstance(payload[k], str) for k in ("id", "destination"))
                        or not DISK.fullmatch(payload["destination"])
                        or ("source" in payload and (not isinstance(payload["source"], str)
                                                     or not (DISK.fullmatch(payload["source"]) or
                                                             action == "restore" and payload["source"] in localfolders.ROOTS)))
                        or not re.fullmatch("[a-f0-9]{32}", payload["id"])):
                    raise ValueError("Invalid restore request")
            elif set(payload) - ({"target", "changeset"} if action == "backup" else {"target"}):
                raise ValueError("Unexpected parameters")
            elif action == "backup":
                if "changeset" in payload:
                    review = self.job.get("review")
                    if (not review or self.job.get("action") != "backup" or self.job["status"] != "error"
                            or payload.get("target") != review["target"] or payload["changeset"] != review["changeset"]):
                        raise ValueError("Backup plan changed. Review it again.")
                selected = {payload["target"]} if "target" in payload else active
                states = self.engine.target_status()
                if not any(states[t] == "ready" for t in selected & active):
                    raise ValueError("Finish setup first.")
            job = dict(idle(), action=action, status="running", running=True,
                       started=datetime.now().astimezone().isoformat())
            if action in ("quick-check", "check") and payload.get("target"):
                job["target"] = payload["target"]
            if action == "rescue":
                # Keep the direction visible through inventory, HA export and file copying.
                destination = payload["target"]
                job.update(target=destination, sources=self.engine._groups(destination, active=True)[destination])
            if scheduled_at:
                self.maintenance.claim(action, scheduled_at)
            elif action not in ("check-smart",):
                self._warm_until = 0
            save(self.last_job, job)
            self.restore_plan = None
            self.job = job
            self._job_started = time.monotonic() if action in ("backup", "rescue", "check", "quick-check", "test-restore", "restore") else None
            self._phase_metrics.clear()
            self.telemetry.notify()
            threading.Thread(target=self._work, args=(action, payload), daemon=True).start()

    def tick(self, now):
        with self.lock:
            if self.job["running"] or self.mounting:
                return
            if self._claim_elapsed_slot(self.engine.config, now):
                self.start("backup", {})
                return
            if (self.engine.replacement or self.job.get("review") or self.restore_plan
                    or not self.engine.file_backup_ready()):
                return
            # A daily sensor refresh must not replace the visible backup job or its log.
            active = self.engine._groups(active=True)
            has_copy = bool(active and time.monotonic() < self._warm_until)
            action = self.maintenance.due(now, has_copy)
            if action in ("test-restore", "quick-check") and not active.keys() <= mounted_paths():
                # Reading procfs never wakes a disconnected or sleeping drive.
                action = self.maintenance.due(now, False)
            if action == "check-smart" and not self._checking_smart:
                self.maintenance.claim(action, now)
                self._checking_smart = True
            elif action in ("test-restore", "quick-check"):
                self.start(action, {}, scheduled_at=now)
                return
            else:
                return
        # The scheduler already runs in its own thread. Never hold the UI lock over HTTP.
        self._daily_smart()

    def scheduler(self):
        while True:
            time.sleep(20)
            try:
                now = datetime.now().astimezone()
                self.tick(now)
                if self.maintenance.pending(now):
                    threading.Thread(target=self.maintenance.send, args=(now,), daemon=True).start()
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
        self.send_header("Content-Type", mime if mime == "application/zip" else mime + "; charset=utf-8")
        if mime == "application/zip":
            self.send_header("Content-Disposition", 'attachment; filename="drive-backup-integration.zip"')
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/telemetry":
            native = self.server.control.native
            if not native.authorized(self.headers.get("Authorization", "")):
                return self.reply(401, {"error": "Authentication required."})
            try:
                return self.reply(200, native.read())
            except DISK_ERRORS:
                return self.reply(503, {"error": "Sensor data unavailable."})
        if self.client_address[0] != INGRESS:
            return self.reply(403, {"error": "Use Home Assistant Ingress."})
        path = urlsplit(self.path).path
        if path in FILES:
            file = HERE / "static" / FILES[path]
            return self.reply(200, file.read_bytes(), mimetypes.guess_type(file)[0] or "text/plain")
        if path == "/api/state":
            if urlsplit(self.path).query == "rescan=1":
                return self.reply(200, self.server.control.state(rescan=True))
            return self.reply(200, self.server.control.state())
        if path == "/api/pairing":
            pairing = self.server.control.native.pairing()
            if not pairing:
                return self.reply(503, {"error": "Pairing is not ready."})
            return self.reply(200, pairing)
        if path == "/api/integration.zip":
            return self.reply(200, integration_archive(MANIFEST.parent), "application/zip")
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
            if self.path == "/api/rescue-issues":
                if payload != {}:
                    raise ValueError("Invalid request")
                return self.reply(200, last_issues(self.server.control))
            if not isinstance(payload, dict) or not re.fullmatch(
                    r"/api/(file-mode|setup|manage|config|backup|check|quick-check|restore|plan-restore|finish-replacement|cancel-replacement|mount-drive|direct|maintenance|test-restore|smart|check-smart|rescue)",
                    self.path):
                raise ValueError("Invalid request")
            if self.path == "/api/direct":
                self.server.control.mount_drive(payload, archive=True)
            elif self.path == "/api/mount-drive":
                self.server.control.mount_drive(payload)
            else:
                self.server.control.start(self.path[5:], payload)
        except DISK_ERRORS as error:
            return self.reply(400, {"error": str(error)})
        self.reply(200, {"ok": True, "saved": True} if self.path in ("/api/file-mode", "/api/maintenance", "/api/smart") else {"ok": True})


if __name__ == "__main__":
    os.umask(0o077)
    control = Controller(Path("/data"))
    httpd = ThreadingHTTPServer(("0.0.0.0", 8099), Handler)
    httpd.control = control
    threading.Thread(target=control.scheduler, daemon=True).start()
    print(f"Drive Backup {VERSION} ready for Ingress ({time.tzname[0]})")
    def shutdown(*_):
        raise SystemExit

    signal.signal(signal.SIGTERM, shutdown)
    control.native.start()
    control.telemetry.start()
    try:
        httpd.serve_forever()
    finally:
        control.native.stop()
        control.telemetry.stop()
        httpd.server_close()
