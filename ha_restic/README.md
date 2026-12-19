# Restic Backup

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/ha_restic/icon.png" width="28" alt="" align="middle"> &nbsp; **Home Assistant OS** · `aarch64` · `amd64` · **Experimental** · v0.5.0

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Setup guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ha_restic/DOCS.md) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ha_restic/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ha_restic/config.yaml)

Each destination gets a full Home Assistant archive and a Restic snapshot of its active data drives. Restore Home Assistant, recover a drive’s files in a new folder or replace a failed drive. Optional MQTT entities let you use backup status in Home Assistant automations.

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open Restic Backup in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_ha_restic&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open Restic Backup and confirm installation in Home Assistant. If your repository address ends in `.git`, keep it and use [this link to open the app](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_ha_restic&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git).

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/ha_restic.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/ha_restic.png" width="780" alt="Restic Backup dashboard showing data drives and backup history"></a><br><sub>App preview with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

## Set up the first backup

Use Home Assistant 2026.11 or later on Home Assistant OS. The app image includes Restic 0.20.0. During the build, the installer downloads the binary for your architecture and verifies its SHA-256 checksum. This step requires internet access. You do not need to install Restic on the host.

1. In **Settings → System → Storage**, mount each local source as **Media** or **Share**. Mount each physically separate backup drive as a writable **Share**. The **Backup** option is for Supervisor. Avoid FAT32 because its 4 GiB file size limit can block large archives.
2. Start the app and open its web interface. Follow **First-time setup** to select drives, review the schedule and confirm the security warning. The suggested schedule runs daily at **01:00** in Home Assistant local time with a **50 GB** free-space reserve.
3. Choose **Set up Restic** to create or verify the repository. When setup succeeds, choose **Start first backup** or wait for the next scheduled run.

**Protect each backup drive and limit access to its network shares.** Anyone who can read the drive can access the unencrypted Home Assistant archive, which may contain passwords and tokens. The encrypted Restic repository and its `recovery.key` are on the same drive so you can recover without entering a backup password. Keep the whole `ResticBackup/` folder together.

## Navigate the app

The sidebar follows the Immich Expander layout. Open **Drive manager** to review sources and destinations, or **Restore data** to choose a recovery method. On a phone, use the menu at the top left. Press **Ctrl+K** or **⌘K** to search for a section or a backup. **App settings** lets you change the language and theme.

## Manage drives and history

In **Drive manager**, assign multiple sources to a destination or back up one source to several destinations. If you have no backup drive yet, leave the destination empty in the setup guide and choose **Save source without a destination**. When the drive is ready, use **Choose destination** in **Drive manager**. Review the pair before enabling it and the schedule. Pausing or removing a pair leaves its existing files in place.

The app keeps the latest successful backup for each of seven days and four weeks with backups. These periods overlap. When space runs low, the app may remove older backups before a new one finishes. It starts with the oldest and protects the last successful backup.

## Monitor backups in Home Assistant

Restic Backup can publish 12 read-only entities through MQTT Discovery. Connect the Home Assistant MQTT integration to the local broker provided through Supervisor and enable discovery. In the app's **Configuration** tab, leave `mqtt_enabled` on (the default). Find **Restic Backup** under **Settings → Devices & services → MQTT** and choose its entities as automation triggers or conditions.

Supervisor supplies the broker connection through the optional `mqtt:want` service. The app publishes status information to the broker. It does not send backup contents or use the Home Assistant Core API. You can turn off `mqtt_enabled` or run backups without a broker.

## Test recovery

Keep an independent copy and test both recovery paths before relying on this experimental release. **Verify backups** reads the Restic data and checks the Home Assistant archives. Allow extra time for large drives.

- **Restore a copy.** In **Backup history**, choose **Restore** and select a source. Restore to a new folder on another writable **Share** and compare the files with the originals.
- **Replace a drive.** Stop applications that write to the drive. Mount a formatted, empty replacement as a writable **Share** under a temporary name. In **Drive manager**, choose **Replace drive**, then select a backup version and the new disk. A smaller disk can work if the selected files and filesystem overhead fit. Review the capacity check before confirming. The schedule stays off until you verify the restored data, remount the replacement at the original path, confirm the drive identity and enable the schedule manually.
- **Home Assistant.** On a spare Home Assistant OS installation, upload a `.tar` file from `ResticBackup/HA/` during onboarding. Sign in with the original account and check the apps and their data. This archive restores Home Assistant on a fresh OS installation. It contains no bootable disk image. Protect external databases separately.

For recovery without a working server, see `ResticBackup/RECOVERY.txt` on the backup drive.

## Build and test

The app bundles [Restic 0.20.0](https://github.com/restic/restic/releases/tag/v0.20.0) under its [BSD 2-Clause license](licenses/restic.txt). The checksum is pinned for each architecture. The interface bundles [DM Sans](licenses/dm-sans-LICENSE.txt) under the SIL Open Font License 1.1.

From the repository root, run `python3 ha_restic/scripts/test_docker.py amd64` with Docker on Linux. Use `arm64` for aarch64. The script builds the image and exercises backup, retention, validation and restore on temporary filesystems without a network connection. Tests simulate Supervisor exports and run the real Restic binary. The [CI workflow](../.github/workflows/ha-restic.yml) also tests navigation in both languages and file recovery through Ingress. Always test full system recovery on spare hardware.

## Updates and local installations

Before updating, back up the app and keep an independent copy of the backup folders. Keep the existing repository address and choose **Update** on the app page.

If you are moving from `local_ha_restic`, stop its schedule and disable automatic startup before stopping the local app. The repository installation has separate settings. Connect the original backup drive first, select the same mount paths and verify the existing repository and history. If the key or history is missing, stop and check the drive. Keep the original installation until you have tested recovery. Enable scheduling in only one installation.
