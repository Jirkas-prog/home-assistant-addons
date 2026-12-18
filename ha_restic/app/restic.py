"""Small subprocess interface. Keep credentials and Supervisor access out of argv and logs."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


class Restic:
    def __init__(self, path: Path, key: Path, log):
        self.path = path
        self.key = key
        self.log = log

    def run(self, *args, cwd=None):
        env = {k: os.environ[k] for k in ("PATH", "TZ", "HOME") if k in os.environ}
        env.update(RESTIC_PASSWORD_FILE=str(self.key), RESTIC_PROGRESS_FPS="1",
                   RESTIC_CACHE_DIR="/tmp/restic-cache", GOMAXPROCS="2")
        cmd = ["restic", "-r", str(self.path), "--json", *args]
        last = None
        # A separate stderr avoids a full pipe deadlocking the CLI on a large tree.
        with tempfile.TemporaryFile() as errors, subprocess.Popen(
            cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=errors, cwd=cwd,
        ) as process:
            try:
                for line in process.stdout:
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    if isinstance(event, dict) and event.get("message_type") == "status":
                        self.log(f"Restic {args[0]}", min(100, max(0, 100 * event.get("percent_done", 0))))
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

    def backup(self, source: Path | list[Path], run_id: str, *, estimate=False):
        sources = [source] if isinstance(source, Path) else source
        if not sources or not all(isinstance(path, Path) and path.is_absolute() for path in sources):
            raise ValueError("Expected at least one absolute source path.")
        args = ["backup", "--one-file-system", "--host", "ha-restic", "--tag", f"ha-restic:{run_id}"]
        if estimate:
            args.append("--dry-run")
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
        return summary
