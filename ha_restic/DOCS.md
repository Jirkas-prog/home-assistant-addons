# Restic Backup 0.3.1 beta

Restic Backup saves a full Home Assistant archive and a snapshot of your data drives to each active backup drive. You can recover Home Assistant, one data drive or both. The web interface is available in English and Czech.

**Keep an independent backup and test both recovery paths before relying on this beta.** Anyone who can read a backup drive can open the unencrypted Home Assistant archive and use the recovery key to read the Restic data. Restrict physical access, network shares and other apps with access to `/share`.

## Prepare your drives

Use Home Assistant OS on **aarch64** or **amd64** with Home Assistant 2026.11 or later. Installation needs internet access to download Restic 0.20.0. The build verifies the pinned SHA-256 checksum and installs Restic inside the app. You do not need a host installation, an exposed port or a change to protection mode.

In **Settings → System → Storage → Add storage → Local disk**, connect the drives you want to use. Keep the existing name and usage of any drive already in use.

| Purpose | Home Assistant storage | Example |
| --- | --- | --- |
| Home Assistant installation | Supervisor includes it automatically | Leave the system SSD out of the drive list |
| Data source | **Media** or **Share** | `/media/data4tb` or `/share/photos` |
| Backup destination | Writable **Share** on a separate physical drive | `/share/backup6tb` |
| Test or replacement drive | Writable **Share** distinct from all backup drives | `/share/replacement` |

Select the root of a mounted local drive. Ordinary folders, nested paths and network shares cannot serve as drives. The app reads `/media` and can write to `/share`. The **Backup** usage is reserved for Supervisor. **Move data disk** migrates Home Assistant OS data and is unnecessary here.

Check that each destination is physically separate from the sources and other destinations. Two partitions on one disk share the same risk of hardware failure. Leave enough free space for the first backup plus the configured reserve. For a new empty drive, consider ext4 and check that your recovery computer can read it. Avoid FAT32 because its 4 GiB file size limit can prevent larger archives from being saved. Never format a drive containing data you need.

## Set up the source now and add a destination later

Open the app and choose **Continue** in **First-time setup**. Select the local data drive, leave the destination empty and choose **Save source without a destination**. Home Assistant is included automatically. The source appears in **Drive manager** as **Awaiting destination**. The app saves the selection without creating a repository, starting a backup or turning on the schedule.

When the backup drive is ready, mount it as a writable **Share**. In **Drive manager**, select **Rescan**, then **Choose destination**. Review the security warning, save the pair and enable automatic backups in **Schedule**.

## First backup

1. **Optional first source.** Before first startup you can set `initial_source` on the app's **Configuration** tab. Enter one mounted path such as `/media/data4tb`, or leave it blank to choose drives in the web interface. The app uses it only when no saved settings exist. This option only adds a waiting source. It cannot authorize a destination, enable the schedule or start a backup.
2. Start the app and open its web interface. **First-time setup** guides you through a single source and destination. For more drives or to save a source on its own, open **Drive manager**. A preselected source appears there as **Awaiting destination**.
3. Check the names and capacities before assigning a destination. In the wizard, review the security warning and choose **Set up Restic**. In **Drive manager**, use **Choose destination**, confirm that you agree to store the archive and key on that drive, check **Include in backups** and choose **Save**.
4. Review the schedule. The suggested daily time is **01:00** in Home Assistant local time with a **50 GB** free-space reserve per destination. You can change the reserve from 1 to 1000 GB. If you saved a source without a destination, enable automatic backups in **Schedule** after assigning a destination. Leave the schedule off for manual backups. An enabled schedule starts at the next future occurrence.
5. Once the repository is ready, choose **Start first backup** in the wizard or **Back up now** on the dashboard. Check **Backup history** for a complete entry on each destination. Run **Verify backups**, then perform the recovery tests below.

The app creates or verifies `ResticBackup/` on each destination. When reusing a drive, keep the complete folder and its key intact. If validation fails, check the selected drives and the log before retrying. Do not initialize a new repository over existing backups.

## Drive manager

Each entry connects one source to one destination. You can add multiple entries for the same source or destination. A drive used as a backup destination cannot also be a source. The app rejects sources with a `ResticBackup/` folder at the root.

For example, assign both `/media/data4tb` and `/share/photos` to `/share/backup6tb`. Assign just `/share/photos` to a second backup drive. Each successful run gives the first drive a Home Assistant archive and a combined snapshot of the two sources. The second drive gets its own Home Assistant archive and a snapshot of the photos alone.

