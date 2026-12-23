"""Build the add-on and run tests against throwaway Linux filesystems only."""
import argparse
from pathlib import Path
import subprocess

project = Path(__file__).resolve().parents[1]
# The standalone project keeps scripts beside the app. In the shared repository
# scripts and tests live inside the app directory itself.
addon = project if (project / "app/server.py").is_file() else project / "ha_restic"
integrations = ("engine", "filejobs", "pressure", "disaster", "setup", "setup_api", "multidisk",
                "replacement", "direct_integration", "usb_integration", "rescue", "folderjobs")
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("platform", choices=("amd64", "arm64"), nargs="?", default="amd64")
parser.add_argument("--skip-build", action="store_true", help="Run the locally built image without pulling or building.")
parser.add_argument("--only", choices=integrations, nargs="+", help="Run selected integration suites on fresh mounts.")
options = parser.parse_args()
platform = options.platform
image = "ha-restic-backup:test-0155-" + platform
target = ["--platform", "linux/" + platform]
if not options.skip_build:
    subprocess.run(["docker", "build", *target, "-t", image, "."], cwd=addon, check=True)

# Run the actual image with no network. Do not mount any host data apart from tests.
common = ["docker", "run", "--rm", "--pull=never", *target, "--network", "none",
          "--mount", f"type=bind,source={project / 'tests'},target=/tests,readonly",
          "--tmpfs", "/media/source:size=32m", "--tmpfs", "/share/dest:size=2g",
          "--tmpfs", "/share/replaced:size=2g", "--tmpfs", "/data:size=128m",
          "--env", "TZ=Europe/Prague", "--env", "PYTHONPATH=/app"]
# Check the built image even when a filtered run skips unit discovery.
subprocess.run([*common, image, "python", "-B", "-c",
                "import importlib.util, shutil; "
                "assert shutil.which('restic') is None, 'Unexpected Restic executable'; "
                "assert importlib.util.find_spec('restic') is None, 'Unexpected Restic client'"],
               check=True)
tests = ["python", "-B", "-m", "unittest", "discover", "-s", "/tests", "-v"]
if not options.only:
    subprocess.run([*common, image, *tests], check=True)
for suite in options.only or integrations:
    extra = (["--tmpfs", "/media/second:size=32m", "--tmpfs", "/share/other:size=2g"]
             if suite in ("multidisk", "replacement", "filejobs", "folderjobs") else [])
    if suite == "folderjobs":
        extra.extend(["--tmpfs", "/media:size=32m", "--tmpfs", "/share:size=32m"])
    if suite == "replacement":
        extra.extend(["--tmpfs", "/share/small:size=8m"])
    subprocess.run([*common, *extra, "--env", "HA_RESTIC_INTEGRATION=1", image, *tests,
                    "-p", f"test_{suite}.py"], check=True)
print("Selected suites passed on" if options.only else "All suites passed on", platform)
