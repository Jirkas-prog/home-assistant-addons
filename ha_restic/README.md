# Drive Backup

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/ha_restic/icon.png" width="28" alt="" align="middle"> &nbsp; **Home Assistant OS** · `aarch64` · `amd64` · **Experimental** · v0.15.5

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Setup guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ha_restic/DOCS.md) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ha_restic/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ha_restic/config.yaml)

Keep a browsable copy of each data drive, earlier versions of changed and deleted files, and a native Home Assistant archive. Expand a source under Manage backups to see its destination. History lists skipped items separately. Inspect available disk health readings and follow restores and integrity checks as they run.

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open Drive Backup in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_ha_restic&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open Drive Backup and confirm installation in Home Assistant. If your repository address ends in `.git`, keep it and use [this link to open the app](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_ha_restic&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git).

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/ha_restic.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/ha_restic.png" width="780" alt="Drive Backup dashboard showing data drives and backup history"></a><br><sub>App preview with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

## Manage backups

**Manage backups** lists the Home Assistant archive, data drives, **Media (Samba)** (`/media`) and **Share (Samba)** (`/share`) for every destination. **Active** and **Inactive** refer to the source assignment. The timer is independent. For a new destination the setup wizard preselects the available shared folders. Review the selection before saving. For existing destinations use **Enable** or **Disable** on individual rows. Each folder has its own file copy outside the system archive. Copies skip mounted storage, configured drive paths, symbolic links and recognized backup folders. Add external drives separately.

**Home Assistant → Configure** controls the archive contents and storage method. Both optional folders are off in the `.tar` by default. Keep them off for separate file copies only. Adding one to the archive can duplicate data and restoring it through Home Assistant replaces its local contents. Direct USB writing blocks `/share` in the archive to protect the backup drive. An unverified mount also blocks the affected archive selection.

The heading displays a single transfer percentage. The progress bar fills the bottom edge. Copied and remaining bytes and file counts appear beside elapsed and estimated time. Open the job log to see skipped items. Use version 0.14.0 or later to open catalogs containing shared folders.

## Checks and incomplete backups

Quick checks read headers and up to two files of 256 KiB each per destination. Due monthly checks and sample restores wait for a successful backup of all active destinations. Full SHA-256 verification requires manual confirmation. Verification does not change the completeness of a backup. Assign existing Home Assistant SMART sensors for daily readings. Failures can create persistent Home Assistant notifications. The app now requests administrator-level Core API access through Supervisor for these functions. After a read error, **Backup with unreadable items skipped** copies existing files and a Home Assistant archive to the displayed destination. This backup is marked incomplete and stays outside normal history.

## Before upgrading

Drive Backup uses its own file copy engine. It does not include Restic or open existing Restic snapshots. Keep the complete old backup directory and key until you have verified a new copy and tested a restore. Previous snapshots require a separate installation of Restic. An existing installation keeps its app ID, drive assignments and integration identifiers. The schedule pauses until you confirm file mode and turn it on again.

## First backup

1. On Home Assistant OS, mount each local source as Media or Share and choose a physically separate, writable Share for the destination.
2. Open **Manage backups**, review the selected source and target, and check free space. You need enough space for a complete first copy, the system archive, working files and the reserve, alongside any earlier repository.
3. Secure the destination. Files and the passwordless system archive are readable to anyone with access to the disk. By default the archive excludes /media and /share. Select each required data source separately.
4. Choose **Back up now**. After both parts finish, choose **Verify backups** and perform a test recovery. Enable the schedule only when you have checked the results.

## Recovery

Open individual files in the source's `Aktualni/` folder. Its `Historie/` folder holds previous versions of changed and deleted files. Keep the catalogs intact for point-in-time recovery. Use **Backup history** to restore a whole source. A replacement disk can be slightly smaller if the selected files and overhead fit. After a system disk failure, install Home Assistant OS and upload a verified archive from `Zalohy/Home_Assistant/` during onboarding.

Read the [operating guide](DOCS.md) for file and NTFS limitations, permissions, direct USB setup, optional monitoring, retention, recovery and troubleshooting. Install only if you trust the Supervisor manager permission. It allows management of other apps.
