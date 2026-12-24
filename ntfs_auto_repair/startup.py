"""Start selected Supervisor apps once per host boot, after verified NTFS checks."""
import json
import logging
import os
import re
import time
import uuid
from http.client import HTTPException
from pathlib import Path
from urllib import request

SUCCESS = {"clean", "repaired", "mirror_repaired", "mirror_restored"}
SLUG = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}")
API_ERRORS = (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError)


def boot_id():
    try:
        return str(uuid.UUID(Path("/proc/sys/kernel/random/boot_id").read_text().strip()))
    except (OSError, ValueError):
        return None


def api(path, body=None):
    """Use only the internal Supervisor. Never pass on the token or app options."""
    req = request.Request("http://supervisor/" + path,
                          data=None if body is None else json.dumps(body).encode(),
                          headers={"Authorization": "Bearer " + os.environ["SUPERVISOR_TOKEN"],
                                   "Content-Type": "application/json"})
    with request.urlopen(req, timeout=20 if body is not None else 5) as response:
        payload = json.load(response)
    if payload.get("result") != "ok":
        raise ValueError("Supervisor declined request")
    return payload.get("data") or {}


def identity(row):
    return row.get("by_id") or row["device"], row["uuid"].upper()


def connection(row):
    return identity(row), row["generation"], row["number"]


def targets(data, owner):
    """Keep installed, user-managed apps only. Names are display data."""
    if not SLUG.fullmatch(owner):
        raise ValueError("Unknown self")
    return {item["slug"]: {"slug": item["slug"], "name": item["name"],
                           "state": item["state"], "boot": "unknown"}
            for item in data["addons"]
            if SLUG.fullmatch(item["slug"]) and item["slug"] not in (owner, "self")
            and not item["slug"].endswith("_ntfs_auto_repair")
            and not item.get("system_managed") and item.get("available", True)}


