"""Build the add-on and run tests against throwaway Linux filesystems only."""
from pathlib import Path
import subprocess
import sys

project = Path(__file__).resolve().parents[1]
platform = sys.argv[1] if len(sys.argv) > 1 else "amd64"
if platform not in ("amd64", "arm64"):
    raise SystemExit("Use amd64 or arm64.")
image = "ha-restic-backup:test-0100-" + platform
target = ["--platform", "linux/" + platform]
subprocess.run(["docker", "build", *target, "-t", image, "."], cwd=project, check=True)

# Run the actual image with no network. Do not mount any host data apart from tests.
common = ["docker", "run", "--rm", "--pull=never", *target, "--network", "none",
          "--mount", f"type=bind,source={project / 'tests'},target=/tests,readonly",
          "--tmpfs", "/media/source:size=32m", "--tmpfs", "/share/dest:size=2g",
          "--tmpfs", "/share/replaced:size=2g", "--tmpfs", "/data:size=128m",
          "--env", "TZ=Europe/Prague", "--env", "PYTHONPATH=/app"]
tests = ["python", "-B", "-m", "unittest", "discover", "-s", "/tests", "-v"]
subprocess.run([*common, image, *tests], check=True)
for suite in ("test_engine.py", "test_pressure.py", "test_disaster.py", "test_setup.py", "test_setup_api.py",
              "test_multidisk.py", "test_replacement.py", "test_direct_integration.py", "test_usb_integration.py"):
    extra = (["--tmpfs", "/media/second:size=32m", "--tmpfs", "/share/other:size=2g"]
             if suite in ("test_multidisk.py", "test_replacement.py") else [])
    if suite == "test_replacement.py":
        extra.extend(["--tmpfs", "/share/small:size=8m"])
    subprocess.run([*common, *extra, "--env", "HA_RESTIC_INTEGRATION=1", image, *tests, "-p", suite], check=True)
print("All suites passed on", platform)
