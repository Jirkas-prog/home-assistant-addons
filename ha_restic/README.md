# Restic Backup

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/ha_restic/icon.png" width="28" alt="" align="middle"> &nbsp; **Home Assistant OS** · `aarch64` · `amd64` · **Experimental** · v0.10.0

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Setup guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ha_restic/DOCS.md) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ha_restic/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ha_restic/config.yaml)

Each destination gets a Home Assistant system archive and a Restic snapshot of its enabled data drives. Restore Home Assistant, recover a drive’s files in a new folder or replace a failed drive. Use the companion integration to trigger Home Assistant automations when a backup fails or a drive disconnects.

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open Restic Backup in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_ha_restic&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open Restic Backup and confirm installation in Home Assistant. If your repository address ends in `.git`, keep it and use [this link to open the app](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_ha_restic&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git).

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/ha_restic.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/ha_restic.png" width="780" alt="Restic Backup dashboard showing data drives and backup history"></a><br><sub>App preview with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

## Discover and mount a drive

Open **Drive manager** to see newly connected drives and why a partition cannot yet be used. Choose **Mount as Share**, review the model, capacity and storage name, and confirm. Home Assistant registers a writable Share and reconnects it after a restart. No formatting occurs. If you already saved a source, use **Choose destination** on that row.

This feature requires the Supervisor **manager** role, which also allows management of other apps. Install only if you trust this permission. Anyone with access to the Share, including through Samba, can read the unencrypted Home Assistant archive and the Restic recovery key. Registration alone does not start a backup.

## Set up the first backup

Use Home Assistant 2026.11 or later on Home Assistant OS. The app image includes Restic 0.20.0. During the build, the installer downloads the binary for your architecture and verifies its SHA-256 checksum. This step requires internet access. You do not need to install Restic on the host.

1. In **Settings → System → Storage**, mount each local source as **Media** or **Share**. Mount each physically separate backup drive as a writable **Share**. The **Backup** option is for Supervisor. Avoid FAT32 because its 4 GiB file size limit can block large archives.
2. Start the app and open its web interface. Follow **First-time setup** to select drives, review the schedule and confirm the security warning. The suggested schedule runs daily at **01:00** in Home Assistant local time with a **50 GB** free-space reserve.
3. Choose **Set up Restic** to create or verify the repository. To avoid staging the archive on the SSD, configure **direct writing** before starting the first backup or enabling the schedule.
4. Choose **Start first backup** or wait for the next scheduled run. Check both parts in the overview.

**Backup coverage in 0.10.0.** In every mode, Supervisor creates a **partial backup** containing Home Assistant Core, its database, all installed apps, the local apps folder and SSL. App-specific exclusions still apply. The archive excludes `/share` and `/media`. Restic still backs up each drive you explicitly assign and enable under those paths. Protect all other media and shared files separately. The update leaves existing backups intact.

