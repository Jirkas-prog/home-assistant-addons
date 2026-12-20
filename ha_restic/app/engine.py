"""A generation links one independent HA archive to one complete Restic snapshot."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from copy import copy, deepcopy
from datetime import datetime, timezone
from pathlib import Path
import re
import secrets
import shutil
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from restic import Restic, validate_restore
from metrics import PhaseProgress
from retention import (DEFAULT_DAILY, DEFAULT_WEEKLY, Generation, make_room, normal_removals,
                       validate_retention)
from storage import (atomic, digest, list_mounts, mark_replacement, matches_volume, read_json,
                     regular, restore_capacity, same_drive, save, subdir, sync_dir, validate_pair,
                     volume_marker)
from supervisor import create_archive, configure_archive
import direct

DEFAULTS = dict(source="", target="", schedule="01:00", enabled=False, accepted=False, reserve_gb=50,
                policy=dict(weekdays=list(range(1, 8)), keep_daily=DEFAULT_DAILY, keep_weekly=DEFAULT_WEEKLY))
GB = 1_000_000_000
APP_FOLDER = "ResticBackup"
MANAGED_FIELDS = {"jobs", "accepted", "enabled", "schedule", "reserve_gb"}
DISK = re.compile(r"/(?:media|share)/[A-Za-z0-9_-]+")
DISK_ERRORS = (ValueError, KeyError, TypeError, OSError, RuntimeError)


def job_list(config):
    """A 0.2.0 pair is active even when the global timer is disabled."""
    if "jobs" in config:
        return config["jobs"]
    if config["source"]:
        return [dict(source=config["source"], target=config["target"], enabled=True)]
    return []


def _managed_config(config, *, current_policy=None):
    if (not isinstance(config, dict) or set(config) - {"policy"} != MANAGED_FIELDS
            or not isinstance(config["jobs"], list)):
        raise ValueError("Invalid backup jobs")
    config = deepcopy(config)
    seen, sources, targets = set(), set(), set()
    for job in config["jobs"]:
        if not isinstance(job, dict) or set(job) != {"source", "target", "enabled"}:
            raise ValueError("Invalid backup job")
        src, dst = job["source"], job["target"]
        if (not isinstance(src, str) or not DISK.fullmatch(src) or not isinstance(dst, str)
                or (dst and (not DISK.fullmatch(dst) or not dst.startswith("/share/")))
                or type(job["enabled"]) is not bool):
            raise ValueError("Invalid job source or destination")
        if (src, dst) in seen:
            raise ValueError("Duplicate backup job")
        seen.add((src, dst))
        sources.add(src)
        if dst:
            targets.add(dst)
        else:
            job["enabled"] = False
    if sources & targets:
        raise ValueError("A backup disk cannot also be a source.")
    if type(config["enabled"]) is not bool or type(config["accepted"]) is not bool:
        raise ValueError("Invalid backup settings")
    if not any(j["enabled"] for j in config["jobs"]):
        config["enabled"] = False
    first = next((j for j in config["jobs"] if j["target"]), None)
    first = first or next(iter(config["jobs"]), DEFAULTS)
    config.update(source=first["source"], target=first["target"])
    validate_settings(config, current_policy=current_policy)
    if current_policy is not None and "policy" not in config:
        config["policy"] = deepcopy(current_policy)
    return config


def _row_sources(row):
    return row.get("sources", [row["source"]])


def validate_policy(policy):
    if not isinstance(policy, dict) or set(policy) != {"weekdays", "keep_daily", "keep_weekly"}:
        raise ValueError("Invalid backup policy.")
    days = policy["weekdays"]
    if (not isinstance(days, list) or not 1 <= len(days) <= 7
            or any(type(day) is not int or not 1 <= day <= 7 for day in days)
            or days != sorted(set(days))):
        raise ValueError("Select at least one weekday in ISO order (1–7).")
    validate_retention(policy["keep_daily"], policy["keep_weekly"])


def validate_settings(config, *, current_policy=None):
    if not isinstance(config, dict) or set(config) - {"jobs", "policy"} != DEFAULTS.keys() - {"policy"}:
        raise ValueError("Invalid settings")
    if "policy" in config:
        validate_policy(config["policy"])
        if current_policy is not None and config["policy"] != current_policy:
            raise ValueError("Use schedule settings to change the backup policy.")
    if (type(config["accepted"]) is not bool or (not config["accepted"] and ("jobs" not in config or config["target"]))
            or type(config["enabled"]) is not bool):
        raise ValueError("Confirm that the backup disk will contain readable secrets.")
    if not isinstance(config["schedule"], str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", config["schedule"]):
        raise ValueError("Invalid schedule")
    if type(config["reserve_gb"]) is not int or not 1 <= config["reserve_gb"] <= 1000:
        raise ValueError("Reserve must be between 1 and 1000 GB.")
    if not all(isinstance(config[k], str) for k in ("source", "target")):
        raise ValueError("Invalid disk selection")


def signature(key, row):
    return hmac.new(key, json.dumps(row, sort_keys=True).encode(), hashlib.sha256).hexdigest()


def generation(row):
    return Generation(row['id'], datetime.fromisoformat(row['time']).astimezone())


def _retention(rows, sources, policy=None):
    """Plan one target's rotation from its verified manifests, newest first.

    A shared generation survives if any of its sources needs it. A paused or
    detached source keeps its history until it is explicitly included again.
    """
    if policy is None:
        policy = DEFAULTS["policy"]
    active = set(sources)
    cohorts = {}
    protected = set()
    versions = []
    for row in rows:
        paths = _row_sources(row)
        if not active.issuperset(paths):
            continue
        version = generation(row)
        versions.append(version)
        for path in paths:
            if path not in cohorts:
                protected.add(version.id)
                cohorts[path] = []
            cohorts[path].append(version)

    # Days and weeks without a backup of this particular source do not count.
    keep = set()
    for versions_for_source in cohorts.values():
        expired = set(normal_removals(versions_for_source, keep_daily=policy["keep_daily"],
                                      keep_weekly=policy["keep_weekly"]))
        keep.update(v.id for v in versions_for_source if v not in expired)
    normal = [v for v in reversed(versions) if v.id not in keep]
    # make_room always leaves its newest element in place. Also withhold
    # other sources' newest copies when assembling the first shared backup.
    pressure = [v for i, v in enumerate(versions) if i == 0 or v.id not in protected]
    return protected, normal, pressure


class Engine:
    def __init__(self, data: Path, log):
        self.data = data
        self.log = log
        self.phase = None
        self.settings = data / "settings.json"
        self.key = data / "recovery.key"
        self.config = read_json(self.settings, limit=None) if self.settings.exists() else deepcopy(DEFAULTS)
        # Upgrade in memory without touching the old file on startup.
        if "policy" not in self.config:
            self.config["policy"] = deepcopy(DEFAULTS["policy"])
        # Keep the repository binding in the same atomic file as the schedule.
        # It is restored by HA, but is never part of editable UI settings.
        self._volumes = self.config.pop("source_volumes", {})
        self._routes = self.config.pop("archive_routes", {})
        if not isinstance(self._routes, dict):
            raise ValueError(direct.INVALID)
        for target, route in self._routes.items():
            direct.validate(target, route)
        self.replacement = self.config.pop("replacement", None)
        if (not isinstance(self._volumes, dict)
                or not all(isinstance(v, str) and v for v in self._volumes.values())):
            raise ValueError("Invalid source identities in settings.")
        if self.replacement is not None:
            if (not isinstance(self.replacement, dict)
                    or self.replacement.get("status") not in ("restoring", "interrupted", "verified")
                    or self.config["enabled"]):
                raise ValueError("Invalid replacement state.")
            if self.replacement["status"] == "restoring":
                self.replacement["status"] = "interrupted"
        self._fingerprint = self.config.pop("repository_sha256", None)
        self._bindings = self.config.pop("repositories", {})
        if not isinstance(self._bindings, dict):
            raise ValueError("Invalid repository identities in settings.")
        if self._fingerprint is not None:
            self._bindings.setdefault(self.config["target"], self._fingerprint)
        if (any(not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value)
                for value in self._bindings.values())
                or self._bindings.get(self.config["target"]) != self._fingerprint):
            raise ValueError("Invalid repository identity in settings.")
        if "jobs" in self.config:
            self.config = _managed_config({k: self.config[k] for k in MANAGED_FIELDS | {"policy"}})
        elif self.config != DEFAULTS:
            validate_settings(self.config)
        else:
            # JSON booleans and floats can compare equal to integer defaults.
            validate_policy(self.config["policy"])

    def _commit(self, config, fingerprint, bindings=None, *, volumes=None, replacement=None, routes=None):
        stored = deepcopy(config)
        # Keep the original settings format for installations using the defaults.
        if stored.get("policy") == DEFAULTS["policy"]:
            del stored["policy"]
        if routes is None:
            routes = self._routes
        if routes:
            stored["archive_routes"] = routes
        if volumes is None:
            volumes = self._volumes
        if volumes:
            stored["source_volumes"] = volumes
        if replacement is not None:
            stored["replacement"] = replacement
        if bindings is None:
            bindings = {config["target"]: fingerprint} if fingerprint else {}
        if "jobs" in stored:
            stored["repositories"] = bindings
        if fingerprint is not None:
            stored["repository_sha256"] = fingerprint
        save(self.settings, stored)
        self._routes = deepcopy(routes)
        self._volumes = volumes.copy()
        self.replacement = replacement
        self._bindings = bindings.copy()
        self._fingerprint = fingerprint
        self.config = deepcopy(config)

    def _require_idle_drives(self):
        if self.replacement is not None:
            raise RuntimeError("Finish or cancel the current drive replacement first.")

    def _source_volumes(self, config, mounts):
        """Bind new sources only. A missing disk cannot silently be replaced."""
        volumes = {}
        for job in job_list(config):
            path = job["source"]
            volume = self._volumes.get(path) or mounts.get(path, {}).get("volume")
            if volume:
                volumes[path] = volume
        return volumes

    def _check_source(self, mounts, source):
        if source in self._volumes and not matches_volume(mounts[source], self._volumes[source]):
            raise RuntimeError("Source drive changed. Check the drive assignments.")

    def changed_sources(self, mounts):
        return sorted(path for path, volume in self._volumes.items()
                      if path in mounts and not matches_volume(mounts[path], volume))

    def set_schedule(self, enabled, schedule, reserve_gb, *, policy=None):
        """A missing drive must not prevent the operator pausing the schedule."""
        self._require_idle_drives()
        config = dict(self.config, enabled=enabled, schedule=schedule, reserve_gb=reserve_gb)
        if policy is not None:
            config["policy"] = policy
        validate_settings(config)
        if not any(j["enabled"] and j["target"] for j in job_list(config)):
            config["enabled"] = False
        self._commit(config, self._fingerprint, self._bindings)

    def configure(self, config):
        self.setup(config)

    def archive_state(self):
        return {target: direct.public(target, self._routes.get(target)) for target in self._groups()}

    def set_archive(self, payload):
        self._require_idle_drives()
        if not isinstance(payload, dict) or set(payload) != {"action", "target"}:
            raise ValueError(direct.INVALID)
        target, action = payload["target"], payload["action"]
        if not isinstance(target, str) or target not in self._groups() or target not in self._bindings:
            raise ValueError(direct.INVALID)
        view = self._view(target, self._groups()[target])
        mounts = view._mounts()
        base = view._base()
        routes = deepcopy(self._routes)
        if action == "local":
            routes.pop(target, None)
        else:
            routes[target] = configure_archive(action, base.parent, view._fingerprint, routes.get(target))
        if view._mounts()[target]["dev"] != mounts[target]["dev"]:
            raise RuntimeError(direct.DISK)
        view._base()
        self._commit(self.config, self._fingerprint, self._bindings, routes=routes)

    def _view(self, target, sources):
        """A per-operation view keeps other drives and concurrent UI reads isolated."""
        view = copy(self)
        view._sources = tuple(sources)
        view.config = dict(self.config, source=view._sources[0], target=target)
        view._fingerprint = self._bindings.get(target)
        return view

    def _groups(self, target=None, *, active=False):
        groups = {}
        for job in job_list(self.config):
            dst = job["target"]
            if dst and (target is None or dst == target) and (not active or job["enabled"]):
                groups.setdefault(dst, []).append(job["source"])
        if target is not None and not groups:
            raise ValueError("Unknown or inactive backup destination.")
        return groups

    def _setup_mounts(self, config, previous=None):
        mounts = list_mounts()
        for source in getattr(self, "_sources", [config["source"]]):
            validate_pair(mounts, source, config["target"])
            self._check_source(mounts, source)
            if previous is not None:
                for path in (source, config["target"]):
                    if mounts[path]["dev"] != previous[path]["dev"]:
                        raise RuntimeError("A disk changed during setup. Check both drives.")
            self._readable(source)
        return mounts

    @staticmethod
    def _readable(path):
        source = Path(path)
        if os.path.lexists(source / APP_FOLDER):
            raise RuntimeError("The source drive contains a ResticBackup folder.")
        with os.scandir(source) as entries:
            next(entries, None)  # Reading an empty drive is valid during setup.

    @staticmethod
    def _identity(base):
        repo = subdir(base, "repository", create=False)
        for name in ("keys", "data", "index", "snapshots", "locks"):
            subdir(repo, name, create=False)
        config = regular(repo / "config")
        if not 0 < config.stat().st_size <= 65536:
            raise RuntimeError("Invalid Restic repository configuration.")
        return digest(config)

    def setup_status(self, states=None):
        """Local checks only. An absent bound repository is never a new drive."""
        if states is None:
            states = self.target_status()
        if not states:
            return "waiting" if job_list(self.config) else "new"
        active = self._groups(active=True)
        considered = {states[t] for t in (active or states)}
        return "ready" if "ready" in considered else "pending" if "pending" in considered else "offline"

    def target_status(self):
        active = self._groups(active=True)
        return {t: self._view(t, active.get(t, sources))._status()
                for t, sources in self._groups().items()}

    def _status(self):
        try:
            self._setup_mounts(self.config)
            target = Path(self.config["target"])
            if not self._fingerprint and not os.path.lexists(target / APP_FOLDER):
                return "pending"
            base = self._base()
            if not self._fingerprint and not os.path.lexists(base / "repository" / "config"):
                return "pending"
            if not self._fingerprint:
                self._identity(base)
            for name in ("HA", "history"):
                subdir(base, name, create=False)
            regular(base / "RECOVERY.txt")
            return "ready" if self._fingerprint else "pending"
        except (ValueError, RuntimeError, OSError):
            return "offline"

    def _verify_setup(self, base, key):
        """Never adopt unrelated data or silently initialize a broken repository."""
        if any(f.name not in {"HA", "history", "repository", "RECOVERY.txt", "recovery.key"}
               for f in base.iterdir()):
            raise RuntimeError("Unknown files in ResticBackup. No files were replaced.")
        if not hmac.compare_digest(self._read_key(base / "recovery.key"), key):
            raise RuntimeError("The selected disk belongs to another installation.")
        fingerprint = self._identity(base)
        if (self._fingerprint and base == Path(self.config["target"]) / APP_FOLDER
                and fingerprint != self._fingerprint):
            raise RuntimeError("The repository on the configured drive has changed.")
        repo = Restic(base / "repository", base / "recovery.key", self.log)
        rows = self._records(base, key=key)
        expected = {row["id"] + ".json" for row in rows}
        if {f.name for f in (base / "history").iterdir()} != expected:
            raise RuntimeError("Unexpected history files. Resolve interrupted backups before setup.")
        if {f.name for f in (base / "HA").iterdir()} != {Path(row["archive"]).name for row in rows}:
            raise RuntimeError("Untracked Home Assistant archives found. Check the HA folder.")
        self.log("Checking Restic repository and backup history", 55)
        snapshots = repo.snapshots()
        self._match(rows, snapshots)
        if len(snapshots) != len(rows):
            raise RuntimeError("The repository contains untracked snapshots.")
        repo.run("check")
        # Prove data can be written even on mounts whose access flags are unreliable.
        for name in ("HA", "history"):
            with tempfile.TemporaryFile(dir=base / name) as probe:
                probe.write(b"1")
                probe.flush()
                os.fsync(probe.fileno())
        return fingerprint

    def setup(self, config, devices=None):
        """Prepare and verify a local disk without taking a backup or rotating data."""
        self._require_idle_drives()
        validate_settings(config, current_policy=self.config["policy"])
        if "jobs" in config:
            raise ValueError("Use multi-drive setup for a list of jobs.")
        config = dict(config, policy=self.config["policy"])
        key, fingerprint = self._prepare(config, devices)
        if not os.path.lexists(self.key):
            atomic(self.key, key)
        self._commit(config, fingerprint, volumes=self._source_volumes(config, self._setup_mounts(config)))
        self.log("Setup complete", 100)

    def _prepare(self, config, devices=None, key_hint=None):
        self.log("Checking source and backup drives", 5)
        mounts = self._setup_mounts(config)
        selected = [*getattr(self, "_sources", [config["source"]]), config["target"]]
        if devices is not None and devices != [mounts[path]["dev"] for path in selected]:
            raise RuntimeError("A disk changed during setup. Check both drives.")
        target = Path(config["target"])
        reserve = config["reserve_gb"] * GB
        if reserve >= mounts[str(target)]["total"]:
            raise ValueError("Reserve exceeds disk capacity.")
        if reserve >= mounts[str(target)]["free"]:
            raise RuntimeError("Insufficient free space for the configured reserve.")
        base = target / APP_FOLDER
        local_key = key_hint or (self._read_key(self.key) if os.path.lexists(self.key) else None)
        guide = Path(__file__).with_name("RECOVERY.txt").read_bytes()
        if os.path.lexists(base):
            self.log("Opening the existing backup disk", 20)
            subdir(target, APP_FOLDER, create=False)
            if not (base / "recovery.key").exists():
                raise RuntimeError("The existing ResticBackup folder has no recovery key. Nothing was replaced.")
            key = local_key or self._read_key(base / "recovery.key")
            fingerprint = self._verify_setup(base, key)
            self._setup_mounts(config, mounts)
            if os.path.lexists(base / "RECOVERY.txt"):
                regular(base / "RECOVERY.txt")
            else:
                atomic(base / "RECOVERY.txt", guide)
        else:
            if self._fingerprint and config["target"] == self.config["target"]:
                raise RuntimeError("Configured repository missing. Check the original backup drive.")
            if not local_key and self._bindings:
                raise RuntimeError("Missing recovery key. Connect the original backup drive.")
            key = local_key or secrets.token_hex(32).encode() + b"\n"
            self.log("Creating the backup folders and recovery key", 20)
            # Publish only a fully initialized tree. A failure during Restic init
            # cannot leave half-created data at the permanent path.
            with tempfile.TemporaryDirectory(dir=target, prefix=".ha-restic-") as directory:
                staging = Path(directory)
                self._setup_mounts(config, mounts)
                atomic(staging / "recovery.key", key)
                atomic(staging / "RECOVERY.txt", guide)
                subdir(staging, "HA")
                subdir(staging, "history")
                repo = Restic(subdir(staging, "repository"), staging / "recovery.key", self.log)
                self.log("Initializing the Restic repository", 35)
                repo.initialize()
                fingerprint = self._verify_setup(staging, key)
                self._setup_mounts(config, mounts)
                if os.path.lexists(base):
                    raise RuntimeError("Backup folder appeared during setup. Nothing was replaced.")
                staging.rename(base)
                sync_dir(target)

        self.log("Verifying the selected backup disk", 90)
        current = self._setup_mounts(config, mounts)
        subdir(target, APP_FOLDER, create=False)
        if (self._identity(base) != fingerprint or self._read_key(base / "recovery.key") != key
                or current[str(target)]["free"] < reserve):
            raise RuntimeError("Backup drive changed or has insufficient free space.")
        return key, fingerprint

    def plan_management(self, config, devices):
        """Check consent and selected mounts without modifying settings or disks."""
        self._require_idle_drives()
        config = _managed_config(config, current_policy=self.config["policy"])
        if not isinstance(devices, dict) or any(
                not isinstance(path, str) or not DISK.fullmatch(path) or type(dev) is not int
                for path, dev in devices.items()):
            raise ValueError("Expected the selected drive identities.")
        old = {(j["source"], j["target"]): j["enabled"] for j in job_list(self.config)}
        known_sources = {source for source, _ in old}
        mounts = list_mounts() if config["jobs"] else {}
        targets = {j["target"] for j in config["jobs"] if j["target"]}
        bindings = {t: self._bindings[t] for t in targets if t in self._bindings}
        prepare = {}
        sources = {j["source"] for j in config["jobs"]}
        for target in targets.intersection(mounts):
            for other in (sources | targets).intersection(mounts) - {target}:
                if same_drive(mounts[other], mounts[target]):
                    raise ValueError("Select physically separate source and backup drives.")
        for job in config["jobs"]:
            src, dst = job["source"], job["target"]
            previous = old.get((src, dst))
            # Removing, retaining or pausing a known pair never requires its media.
            if not dst and src in known_sources:
                continue
            if previous is not None and (not job["enabled"] or previous):
                bound = dst in bindings and os.path.lexists(self.key)
                if bound or not all(p in mounts and p in devices for p in (src, dst)):
                    continue
            for path in (src, dst) if dst else (src,):
                if path not in mounts or devices.get(path) != mounts[path]["dev"]:
                    raise RuntimeError("Drive selection changed. Review the connected drives.")
            self._readable(src)
            if dst:
                validate_pair(mounts, src, dst)
                prepare.setdefault(dst, []).append(src)
        return config, mounts, bindings, prepare

    def manage(self, config, devices):
        """Recheck the selection in the worker and publish only verified destinations."""
        config, mounts, bindings, prepare = self.plan_management(config, devices)

        # When recovering the app, discover its existing key before creating
        # additional repositories. Never write a key for a waiting-only list.
        key = None
        for target in sorted(prepare, key=lambda t: not os.path.lexists(Path(t) / APP_FOLDER)):
            view = self._view(target, prepare[target])
            candidate = dict(config, source=view._sources[0], target=target)
            expected = [devices[path] for path in (*view._sources, target)]
            key, bindings[target] = view._prepare(candidate, expected, key)
        if key is not None:
            for target, paths in prepare.items():
                view = self._view(target, paths)
                view._setup_mounts(view.config, mounts)
                base = subdir(Path(target), APP_FOLDER, create=False)
                if view._identity(base) != bindings[target] or self._read_key(base / "recovery.key") != key:
                    raise RuntimeError("Backup disk changed before setup finished.")
            if not os.path.lexists(self.key):
                atomic(self.key, key)
        self._commit(config, bindings.get(config["target"]), bindings,
                     volumes=self._source_volumes(config, mounts))
        self.log("Setup complete", 100)

    @staticmethod
    def _read_key(path):
        if regular(path).stat().st_size != 65:
            raise RuntimeError("Invalid recovery key file.")
        key = path.read_bytes()
        if not re.fullmatch(rb"[0-9a-f]{64}\n", key):
            raise RuntimeError("Invalid recovery key.")
        return key

    def _mounts(self, backup=False):
        if not self.config["accepted"]:
            raise RuntimeError("Finish setup first.")
        mounts = list_mounts()
        for path in getattr(self, "_sources", [self.config["source"]]):
            validate_pair(mounts, path, self.config["target"], allow_missing_source=not backup)
            if backup:
                self._check_source(mounts, path)
        return mounts

    def _base(self):
        target = Path(self.config["target"])
        base = subdir(target, APP_FOLDER, create=False)
        key = self._read_key(self.key)
        if not hmac.compare_digest(self._read_key(base / "recovery.key"), key):
            raise RuntimeError("Wrong backup disk or key. No operation was performed.")
        if self._fingerprint and self._identity(base) != self._fingerprint:
            raise RuntimeError("The configured Restic repository has changed.")
        return base

    def _repository(self, base):
        path = subdir(base, "repository", create=False)
        regular(path / "config")
        return Restic(path, self.key, self.log)

    def history(self, issues=None, target=None):
        rows = []
        for dst, sources in self._groups(target).items():
            view = self._view(dst, sources)
            try:
                for row in view._history(issues):
                    rows.append(dict(row, target=dst, sources=list(_row_sources(row))))
            except DISK_ERRORS as error:
                if issues is None:
                    raise
                issues.append(f"{dst}: {error}")
        return sorted(rows, key=lambda row: (generation(row).time.timestamp(), row["id"]), reverse=True)

    def _history(self, issues=None):
        self._mounts()
        if not self._fingerprint and not (Path(self.config["target"]) / APP_FOLDER).exists():
            return []
        return self._records(self._base(), issues)

    @staticmethod
    def _record(record, key):
        row = read_json(record, limit=1024 * 1024)
        if not isinstance(row, dict):
            raise RuntimeError("Invalid backup manifest.")
        signed = row.pop("signature", "")
        if (not hmac.compare_digest(signed, signature(key, row))
                or not re.fullmatch("[a-f0-9]{32}", record.stem)
                or row["id"] != record.stem
                or not re.fullmatch("[a-f0-9]{64}", row["snapshot"])
                or not re.fullmatch(r"HA/ha-[0-9TZ]+-[a-f0-9]{6,32}\.tar", row["archive"])):
            raise RuntimeError("Invalid backup manifest. Automatic removal blocked.")
        paths = _row_sources(row)
        if (not isinstance(paths, list) or not paths or paths[0] != row["source"]
                or not all(isinstance(s, str) and DISK.fullmatch(s) for s in paths)
                or len(paths) != len(set(paths))):
            raise RuntimeError("Invalid backup source list.")
        generation(row)
        return row

    def _records(self, base, issues=None, *, key=None):
        if key is None:
            key = self._read_key(self.key)
        history = subdir(base, "history", create=False)
        archives = subdir(base, "HA", create=False)
        rows = []
        for record in history.glob("*.json"):
            try:
                row = self._record(record, key)
                if regular(archives / Path(row["archive"]).name).stat().st_size != row["size"]:
                    raise RuntimeError("Missing or truncated Home Assistant archive.")
            except (ValueError, KeyError, TypeError, OSError, RuntimeError) as error:
                # Browsing and restoring healthy pairs must remain possible.
                # A backup or rotation always uses strict mode.
                if issues is None:
                    raise
                issues.append(f"{record.name}: {error}")
                continue
            rows.append(row)
        if (len({r["snapshot"] for r in rows}) != len(rows)
                or len({r["archive"] for r in rows}) != len(rows)):
            raise RuntimeError("Duplicate backup references. Automatic removal blocked.")
        return sorted(rows, key=lambda row: (generation(row).time.timestamp(), row["id"]), reverse=True)

    @staticmethod
    def _match(rows, snapshots):
        for row in rows:
            snap = snapshots.get(row["snapshot"])
            if (not snap or snap["hostname"] != "ha-restic"
                    or snap.get("tags") != ["ha-restic:" + row["id"]]
                    or sorted(snap["paths"]) != sorted(_row_sources(row))):
                raise RuntimeError("The snapshot does not match the recorded backup.")

    def _guard(self, mounts):
        now = self._mounts(backup=True)
        for path in (*self._sources, self.config["target"]):
            if now[path]["dev"] != mounts[path]["dev"]:
                raise RuntimeError("A disk changed during the operation.")
        self._base()
        for source in self._sources:
            self._nonempty(Path(source), require_files=len(self._sources) > 1)

    def _resume_rotation(self, base, repo, mounts):
        history = base / "history"
        for marker in history.glob("*.retiring"):
            self._guard(mounts)
            row = self._record(marker, self._read_key(self.key))
            snapshots = repo.snapshots()
            if row["snapshot"] in snapshots:
                self._match([row], snapshots)
                if marker.with_suffix(".json").exists():
                    raise RuntimeError("Conflicting retention journal.")
                marker.rename(marker.with_suffix(".json"))
            else:
                # Leave the standalone archive recoverable after a crash. Only a
                # subsequent successful backup may resume normal rotation.
                self.log(f"Interrupted rotation. Check the HA folder for {row['archive']}.")
                repo.run("prune", "--max-unused", "0", "--max-repack-size", "512M")
                marker.unlink()
            sync_dir(history)

    def _nonempty(self, source, *, require_files=False, volume=None):
        if os.path.lexists(source / APP_FOLDER):
            raise RuntimeError("Cannot back up a disk containing a ResticBackup repository.")
        # A combined Restic summary counts files across all drives. Do not let
        # one populated drive conceal an empty tree on another.
        device = source.stat().st_dev
        marker = volume_marker(volume or self._volumes.get(str(source)))
        pending = [source]
        while pending:
            directory = pending.pop()
            with os.scandir(directory) as entries:
                for item in entries:
                    if directory == source and (
                        item.name in {"lost+found", "$RECYCLE.BIN", "System Volume Information", marker}
                        or (item.name == "restored" and (source / "restored" / ".ha-restic-restore").exists())
                    ):
                        continue
                    if not require_files or not item.is_dir(follow_symlinks=False):
                        return
                    child = Path(item.path)
                    if child.stat(follow_symlinks=False).st_dev == device:
                        pending.append(child)
        raise RuntimeError(f"Source disk is empty: {source}. History will not be rotated.")

    def _run_targets(self, action, target):
        groups = self._groups(target, active=action == "backup")
        if not groups:
            raise RuntimeError("No active backup destination.")
        errors = []
        for dst, sources in groups.items():
            view = self._view(dst, sources)
            try:
                self.log(f"{action.capitalize()} · {dst}")
                if action == "backup":
                    view._backup()
                else:
                    view._check()
            except DISK_ERRORS as error:
                if len(groups) == 1:
                    raise
                errors.append(f"{dst}: {error}")
                self.log(errors[-1])
        if errors:
            raise RuntimeError(" | ".join(errors))

    def backup(self, target=None):
        self._require_idle_drives()
        # Migrate older settings without changing signed backup manifests.
        volumes = self._source_volumes(self.config, list_mounts())
        if volumes != self._volumes:
            self._commit(self.config, self._fingerprint, self._bindings, volumes=volumes)
        self._run_targets("backup", target)

    def _parallel(self, archives, reserve, ensure_space, route, mounts, repo, sources, run_id, markers):
        """One HA export and one Restic writer. Join both before releasing the job."""
        target = self.config["target"]
        def report(key, message, percent, status, sample):
            if self.phase:
                self.phase(target, self._sources, key, status, message, percent, sample)
            elif message:
                self.log(message, percent)

        archive_progress = PhaseProgress(partial(report, "archive"))
        data_progress = PhaseProgress(partial(report, "data"))

        def write_data():
            try:
                self._guard(mounts)
                data_progress("Backing up the data disk" if len(sources) == 1 else f"Backing up {len(sources)} data disks")
                writer = copy(repo)
                writer.log = data_progress
                result = writer.backup(sources, run_id, markers=markers)
                data_progress("Data snapshot created", 100, "success")
                return result
            except Exception as error:
                data_progress(str(error)[:512], status="error")
                self.log(f"Check data snapshot tag: ha-restic:{run_id}")
                raise

        data = None
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="restic-data") as pool:
            def start_data():
                nonlocal data
                if data is None:
                    data = pool.submit(write_data)

            try:
                options = dict(route=route, guard=lambda: self._guard(mounts), on_started=start_data) if route else {}
                archive = create_archive(archives, archive_progress, reserve, ensure_space=ensure_space, **options)
                archive_progress("Home Assistant archive verified", 100, "success")
                self.log(f"Verified standalone archive: HA/{archive.name}")
            except Exception as error:
                archive_progress(str(error)[:512], status="error")
                if data is not None and data.exception() is None:
                    self.log("Separate data snapshot: " + data.result()["snapshot_id"])
                raise
            if not route:  # Local staging must finish before the data writer starts.
                return archive, write_data()
            start_data()  # A synchronous Supervisor response has no job ID.
            return archive, data.result()

    def _backup(self):
        if self.phase:
            self.phase(self.config["target"], self._sources, None, "waiting", "", None)
        if not self._fingerprint:
            raise RuntimeError("Run setup to verify the backup drive first.")
        route = self._routes.get(self.config["target"])
        if route and (route["mode"] != "direct" or route["repository"] != self._fingerprint):
            raise RuntimeError(direct.PENDING)
        mounts = self._mounts(backup=True)
        sources = [Path(path) for path in self._sources]
        markers = [path / name for path in sources
                   if (name := volume_marker(self._volumes.get(str(path))))]
        for source in sources:
            self._nonempty(source, require_files=len(sources) > 1)
        base = self._base()
        archives = subdir(base, "HA", create=False)
        history = subdir(base, "history", create=False)
        repo = self._repository(base)
        self._resume_rotation(base, repo, mounts)
        run_id = uuid.uuid4().hex
        reserve = self.config["reserve_gb"] * GB
        rows = self._records(base)
        self._match(rows, repo.snapshots())
        protected, _, pressure = _retention(rows, self._sources, self.config["policy"])
        checked = False

        def free():
            self._guard(mounts)
            return shutil.disk_usage(base).free

        def remove(old):
            nonlocal checked
            self._guard(mounts)
            if not rows or old.id in protected or old not in pressure:
                raise RuntimeError("The last successful backup is protected.")
            row = next(r for r in rows if r["id"] == old.id)
            survivors = [r for r in rows if r["id"] in protected]
            if not checked:
                self.log("Checking the repository before rotation")
                repo.run("check")
                if any(digest(base / r["archive"]) != r["sha256"] for r in survivors):
                    raise RuntimeError("Newest Home Assistant archive failed verification.")
                checked = True
            self._guard(mounts)
            self._match([row, *survivors], repo.snapshots())
            self.log(f"Retiring older backup {row['time']}")
            # Never run forget with an open-ended selector. Only our signed pair is eligible.
            record = history / (old.id + ".json")
            marker = record.with_suffix(".retiring")
            record.rename(marker)
            sync_dir(history)
            repo.run("forget", row["snapshot"])
            self._guard(mounts)
            regular(base / row["archive"]).unlink()
            sync_dir(archives)
            rows.remove(row)
            pressure.remove(old)
            repo.run("prune", "--max-unused", "0", "--max-repack-size", "512M")
            marker.unlink()
            sync_dir(history)

        # A first full read of several TB is expensive. Only do an extra dry run
        # when even a complete copy of the source would approach the limit.
        def ensure_space(archive_bytes):
            estimated = False
            used = sum(shutil.disk_usage(path).used for path in sources)
            estimate = used + used // 50 + 16 * 1024**2
            while free() < reserve + archive_bytes + estimate:
                estimated = True
                self.log("Estimating changed data before freeing space")
                planned = repo.backup(sources, run_id, estimate=True, markers=markers)
                packed = planned["data_added_packed"]
                estimate = packed + packed // 20 + 16 * 1024**2
                need = archive_bytes + reserve + estimate
                if need > shutil.disk_usage(base).total:
                    raise RuntimeError("This backup would exceed the capacity of the destination.")
                if not make_room(pressure, free, need, remove):
                    break
                # Pruning can discard deduplicated chunks needed for the next run.
                estimate = shutil.disk_usage(base).total
            return estimated

        self.log("Preparing the Home Assistant archive")
        archive, result = self._parallel(archives, reserve, ensure_space, route,
                                         mounts, repo, sources, run_id, markers)
        self._guard(mounts)
        row = dict(id=run_id, time=datetime.now(timezone.utc).isoformat(),
                   source=self._sources[0], sources=list(self._sources), snapshot=result["snapshot_id"],
                   archive=f"HA/{archive.name}", size=archive.stat().st_size,
                   sha256=digest(archive), added=result["data_added_packed"])
        self._match([row], repo.snapshots())
        if rows and generation(rows[0]).time >= generation(row).time:
            raise RuntimeError("System clock moved backwards. Automatic rotation cancelled.")
        save(history / f"{run_id}.json", dict(row, signature=signature(self._read_key(self.key), row)))
        rows = self._records(base)
        protected, obsolete, pressure = _retention(rows, self._sources, self.config["policy"])
        checked = False
        for old in obsolete:
            remove(old)
        make_room(pressure, free, reserve, remove)
        self.log("Backup complete", 100)

    def check(self, target=None):
        self._run_targets("check", target)

    def _check(self):
        rows = self._history()
        if not rows:
            raise RuntimeError("No complete backup to check.")
        base = self._base()
        repo = self._repository(base)
        self.log("Checking repository structure and all data blocks")
        repo.run("check", "--read-data")
        self._match(rows, repo.snapshots())
        for i, row in enumerate(rows):
            self.log("Checking Home Assistant archives", 100 * i / len(rows))
            if digest(base / row["archive"]) != row["sha256"]:
                raise RuntimeError(f"Archive verification failed: {row['archive']}")
        self.log("Verification complete", 100)

    def _restore_record(self, id, source, target, direct):
        self._require_idle_drives()
        matches = [r for r in self.history(issues=[], target=target) if r["id"] == id]
        if len(matches) != 1:
            raise ValueError("Unknown or ambiguous backup. Select its backup disk.")
        row = matches[0]
        sources = row["sources"]
        if source is None and len(sources) == 1:
            source = sources[0]
        if source not in sources:
            raise ValueError("Choose one of the source disks in this backup.")
        if direct and source not in self._groups().get(row["target"], []):
            raise ValueError("The source is no longer assigned to this backup drive.")
        view = self._view(row["target"], sources)
        repo = view._repository(view._base())
        self._match([row], repo.snapshots())
        selected = row["snapshot"] + (":" + source if len(sources) > 1 else "")
        return row, source, repo, selected

    def _restore_disk(self, target, destination, expected_device, direct):
        mounts = list_mounts()
        disk = mounts.get(destination)
        if (not disk or not disk["writable"] or target not in mounts
                or any(same_drive(disk, mounts[t]) for t in self._groups() if t in mounts)):
            raise RuntimeError("Choose a mounted, writable disk other than the backup disk.")
        if expected_device is not None and disk["dev"] != expected_device:
            raise RuntimeError("Restore destination changed.")
        path = Path(destination)
        if os.path.lexists(path / APP_FOLDER):
            raise RuntimeError("Do not restore onto a disk containing a backup repository.")
        if direct:
            if not disk.get("mount_id"):
                raise RuntimeError("Cannot identify the replacement filesystem.")
            if (any(matches_volume(disk, v) for v in self._volumes.values())
                    or any(matches_volume(disk, mounts[t].get("volume")) for t in self._groups() if t in mounts)
                    or any(same_drive(disk, mounts[j["source"]]) for j in job_list(self.config)
                           if j["source"] in mounts)):
                raise RuntimeError("The replacement must be an unassigned drive.")
            if any(p.name != "lost+found" or p.is_symlink() or not p.is_dir()
                   or p.stat().st_dev != disk["dev"] or any(p.iterdir()) for p in path.iterdir()):
                raise RuntimeError("Direct restore requires an empty disk.")
        fs = os.statvfs(path)
        if path.stat().st_dev != disk["dev"]:
            raise RuntimeError("Restore destination changed.")
        return dict(expected_device=disk["dev"], _volume=disk.get("volume"), _mount_id=disk.get("mount_id"),
                    _target_mount=mounts[target].get("mount_id"),
                    _target_volume=mounts[target].get("volume"), _target_dev=mounts[target]["dev"],
                    _block=fs.f_frsize or fs.f_bsize, _filesystem=disk.get("filesystem"))

    def plan_restore(self, id, destination, empty_root=True, expected_device=None, source=None, target=None):
        """Measure exactly the selected snapshot subtree without writing to the destination."""
        if type(empty_root) is not bool:
            raise ValueError("Invalid restore mode.")
        row, source, repo, selected = self._restore_record(id, source, target, empty_root)
        target = row["target"]
        disk = self._restore_disk(target, destination, expected_device, empty_root)
        self.log("Checking restore size")
        estimate = repo.estimate_restore(selected, disk["_block"])
        if disk["_filesystem"] == "vfat" and estimate["largest"] >= 2**32:
            raise RuntimeError("The selected drive cannot store files this large.")
        if disk != self._restore_disk(target, destination, expected_device, empty_root):
            raise RuntimeError("Restore destination changed.")
        capacity = restore_capacity(Path(destination), estimate)
        self.log("Restore plan ready", 100)
        return dict(id=id, time=row["time"], source=source, target=target, destination=destination,
                    needs_marker=empty_root and not disk["_volume"],
                    bytes=estimate["bytes"], items=estimate["items"], _estimate=estimate,
                    _selected=selected, _direct=empty_root, **disk, **capacity)

    def _recheck_plan(self, plan):
        disk = self._restore_disk(plan["target"], plan["destination"], plan["expected_device"], plan["_direct"])
        if any(plan[key] != value for key, value in disk.items()):
            raise RuntimeError("Restore destination changed.")
        capacity = restore_capacity(Path(plan["destination"]), plan["_estimate"])
        if capacity["reason"] == "inodes":
            raise RuntimeError("Not enough free inodes for restored files.")
        if not capacity["fits"] or not plan["fits"]:
            raise RuntimeError("Not enough space for restored files.")

    def restore(self, id, destination, empty_root=False, expected_device=None, source=None, target=None):
        plan = self.plan_restore(id, destination, empty_root, expected_device, source, target)
        return self.execute_restore(plan)

    def execute_restore(self, plan):
        """A plan is server-owned. Recheck the signed record and mounts after user review."""
        direct = plan["_direct"]
        row, source, repo, selected = self._restore_record(plan["id"], plan["source"], plan["target"], direct)
        if selected != plan["_selected"]:
            raise RuntimeError("Review the replacement drive again.")
        self._recheck_plan(plan)
        disk = Path(plan["destination"])
        if direct:
            # One atomic write pauses the timer and locks manual backups and
            # rotation, even if power is lost before the first file is restored.
            pending = {key: plan[key] for key in ("id", "time", "source", "target", "destination")}
            pending.update(status="restoring", volume=plan["_volume"] or "marker:" + secrets.token_hex(16))
            self._commit(dict(self.config, enabled=False), self._fingerprint, self._bindings,
                         replacement=pending)
            out = disk
        else:
            if (disk / "restored").exists() and not (disk / "restored" / ".ha-restic-restore").is_file():
                raise RuntimeError("The restored folder already exists and is not owned by this app.")
            root = subdir(disk, "restored")
            atomic(root / ".ha-restic-restore", b"Restic Backup\n")
            out = root / (row["id"] + "-" + secrets.token_hex(4))
            out.mkdir(mode=0o700)
        try:
            self._recheck_plan(plan)
            self.log(f"Restoring data to {out}")
            # Keep the mount in use until verification finishes. Never retry
            # automatically after a disconnect or a partially written restore.
            restored = repo.run("restore", selected, "--target", str(out), "--verify",
                                "--overwrite", "never", cwd=out)
            validate_restore(restored, plan["_estimate"])
            current = list_mounts().get(str(disk), {})
            if (current.get("dev") != plan["expected_device"] or current.get("volume") != plan["_volume"]
                    or current.get("mount_id") != plan["_mount_id"]
                    or out.stat().st_dev != plan["expected_device"]):
                raise RuntimeError("Restore incomplete. Check skipped files or disk connection.")
            sync_dir(out)
            if direct:
                mark_replacement(out, plan["expected_device"], pending["volume"])
                if not matches_volume(list_mounts().get(str(disk)), pending["volume"]):
                    raise RuntimeError("Restore destination changed.")
                self._commit(self.config, self._fingerprint, self._bindings,
                             replacement=dict(pending, status="verified"))
        except BaseException:
            if direct:
                self._commit(self.config, self._fingerprint, self._bindings,
                             replacement=dict(pending, status="interrupted"))
            raise
        self.log(f"Restored and verified: {out}", 100)
        return out

    def replacement_status(self, mounts):
        pending = self.replacement
        if not pending:
            return None
        source = mounts.get(pending["source"])
        ready = bool(pending["status"] == "verified" and matches_volume(source, pending["volume"])
                     and not matches_volume(mounts.get(pending["destination"]), pending["volume"])
                     and not any(same_drive(source, mounts[t]) for t in self._groups() if t in mounts))
        public = {key: value for key, value in pending.items() if key != "volume"}
        return dict(public, can_finish=ready)

    def close_replacement(self, id, *, cancel=False):
        pending = self.replacement
        if not pending or pending["id"] != id or pending["status"] == "restoring":
            raise ValueError("Invalid replacement request.")
        volumes = self._volumes.copy()
        if not cancel:
            if not self.replacement_status(list_mounts())["can_finish"]:
                raise RuntimeError("Reconnect the verified drive at the original source path.")
            volumes[pending["source"]] = pending["volume"]
            self._nonempty(Path(pending["source"]), require_files=True, volume=pending["volume"])
        # Never resume a timer as a side effect of completing or abandoning recovery.
        self._commit(dict(self.config, enabled=False), self._fingerprint, self._bindings, volumes=volumes)
