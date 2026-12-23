"""Independent, local-calendar checks and privacy-safe Home Assistant alerts."""
from __future__ import annotations

from datetime import timedelta
import json
from threading import RLock

import supervisor
from storage import read_json, save

DEFAULTS = dict(integrity=True, sample=True, smart=True, notify=True)
ACTIONS = {"check": "integrity", "quick-check": "integrity", "test-restore": "sample", "check-smart": "smart"}
ALERTS = {
    "backup": ("Záloha se nezdařila.", "Backup failed."),
    "rescue": ("Záloha s vynecháním chyb není úplná.", "The backup that skips unreadable items is incomplete."),
    "check": ("Kontrola integrity se nezdařila.", "Integrity check failed."),
    "quick-check": ("Rychlá kontrola se nezdařila.", "Quick check failed."),
    "test-restore": ("Zkušební obnova se nezdařila.", "Test restore failed."),
    "check-smart": ("SMART hlásí problém s diskem.", "SMART reported a drive problem."),
}


def _settings(config):
    if (not isinstance(config, dict) or set(config) != set(DEFAULTS)
            or any(type(v) is not bool for v in config.values())):
        raise ValueError("Invalid maintenance settings.")
    return config.copy()


def _alert(action):
    # Fixed endpoint and text only. Paths, filenames and server errors stay in Ingress.
    cz = False
    try:
        with supervisor._request("GET", "/core/api/config", timeout=5) as response:
            cz = json.loads(response.read(1024 * 1024)).get("language", "").startswith("cs")
    except Exception:
        pass
    notice = ALERTS[action][0 if cz else 1]
    detail = ("Podrobnosti najdete v protokolu úlohy v doplňku Drive Backup."
              if cz else "Open the job log in Drive Backup for details.")
    body = dict(title="Drive Backup", message=f"{notice} {detail}",
                notification_id="drive_backup_" + action.replace("-", "_"))
    with supervisor._request("POST", "/core/api/services/persistent_notification/create",
                             body, timeout=8) as response:
        response.read(65536)


class Maintenance:
    """Save claims before starting work to survive restarts and repeated local times."""

    def __init__(self, data):
        self.path = data / "maintenance.json"
        self.lock = RLock()
        self.sending = False
        stored = read_json(self.path, limit=None) if self.path.exists() else {}
        self.config = _settings(stored.get("config", DEFAULTS))
        self.last = stored.get("last", {})
        self.claims = stored.get("claims", {})
        self.outbox = stored.get("outbox", {})
        self.rescue = stored.get("rescue")
        # Keep an inventory on the system disk so loss of a completed rescue
        # can't look like an empty folder. Import the last 0.13.0 record too.
        self.rescues = stored.get("rescues", {})
        if not isinstance(self.rescues, dict) or any(
                not isinstance(folders, list) or not all(isinstance(p, str) for p in folders)
                for folders in self.rescues.values()):
            raise ValueError("Invalid rescue records.")
        if self.rescue:
            self._remember_rescue()
        if not all(isinstance(d, dict) for d in (self.last, self.claims, self.outbox)):
            raise ValueError("Invalid maintenance records.")

    def _remember_rescue(self):
        folders = self.rescues.setdefault(self.rescue["target"], [])
        if self.rescue["folder"] not in folders:
            folders.append(self.rescue["folder"])

    def _save(self):
        save(self.path, dict(config=self.config, last=self.last, claims=self.claims,
                             outbox=self.outbox, rescue=self.rescue, rescues=self.rescues))

    def configure(self, config):
        with self.lock:
            updated = _settings(config)
            old, queued = self.config, self.outbox
            self.config = updated
            if not updated["notify"]:
                self.outbox = {}
            try:
                self._save()
            except Exception:
                self.config, self.outbox = old, queued
                raise

    def snapshot(self):
        with self.lock:
            return dict(config=self.config.copy(), last=self.last.copy())

    def next_integrity(self, now):
        """Return the next scheduled HA local time, independent of browser timezone."""
        with self.lock:
            if not self.config["integrity"]:
                return None
            first = now.replace(day=1, hour=3, minute=0, second=0, microsecond=0, tzinfo=None)
            for _ in range(2):
                slot = first + timedelta(days=(6 - first.weekday()) % 7)
                if self.claims.get("integrity", "") < self._slot("integrity", slot):
                    return slot.isoformat()
                first = (first + timedelta(days=32)).replace(day=1)
            return None

    @staticmethod
    def _slot(kind, now):
        return now.date().isoformat()[:10 if kind == "smart" else 7]

    def due(self, now, has_backup):
        """The caller offers monthly checks only during a fresh backup session."""
        with self.lock:
            first_sunday = 1 + (6 - now.replace(day=1).weekday()) % 7
            for key, day in (("sample", 1), ("integrity", first_sunday), ("smart", 1)):
                if not self.config[key] or self.claims.get(key, "") >= self._slot(key, now):
                    continue
                if key == "smart":
                    return "check-smart"
                if has_backup and (now.day, now.hour) >= (day, 3):
                    return "test-restore" if key == "sample" else "quick-check"
            return None

    def claim(self, action, now):
        key = ACTIONS[action]
        with self.lock:
            self.claims[key] = self._slot(key, now)
            self._save()

    def record(self, action, status, now, result=None, *, target=None):
        with self.lock:
            key = ACTIONS.get(action)
            if key and not target:
                self.last[key] = {**(result or {}), "time": now.isoformat(), "status": status}
                if key == "integrity":
                    self.last[key]["mode"] = "quick" if action == "quick-check" else "full"
            if action == "rescue" and result:
                self.rescue = dict(result, target=target, time=now.isoformat())
                self._remember_rescue()
            if (self.config["notify"] and action in ALERTS and status in ("error", "problem")
                    and (action != "check-smart" or status == "problem")):
                self.outbox[action] = dict(at=now.timestamp(), attempt=0)
            if key or action in ("backup", "rescue"):
                self._save()

    def pending(self, now):
        with self.lock:
            if self.config["notify"] and not self.sending:
                return next((k for k, v in self.outbox.items()
                             if k in ALERTS and v["at"] <= now.timestamp()), None)

    def send(self, now):
        """Retry failed deliveries without retrying the disk operation itself."""
        with self.lock:
            action = self.pending(now)
            if not action:
                return
            self.sending = True
            item = self.outbox[action]
        try:
            _alert(action)
            ok = True
        except Exception:
            ok = False
        with self.lock:
            self.sending = False
            if self.outbox.get(action) is not item:
                return
            self.last["notify"] = dict(time=now.isoformat(), status="ok" if ok else "error")
            if ok or item["attempt"] >= 3:
                del self.outbox[action]
            else:
                item["at"] = (now + timedelta(minutes=(1, 5, 30)[item["attempt"]])).timestamp()
                item["attempt"] += 1
            self._save()