Choose **Add drive** and **Connect a destination later** to register just a source. It stays inactive until you assign a destination, accept the security warning and enable the pair. Pause a pair to omit it from new backups. Removing a pair drops it from the configuration. Neither action deletes existing files. Add a removed destination again to see its history.

Turning off the global schedule leaves enabled pairs available for manual backups. If a configured drive is unavailable, check its mount name, connection and permissions. Review the log and history for each destination and retry failed backups after reconnecting the drive.

## Backup contents

Keep the entire `ResticBackup/` folder on every destination. Leave its contents under the app's control.

| Path | Contents |
| --- | --- |
| `HA/` | Standalone, unencrypted `.tar` archives from Supervisor. These can contain passwords, tokens and private app data. |
| `repository/` | Encrypted Restic snapshots of the assigned data sources. Subsequent backups reuse unchanged data blocks. |
| `recovery.key` | Automatically generated key for recovery without typing a backup password. The app's data in the HA archive also includes the key. |
| `history/` | Records linking each completed archive and snapshot. |
| `RECOVERY.txt` | Recovery steps and Restic commands for a separate computer. |

Supervisor needs temporary space on the system drive to create the full archive. The app verifies the exported archive, including its own settings and key, before removing its temporary copy. The archive covers Home Assistant settings, default database history, local folders and the data apps include in their backups. You need a fresh installation of Home Assistant OS to recover a failed system drive. The archive contains no bootable disk image.

Restic stays on the selected filesystems and skips the app's marked `restored/` folder. Protect external databases, nested mounts, network storage and excluded app data separately. For Immich, confirm that you have both the original media and a current database export. The archive and snapshots are created in sequence. Pause writes when applications need a consistent recovery point.

## Retention and limited space

For each source on each destination, the app keeps the latest complete backup for each of the last seven distinct local days and four ISO weeks with backups. These sets can overlap. A newer backup can replace an earlier one from the same day.

When free space is low, the app estimates changed data, checks the repository and latest archive, then removes eligible older backups starting with the oldest. It measures free space after each removal. Earlier backups can be removed before the new run finishes. The latest complete backup of each source remains protected. A shared snapshot stays as long as any of its sources needs it. If space is still insufficient, the run fails.

If an export fails, check **Settings → System → Backups** for the temporary copy identified in the log. Save it elsewhere and remove only that copy if prompted. If the file snapshot fails after export, a verified standalone HA archive can remain on the destination. The app leaves unpaired archives and unrelated files untouched.

## Verify and restore

**Verify backups** reads all Restic data blocks and checks archive hashes. Allow several hours for multi-terabyte drives. Test recovery as well.

- **Data drive.** Mount a separate test or replacement drive with enough free space as a writable **Share**. In **Backup history**, choose the destination and backup, select **Restore**, then choose the source you need. The default mode writes to a new folder under `restored/`. Compare restored files with the originals. Repeat for other sources as needed.
- **Direct restore.** Stop all other writers before selecting this option. It restores the original directory layout at the root of an empty replacement drive. Even hidden files prevent direct restore. Only an empty `lost+found` directory is allowed. Never use a backup drive for recovery output. After verification, restore the original storage name and usage.
- **Home Assistant.** Disconnect data and backup drives before installing Home Assistant OS on a replacement SSD. Upload the matching `.tar` from `ResticBackup/HA/` during onboarding, restore all components and sign in with the original account. Reconnect storage under its original names. Verify apps, permissions, files and databases. Leave intact data drives unchanged. Test this process on spare hardware first.

If Home Assistant is unavailable, read `ResticBackup/RECOVERY.txt` on the backup drive. After recovery or an interrupted job, check the drives and re-enable the schedule if it was paused.

## Updates and local installations

Before updating, back up the app and preserve an independent copy of the complete backup folders. Keep the same repository address and choose **Update**. Check your existing source, destination, history and schedule after the update.

A local installation (`local_ha_restic`) and a repository installation have separate private settings. To switch, disable scheduling and automatic startup in the local app, then stop it. In the new installation, connect the original backup drive first and use the same paths. Verify the existing repository, history and a test restore before removing the old installation. Keep only one scheduler active.

This community app uses [Restic](https://github.com/restic/restic). Its BSD 2-Clause license is included in the app image.