**Direct writing.** Select **Set up USB** for a physical Supervisor Backup disk whose root is also available locally at the matching Share path. A host administrator must provide this bind mount and re-establish it at startup. Samba is optional for PC access. Alternatively, keep a writable Share and register its dedicated CIFS folder for backups. The app verifies the destination before starting both writers. If verification fails, the export stops without falling back to the system disk. [Instructions](DOCS.md#write-the-home-assistant-archive-directly-to-a-backup-drive).

**Local mode.** Until you set up direct writing, the app stages the archive on the system disk and completes its export and verification before starting the data snapshot. Leave enough space on the SSD for the temporary archive. Restic keeps its working files on the destination in both modes.

**Protect each backup drive and limit access to its network shares.** Anyone who can read the drive can access the unencrypted Home Assistant archive, which may contain passwords and tokens. The encrypted Restic repository and its `recovery.key` are on the same drive so you can recover without entering a backup password. Keep the whole `ResticBackup/` folder together.

## Navigate the app

Open **Backup plan** to see each source, destination and archive path. Choose **Edit rules** to set weekdays, time, free space and daily and weekly retention for all active destinations. **Overview** shows elapsed time and recent speed for each operation. Estimates appear once size and rate are available. Let active jobs finish before upgrading.

The sidebar follows the Immich Expander layout. Open **Drive manager** to review sources and destinations, or **Restore data** to choose a recovery method. On a phone, use the menu at the top left. Press **Ctrl+K** or **⌘K** to search for a section or a backup. **App settings** lets you change the language and theme.

## Manage drives and history

In **Drive manager**, assign multiple sources to a destination or back up one source to several destinations. If you have no backup drive yet, leave the destination empty in the setup guide and choose **Save source without a destination**. When the drive is ready, use **Choose destination** in **Drive manager**. Review the pair before enabling it and the schedule. Pausing or removing a pair leaves its existing files in place.

Only confirmed archive and snapshot pairs appear in **Backup history**. If one part fails, let the other finish. Check the job log for the filename or snapshot ID of the successful part for manual recovery.

The app keeps the latest successful backup for each of seven days and four weeks with backups. These periods overlap. When space runs low, the app may remove older backups before a new one finishes. It starts with the oldest and protects the last successful backup.

## Monitor backups in Home Assistant

The **Restic Backup** integration provides 12 read-only entities on one device. It checks the app’s status locally every 15 seconds. The app needs no Home Assistant Core API permissions. Backups and restores work without the integration.

**Moving from MQTT?** Turn off `mqtt_enabled` in the app’s **Configuration** tab before pairing to avoid duplicate entities. Save and restart the app when it is idle. After pairing, update your automations to use the new entities. MQTT remains optional and is off on new installations.

1. Open the app through Home Assistant Ingress. Go to **App settings → Restic Backup integration → Download integration (.zip)**.
2. Extract `restic-backup-integration.zip` and copy only `custom_components/restic_backup` to `/config/custom_components/restic_backup`. Keep other integrations in place. Restart Home Assistant Core.
3. In **Settings → Devices & services**, accept the discovered **Restic Backup** integration. If it is missing, choose **Add integration → Restic Backup**. In the app, select **Show manual pairing details** to reveal the host and token. Keep the token private.

## System recovery

Install Home Assistant OS on the replacement SSD or boot from SD and use a separate data SSD. Follow the corresponding recovery guide in the app. Moving the data disk erases the selected drive. Keep the backup drive disconnected during that step.

Upload the verified system archive and select **all included components**. The archive omits the operating system, existing backup archives, `/share`, `/media` and externally mounted volumes. Reconnect healthy drives and restore missing files from the matching Restic snapshot or a separate backup.

## Test recovery

Keep an independent copy and test both recovery paths before relying on this experimental release. **Verify backups** reads the Restic data and checks the Home Assistant archives. Allow extra time for large drives.

- **Restore a copy.** In **Backup history**, choose **Restore** and select a source. Restore to a new folder on another writable **Share** and compare the files with the originals.
- **Replace a drive.** Stop applications that write to the drive. Mount a formatted, empty replacement as a writable **Share** under a temporary name. In **Drive manager**, choose **Replace drive**, then select a backup version and the new disk. A smaller disk can work if the selected files and filesystem overhead fit. Review the capacity check before confirming. The schedule stays off until you verify the restored data, remount the replacement at the original path, confirm the drive identity and enable the schedule manually.
- **Home Assistant.** On a spare Home Assistant OS installation, upload a verified `.tar` file from `ResticBackup/HA/` during onboarding. Select all included components, sign in with the original account and check the apps and their data. The archive contains no bootable disk image. Protect external databases separately.

For recovery without a working server, see `ResticBackup/RECOVERY.txt` on the backup drive.

## Build and test

The app bundles [Restic 0.20.0](https://github.com/restic/restic/releases/tag/v0.20.0) under its [BSD 2-Clause license](licenses/restic.txt). The checksum is pinned for each architecture. The interface bundles [DM Sans](licenses/dm-sans-LICENSE.txt) under the SIL Open Font License 1.1.

From the repository root, run `python3 ha_restic/scripts/test_docker.py amd64` with Docker on Linux. Use `arm64` for aarch64. The script builds the image and exercises backup, retention, validation and restore on temporary filesystems without a network connection. Tests simulate Supervisor exports and run the real Restic binary. The [CI workflow](../.github/workflows/ha-restic.yml) also tests navigation in both languages and file recovery through Ingress. Always test full system recovery on spare hardware.

## Updates and local installations

Let running jobs finish before updating. Back up the app and keep an independent copy of the backup folders. Keep the existing repository address and choose **Update** on the app page.

If you are moving from `local_ha_restic`, stop its schedule and disable automatic startup before stopping the local app. The repository installation has separate settings. Connect the original backup drive first, select the same mount paths and verify the existing repository and history. If the key or history is missing, stop and check the drive. Keep the original installation until you have tested recovery. Enable scheduling in only one installation.
