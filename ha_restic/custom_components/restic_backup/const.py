"""Restic Backup telemetry contract."""

DOMAIN = "restic_backup"
NAME = "Restic Backup"
PORT = 8099
CONF_INSTANCE = "instance"

STATUSES = (
    "idle", "running", "success", "error", "waiting_for_source",
    "waiting_for_target", "drive_offline", "replacement",
)
ACTIONS = ("idle", "setup", "manage", "backup", "check", "plan-restore", "restore")
SWITCHES = (
    "running", "problem", "schedule", "sources_connected",
    "targets_connected", "replacement",
)
