# Restic Backup 0.10.0 · Experimental

Restic Backup saves a Home Assistant system archive and a snapshot of the data drives enabled for each destination. You can recover Home Assistant, one data drive or both. The web interface is available in English and Czech.

**Before upgrading from 0.7 or earlier**, check how you protect shared files and media. System archives exclude both directories in every mode. Restic still backs up each explicitly assigned and enabled drive. Arrange separate backups for remaining files, including media stored directly on the system SSD. The update leaves existing archives and snapshots intact.

**Keep an independent backup and test both recovery paths before relying on this experimental version.** Anyone who can read a backup drive can open the unencrypted Home Assistant archive and use the recovery key to read the Restic data. Restrict physical access, network shares and other apps with access to `/share`.

## Find your way around

The menu at the top left opens the sidebar on smaller screens. **App settings** holds language and theme preferences for the current browser. Use **Ctrl+K** or **⌘K** to search navigation and backups by name, date, path or snapshot identifier. Use the arrow keys and Enter to choose a result, or Escape to dismiss the list.

**Restore data** separates ordinary file recovery, replacement of a failed data drive and instructions for restoring Home Assistant on a system SSD. Opening a recovery option does not start a restore.

## Prepare your drives

Use Home Assistant OS on **aarch64** or **amd64** with Home Assistant 2026.11 or later. Installation needs internet access to download Restic 0.20.0. The build verifies the pinned SHA-256 checksum and installs Restic inside the app. You do not need a host installation, an exposed port or a change to protection mode.

Open **Drive manager**. While the panel is open, the app checks Supervisor for newly attached drives about every ten seconds. An attached partition appears with its capacity, filesystem and connection instructions. Only a mounted, writable Share can be selected as a destination.

1. Check the drive model, capacity and partition label. If the disk is already mounted, keep its existing name and usage.
2. Select **Mount as Share** for the intended backup partition. Review the name and confirm. This registers an existing filesystem with Home Assistant. It does not erase the disk. Other apps with Share access and potentially network clients can see the contents.
3. Wait for the writable path to appear. On an existing data source, use **Choose destination**. Review the folder and the unencrypted recovery material before saving. Connecting a disk does not start a backup.

Mount registration uses the Supervisor **manager** role, which can also manage other apps. This app restricts the action to local partitions offered by Supervisor. It rechecks drive identity and name conflicts before submitting a mount. Only use this release if you trust the app with that role. The app does not format devices or move Home Assistant data.

If discovery is unavailable, the disk is in use, or a mount fails, inspect **Settings → System → Storage → Add storage → Local disk**. Close and reopen the Home Assistant picker after plugging in a drive. Check the power supply and USB cable if the drive is absent. Repair a damaged filesystem separately after protecting the data.

| Purpose | Home Assistant storage | Example |
| --- | --- | --- |
| Home Assistant installation | Supervisor includes it automatically | Leave the system SSD out of the drive list |
| Data source | **Media** or **Share** | `/media/data4tb` or `/share/photos` |
| Backup destination | Writable **Share** on a separate physical drive | `/share/backup6tb` |
| Replacement data drive | Empty writable **Share** with a temporary name, unused by any backup pair | `/share/replacement` |

