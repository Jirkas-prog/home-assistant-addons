"""Small subprocess interface. Keep credentials and Supervisor access out of argv and logs."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from metrics import PhaseProgress


_SIZE_ERROR = "Restic could not estimate the restore size."


def _uint(value):
    return type(value) is int and 0 <= value < 1 << 64


def _complete(summary, items, size):
    if (not _uint(items) or not items or not _uint(size)
            or not isinstance(summary, dict) or summary.get("message_type") != "summary"):
        return False
    expected = {"total_files": items, "files_restored": items}
    # Restic 0.20 omits zero totals. Absence is safe only when every item
    # in the independently counted verbose dry run had a known size of zero.
    if size or "total_bytes" in summary or "bytes_restored" in summary:
        expected.update(total_bytes=size, bytes_restored=size)
    for field in ("files_skipped", "bytes_skipped", "files_deleted"):
        if field in summary:
            expected[field] = 0
    return all(_uint(summary.get(k)) and summary[k] == v for k, v in expected.items())


def validate_restore(summary, estimate):
    """Compare the verified restore with the dry run after the CLI has exited."""
    if (not isinstance(estimate, dict)
            or not _complete(summary, estimate.get("items"), estimate.get("bytes"))
            or summary.get("dry_run", False) is not False):
        raise RuntimeError("Restore incomplete. Check skipped files or disk connection.")


class Restic:
    def __init__(self, path: Path, key: Path, log):
        self.path = path
        self.key = key
        self.log = log
        self._base = path.absolute().parent
        self._device = self._base.stat().st_dev

    @contextmanager
    def _workspace(self):
        # A crash must not leave untracked files in the signed backup layout.
        # During initial setup the repository is already in a staging folder.
        base = self._base
        root = base.parent if base.name == "ResticBackup" else base
        for folder in (base, root):
            if folder.is_symlink() or folder.stat().st_dev != self._device:
                raise RuntimeError("Backup disk changed before creating the Restic workspace.")
        if self.path.is_absolute() and (self.path.is_symlink() or self.path.stat().st_dev != self._device):
            raise RuntimeError("Restic repository changed before creating the workspace.")
        # Always supply dir explicitly. A missing or unwritable disk must fail
        # here instead of falling back to the container's temporary directory.
        with tempfile.TemporaryDirectory(dir=root, prefix=".ha-restic-work-") as work:
            if os.stat(work).st_dev != self._device:
                raise RuntimeError("Restic workspace is not on the backup disk.")
            yield work

    def run(self, *args, cwd=None, on_item=None):
        with self._workspace() as work:
            return self._run(work, args, cwd, on_item)

    def _run(self, work, args, cwd, on_item):
        env = {k: os.environ[k] for k in ("PATH", "TZ") if k in os.environ}
        env.update(RESTIC_PASSWORD_FILE=str(self.key), RESTIC_PROGRESS_FPS="1",
                   RESTIC_CACHE_DIR=os.path.join(work, "cache"), GOMAXPROCS="2",
                   HOME=work, TMPDIR=work, TMP=work, TEMP=work, XDG_CACHE_HOME=work)
        cmd = ["restic", "-r", str(self.path), "--json", *args]
        last = None
        # A separate stderr avoids a full pipe deadlocking the CLI on a large tree.
        with tempfile.TemporaryFile(dir=work) as errors, subprocess.Popen(
            cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=errors, cwd=cwd,
        ) as process:
            try:
                for line in process.stdout:
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    kind = event.get("message_type") if isinstance(event, dict) else None
                    if on_item is not None and (last is not None or kind not in ("status", "verbose_status", "summary")):
                        raise ValueError("Unexpected Restic event stream.")
                    if kind == "status":
                        if args[0] == "backup" and "--dry-run" in args:
                            # The capacity preflight is not progress on the actual snapshot.
                            continue
                        if args[0] == "backup" and isinstance(self.log, PhaseProgress):
                            # Forward only numeric counters, never current_files or paths.
                            done = event.get("bytes_done", 0)
                            total = event.get("total_bytes")
                            eta = event.get("seconds_remaining")
                            if _uint(done):
                                if not _uint(total) or done > total or event.get("error_count"):
                                    total = None
                                if not total or not _uint(eta) or not eta:
                                    eta = None
                                self.log.measure("processed", done, total, eta)
                        else:
                            self.log(f"Restic {args[0]}", min(100, max(0, 100 * event.get("percent_done", 0))))
                    elif on_item is not None and kind == "verbose_status":
                        on_item(event)
                    else:
                        last = event
            except BaseException:
                process.kill()
                raise
            rc = process.wait()
            if rc != 0:
                errors.seek(0)
                detail = errors.read(4096).decode("utf-8", "replace")
                try:
                    detail = json.loads(detail.splitlines()[0]).get("message", detail)
                except (ValueError, AttributeError, IndexError):
                    pass
                if rc == 3:
                    raise RuntimeError("Incomplete backup. Restic could not read all source files.")
                raise RuntimeError(f"Restic {args[0]} failed ({rc}): {str(detail)[:400]}")
        return last

    def estimate_restore(self, selected: str, block: int):
        """Count only the selected snapshot tree, without retaining its filenames."""
        if not _uint(block) or not block:
            raise RuntimeError(_SIZE_ERROR)
        size = allocated = items = largest = 0

        def count(event):
            nonlocal size, allocated, items, largest
            length = event.get("size")
            if event.get("action") != "restored" or not _uint(length):
                raise RuntimeError(_SIZE_ERROR)
            # Restic reports zero for directories and subsequent hard links.
            items += 1
            size += length
            allocated += (length + block - 1) // block * block
            largest = max(largest, length)

        with self._workspace() as scratch:
            try:
                summary = self.run("restore", selected, "--dry-run", "--target", scratch,
                                   "--overwrite", "never", "--verbose=2", on_item=count)
            except (ValueError, TypeError) as error:
                raise RuntimeError(_SIZE_ERROR) from error
        if not _complete(summary, items, size):
            raise RuntimeError(_SIZE_ERROR)
        return dict(bytes=size, allocated=allocated, items=items, largest=largest)

    def snapshots(self):
        result = self.run("snapshots")
        if not isinstance(result, list):
            raise RuntimeError("Cannot verify repository snapshots.")
        return {s["id"]: s for s in result}

    def initialize(self):
        """Only initialize our own fresh staging directory."""
        if any(self.path.iterdir()):
            raise RuntimeError("Refusing to initialize a nonempty repository.")
        result = self.run("init")
        if (not isinstance(result, dict) or result.get("message_type") != "initialized"
                or not re.fullmatch(r"[a-f0-9]{64}", result.get("id", ""))):
            raise RuntimeError("Restic did not confirm repository initialization.")

    def backup(self, source: Path | list[Path], run_id: str, *, estimate=False, markers=()):
        sources = [source] if isinstance(source, Path) else source
        if not sources or not all(isinstance(path, Path) and path.is_absolute() for path in sources):
            raise ValueError("Expected at least one absolute source path.")
        args = ["backup", "--one-file-system", "--host", "ha-restic", "--tag", f"ha-restic:{run_id}"]
        if estimate:
            args.append("--dry-run")
        for marker in markers:
            args.extend(["--exclude", str(marker)])
        for path in sources:
            if (path / "restored" / ".ha-restic-restore").is_file():
                args.extend(["--exclude", str(path / "restored")])
        # Keep the 0.2.0 single-disk layout. Absolute names in a combined
        # snapshot let Restic restore exactly one source without name clashes.
        if len(sources) == 1:
            summary = self.run(*args, ".", cwd=sources[0])
        else:
            summary = self.run(*args, *(str(path) for path in sources))
        if (not isinstance(summary, dict) or summary.get("message_type") != "summary"
                or summary.get("total_files_processed", 0) <= 0
                or bool(summary.get("dry_run")) != estimate):
            raise RuntimeError("Restic did not confirm a nonempty data backup.")
        if not estimate and not re.fullmatch("[a-f0-9]{64}", summary.get("snapshot_id", "")):
            raise RuntimeError("Restic did not return a valid snapshot ID.")
        if not estimate and isinstance(self.log, PhaseProgress) and _uint(summary.get("total_bytes_processed")):
            done = summary["total_bytes_processed"]
            self.log.measure("processed", done, done, 0)
        return summary