class Startup:
    """All updates are serialized by the server lock. No disk result survives restart."""

    def __init__(self, database):
        self.database = database
        self.boot = boot_id()
        self.owner_boot = "unknown"
        self.available = False
        self.apps = {}
        self.checks = {}
        self.statuses = {}
        self.poll_at = 0
        self.ui_until = 0
        with database() as db:
            db.execute("CREATE TABLE IF NOT EXISTS startup (slug TEXT PRIMARY KEY, "
                       "disks TEXT NOT NULL, boot TEXT NOT NULL, outcome TEXT NOT NULL)")
            self.rules = {slug: json.loads(disks) for slug, disks in
                          db.execute("SELECT slug,disks FROM startup ORDER BY rowid")}
            self.handled = dict(db.execute("SELECT slug,outcome FROM startup WHERE boot=?", (self.boot,)))

    def config(self):
        return [{"slug": slug, "disks": disks} for slug, disks in self.rules.items()]

    def snapshot(self):
        self.ui_until = time.monotonic() + 60
        return dict(apps=[dict(app) for app in self.apps.values()], rules=self.config(), available=self.available,
                    boot=self.owner_boot, statuses=dict(self.statuses))

    def configure(self, rules, selected):
        if not isinstance(rules, list):
            raise ValueError
        new = {}
        for rule in rules:
            if not isinstance(rule, dict) or set(rule) != {"slug", "disks"}:
                raise ValueError
            slug, volumes = rule["slug"], rule["disks"]
            if (not isinstance(slug, str) or not SLUG.fullmatch(slug) or slug in new
                    or not isinstance(volumes, list) or not volumes
                    or not all(isinstance(pair, list) and len(pair) == 2 and
                               all(isinstance(v, str) for v in pair) for pair in volumes)):
                raise ValueError
            disks = sorted(volumes)
            keys = set(map(tuple, disks))
            if len(keys) != len(disks):
                raise ValueError
            if self.rules.get(slug) != disks:
                if not self.boot or not self.available or slug not in self.apps or not keys <= selected:
                    raise LookupError
            new[slug] = disks
        with self.database() as db:
            for slug in self.rules.keys() - new.keys():
                db.execute("DELETE FROM startup WHERE slug=?", (slug,))
            for slug, disks in new.items():
                if self.rules.get(slug) != disks:
                    # Never start a service as a side effect of editing a rule.
                    db.execute("INSERT OR REPLACE INTO startup VALUES (?,?,?,?)",
                               (slug, json.dumps(disks), self.boot, "next_boot"))
            handled = dict(db.execute("SELECT slug,outcome FROM startup WHERE boot=?", (self.boot,)))
        self.rules = new
        self.handled = handled
        self.statuses = {s: handled.get(s, "supervisor_wait") for s in new}
        self.poll_at = 0

    def mark(self, slug, outcome):
        with self.database() as db:
            db.execute("UPDATE startup SET boot=?,outcome=? WHERE slug=?", (self.boot, outcome, slug))
        self.handled[slug] = self.statuses[slug] = outcome
        logging.info("Startup %s: %s", slug, outcome)

    def discover(self):
        own = api("addons/self/info")
        self.apps = targets(api("addons"), own["slug"])
        self.owner_boot = own["boot"]
        self.available = True

    def disk_status(self, slug, selected, rows):
        for pair in self.rules[slug]:
            key = tuple(pair)
            if key not in selected:
                return "invalid_disk"
            matches = [row for row in rows if identity(row) == key]
            if not matches:
                return "waiting_disk"
            if len(matches) != 1:
                return "blocked"
            result = self.checks.get(connection(matches[0]))
            if not result:
                return "checking"
            if result not in SUCCESS:
                return "blocked"
        return None if self.rules[slug] else "invalid_disk"

    def evaluate(self, slug, enabled, selected, inventory):
        if not self.boot:
            return "boot_unknown"
        if slug not in self.apps or not SLUG.fullmatch(slug):
            return "missing_app"
        info = api(f"addons/{slug}/info")
        if info.get("slug") != slug or info.get("system_managed"):
            return "unsupported"
        state = info["state"]
        self.apps[slug].update(boot=info["boot"], state=state)
        if info["boot"] != "manual":
            return "boot_conflict"
        if self.owner_boot != "auto":
            return "own_boot"
        if not enabled:
            return "paused"
        previous = self.handled.get(slug)
        if previous in ("starting", "uncertain", "failed") and state == "started":
            self.mark(slug, "started")
            return "started"
        if previous == "starting" and state == "error":
            self.mark(slug, "failed")
            return "failed"
        if previous:
            return "uncertain" if previous == "starting" and state != "startup" else previous
        if state in ("started", "startup"):
            self.mark(slug, "already_running")
            return "already_running"
        # Supervisor may report the previous container's exit before this
        # boot's first start. Both inactive states must pass the same checks.
        if state not in ("stopped", "error"):
            return "supervisor_wait"
        # Do not wait for the full HA startup before starting storage providers.
        if api("info").get("state") not in ("startup", "running"):
            return "supervisor_wait"
        wait = self.disk_status(slug, selected, inventory())
        if wait:
            return wait
        # Commit before the POST. A lost response or container restart must not
        # cause a second start, including after an intentional manual stop.
        self.mark(slug, "starting")
        try:
            api(f"addons/{slug}/start", {})
            state = api(f"addons/{slug}/info")["state"]
            self.apps[slug]["state"] = state
            result = {"started": "started", "startup": "starting", "error": "failed"}.get(state, "uncertain")
        except API_ERRORS:
            result = "uncertain"
            logging.warning("Supervisor did not confirm startup of %s", slug)
        self.mark(slug, result)
        return result

    def poll(self, enabled, selected, inventory):
        now = time.monotonic()
        pending = any(self.handled.get(s) not in ("next_boot", "started", "already_running")
                      for s in self.rules)
        if now < self.poll_at or (not pending and self.ui_until < now):
            return
        try:
            self.discover()
        except API_ERRORS:
            self.available = False
            self.statuses = dict.fromkeys(self.rules, "supervisor_wait")
            return
        for slug in self.rules:
            try:
                self.statuses[slug] = self.evaluate(slug, enabled, selected, inventory)
            except API_ERRORS:
                self.statuses[slug] = "supervisor_wait"
        self.poll_at = time.monotonic() + (5 if self.rules else 45)
