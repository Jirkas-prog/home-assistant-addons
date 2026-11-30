"""Compile a project or start its last successful QEMU image without rebuilding."""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "run", "buildRun"])
    parser.add_argument("project", type=Path)
    parser.add_argument("board", nargs="?")
    args = parser.parse_args()
    project = args.project.resolve(strict=True)
    identity = hashlib.sha256(os.fsencode(project)).hexdigest()
    storage = Path.home() / ".cache" / "zephyr-lab-builds" / identity
    storage.mkdir(parents=True, exist_ok=True)
    print(f"Projekt: {project}", flush=True)

    # Keep both the last good build and the next build at stable CMake paths.
    # A failed or interrupted build must leave the published slot untouched.
    with (storage / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("V jiné relaci už běží akce pro tento projekt.")
        marker = storage / "last"
        last = marker.read_text().strip() if marker.exists() else None
        if last not in (None, "a", "b"):
            sys.exit("Neplatný záznam posledního sestavení.")
        if args.action != "run":
            if not args.board:
                parser.error("Pro sestavení vyber desku.")
            slot = "b" if last == "a" else "a"
            build = storage / slot
            print(f"Sestavuji pro {args.board}…", flush=True)
            subprocess.run(["west", "build", "-p", "auto", "-b", args.board,
                            "-d", str(build), str(project)], check=True)
            # -t commands -s only prints the final Ninja edge. It does not
            # schedule targets or compile. Zephyr supplies all emulator flags.
            command = subprocess.check_output(
                ["ninja", "-C", str(build), "-t", "commands", "-s",
                 "zephyr/CMakeFiles/run_qemu"], text=True).strip()
            if not command or "\n" in command:
                sys.exit("Sestavení neobsahuje samostatný příkaz pro QEMU.")
            (build / "zephyr-lab-run.sh").write_text(command + "\n")
            pending = storage / "next"
            pending.write_text(slot)
            pending.replace(marker)
            last = slot
            print("Sestavení dokončeno.", flush=True)
        if args.action != "build":
            if last is None:
                sys.exit("Tento projekt ještě nemá úspěšné sestavení z nabídky Zephyr Lab. Zvol Sestavit.")
            build = storage / last
            print("Spouštím poslední úspěšné sestavení v QEMU. Konec: Ctrl+A a poté X.", flush=True)
            subprocess.run(["/bin/sh", str(build / "zephyr-lab-run.sh")], cwd=build, check=True)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode if error.returncode > 0 else 128 - error.returncode)
    except OSError as error:
        sys.exit(str(error))
