"""Invoke with the project mounted read-only in a Supervisor container."""
from pathlib import Path
from supervisor.apps.validate import SCHEMA_APP_CONFIG, SCHEMA_APP_TRANSLATIONS
from supervisor.utils.common import read_json_or_yaml_file as read

base = Path(__file__).resolve().parents[1]
config = SCHEMA_APP_CONFIG(read(base / "config.yaml"))
assert config["slug"] == "drive_health"
assert config["ingress"] and config["panel_admin"] and not config.get("full_access")
assert not config.get("docker_api") and not config.get("host_pid")
assert set(config["privileged"]) == {"SYS_RAWIO"}
for language in ("cs", "en"):
    data = SCHEMA_APP_TRANSLATIONS(read(base / "translations" / f"{language}.yaml"))
    assert set(data["configuration"]) == set(config["schema"])
print("Validated", config["slug"], config["version"], config["arch"])
