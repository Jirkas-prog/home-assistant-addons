"""Drive Backup links a native Home Assistant archive to one complete file generation."""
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
import errno
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from metrics import OperationProgress, PhaseProgress
from retention import (DEFAULT_DAILY, DEFAULT_WEEKLY, Generation, make_room, normal_removals,
                       validate_retention)
from storage import (atomic, digest, list_mounts, mark_replacement, matches_volume, read_json,
                     regular, restore_capacity, same_drive, save, subdir, sync_dir, validate_pair,
                     volume_marker)
from supervisor import create_archive, configure_archive
import direct
import filelayout
import localfolders
import rescue
from rescuecheck import check_rescues
from filecopy import FileCopy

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


def _job_mounts(sources, *, target=None):
    """Local HA folders can be selected as inputs, never as writable drives."""
    mounts = list_mounts(only={*sources, target}) if target else list_mounts()
    if localfolders.ROOTS.intersection(sources):
        mounts = {**mounts, **localfolders.local_mounts()}
    return mounts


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
        if (not isinstance(src, str) or not filelayout.SOURCE.fullmatch(src) or not isinstance(dst, str)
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


def _archive_selection(value):
    if (not isinstance(value, list) or not all(v in ("media", "share") for v in value)
            or len(value) != len(set(value))):
        raise ValueError("Invalid archive folder selection.")
    return sorted(value)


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
    if (config["target"] in localfolders.ROOTS
            or "jobs" not in config and config["source"] in localfolders.ROOTS):
        raise ValueError("Invalid disk selection")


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
        self.operation = None
        self.on_read_error = None
        self.on_review = None
        self.rescues = {}
        self.settings = data / "settings.json"
        self.key = data / "recovery.key"
        self.config = read_json(self.settings, limit=None) if self.settings.exists() else deepcopy(DEFAULTS)
        # Upgrade in memory without touching the old file on startup.
        if "policy" not in self.config:
            self.config["policy"] = deepcopy(DEFAULTS["policy"])
        # Keep the repository binding in the same atomic file as the schedule.
        # It is restored by HA, but is never part of editable UI settings.
        self._volumes = self.config.pop("source_volumes", {})
        self._archive_folders = self.config.pop("archive_folders", {})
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
                    or any(self.replacement.get(k) in localfolders.ROOTS for k in ("source", "destination"))
                    or self.config["enabled"]):
                raise ValueError("Invalid replacement state.")
            if self.replacement["status"] == "restoring":
                self.replacement["status"] = "interrupted"
        mode = self.config.pop("format", None)
        if mode not in (None, "files"):
            raise ValueError("Invalid backup format.")
        self._files = mode == "files" or not any(j["target"] for j in job_list(self.config))
        if not self._files:
            self.config["enabled"] = False
        self._fingerprint = self.config.pop("repository_sha256", None)
        self._bindings = self.config.pop("repositories", {})
        if not isinstance(self._bindings, dict):
            raise ValueError("Invalid repository identities in settings.")
        if self._fingerprint is not None:
            self._bindings.setdefault(self.config["target"], self._fingerprint)
        if not isinstance(self._archive_folders, dict) or self._archive_folders.keys() - self._bindings.keys():
            raise ValueError("Invalid archive folder selection.")
        for selected in self._archive_folders.values():
            _archive_selection(selected)
        if (any(not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value)
                for value in self._bindings.values())
                or self._bindings.get(self.config["target"]) != self._fingerprint):
            raise ValueError("Invalid repository identity in settings.")
        pending = self.config.pop("pending_file_targets", [])
        if (not isinstance(pending, list) or not all(isinstance(t, str) and t in self._bindings for t in pending)
                or pending and not self._files):
            raise ValueError("Invalid pending file backup drives.")
        self._pending_files = set(pending)
        if "jobs" in self.config:
            self.config = _managed_config({k: self.config[k] for k in MANAGED_FIELDS | {"policy"}})
        elif self.config != DEFAULTS:
            validate_settings(self.config)
        else:
            # JSON booleans and floats can compare equal to integer defaults.
            validate_policy(self.config["policy"])

    def _commit(self, config, fingerprint, bindings=None, *, volumes=None, replacement=None, routes=None,
                files=None, pending=None, archive_folders=None):
        stored = deepcopy(config)
        files = self._files if files is None else files
        if files:
            stored["format"] = "files"
        elif config["enabled"]:
            raise RuntimeError("Confirm file backup mode first.")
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
        selected = self._archive_folders if archive_folders is None else archive_folders
        selected = {t: list(names) for t, names in selected.items() if t in bindings and names}
        if selected:
            stored["archive_folders"] = selected
        pending = (self._pending_files if pending is None else set(pending)).intersection(bindings)
        if pending:
            stored["pending_file_targets"] = sorted(pending)
        if "jobs" in stored:
            stored["repositories"] = bindings
        if fingerprint is not None:
            stored["repository_sha256"] = fingerprint
        save(self.settings, stored)
        self._files = files
        self._pending_files = pending
        self._routes = deepcopy(routes)
        self._archive_folders = selected
        self._volumes = volumes.copy()
        self.replacement = replacement
        self._bindings = bindings.copy()
        self._fingerprint = fingerprint
        self.config = deepcopy(config)

    def file_backup_ready(self):
        return self._files

    def enable_file_mode(self):
        self._require_idle_drives()
        if self._files:
            raise ValueError("File backup mode is already enabled.")
        self._commit(dict(self.config, enabled=False), self._fingerprint, self._bindings, files=True,
                     pending=self._bindings)

    def _require_idle_drives(self):
        if self.replacement is not None:
            raise RuntimeError("Finish or cancel the current drive replacement first.")

    def _source_volumes(self, config, mounts):
        """Bind new sources only. A missing disk cannot silently be replaced."""
        volumes = {}
        for job in job_list(config):
            path = job["source"]
            if path in localfolders.ROOTS:
                continue
            volume = self._volumes.get(path) or mounts.get(path, {}).get("volume")
            if volume:
                volumes[path] = volume
        return volumes

    def _check_source(self, mounts, source):
        if source in localfolders.ROOTS:
            if not mounts[source].get("local_folder") or not mounts[source].get("mount_id"):
                raise RuntimeError("Source drive changed. Check the drive assignments.")
            return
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
        state = {target: direct.public(target, self._routes.get(target)) for target in self._groups()}
        for target in state.keys() & self._archive_folders.keys():
            state[target]["folders"] = list(self._archive_folders[target])
        return state

    def _configured_paths(self):
        paths = {job[key] for job in job_list(self.config) for key in ("source", "target") if job[key]}
        return paths.union(self._bindings, self._volumes)

    def _check_archive_folders(self, selected):
        if not selected:
            return
        if "share" in selected and any(self._routes.get(t, {}).get("transport") == "usb" for t in self._bindings):
            raise RuntimeError("Share cannot be included in the archive with direct USB writing.")
        for name in selected:
            if not localfolders.archive_allowed(name, self._configured_paths()):
                raise RuntimeError("Unsafe archive folder. Check mounts or deselect this folder in the Home Assistant archive.")

    def _archive_options(self):
        selected = tuple(self._archive_folders.get(self.config["target"], []))
        if not selected:
            return {}
        self._check_archive_folders(selected)
        return dict(archive_folders=selected, before_export=partial(self._check_archive_folders, selected))

    def set_archive(self, payload):
        self._require_idle_drives()
        if not isinstance(payload, dict) or set(payload) != (
                {"action", "target", "folders"} if payload.get("action") == "folders" else {"action", "target"}):
            raise ValueError(direct.INVALID)
        target, action = payload["target"], payload["action"]
        if not isinstance(target, str) or target not in self._groups() or target not in self._bindings:
            raise ValueError(direct.INVALID)
        view = self._view(target, self._groups()[target])
        mounts = view._mounts()
        base = view._base()
        routes = deepcopy(self._routes)
        folders = deepcopy(self._archive_folders)
        if action == "folders":
            folders[target] = _archive_selection(payload["folders"])
            view._check_archive_folders(folders[target])
        elif action == "local":
            routes.pop(target, None)
        else:
            if action == "usb" and any("share" in selected for selected in folders.values()):
                raise RuntimeError("Share cannot be included in the archive with direct USB writing.")
            routes[target] = configure_archive(action, base.parent, view._fingerprint, routes.get(target))
        actual = view._mounts()[target]
        if any(actual.get(k) != mounts[target].get(k) for k in ("dev", "volume", "mount_id")):
            raise RuntimeError(direct.DISK)
        view._base()
        self._commit(self.config, self._fingerprint, self._bindings, routes=routes, archive_folders=folders)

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
        sources = getattr(self, "_sources", [config["source"]])
        mounts = _job_mounts(sources)
        for source in sources:
            validate_pair(mounts, source, config["target"])
            self._check_source(mounts, source)
            if previous is not None:
                for path in (source, config["target"]):
                    if any(mounts[path].get(k) != previous[path].get(k)
                           for k in ("dev", "volume", "mount_id")):
                        raise RuntimeError("A disk changed during setup. Check both drives.")
            self._readable(source)
        return mounts

    @staticmethod
    def _readable(path):
        source = Path(path)
        if str(source) not in localfolders.ROOTS and any(
                os.path.lexists(source / name) for name in (APP_FOLDER, filelayout.ROOT)):
            raise RuntimeError("The source drive contains a backup folder.")
        with os.scandir(source) as entries:
            next(entries, None)  # Reading an empty drive is valid during setup.

    @staticmethod
    def _identity(base):
        if base.name == filelayout.ROOT:
            return filelayout.identity(base.parent)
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
            if not self._fingerprint:
                return "pending"
            base = self._base()
            if base.name == APP_FOLDER:
                for name in ("HA", "history"):
                    subdir(base, name, create=False)
            return "ready"
        except (ValueError, RuntimeError, OSError):
            return "offline"

    def setup(self, config, devices=None):
        """Prepare and verify a local disk without taking a backup or rotating data."""
        self._require_idle_drives()
        if not self._files:
            raise RuntimeError("Confirm file backup mode first.")
        validate_settings(config, current_policy=self.config["policy"])
        if "jobs" in config:
            raise ValueError("Use multi-drive setup for a list of jobs.")
        config = dict(config, policy=self.config["policy"])
        key, fingerprint = self._prepare(config, devices)
        if not os.path.lexists(self.key):
            atomic(self.key, key)
        self._commit(config, fingerprint, volumes=self._source_volumes(config, self._setup_mounts(config)), pending=())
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
        legacy = target / APP_FOLDER
        expected = self._bindings.get(str(target))
        key = key_hint or (self._read_key(self.key) if os.path.lexists(self.key) else None)
        if os.path.lexists(target / filelayout.ROOT):
            self.log("Opening the existing backup disk", 20)
            fingerprint = filelayout.identity(target)
            key = key or self._read_key(filelayout.key_path(target))
            base = filelayout.open_layout(target, key, expected)
            filelayout.records(base, key)
        else:
            if expected and str(target) not in self._pending_files:
                raise RuntimeError("Configured repository missing. Check the original backup drive.")
            if os.path.lexists(legacy):
                # Old unpaired archives and incomplete snapshots are never adopted or modified.
                subdir(target, APP_FOLDER, create=False)
                old_key = self._read_key(legacy / "recovery.key")
                if key is not None and not hmac.compare_digest(key, old_key):
                    raise RuntimeError("The selected disk belongs to another installation.")
                key = old_key
                fingerprint = self._identity(legacy)
                if expected and expected != fingerprint:
                    raise RuntimeError("The repository on the configured drive has changed.")
            elif expected:
                raise RuntimeError("Configured repository missing. Check the original backup drive.")
            else:
                if not key and self._bindings:
                    raise RuntimeError("Missing recovery key. Connect the original backup drive.")
                key = key or secrets.token_hex(32).encode() + b"\n"
                fingerprint = None
            self._setup_mounts(config, mounts)
            self.log("Creating the backup folders and recovery key", 20)
            fingerprint = filelayout.initialize(target, key, fingerprint)
        self.log("Verifying the selected backup disk", 90)
        current = self._setup_mounts(config, mounts)
        filelayout.open_layout(target, key, fingerprint)
        if current[str(target)]["free"] < reserve:
            raise RuntimeError("Backup drive changed or has insufficient free space.")
        return key, fingerprint

    def plan_management(self, config, devices):
        """Check consent and selected mounts without modifying settings or disks."""
        self._require_idle_drives()
        if not self._files:
            raise RuntimeError("Confirm file backup mode first.")
        config = _managed_config(config, current_policy=self.config["policy"])
        if not isinstance(devices, dict) or any(
                not isinstance(path, str) or not filelayout.SOURCE.fullmatch(path) or type(dev) is not int
                for path, dev in devices.items()):
            raise ValueError("Expected the selected drive identities.")
        old = {(j["source"], j["target"]): j["enabled"] for j in job_list(self.config)}
        same_pairs = old.keys() == {(j["source"], j["target"]) for j in config["jobs"]}
        known_sources = {source for source, _ in old}
        sources = {j["source"] for j in config["jobs"]}
        mounts = _job_mounts(sources) if config["jobs"] else {}
        targets = {j["target"] for j in config["jobs"] if j["target"]}
        bindings = {t: self._bindings[t] for t in targets if t in self._bindings}
        prepare = {}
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
            # Resume a saved manual assignment while its destination is unplugged.
            # This changes settings only. Backup still validates both volumes and
            # the signed layout, and never falls back to the underlying folder.
            if (previous is False and job["enabled"] and same_pairs and not self.config["enabled"]
                    and not config["enabled"] and dst not in mounts and dst not in devices
                    and dst in bindings and dst not in self._pending_files
                    and src in mounts and devices.get(src) == mounts[src]["dev"]
                    and (src in self._volumes or src in localfolders.ROOTS)):
                self._read_key(self.key)
                self._check_source(mounts, src)
                self._readable(src)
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
        for target in sorted(prepare, key=lambda t: not any(
                os.path.lexists(Path(t) / folder) for folder in (APP_FOLDER, filelayout.ROOT))):
            view = self._view(target, prepare[target])
            candidate = dict(config, source=view._sources[0], target=target)
            expected = [devices[path] for path in (*view._sources, target)]
            key, bindings[target] = view._prepare(candidate, expected, key)
        if key is not None:
            for target, paths in prepare.items():
                view = self._view(target, paths)
                view._setup_mounts(view.config, mounts)
                filelayout.open_layout(Path(target), key, bindings[target])

            if not os.path.lexists(self.key):
                atomic(self.key, key)
        self._commit(config, bindings.get(config["target"]), bindings,
                     volumes=self._source_volumes(config, mounts), pending=self._pending_files.difference(prepare))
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
        sources = getattr(self, "_sources", [self.config["source"]])
        # A restore or integrity check must work with only the backup disk.
        target = self.config["target"]
        mounts = (_job_mounts(sources, target=target) if backup
                  else list_mounts(only={*sources, target}))
        for path in sources:
            validate_pair(mounts, path, self.config["target"], allow_missing_source=not backup)
            if backup:
                self._check_source(mounts, path)
        return mounts

    def _base(self):
        target = Path(self.config["target"])
        if os.path.lexists(target / filelayout.ROOT):
            return filelayout.open_layout(target, self._read_key(self.key), self._fingerprint)
        if self._files and self._fingerprint and str(target) not in self._pending_files:
            raise RuntimeError("Configured repository missing. Check the original backup drive.")
        return self._legacy_base()

    def _legacy_base(self):
        target = Path(self.config["target"])
        base = subdir(target, APP_FOLDER, create=False)
        key = self._read_key(self.key)
        if not hmac.compare_digest(self._read_key(base / "recovery.key"), key):
            raise RuntimeError("Wrong backup disk or key. No operation was performed.")
        if self._fingerprint and self._identity(base) != self._fingerprint:
            raise RuntimeError("The configured Restic repository has changed.")
        return base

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
        target = Path(self.config["target"])
        if not self._fingerprint:
            return []
        if not os.path.lexists(target / filelayout.ROOT) and (
                not self._files or str(target) in self._pending_files):
            # Legacy data is not a Drive Backup recovery point.
            self._legacy_base()
            return []
        return filelayout.records(self._base(), self._read_key(self.key), issues=issues)

    def _guard(self, mounts):
        now = self._mounts(backup=True)
        for path in (*self._sources, self.config["target"]):
            if any(now[path].get(k) != mounts[path].get(k) for k in ("dev", "volume", "mount_id")):
                raise RuntimeError("A disk changed during the operation.")
        self._base()
        for source in self._sources:
            if source not in localfolders.ROOTS:
                self._nonempty(Path(source), require_files=len(self._sources) > 1)

    def _exclusions(self, source):
        if source in localfolders.ROOTS:
            # Paused jobs and currently disconnected drives must also stay out
            # of the ordinary folder copy. Never probe their mount points here.
            return localfolders.exclusions(source, self._configured_paths().union(self._routes))
        ignored = {"lost+found", "$RECYCLE.BIN", "System Volume Information"}
        marker = volume_marker(self._volumes.get(source))
        if marker:
            ignored.add(marker)
        restored = Path(source) / "restored"
        marker = restored / ".ha-restic-restore"
        if not restored.is_symlink() and not marker.is_symlink() and marker.is_file():
            ignored.add("restored")
        return ignored

    def _file_guard(self, mounts, key):
        target = self.config["target"]
        current = list_mounts(only={target}).get(target, {})
        disk = mounts[self.config["target"]]
        if any(current.get(k) != disk.get(k) for k in ("dev", "volume", "mount_id")):
            raise RuntimeError("A disk changed during the operation.")
        return filelayout.open_layout(Path(self.config["target"]), key, self._fingerprint)

    def _nonempty(self, source, *, require_files=False, volume=None):
        if any(os.path.lexists(source / name) for name in (APP_FOLDER, filelayout.ROOT)):
            raise RuntimeError("Cannot back up a disk containing a backup folder.")
        # Do not let one populated drive conceal an empty tree on another.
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

    def _run_targets(self, action, target, changeset=None):
        groups = self._groups(target, active=action == "backup")
        if not groups:
            raise RuntimeError("No active backup destination.")
        errors = []
        for dst, sources in groups.items():
            view = self._view(dst, sources)
            try:
                self.log(f"{action.capitalize()} · {dst}")
                if action == "backup":
                    if dst in self._pending_files:
                        # Consume migration permission once, before the HA archive captures
                        # settings. A lost file tree must never be silently recreated.
                        mounted = view._mounts(backup=True)
                        view._guard(mounted)
                        filelayout.initialize(Path(dst), self._read_key(self.key), view._fingerprint)
                        view._guard(mounted)
                        self._commit(self.config, self._fingerprint, self._bindings,
                                     pending=self._pending_files - {dst})
                        view = self._view(dst, sources)
                    view._backup(changeset)
                else:
                    view._check(previous_errors=len(errors))
            except DISK_ERRORS as error:
                if len(groups) == 1:
                    raise
                errors.append(f"{dst}: {error}")
                self.log(errors[-1])
        if errors:
            raise RuntimeError(" | ".join(errors))

    def backup(self, target=None, changeset=None):
        self._require_idle_drives()
        if not self._files:
            raise RuntimeError("Confirm file backup mode first.")
        # Migrate older settings without changing signed backup manifests.
        volumes = self._source_volumes(self.config, list_mounts())
        if volumes != self._volumes:
            self._commit(self.config, self._fingerprint, self._bindings, volumes=volumes)
        self._run_targets("backup", target, changeset)

    def rescue(self, target):
        """Manual salvage only. Never invoke retention or publish a complete pair."""
        self._require_idle_drives()
        if not isinstance(target, str) or not target or not self._files:
            raise ValueError("Choose an active file backup destination.")
        sources = self._groups(target, active=True)[target]
        view = self._view(target, sources)
        if not view._fingerprint or target in self._pending_files:
            raise RuntimeError("Run setup to verify the backup drive first.")
        route = self._routes.get(target)
        if route and (route["mode"] != "direct" or route["repository"] != view._fingerprint):
            raise RuntimeError(direct.PENDING)
        mounts = view._mounts(backup=True)
        key = self._read_key(self.key)
        reserve = self.config["reserve_gb"] * GB

        def guard():
            # A damaged entry must not make the normal nonempty check fatal.
            # Pin the source and destination mounts throughout instead.
            now = view._mounts(backup=True)
            for name in (*sources, target):
                if any(now[name].get(k) != mounts[name].get(k) for k in ("dev", "volume", "mount_id")):
                    raise RuntimeError("A disk changed during the operation.")
            return filelayout.open_layout(Path(target), key, view._fingerprint)

        base = guard()
        excluded = {}
        for name in sources:
            path = Path(name)
            if name not in localfolders.ROOTS and any(
                    os.path.lexists(path / part) for part in (APP_FOLDER, filelayout.ROOT)):
                raise RuntimeError("Cannot back up a disk containing a backup folder.")
            excluded[name] = view._exclusions(name)
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S-") + uuid.uuid4().hex[:8]
        folder = base / filelayout.RECOVERY / ("Zachrana-" + stamp)
        tree = rescue._Tree(base)

        def export(ensure_space):
            guard()
            with tree.directory(filelayout.HA) as fd:
                previous = set(os.listdir(fd))
            with job.tree.directory(filelayout.HA) as fd:
                expected = os.fstat(fd)
            options = dict(route=route, guard=guard) if route else {}
            options.update(view._archive_options())
            # The direct USB transport resolves the disk from the standard
            # archive directory. Move only this newly verified export.
            path = create_archive(base / filelayout.HA, job.archive_progress, reserve,
                                  ensure_space=ensure_space, **options)
            guard()
            if (path.parent != base / filelayout.HA
                    or path.name in previous
                    or not filelayout.ARCHIVE.fullmatch(f"{filelayout.HA}/{path.name}")
                    or regular(path).stat().st_dev != mounts[target]["dev"]):
                raise rescue.RescueError(rescue.FAILED)
            destination = folder / filelayout.HA / path.name
            with job.tree.directory(filelayout.HA) as fd:
                if not os.path.samestat(expected, os.fstat(fd)):
                    raise rescue.RescueError(rescue.FAILED)
                tree.move(path.relative_to(base).as_posix(), destination.relative_to(base).as_posix())
                os.fsync(fd)
            with tree.directory(filelayout.HA) as fd:
                os.fsync(fd)
            return destination

        try:
            tree.mkdir(folder.relative_to(base).as_posix())
            sync_dir(folder.parent)
            job = rescue.Rescue(folder, sources, guard, self.log, reserve, mounts[target].get("filesystem"),
                                phase=partial(self.phase, target, sources) if self.phase else None)
            return job.run(excluded, export)
        except rescue.RescueError:
            raise
        except DISK_ERRORS:
            # Raw filesystem exceptions can contain private original names.
            raise RuntimeError(rescue.FAILED) from None

    def _parallel(self, archives, reserve, ensure_space, route, mounts, copies, plans=None):
        """One HA export and one file writer. Join both before releasing the job."""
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
                data_progress("Backing up the data disk" if len(copies) == 1 else f"Backing up {len(copies)} data disks")
                total = sum(p.get("transfer", 0) for p in (plans or {}).values())
                total_files = sum(p.get("transfer_files", 0) for p in (plans or {}).values())
                offset = file_offset = 0
                def report_copy(message, percent, status, sample):
                    if sample and plans and len(sample) == 6:
                        sample = ("copy", offset + sample[1], total, None,
                                  file_offset + sample[4], total_files)
                    elif sample and total:
                        sample = ("copy", offset + sample[1], total, None)
                    report("data", message, percent, status, sample)
                for path, writer in copies.items():
                    writer.log = PhaseProgress(report_copy)
                    try:
                        writer.apply()
                        if plans:
                            offset += plans[path].get("transfer", 0)
                            file_offset += plans[path].get("transfer_files", 0)
                    except OSError as error:
                        self._copy_error(Path(path), error, False)
                data_progress("File copy verified", 100, "success")
            except Exception as error:
                data_progress(str(error)[:512], status="error")
                raise

        data = None
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="drive-data") as pool:
            def start_data():
                nonlocal data
                if data is None:
                    data = pool.submit(write_data)

            try:
                options = dict(route=route, guard=lambda: self._guard(mounts), on_started=start_data) if route else {}
                options.update(self._archive_options())
                archive = create_archive(archives, archive_progress, reserve, ensure_space=ensure_space, **options)
                archive_progress("Home Assistant archive verified", 100, "success")
                self.log(f"Verified standalone archive: {archives.name}/{archive.name}")
            except Exception as error:
                archive_progress(str(error)[:512], status="error")
                raise
            if not route:  # Local staging must finish before the data writer starts.
                write_data()
                return archive
            start_data()  # A synchronous Supervisor response has no job ID.
            data.result()
            return archive

    def _copy_error(self, source, error, scan):
        """Keep private diagnostics inside ingress, never include file names in telemetry."""
        name = str(error.filename or source)
        if os.path.isabs(name) and not Path(name).is_relative_to(source):
            raise RuntimeError("Backup disk operation failed.") from error
        reason = {errno.EIO: "io", errno.EACCES: "denied", errno.EPERM: "denied",
                  errno.ENOENT: "missing"}.get(error.errno, "other")
        if self.on_read_error:
            self.on_read_error(self.config["target"], dict(
                counts={reason: 1}, dry_run=scan, snapshot=None,
                examples=[dict(path=str(source / name)[:320], reason=reason,
                               during="scan" if scan else "archival")]))
        raise RuntimeError("Incomplete backup. Could not read all source files.") from error

    def _review_changes(self, plans, expected):
        risky = any(((n := p["changed"] + p["deleted"]) >= 20 and n * 10 >= p["previous_files"])
                    or (s in localfolders.ROOTS and p["previous_files"] and not p["files"])
                    for s, p in plans.items())
        identity = [self.config["target"], self._fingerprint,
                    [[s, self._volumes.get(s), p["changeset"]] for s, p in plans.items()]]
        token = hashlib.sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()
        if (risky or expected is not None) and token != expected:
            if self.on_review and risky:
                counts = {k: sum(p[k] for p in plans.values()) for k in ("changed", "deleted", "added")}
                self.on_review(dict(target=self.config["target"], changeset=token, **counts))
            raise RuntimeError("Large changes require confirmation." if risky else "Backup plan changed. Review it again.")

    @staticmethod
    def _runs(rows, source):
        return {r["id"] for r in rows if source in r["sources"]}

    def _recover_files(self, base, key, copies):
        # Re-read after the atomic rename, including when a subsequent fsync failed.
        rows = filelayout.records(base, key)
        for source, writer in copies.items():
            writer.recover(self._runs(rows, source))
        return rows

    def _finish_retirement(self, base, key, copies, remaining, row, guard, *, resume=False):
        guard()
        archive = base / row["archive"]
        if not resume or os.path.lexists(archive):
            if digest(regular(archive)) != row["sha256"]:
                raise RuntimeError("Home Assistant archive changed. Rotation blocked.")
        keep = {s: self._runs(remaining, s) for s in row["sources"]}
        for source, ids in keep.items():
            if not ids:
                raise RuntimeError("The last successful backup is protected.")
            copies[source].validate_kept(ids)
        guard()
        if not resume:
            filelayout.retire(base, key, row)
        for source, ids in keep.items():
            copies[source].retire(row["id"], ids)
        guard()
        if os.path.lexists(archive):
            if digest(regular(archive)) != row["sha256"]:
                raise RuntimeError("Home Assistant archive changed. Rotation blocked.")
            archive.unlink()
            sync_dir(archive.parent)
        filelayout.finish_retire(base, key, row)

    def _backup(self, changeset=None):
        target = self.config["target"]
        if self.phase:
            self.phase(target, self._sources, None, "waiting", "", None)
        if not self._fingerprint:
            raise RuntimeError("Run setup to verify the backup drive first.")
        route = self._routes.get(target)
        if route and (route["mode"] != "direct" or route["repository"] != self._fingerprint):
            raise RuntimeError(direct.PENDING)
        mounts = self._mounts(backup=True)
        self._guard(mounts)
        key = self._read_key(self.key)
        guard = partial(self._file_guard, mounts, key)
        base = guard()
        pending = filelayout.retiring(base, key)
        if any(not set(row["sources"]).issubset(self._sources) for row in pending):
            raise RuntimeError("Reconnect all drives for the interrupted rotation.")
        mapping = filelayout.folders(base, key, list(self._sources), create=True)
        copies = {s: FileCopy(base / folder, Path(s), guard, self.log, key)
                  for s, folder in mapping.items()}
        rows = self._recover_files(base, key, copies)
        for row in pending:
            self._finish_retirement(base, key, copies, rows, row, guard, resume=True)
        run_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        stamp = now.astimezone().strftime("%Y-%m-%d_%H%M%S-") + run_id[:8]
        if rows and generation(rows[0]).time >= now:
            raise RuntimeError("System clock moved backwards. Automatic rotation cancelled.")
        reserve = self.config["reserve_gb"] * GB
        plans = {}
        checked = set()

        def free():
            guard()
            return shutil.disk_usage(base).free

        def remove(old):
            self._guard(mounts)
            if old.id in protected or old not in pressure:
                raise RuntimeError("The last successful backup is protected.")
            row = next(r for r in rows if r["id"] == old.id)
            remaining = [r for r in rows if r["id"] != old.id]
            for keep in remaining:
                if keep["id"] not in checked and set(keep["sources"]).intersection(row["sources"]):
                    if digest(regular(base / keep["archive"])) != keep["sha256"]:
                        raise RuntimeError("Home Assistant archive changed. Rotation blocked.")
                    checked.add(keep["id"])
            self.log(f"Retiring older backup {row['time']}")
            self._finish_retirement(base, key, copies, remaining, row, guard)
            rows.remove(row)
            pressure.remove(old)

        def ensure_space(archive_bytes):
            self._guard(mounts)
            need = reserve + archive_bytes + sum(p["required"] for p in plans.values())
            if need > shutil.disk_usage(base).total:
                raise RuntimeError("This backup would exceed the capacity of the destination.")
            if free() >= need:
                return False
            # Check readability before freeing anything to make room.
            for s, writer in copies.items():
                try:
                    writer.preflight_read()
                except OSError as error:
                    self._copy_error(Path(s), error, True)
            make_room(pressure, free, need, remove)
            return True

        try:
            self.log("Scanning source files")
            for s, writer in copies.items():
                source = Path(s)
                ignored = tuple(source / name for name in self._exclusions(s))
                try:
                    plans[s] = writer.prepare(run_id, stamp, ignored)
                except OSError as error:
                    self._copy_error(source, error, True)
                if mounts[target].get("filesystem") == "vfat" and plans[s]["largest"] >= 2**32:
                    raise RuntimeError("The selected drive cannot store files this large.")
            self._review_changes(plans, changeset)
            protected, _, pressure = _retention(rows, self._sources, self.config["policy"])
            self.log("Preparing the Home Assistant archive")
            archive = self._parallel(base / filelayout.HA, reserve, ensure_space, route,
                                        mounts, copies, plans)
            self._guard(mounts)
            guard()
            row = dict(id=run_id, format="files", time=now.isoformat(),
                       source=self._sources[0], sources=list(self._sources), snapshot=run_id,
                       folders=mapping, archive=f"{filelayout.HA}/{archive.name}",
                       size=regular(archive).stat().st_size, sha256=digest(archive),
                       bytes=sum(p["bytes"] for p in plans.values()), files=sum(p["files"] for p in plans.values()))
            for writer in copies.values():
                writer.verify_catalog(run_id)
            self._guard(mounts)
            guard()
            filelayout.commit(base, key, row)
        finally:
            guard()
            rows = self._recover_files(base, key, copies)
        protected, obsolete, pressure = _retention(rows, self._sources, self.config["policy"])
        for old in obsolete:
            remove(old)
        make_room(pressure, free, reserve, remove)
        self.log("Backup complete", 100)

    def check(self, target=None):
        self._require_idle_drives()
        self._run_targets("check", target)

    def quick_check(self, target=None, *, restore=False):
        """Bounded checks only on the selected targets. Never open source data."""
        import quickcheck

        self._require_idle_drives()
        groups = self._groups(target, active=target is None)
        if not groups:
            raise RuntimeError("No active backup destination.")
        end = time.monotonic() + 90
        counters = ("sets", "archives", "samples", "bytes", "unfinished", "skipped", "missing")
        result = dict.fromkeys(counters, 0)
        result.update(status="ok", limited=False)
        key = self._read_key(self.key)
        for dst, sources in groups.items():
            if time.monotonic() >= end:
                result.update(limited=True, status="partial")
                break
            view = self._view(dst, sources)
            if not view._fingerprint or not view._files:
                raise RuntimeError("Quick check failed.")
            mounts = list_mounts(only={dst})
            validate_pair(mounts, sources[0], dst, allow_missing_source=True)
            guard = partial(view._file_guard, mounts, key)
            row = quickcheck.run(guard(), key, guard, sources, self.rescues.get(dst, []),
                                 end, restore=restore)
            guard()
            for name in counters:
                result[name] += row[name]
            result["limited"] |= row["limited"]
            if row["status"] != "ok" or row["limited"] or (restore and not row["samples"]):
                result["status"] = "partial"
        if restore:
            result.update(files=result["samples"], targets=len(groups))
        return result

    def _check_rescues(self, base, guard, *, sample, progress=None, other=(0, 0)):
        expected = self.rescues.get(self.config["target"], [])
        report = check_rescues(base, guard, self.log, sample=sample,
                               expected=expected[-1] if expected else None, progress=progress, other=other)
        if not set(expected).issubset(report["folders"]):
            raise RuntimeError("A completed rescue copy is missing.")
        return report

    def test_restore(self):
        """Exercise complete pairs and separately sample finished rescue copies."""
        self._require_idle_drives()
        groups = self._groups(active=True)
        if not groups:
            raise RuntimeError("No active backup destination.")
        result = dict(files=0, bytes=0, targets=0)
        errors = []
        for target, sources in groups.items():
            view = self._view(target, sources)
            try:
                if not view._fingerprint or not view._files:
                    raise RuntimeError("No complete backup to test.")
                key = self._read_key(self.key)
                guard = partial(view._file_guard, view._mounts(), key)
                base = guard()
                # Check the selected paired archives below. A missing older
                # archive must not hide a healthy current generation.
                rows = filelayout.records(base, key, verify_archives=False)
                rescued = view._check_rescues(base, guard, sample=True)
                result["files"] += rescued["files"]
                result["bytes"] += rescued["bytes"]
                for source in sources:
                    row = next((r for r in rows if source in r["sources"]), None)
                    if not row and source in rescued["sources"]:
                        continue
                    if not row:
                        raise RuntimeError(f"No complete backup to test for {source}.")
                    guard()
                    if regular(base / row["archive"]).stat().st_size != row["size"]:
                        raise RuntimeError("Missing or truncated Home Assistant archive.")
                    self.log(f"Testing restore · {source} → {target}")
                    # Sampling is read-only. Do not recover, retire, or commit
                    # interrupted write transactions as a side effect of a test.
                    reader = FileCopy(base / row["folders"][source], Path(source), guard, self.log, key)
                    sample = reader.sample(row["id"])
                    if not sample["files"] and source in localfolders.ROOTS:
                        self.log("No files to test in the selected Home Assistant folder.")
                    result["files"] += sample["files"]
                    result["bytes"] += sample["bytes"]
                result["targets"] += 1
            except DISK_ERRORS as error:
                if len(groups) == 1:
                    raise
                errors.append(f"{target}: {error}")
                self.log(errors[-1])
        if errors:
            raise RuntimeError(" | ".join(errors))
        if result["files"]:
            self.log("Test restore complete", 100)
        return result

    def _reader(self, row, source, *, recover=False):
        key = self._read_key(self.key)
        guard = partial(self._file_guard, self._mounts(), key)
        base = guard()
        writer = FileCopy(base / row["folders"][source], Path(source), guard, self.log, key)
        if recover:
            writer.recover(self._runs(filelayout.records(base, key, verify_archives=False), source))
        return writer

    def _check(self, *, previous_errors=0):
        progress = (OperationProgress(self.operation, target=self.config["target"], errors=previous_errors)
                    if self.operation else None)
        rows = self._history()
        if not self._files or not self._fingerprint or self.config["target"] in self._pending_files:
            raise RuntimeError("No complete backup to check.")
        guard = partial(self._file_guard, self._mounts(), self._read_key(self.key))
        base = guard()
        # Count only distinct stored payloads across the retained versions.
        readers = {}
        size, count = sum(row["size"] for row in rows), len(rows)
        for row in rows:
            for source in row["sources"]:
                if source in readers:
                    continue
                reader = self._reader(row, source, recover=True)
                ids = self._runs(rows, source)
                readers[source] = (reader, ids)
                if progress:
                    nbytes, nfiles = reader.kept_size(ids)
                    size += nbytes
                    count += nfiles
        rescued = self._check_rescues(base, guard, sample=False, progress=progress, other=(size, count))
        if not rows and not rescued["copies"]:
            raise RuntimeError("No complete backup to check.")
        for reader, ids in readers.values():
            reader.validate_kept(ids, read_data=True, progress=progress)
        for row in rows:
            self.log("Checking Home Assistant archives")
            guard()
            if digest(regular(base / row["archive"]), progress=progress) != row["sha256"]:
                raise RuntimeError(f"Archive verification failed: {row['archive']}")
            if progress:
                progress.complete()
        guard()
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
        if direct and source in localfolders.ROOTS:
            raise ValueError("Home Assistant folders can only be restored to a new folder.")
        if direct and source not in self._groups().get(row["target"], []):
            raise ValueError("The source is no longer assigned to this backup drive.")
        view = self._view(row["target"], sources)
        return row, source, view._reader(row, source, recover=True), row["id"]

    def _restore_disk(self, target, destination, expected_device, direct):
        mounts = list_mounts()
        disk = mounts.get(destination)
        if (destination in localfolders.ROOTS or not disk or not disk["writable"] or target not in mounts
                or any(same_drive(disk, mounts[t]) for t in self._groups() if t in mounts)):
            raise RuntimeError("Choose a mounted, writable disk other than the backup disk.")
        if expected_device is not None and disk["dev"] != expected_device:
            raise RuntimeError("Restore destination changed.")
        path = Path(destination)
        if any(os.path.lexists(path / name) for name in (APP_FOLDER, filelayout.ROOT)):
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
        """Measure the selected file generation without writing to the destination."""
        if type(empty_root) is not bool:
            raise ValueError("Invalid restore mode.")
        row, source, reader, selected = self._restore_record(id, source, target, empty_root)
        target = row["target"]
        disk = self._restore_disk(target, destination, expected_device, empty_root)
        self.log("Checking restore size")
        estimate = reader.estimate(selected, disk["_block"], include_files=True)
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
        row, source, reader, selected = self._restore_record(plan["id"], plan["source"], plan["target"], direct)
        if selected != plan["_selected"]:
            raise RuntimeError("Review the replacement drive again.")
        self._recheck_plan(plan)
        disk = Path(plan["destination"])
        progress = None
        if self.operation:
            context = {key: plan[key] for key in ("target", "source", "destination", "time", "required", "free")}
            progress = OperationProgress(self.operation, **context)
            progress.start(plan["bytes"], plan["_estimate"]["files"])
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
            atomic(root / ".ha-restic-restore", b"Drive Backup\n")
            out = root / (row["id"] + "-" + secrets.token_hex(4))
            out.mkdir(mode=0o700)
        try:
            self._recheck_plan(plan)
            self.log(f"Restoring data to {out}")
            # Keep the mount in use until verification finishes. Never retry
            # automatically after a disconnect or a partially written restore.
            file_guard = reader.guard
            def guard_restore():
                file_guard()
                mount = list_mounts().get(str(disk), {})
                if (mount.get("dev") != plan["expected_device"] or mount.get("volume") != plan["_volume"]
                        or mount.get("mount_id") != plan["_mount_id"]):
                    raise RuntimeError("Restore destination changed.")
            reader.guard = guard_restore
            guard_restore()
            reader.restore(selected, out, progress=progress)
            guard_restore()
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