Select the root of a mounted local drive. Ordinary folders, nested paths and network shares cannot serve as drives. The app reads `/media` and can write to `/share`. The **Backup** usage is reserved for Supervisor. **Do not choose Move data disk.** That operation migrates Home Assistant OS data and [overwrites the destination](https://www.home-assistant.io/common-tasks/os/#using-external-data-disk).

Check that each destination is physically separate from the sources and other destinations. Two partitions on one disk share the same risk of hardware failure. Leave enough free space for the first backup plus the configured reserve. For a new empty drive, consider ext4 and check that your recovery computer can read it. Avoid FAT32 because its 4 GiB file size limit can prevent larger archives from being saved. Never format a drive containing data you need.

## Set up the source now and add a destination later

Open the app and choose **Continue** in **First-time setup**. Select the local data drive, leave the destination empty and choose **Save source without a destination**. Home Assistant is included automatically. The source appears in **Drive manager** as **Awaiting destination**. The app saves the selection without creating a repository, starting a backup or turning on the schedule.

When the backup drive is ready, mount it as a writable **Share**. In **Drive manager**, select **Rescan**, then **Choose destination**. Review the security warning, save the pair and enable automatic backups in **Backup plan**.

## First backup

1. **Optional first source.** Before first startup you can set `initial_source` on the app's **Configuration** tab. Enter one mounted path such as `/media/data4tb`, or leave it blank to choose drives in the web interface. The app uses it only when no saved settings exist. This option only adds a waiting source. It cannot authorize a destination, enable the schedule or start a backup.
2. Start the app and open its web interface. **First-time setup** guides you through a single source and destination. For more drives or to save a source on its own, open **Drive manager**. A preselected source appears there as **Awaiting destination**.
3. Check the names and capacities before assigning a destination. In the wizard, review the security warning and choose **Set up Restic**. In **Drive manager**, use **Choose destination**, confirm that you agree to store the archive and key on that drive, check **Include in backups** and choose **Save**.
4. Review the schedule. The suggested daily time is **01:00** in Home Assistant local time with a **50 GB** free-space reserve per destination. You can change the reserve from 1 to 1000 GB. If you saved a source without a destination, enable automatic backups in **Backup plan** after assigning a destination. Leave the schedule off for manual backups. An enabled schedule starts at the next future occurrence.
5. Once the repository is ready, [set up direct writing](#write-the-home-assistant-archive-directly-to-a-backup-drive) before the first run if you want to avoid staging the archive on the SSD. Otherwise, leave enough room for a temporary archive there. Choose **Start first backup** in the wizard or **Back up now** on the dashboard. Check **Backup history** for a complete entry on each destination. Run **Verify backups**, then perform the recovery tests below.

The app creates or verifies `ResticBackup/` on each destination. When reusing a drive, keep the complete folder and its key intact. If validation fails, check the selected drives and the log before retrying. Do not initialize a new repository over existing backups.

## Home Assistant integration

The **Restic Backup** integration provides 12 read-only entities on one device. It checks the app’s status locally every 15 seconds. The app needs no Home Assistant Core API permissions. Backups and restores work without the integration.

**Moving from MQTT?** Turn off `mqtt_enabled` in the app’s **Configuration** tab before pairing to avoid duplicate entities. Save and restart the app when it is idle. After pairing, update your automations to use the new entities. MQTT remains optional and is off on new installations.

1. Open the app through Home Assistant Ingress. Go to **App settings → Restic Backup integration → Download integration (.zip)**.
2. Extract `restic-backup-integration.zip` and copy only `custom_components/restic_backup` to `/config/custom_components/restic_backup`. Keep other integrations in place. Restart Home Assistant Core.
3. In **Settings → Devices & services**, accept the discovered **Restic Backup** integration. If it is missing, choose **Add integration → Restic Backup**. In the app, select **Show manual pairing details** to reveal the host and token. Keep the token private.

The app serves the integration source archive through Ingress. The download contains the integration only. To update the integration, download a fresh copy from the updated app, replace just its `restic_backup` folder and restart Home Assistant Core. If the integration is missing from **Add integration**, check that `/config/custom_components/restic_backup/manifest.json` exists and that Core has restarted.

If entities become unavailable, check that the app is running and that Home Assistant can reach its internal endpoint. A lost connection alone does not mean a backup failed. Use the app’s history to confirm the result.

### Available entities

| Entity type | Values |
| --- | --- |
| Six sensors | Overall status, current action, progress in percent, last successful backup, number of sources, number of destinations |
| Six binary sensors | Job running, problem detected, schedule enabled, sources connected, destinations connected, drive replacement in progress |

For a failure alert, create a state trigger on the problem sensor changing from off to on, then add a notification action. To detect a missing destination, first check that the destination count is above zero. A source waiting for its first destination is a normal setup state. Until the first successful backup, the last success time can be unknown.

## MQTT Discovery

MQTT offers the same 12 entities as the companion integration. Choose one method. To use MQTT, connect Home Assistant’s MQTT integration to the local broker supplied by Supervisor through the optional `mqtt:want` service. Enable discovery, turn on `mqtt_enabled` in the app’s **Configuration** tab, save and restart the idle app. Find **Restic Backup** under **Settings → Devices & services → MQTT**.

When you disable MQTT after using it, the app makes one attempt to clear its own retained discovery announcements. Keep the broker available during the change. If it cannot be reached, old entries may remain. The app leaves unrelated topics alone.

MQTT messages contain operational status and discovery metadata. The app sends no files, archive contents, paths, recovery keys or log text through MQTT. Restrict broker access to trusted clients. The entities cannot start a job or change the schedule.

If the device is missing, verify that Supervisor provides the MQTT service, the integration uses the same broker, discovery is enabled and the broker permits publishing to `homeassistant/` and `restic_backup/`. If the entities are unavailable, check the app and broker connections before treating the state as a backup failure. The app republishes discovery when Home Assistant announces that it is online.

## Drive manager

Each entry connects one source to one destination. You can add multiple entries for the same source or destination. A drive used as a backup destination cannot also be a source. The app rejects sources with a `ResticBackup/` folder at the root.

For example, assign both `/media/data4tb` and `/share/photos` to `/share/backup6tb`. Assign just `/share/photos` to a second backup drive. Each successful run gives the first drive a Home Assistant archive and a combined snapshot of the two sources. The second drive gets its own Home Assistant archive and a snapshot of the photos alone.

Choose **Add drive** and **Connect a destination later** to register just a source. It stays inactive until you assign a destination, accept the security warning and enable the pair. Pause a pair to omit it from new backups. Removing a pair drops it from the configuration. Neither action deletes existing files. Add a removed destination again to see its history.

Turning off the global schedule normally leaves enabled pairs available for manual backups. During a [data drive replacement](#replace-a-data-drive), all backups are blocked. If a configured drive is unavailable, check its mount name, connection and permissions. Review the log and history for each destination and retry failed backups after reconnecting the drive.

## Backup contents

Keep the entire `ResticBackup/` folder on every destination. Leave its contents under the app's control.

| Path | Contents |
| --- | --- |
| `HA/` | Standalone, unencrypted `.tar` archives from Supervisor. These can contain passwords, tokens and private app data. |
| `repository/` | Encrypted Restic snapshots of the assigned data sources. Subsequent backups reuse unchanged data blocks. |
| `recovery.key` | Automatically generated key for recovery without typing a backup password. The app's data in the HA archive also includes the key. |
| `history/` | Records linking each completed archive and snapshot. |
| `RECOVERY.txt` | Recovery steps and Restic commands for a separate computer. |

In both modes, Supervisor creates a **partial backup**. This label means the app selects specific components. The archive contains Home Assistant Core with its settings and built-in database, all installed apps with the data each app supplies, the local apps folder and SSL. It excludes both `/share` and `/media`. App-specific exclusions still apply.

Restic reads the individual drives you assign and enable. For example, an enabled drive at `/media/data4tb` still goes into its Restic snapshot, even though the system archive skips `/media`. Other files in `/media` or `/share` need a separate backup. A system restore alone will not bring them back.

### Write the Home Assistant archive directly to a backup drive

Existing installations keep their previous mode until you set up each destination. **Local** creates a temporary archive on the system disk and completes its export and verification before starting the data snapshot. **Direct** runs the archive export and snapshot concurrently on the destination after checking the folder and space for both. Restic keeps its cache and working files on the destination in both modes. Home Assistant still writes normal logs, settings and application data on the system disk.

#### Native USB with a local bind mount (advanced)

This mode needs a host administrator. Supervisor must own the physical USB partition as writable **Backup** storage. Home Assistant OS hides that mount from apps by default. The administrator must also expose the root of that same partition at `/share/<storage-name>` using a local Linux bind mount with the same name. Register the disk only once. The app has no host mount privileges. A bind mount is a custom host configuration and must be re-established after startup. Recheck it after OS updates.

1. Stop other writers, disable scheduling and check the drive identity. Preserve any previous storage entry details for rollback. Switching storage usage temporarily interrupts access to that folder. Avoid any disk migration or formatting operation.
2. Verify both paths, the filesystem identifier and access from any computers. Keep the bind dependent on the native mount and refuse to bind an empty directory on the system drive. Ensure the bind starts again after a reboot. Review the default destination for unrelated system backups.
3. Use **Set up USB** in the direct writing dialog. Confirm the verified disk before enabling scheduling. The app compares the Supervisor mount, USB hardware, filesystem identifier, Linux device numbers and mount root. Failure leaves the previous setting unchanged. A missing configured USB target blocks new runs without using the system disk.
4. Supervisor writes the system archive at the USB root while Restic saves the data snapshot. After verification the app moves its own archive into ResticBackup/HA on the same filesystem. Other backup files remain untouched. If an export is interrupted, inspect the matching export file on the USB root before retrying. Never use an incomplete export for recovery. Ordinary system logs and temporary app packaging can still use the system disk.

#### CIFS folder on the same server

1. Let all jobs finish before updating the app. Keep the existing writable **Share** and its Samba access. Use a Samba server that stays running during the backup, a stable local IPv4 address and an account with write access to the folder. Keep the physical disk registered as **Share** for this method.
2. In **Overview** or **App settings**, select **Set up direct writing** for the initialized destination. Confirm preparation. This creates a separate `ResticHA_…` folder next to `ResticBackup/`. Preparation blocks new backups for this destination until verification. Other destinations have their own settings.
3. Note the default location for unrelated backups. In **Settings → System → Storage**, add network storage for **Backup** using **CIFS**. Copy the exact name, server and share path from the guide, including the final folder. Enter Samba credentials in Home Assistant only. Check the default backup location afterwards and restore the old default if it changed. Reserve the generated folder for this app alone.
4. Return to the app and choose **Verify connection**. It checks the destination identity, network endpoint and a fresh test file through Supervisor. Run a backup and check both the archive under `ResticBackup/HA/` and the matching snapshot in **History**. Test recovery independently.

Before each direct export the app repeats these checks. It budgets space for the data snapshot, the configured reserve and a conservative archive estimate based on occupied system space plus 5% and 16 MiB. The estimate can exceed the final archive size. Supervisor writes one unencrypted archive on that drive. The app verifies the archive, its settings and key, then renames it on the same filesystem without overwriting existing files. The archive leaves the network backup folder, so use the file in `ResticBackup/HA/` for recovery. The archive can include network storage credentials. Restrict access to the entire drive.

If the folder, mount, server address or verification fails, the app blocks that destination. It never silently stages the archive on the SSD. After a network change, check the address and share in both places. Only an explicit switch back to local mode re-enables SSD staging for this assignment. This does not unmount the drive or delete any data.

Restic stays on the selected filesystems and skips the app's marked `restored/` folder. Protect external databases, nested mounts, network storage and excluded app data separately. For Immich, confirm that you have both the original media and a current database export. Even concurrent jobs can read files at different times. Pause writes when applications need a consistent recovery point.

## Backup plan and progress

Open **Backup plan** in the sidebar. Each destination shows a system archive in `ResticBackup/HA/` and the assigned data sources in `ResticBackup/repository/`. Enabled sources for the same destination share a single snapshot. Use **Add backup** to choose a source and destination, **Add source** to reuse a destination, or the row buttons to pause, edit or remove a pair. With no enabled source, that destination also stops receiving system archives. Removing an assignment leaves existing files intact.

**Edit rules** sets the local start time, weekdays, reserve per destination and daily and weekly retention for all active pairs in this app. Disable automatic backups for manual use. Home Assistant's built-in automatic backups have a separate schedule. Changing rules does not run cleanup immediately. Reducing retention or increasing the reserve requires confirmation. Let the current job finish before editing.

In **Overview** and **Job log**, each active phase reports elapsed time, bytes and recent speed. Restic measures source data processed, which can differ from USB writes due to deduplication and compression. The estimate appears once Restic has finished scanning and has a usable rate. During system archive creation the final size is unknown. The direct write rate measures archive growth, then verification has its own progress and estimate. A phase estimate covers only that operation. Other destinations, cleanup and final checks can add time. If the byte counter stops moving, the app pauses the estimate.

## Retention and limited space

By default, each source on each destination keeps the latest complete backup for each of the last seven distinct local days and four ISO weeks with backups. Choose 1–365 daily and 0–104 weekly copies in **Backup plan**. These sets can overlap. A newer backup can replace an earlier one from the same day.

When free space is low, the app estimates changed data, checks the repository and latest archive, then removes eligible older backups starting with the oldest. It measures free space after each removal. Earlier backups can be removed before the new run finishes. The latest complete backup of each source remains protected. A shared snapshot stays as long as any of its sources needs it. If space is still insufficient, the run fails.

**If one part fails**, let the other finish. A successful archive or snapshot remains available for manual recovery. Only confirmed pairs appear in **Backup history**. Check the job log for the archive filename or snapshot identifier. Use a verified archive from `ResticBackup/HA/` for system recovery or follow the standalone Restic instructions in `RECOVERY.txt` to inspect and restore a data snapshot.

If a direct export fails, check the dedicated export folder for an unfinished or unverified file before retrying. Keep it until you have checked it and ruled out an active export. A leftover archive blocks the next direct export. In local mode check **Settings → System → Backups** for the temporary copy identified in the log. Save it elsewhere and remove only that copy if prompted.

## Verify and restore

**Verify backups** reads all Restic data blocks and checks archive hashes. Allow several hours for multi-terabyte drives. Test recovery as well.

- **Recover a copy.** In **Backup history**, choose a backup, select **Restore** and choose one source. Use a separate writable **Share** with enough room. The app writes to a new folder under `restored/`. Compare the recovered files with the originals. This leaves the original source path and schedule unchanged.
- **Replace a data drive.** Follow the procedure below to recover the original directory layout at the root of an empty drive.
- **Replace the system SSD.** [Restore the Home Assistant archive](#replace-the-system-ssd) during onboarding.

If Home Assistant is unavailable, read `ResticBackup/RECOVERY.txt` on the backup drive.

## Replace a data drive

Use this procedure when a new physical drive needs to take over an existing source path, such as `/media/data4tb`. Keep the backup drive connected. If the original drive is still readable, keep it intact until you have checked the replacement.

1. **Prepare the replacement.** Stop other apps and clients that write to the original or replacement drive. Note the original storage name and usage. Use a preformatted, empty drive with its own filesystem identifier. We recommend ext4. Hidden files count as data. Only an empty `lost+found` directory is allowed.
2. **Mount it temporarily.** In Home Assistant, go to **Settings → System → Storage → Add storage → Local disk**. Select the new partition, give it a temporary name such as `replacement`, select **Share** and leave **Read-only** off. Check that the app sees `/share/replacement`. Keep it out of all source and destination assignments, including paused pairs and waiting sources.
3. **Check the selection.** Select **Replace drive** in **Drive manager** or choose **Restore** in **Backup history** and check **Replace drive**. Choose the original source, the backup version and the new drive. For a snapshot with multiple sources, the app checks the space required for the selected source alone, plus an allowance for filesystem metadata. Review the paths, date and free space before confirming.
4. **Restore and verify.** Before the first write, the app turns off the entire schedule and saves the replacement state. It blocks all backups and drive configuration changes until you finish or cancel the replacement. This protection survives errors and restarts. Restic writes the selected source to the new drive's root with `--verify --overwrite never`. The app does not format the drive, delete files or overwrite existing files.
5. **Restore the original path.** Wait for verification to succeed and inspect the files. Keep other writers stopped. In Home Assistant, remove the temporary storage entry. If the old drive has failed permanently, remove its old storage entry as well. A missing drive can be removed from its [repair issue](https://www.home-assistant.io/common-tasks/os/#keeping-a-local-disk-connected). These steps remove the mount registrations. Keep the restored partition and its files intact.
6. **Reconnect the same restored partition.** In [Local disk storage](https://www.home-assistant.io/common-tasks/os/#adding-a-local-disk), use the exact original name and usage. For `/media/data4tb`, choose **Media** and name it `data4tb`. For `/share/photos`, choose **Share** and name it `photos`. Home Assistant tracks the filesystem by its identifier. Reconnecting the old entry alone cannot select a different disk.
7. **Finish the replacement.** Return to Restic Backup. The app checks that the restored volume is now at the original path. Confirm the replacement only when that check passes. Check permissions, file access and any external databases before restarting other apps. Turn the schedule back on manually when ready.

**Drive identification.** On filesystems without a reliable persistent ID available to the app, including exFAT, FAT and F2FS, the review screen explains that the app creates an empty hidden `.ha-restic-volume-…` file after verification. Leave this marker in place. The app checks it after remounting and excludes it from subsequent backups. The app does not add a marker to an existing source during setup. On those original volumes it relies on Home Assistant's storage registration.

**If a step fails or Home Assistant restarts**, keep the backup drive and any restored files intact. Inspect the log and the mounted paths. If the data is complete and only the mount is wrong, correct the mount before finishing. If the restore failed, cancelling the replacement leaves all files in place and the schedule off. Preserve any partial files you need and start again with an empty volume. Never use the backup drive as the replacement.

## Replace the system SSD

Keep a separate copy of a verified system archive from `ResticBackup/HA/` before a failure. The archive excludes the OS image, boot partitions, existing backup archives, `/share`, `/media`, externally mounted volumes and anything an app excludes. Install Home Assistant OS first, then select **all components included in the partial backup**.

- **Boot from a new SSD.** Disconnect other drives, install Home Assistant OS on the replacement SSD and upload the verified archive during onboarding. You can also restore from a running installation under **Settings → System → Backups**.
- **Boot from SD and store data on a replacement SSD.** Start a fresh Home Assistant OS installation on the SD card. Attach only the empty replacement SSD. In **Settings → System → Storage**, use **Move data disk** to prepare that SSD. This erases the selected drive. After restart, upload the archive under **Settings → System → Backups** and restore all included components. Keep the drive holding your only backup disconnected throughout the move.

Sign in with the original account. Reconnect intact drives under their original names. Verify apps, permissions, files and databases. If a data drive failed too, use the matching snapshot and follow [Replace a data drive](#replace-a-data-drive). Review the schedule after recovery and enable it manually when ready.

## Updates and local installations

Before updating, back up the app and preserve an independent copy of the complete backup folders. Keep the same repository address and choose **Update**. Check your existing source, destination, history and schedule after the update.

A local installation (`local_ha_restic`) and a repository installation have separate private settings. To switch, disable scheduling and automatic startup in the local app, then stop it. In the new installation, connect the original backup drive first and use the same paths. Verify the existing repository, history and a test restore before removing the old installation. Keep only one scheduler active.

This community app uses [Restic](https://github.com/restic/restic). Its BSD 2-Clause license is included in the app image.
