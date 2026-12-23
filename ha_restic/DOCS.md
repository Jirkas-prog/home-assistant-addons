# Drive Backup 0.15.5 · Experimental

A successful run pairs a native Home Assistant system archive with ordinary files from every source enabled for one destination. Each destination has its own history. You can copy individual files with a file manager, restore one complete source at a chosen date, or recover Home Assistant separately. Drive Backup runs its own file copy engine. It does not include Restic. Its interface is available in English and Czech.

**Protect every disk and share.** New data files are uncompressed and unencrypted. Anyone who can read the disk can open the system archive, which may contain passwords, tokens and private app settings. The recovery key is readable too. Restrict physical access, network shares and other apps with access to `/share`. Keep an independent backup and test both recovery paths.

## Moving from Restic snapshots to file copies

1. Let all jobs finish. Preserve the complete `ResticBackup/` folder and the app settings. Check the original source paths, target identities and free space. If you are coming from 0.7 or earlier, also check which shared files and media need a separate backup. Current system archives exclude both directories.
2. With an existing Restic destination in saved settings, the app pauses scheduling and blocks new backups. Old snapshots remain on disk and require a separate installation of Restic for recovery. Select **Switch to file copies → Confirm switch** when ready. This authorizes the new format for the installation. It does not start a backup or turn the schedule back on.
3. Run a manual backup. On an existing destination the app prepares `Zalohy/` beside `ResticBackup/`, retaining the old destination fingerprint and key. New installations use the file format from setup. A pre-existing `Zalohy/` must pass identity and key checks. If this folder later disappears from an initialized destination, the app blocks new backups there instead of silently recreating it. If the disk, key or folders do not match, stop and check the mounts. Never create an empty replacement catalog.
4. Check **Backup history** on each destination, run **Quick check** and test a restore. Re-enable the schedule manually when ready.

There is no in-place conversion or automatic pruning of old Restic backups. The original repository, snapshots, archives, key and records remain under `ResticBackup/`. Budget for an entire first copy of all active files, a system archive, catalogs, temporary work and the free-space reserve **on top of the old repository**. For example, a 6 TB disk already holding 3 TB of Restic data cannot also fit a 4 TB first copy. Use a separate destination if necessary. Two trees on one drive share the risk of hardware failure.

## Find your way around

The menu at the top left opens the sidebar on smaller screens. **App settings** holds language and theme preferences for the current browser. Use **Ctrl+K** or **⌘K** to search navigation and backups by name, date, path or backup identifier. Use the arrow keys and Enter to choose a result, or Escape to dismiss the list.

**Restore data** separates ordinary file recovery, replacement of a failed data drive and instructions for restoring Home Assistant on a system SSD. Opening a recovery option does not start a restore.

In **Drive manager**, the system card reports the Home Assistant data partition. Other cards show each assigned drive, its role, available space and the most recent SMART result. A dash means a reading is unavailable. Temperature requires a recent Drive Health sensor for the same Home Assistant device. Select a card for details or use an unassigned volume below the cards to add another drive.

In **Backup history**, select a date to inspect a complete version or choose **Restore** to review the destination. The latest incomplete copy has its own warning. Expand its exceptions to read grouped causes and file names through Ingress. The view shows up to 250 paths and refers you to the report on disk if the log exceeds 4 MiB or 20,000 entries. The counts describe the original run, even if a separate copy later saved some of those files.

## Prepare your drives

Use Home Assistant OS on **aarch64** or **amd64** with Home Assistant 2026.11 or later. Building the image needs internet access for the base image and its dependencies. You do not need a host installation, an exposed port or a change to protection mode.

Open **Drive manager**. While the panel is open, the app checks Supervisor for newly attached drives about every ten seconds. An attached partition appears with its capacity, filesystem and connection instructions. Only a mounted, writable Share can be selected as a destination.

1. Check the drive model, capacity and partition label. If the disk is already mounted, keep its existing name and usage.
2. Select **Mount as Share** for the intended backup partition. Review the name and confirm. This registers an existing filesystem with Home Assistant. It does not erase the disk. Other apps with Share access and potentially network clients can see the contents.
3. Wait for the writable path to appear. In **Manage backups**, use **Choose destination** on an existing data source. Review the folder and the unencrypted recovery material before saving. Connecting a disk does not start a backup.

Mount registration uses the Supervisor **manager** role, which can also manage other apps. This app restricts the action to local partitions offered by Supervisor. It rechecks drive identity and name conflicts before submitting a mount. Only use this build if you trust the app with that role. The app does not format devices or move Home Assistant data.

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

Open the app and choose **Continue** in **First-time setup**. Select the local data drive, leave the destination empty and choose **Save source without a destination**. Home Assistant is included automatically. The source appears in **Manage backups** as **Awaiting destination**. The app saves the selection without creating backup folders, starting a backup or turning on the schedule.

When the backup drive is ready, mount it as a writable **Share**. In **Drive manager**, select **Rescan**. In **Manage backups**, select **Choose destination**. Review the security warning, save the pair and enable automatic backups in **Manage backups**.

## File and NTFS limitations

The app copies regular files and directories visible through Linux on the selected filesystem. It does not capture partitions, boot records, NTFS metadata tables, Windows ACLs, alternate data streams, file ownership or extended attributes. It attempts to restore modification times and basic Unix permissions where supported. Hard-linked source names are copied separately and sparse files can consume their full logical size. Allow extra room for filesystem allocation and metadata. For a new empty backup or replacement drive, ext4 is a practical choice.

- For a data drive, a nested mount, symbolic link, special file, unsafe name or collision after case folding and Unicode normalization stops the job. The separate Media and Share copies exclude nested mounts and symbolic links. Windows device names, trailing spaces or periods and characters such as `:` and `?` are examples of unsupported names. An empty drive cannot produce a backup. Local HA folders may be empty. Legacy Unicode characters U+0080 through U+009F are preserved in names and escaped in job messages. The app does not guess the original encoding or rename source files.
- At each source root, the copier skips `lost+found`, `$RECYCLE.BIN`, `System Volume Information`, its active volume marker and the app’s marked `restored/` directory. Keep originals outside those locations.
- A read error, inaccessible directory or change during copying can stop the run. Check the affected path, mount, cable, power and filesystem logs. An I/O error alone does not establish the cause. The app cannot repair NTFS or recover unreadable sectors. Stop writers and preserve readable data on another drive before considering filesystem repair. Do not format a drive to clear an error.

## Incomplete or interrupted backups

Read **Job log** before the next job or restart. Source read errors can include a private example path in the web interface. A scan can stop at the first unreadable entry. A failed scan or an incomplete copy never becomes a completed backup. Check each destination individually.

- **Many changes.** If the combined changed and deleted file count on any source reaches both 20 files and 10% of its previous file count, automatic processing for that target stops for review. New files alone do not trigger this check. Investigate unexpected changes, including a wrong mount or damaged data. When satisfied, choose **Review changes → Approve and back up**. The app rescans just that destination’s sources and rejects approval if the plan no longer matches.
- **Only the HA archive succeeded.** A verified standalone `.tar` can still restore the included system components. Find its name in the job log and preserve it separately. It has no matching data version in history and is outside automatic rotation. An unfinished `export-…tar` or temporary file is unsafe to use.
- **No completed pair.** Let both writers stop. The app reconciles interrupted file work against the signed records, rolling back unpublished changes and finishing published work. Reconnect the original drives and retry. Never move files in the backup tree or delete a work file to clear a warning. A cleanup error can occur after publication, so check the history as well as the final job status.
- **Signature, checksum or identity error.** Check the selected disk, its original path and the key. Preserve the entire directory tree and avoid further writes if corruption is suspected. Restore from an intact version or an independent backup. Do not edit the catalogs, generate a replacement key or remove a record by hand.
- **An export is left behind.** Check the dedicated CIFS folder or the USB root for a matching unfinished export. A leftover export can block the next attempt. Confirm no job is running before preserving it elsewhere. For local staging, check **Settings → System → Backups** for the temporary copy identified by the app. Save it elsewhere and remove only that local copy if prompted.

## First backup

1. **Optional first source.** Before first startup you can set `initial_source` on the app's **Configuration** tab. Enter one mounted path such as `/media/data4tb`, or leave it blank to choose drives in the web interface. The app uses it only when no saved settings exist. This option only adds a waiting source. It cannot authorize a destination, enable the schedule or start a backup.
2. Start the app and open its web interface. **First-time setup** guides you through a single source and destination. For more drives or to save a source on its own, open **Manage backups**. A preselected source appears there as **Awaiting destination**.
3. Check the names and capacities before assigning a destination. In the wizard, review the security warning and choose **Save setup**. In **Manage backups**, use **Choose destination**, confirm that you agree to store readable files, the archive and key on that drive, check **Back up this source** and choose **Save**.
4. Review the schedule. The suggested daily time is **01:00** in Home Assistant local time with a **50 GB** free-space reserve per destination. You can change the reserve from 1 to 1000 GB. If you saved a source without a destination, enable automatic backups in **Manage backups** after assigning a destination. Leave the schedule off for manual backups. An enabled schedule starts at the next future occurrence.
5. Once the destination is ready, [set up direct writing](#write-the-home-assistant-archive-directly-to-a-backup-drive) before the first run if you want to avoid staging the archive on the SSD. Otherwise, leave enough room for a temporary archive there. Choose **Start first backup** in the wizard or **Back up now** on the dashboard. Check **Backup history** for a complete entry on each destination. Run **Quick check**, then perform the [recovery tests](#verify-and-restore) below.

## Checks and alerts

Open **Checks & alerts** to choose which monthly tasks to run. Once due, a quick check or test restore waits for a successful backup covering all active destinations. The timer alone does not wake a drive for maintenance. If automatic backups are off, a completed manual backup can trigger due checks. Starting a check yourself may wake the drive. **The app never schedules a full SHA-256 check.**

- **Quick check** is the default manual check. It is due monthly at 03:00 on the first Sunday. It inspects the backup structure and the first header of each archive it checks. On each destination it compares SHA-256 hashes for up to two files of up to 256 KiB each. The check is read-only. A pass covers only the items checked.
- **Full SHA-256 check** runs only after manual confirmation. It reads the retained file contents and paired system archives and compares their hashes with the recorded values. On large drives this can take hours or days and prevents other jobs from starting.
- **Test restore** is due at 03:00 on the first day of each month. It randomly selects files from a limited list, restores them to temporary storage and verifies the recovered files. The same sample size and count limits apply. An interrupted or incomplete rescue alone does not trigger a scheduled test. A file restore test cannot simulate a Home Assistant OS reinstall.
- **SMART.** Assign the existing Home Assistant entity for the physical drive. Use a problem-class binary sensor or an explicit overall result such as PASSED or FAILED. Check the drive and sensor identities before saving. The system entry refers to the Home Assistant data volume. Refresh daily or manually. Unknown, unsupported, offline or stale readings are shown as unknown. Without a SMART provider in Home Assistant no measurement is possible. A new mount or app restart may require reassignment if the volume lacks a stable ID. [Drive Health](https://github.com/Jirkas-prog/home-assistant-addons/tree/main/drive_health) can provide problem sensors via MQTT discovery.
- **Notifications.** A failed backup or verification, an incomplete backup or a SMART warning can create a persistent Home Assistant notification. Repeated failures of the same type update the same notice. To protect private data the notification omits filenames and paths. Open the job log in Ingress for details. Delivery retries do not rerun the backup.

**When monthly checks run.** Times use the app’s local clock. A due task can start within three minutes after a successful backup of all active destinations, provided those destinations are still mounted. An app restart closes this window. If a task cannot start in time, it waits for another qualifying backup. A manual backup of just one of several active destinations does not trigger maintenance for the others.

**Keeping drives asleep.** During a job, repeated mount checks are limited to the drives needed for that operation. This reduces unrelated automount requests. Drive Backup reads SMART values from Home Assistant entities. Their providers run on independent schedules. Storage managers, other apps and some USB adapters may still wake a drive.

Drive Backup requests [Home Assistant Core API access](https://contributors.home-assistant.io/apps/guides/communication/) through Supervisor for these sensors and alerts. This grants administrator-level API access. The app uses fixed endpoints, requires no personal token and does not request direct access to block devices.

## Backup with unreadable items skipped

After a read error, select **Backup with unreadable items skipped** and confirm the destination. The app copies current files from the displayed sources to the backup drive. It never searches for deleted files or writes data back to the source. It first inventories the source, then exports the Home Assistant archive and copies readable files, verifying the written bytes. Keep the computer powered and limit changes on the source. Widespread source errors, a disconnected disk, insufficient space or a destination error stop the operation.

Look under `Zalohy/Obnova/Zachrana-…/`. The `Data/` folder holds ordinary files. `Home_Assistant/` holds the verified system archive. `Chyby.jsonl` lists skipped paths and reasons. `Soubory.jsonl` records verified files and checksums. `Vysledek.json` is written after completion. A failed or interrupted copy may leave working files. The app marks this backup as incomplete and keeps it outside normal history and retention. It cannot replace a complete restore point. Secure this copy and resolve the source errors before retrying a normal backup. Allow space for both copies.

## Home Assistant integration

The **Drive Backup** integration provides 12 read-only entities on one device. It checks the app’s status locally every 15 seconds. The app uses the Core API for SMART readings and alerts. Backups and restores work without the integration.

**Moving from MQTT?** Turn off `mqtt_enabled` in the app’s **Configuration** tab before pairing to avoid duplicate entities. Save and restart the app when it is idle. After pairing, update your automations to use the new entities. MQTT remains optional and is off on new installations.

1. Open the app through Home Assistant Ingress. Go to **App settings → Drive Backup integration → Download integration (.zip)**.
2. Extract `drive-backup-integration.zip` and copy only `custom_components/restic_backup` to `/config/custom_components/restic_backup`. Keep other integrations in place. Restart Home Assistant Core.
3. In **Settings → Devices & services**, accept the discovered **Drive Backup** integration. If it is missing, choose **Add integration → Drive Backup**. In the app, select **Show manual pairing details** to reveal the host and token. Keep the token private.

The app serves the integration source archive through Ingress. The download contains the integration only. To update the integration, download a fresh copy from the updated app, replace just its `restic_backup` folder and restart Home Assistant Core. If the integration is missing from **Add integration**, check that `/config/custom_components/restic_backup/manifest.json` exists and that Core has restarted.

If entities become unavailable, check that the app is running and that Home Assistant can reach its internal endpoint. A lost connection alone does not mean a backup failed. Use the app’s history to confirm the result.

### Available entities

| Entity type | Values |
| --- | --- |
| Six sensors | Overall status, current action, progress in percent, last successful backup, number of sources, number of destinations |
| Six binary sensors | Job running, problem detected, schedule enabled, sources connected, destinations connected, drive replacement in progress |

For a failure alert, create a state trigger on the problem sensor changing from off to on, then add a notification action. To detect a missing destination, first check that the destination count is above zero. A source waiting for its first destination is a normal setup state. Until the first successful backup, the last success time can be unknown.

## MQTT Discovery

MQTT offers the same 12 entities as the companion integration. Choose one method. To use MQTT, connect Home Assistant’s MQTT integration to the local broker supplied by Supervisor through the optional `mqtt:want` service. Enable discovery, turn on `mqtt_enabled` in the app’s **Configuration** tab, save and restart the idle app. Find **Drive Backup** under **Settings → Devices & services → MQTT**.

When you disable MQTT after using it, the app makes one attempt to clear its own retained discovery announcements. Keep the broker available during the change. If it cannot be reached, old entries may remain. The app leaves unrelated topics alone.

MQTT messages contain operational status and discovery metadata. The app sends no files, archive contents, paths, recovery keys or log text through MQTT. Restrict broker access to trusted clients. The entities cannot start a job or change the schedule.

If the device is missing, verify that Supervisor provides the MQTT service, the integration uses the same broker, discovery is enabled and the broker permits publishing to `homeassistant/` and `restic_backup/`. If the entities are unavailable, check the app and broker connections before treating the state as a backup failure. The app republishes discovery when Home Assistant announces that it is online.

## Manage backups

Expand a row in **Manage backups** to see its full path and actions. Until the first successful backup, the app may show only the base folder because duplicate source names can require a suffix. Each destination lists the Home Assistant archive, data drives, **Media (Samba)** (`/media`) and **Share (Samba)** (`/share`) for every destination. **Active** and **Inactive** refer to the source assignment. The timer is independent. For a new destination the setup wizard preselects the available shared folders. Review the selection before saving. For existing destinations use **Enable** or **Disable** on individual rows. Each folder has its own file copy outside the system archive. Copies skip mounted storage, configured drive paths, symbolic links and recognized backup folders. Add external drives separately.

**Home Assistant → Configure archive** controls the archive contents and storage method. Both optional folders are off in the `.tar` by default. Keep them off for separate file copies only. Adding one to the archive can duplicate data and restoring it through Home Assistant replaces its local contents. Direct USB writing blocks `/share` in the archive to protect the backup drive. An unverified mount also blocks the affected archive selection.

Look for `HA_Media/Aktualni/` and `HA_Share/Aktualni/` under `Zalohy/`. A suffix may be added to avoid a name conflict. Older versions of changed and deleted files go in `Historie/`. Restore a local folder into a new directory on a separate writable drive and review its contents before copying files back into Home Assistant. Once a local folder is recorded in a catalog, use Drive Backup 0.14.0 or later to open that catalog.

Each entry connects one source to one destination. You can add multiple entries for the same source or destination. A drive used as a backup destination cannot also be a source. The app rejects sources with a `Zalohy/` or `ResticBackup/` folder at the root.

For example, assign both `/media/data4tb` and `/share/photos` to `/share/backup6tb`. Assign just `/share/photos` to a second backup drive. The first drive gets one HA archive and two source folders, linked by a single signed record for that run. The second gets its own HA archive and the photos only. If one destination fails, check the results for the others.

Choose **Add source** and **Connect a destination later** to register just a source. It stays inactive until you assign a destination, accept the security warning and enable the pair. Pause a pair to omit it from new backups. Removing a pair drops it from the configuration. Neither action deletes existing files. Add a removed destination again to see its history.

Turning off the global schedule normally leaves enabled pairs available for manual backups. During a [data drive replacement](#replace-a-data-drive), all backups are blocked. If a configured drive is unavailable, check its mount name, connection and permissions. Review the log and history for each destination and retry failed backups after reconnecting the drive.

## Backup contents

Keep the entire `Zalohy/` folder together. Treat its contents as read-only outside the app. The example uses a source mounted at `/media/photos`. The app adds a stable suffix if a folder name is reserved or already assigned. The source mapping uses the original mount path, so reconnect a replacement under that same path.

| Path inside `Zalohy/` | What it contains |
| --- | --- |
| `Home_Assistant/ha-YYYYmmddTHHMMSSZ-<slug>.tar` | Native passwordless Supervisor archive. The filename uses UTC. An archive alone does not prove that the file backup completed. |
| `photos/Aktualni/` | The current file tree for this source after a completed run. Copy individual files out when the app is idle. |
| `photos/Historie/<local-date_time>-<short-id>/Zmenene/` | Previous contents of changed files. The date indicates when those contents were displaced. |
| `photos/Historie/<local-date_time>-<short-id>/Smazane/` | Previous contents of files removed from the source. |
| `photos/Katalog/` | Signed `stav.json`, the SQLite catalog it identifies and any pending work. The catalog tracks paths, versions, directories, metadata and file SHA-256 digests. |
| `Obnova/identita.json` | Signed destination identity and mapping of HA source paths to their folder names and identifiers. |
| `Obnova/Katalog/<id>.json` | Signed link between one HA archive and the corresponding versions of all participating sources. |
| `Obnova/recovery.key` | Readable copy of the app key. Keep a second copy in a secure place off this disk. |
| `Obnova/Postup.txt` | Short recovery steps in Czech and English. |

For a whole source as of a particular run, use **Backup history → Restore**. A dated history folder holds only the displaced files. A file that did not change may serve many backup dates. The app reconstructs the selected tree from current and historical contents using the catalog. A changed file is copied in full, even if a small part changed. There is no block deduplication, compression or encryption of these data files.

The app compares path, type, size, modification and change times, basic permissions and inode to select files for copying. It calculates SHA-256 while copying and reads the new file back to confirm the same digest. It rescans before moving the old contents. Files with unchanged metadata are not all reread during a routine backup. To recheck all retained contents, choose **Full SHA-256 check** manually.

The app publishes a signed record only after the archive and all source catalogs for that run are ready. Each record includes its ID and UTC time, source paths and folders, file count and logical byte total, and the archive path, size and SHA-256. For file copies, the `snapshot` field repeats the run ID. It is not a Restic snapshot identifier. History checks signatures, mappings and archive sizes. A complete integrity check also reads the stored contents.

The installation keeps its key in `/data/recovery.key` and copies it to each destination. A fresh setup generates a random key. The system archive also carries the app settings and key. HMAC-SHA256 signatures help detect altered records. Anyone with the key can create valid signatures and open any matching older encrypted Restic repository. Do not rely on signatures to prevent malicious changes by someone with disk access.

### What the Home Assistant archive includes

In both modes, Supervisor creates a compressed, passwordless **partial backup**. This label means the app selects specific components. The archive contains Home Assistant Core with its settings and built-in database, all installed apps with the data each app supplies, the local apps folder and SSL. By default, it excludes both `/share` and `/media`. App-specific exclusions still apply.

For example, an enabled source at `/media/data4tb` is copied separately under `Zalohy/`, even though the system archive skips `/media`. Use **Enable** to back up local files in `/media` or `/share` separately. Restoring the default archive alone leaves those files out.

### Reading older backups

Keep the original `ResticBackup/` directory, including its key, until you have tested an independent recovery. To open legacy snapshots, use [Restic](https://restic.net/) on another computer with the original repository and key. The offline guide in `app/RECOVERY.txt` includes examples. An incomplete snapshot may still contain unique readable files. Drive Backup never treats it as a complete generation.

### Write the Home Assistant archive directly to a backup drive

Existing installations keep their previous archive route until you configure each destination. After the source scan, **Local** creates a temporary archive on the system disk and completes its export and verification before copying data files. The app only asks Supervisor to remove its own temporary copy after checking the run identifier and archive metadata again. **Direct** can run the system export and file copying concurrently after checking the destination and space for both. In either mode, Home Assistant still writes normal logs, settings and application data on the system disk.

#### Native USB with a local bind mount (advanced)

This mode needs a host administrator. Supervisor must own the physical USB partition as writable **Backup** storage. Home Assistant OS hides that mount from apps by default. The administrator must also expose the root of that same partition at `/share/<storage-name>` using a local Linux bind mount with the same name. Register the disk only once. The app has no host mount privileges. A bind mount is a custom host configuration and must be re-established after startup. Recheck it after OS updates.

1. Stop other writers, disable scheduling and check the drive identity. Preserve any previous storage entry details for rollback. Switching storage usage temporarily interrupts access to that folder. Avoid any disk migration or formatting operation.
2. Verify both paths, the filesystem identifier and access from any computers. Keep the bind dependent on the native mount and refuse to bind an empty directory on the system drive. Ensure the bind starts again after a reboot. Review the default destination for unrelated system backups.
3. Open **Manage backups → Home Assistant → Configure → Set up USB**. Confirm the verified disk before enabling scheduling. The app compares the Supervisor mount, USB hardware, filesystem identifier, Linux device numbers and mount root. Failure leaves the previous setting unchanged. A missing configured USB target blocks new runs without using the system disk.
4. Supervisor writes the system archive at the USB root while the app copies the data files. After verification the app moves its own archive into `Zalohy/Home_Assistant/` on the same filesystem. Other backup files remain untouched. If an export is interrupted, inspect the matching export file on the USB root before retrying. Never use an incomplete export for recovery. Ordinary system logs and temporary app packaging can still use the system disk.

#### CIFS folder on the same server

1. Let all jobs finish before updating the app. Keep the existing writable **Share** and its Samba access. Use a Samba server that stays running during the backup, a stable local IPv4 address and an account with write access to the folder. Keep the physical disk registered as **Share** for this method.
2. In **Manage backups**, choose **Configure** on the Home Assistant row of the initialized destination. Confirm preparation. This creates a separate `ResticHA_…` folder at the root of the destination, outside `Zalohy/`. Preparation blocks new backups for this destination until verification. Other destinations have their own settings.
3. Note the default location for unrelated backups. In **Settings → System → Storage**, add network storage for **Backup** using **CIFS**. Copy the exact name, server and share path from the guide, including the final folder. Enter Samba credentials in Home Assistant only. Check the default backup location afterwards and restore the old default if it changed. Reserve the generated folder for this app alone.
4. Return to the app and choose **Verify connection**. It checks the destination identity, network endpoint and a fresh test file through Supervisor. Run a backup and check both the archive under `Zalohy/Home_Assistant/` and the matching entry in **History**. Test recovery independently.

Before each direct export the app repeats these checks. It budgets space for new and changed files, catalog work, the configured reserve and a conservative archive estimate based on occupied system space plus 5% and 16 MiB. The estimate can exceed the final archive size. Supervisor writes one unencrypted archive on that drive. The app verifies the archive, its settings and key, then renames it on the same filesystem without overwriting existing files. The archive leaves the network backup folder, so use the file in `Zalohy/Home_Assistant/` for recovery. The archive can include network storage credentials. Restrict access to the entire drive.

If the folder, mount, server address or verification fails, the app blocks that destination. It never silently stages the archive on the SSD. After a network change, check the address and share in both places. Only an explicit switch back to local mode re-enables SSD staging for this assignment. This does not unmount the drive or delete any data.

Protect external databases, nested mounts, network storage and excluded app data separately. For Immich, confirm that you have both the original media and a current database export. A completed pair can span a period of time, and different files and databases can be read at different moments. Pause writes when applications need a consistent recovery point.

## Backup plan and progress

The green panel tracks total elapsed time, the estimated time left for the current phase and recent speed. The heading shows the transfer percentage and the bottom edge fills as files are copied. The elapsed and remaining sections show bytes and file counts. Only files that need copying count toward this transfer. A file counts as complete after verification. If a file is skipped, it leaves the remaining work and appears in **Job log**. During a scan or an additional verification pass the app may have no reliable time estimate. An incomplete backup stays marked incomplete after the transfer finishes.

Open **Manage backups** in the sidebar. Each destination shows the system archive under `Zalohy/Home_Assistant/` and its assigned sources. Enabled sources for the same destination share a single entry in history. Use **Add source** at the top to choose a source and destination. The same button on a destination preselects that drive. Each assignment has its own pause, edit and remove controls. With no enabled source, that destination also stops receiving system archives. Removing an assignment leaves existing files intact.

**Edit schedule** sets the local start time, weekdays, reserve per destination and daily and weekly retention for all active pairs in this app. Disable automatic backups for manual use. Home Assistant's built-in automatic backups have a separate schedule. Changing rules does not run cleanup immediately. Reducing retention or increasing the reserve requires confirmation. Let the current job finish before editing.

In **Overview** and **Job log**, each active phase reports progress as measurements become available. During a file copy, the transfer total covers new and changed files. The logical size of a backup can be much larger. During archive creation the final size is unknown. The direct write rate measures archive growth, then verification has its own progress. An estimate covers only the current phase. Other destinations, cleanup and final checks can add time.

The blue restore panel shows the selected version, required space including the reserve, and free space at planning time. The teal panel reports full SHA-256 check progress for one destination at a time. The next monthly time marks when a check becomes due. It waits for the next completed backup. Full SHA-256 totals include system archives and each distinct file revision once. During restore, reading back a large file can temporarily pause the time estimate. File counts advance after verification.

## Retention and limited space

By default, each source on each destination keeps the latest complete backup for each of the last seven distinct local days and four ISO weeks with backups. Choose 1–365 daily and 0–104 weekly copies in **Manage backups**. These sets can overlap. A newer backup can replace an earlier one from the same day.

The policy applies only to completed file backups. A shared pair is kept while any source needs it. Pairs containing a paused or removed source are excluded from rotation until all their sources are active on that destination again. Standalone HA archives, unfinished exports and the entire older `ResticBackup/` tree are outside this cleanup. Home Assistant’s own retention settings are separate.

When space is low, the app budgets for new and changed files, allocation and catalog overhead, the system archive and the reserve. Before freeing space for a run it attempts to read the files that need copying. It checks the affected archives and retained catalog entries, then removes eligible older pairs oldest first, measuring free space after each removal. **Even a copy inside the normal retention window can be removed before the new run succeeds.** The latest complete copy of each active source stays protected. If space is still insufficient the run stops. A full drive may also lack room to create the catalog needed for planning.

The app marks a record as being removed before deleting versions that no remaining pair uses and removing its corresponding HA archive. Shared contents remain in place. If interrupted, the app needs all participating sources connected and enabled to finish the cleanup on a later backup. An invalid signature, missing archive, changed checksum or clock moving backwards can block rotation. Check the log and the original mounts before retrying.

## Verify and restore

Use **Quick check** after the first backup or to check a destination in minutes. In **Drive manager**, open a backup drive to check just that destination. The app limits the number of records and bytes it inspects. It checks signed backup records, catalog references and the first 512-byte header of each selected Home Assistant archive. It looks at only a short list of file entries when choosing samples. The quick check and test restore each use a 90-second budget across destinations. A slow or stalled storage request can take longer.

**Quick check complete** means the limited checks passed. A valid header cannot establish that the rest of the archive is readable. Corruption outside the sample can go undetected. **Quick check incomplete** means some coverage was missing, for example because there was no suitable sample, a budget was reached, work was unfinished or a rescue skipped items. Review the counts and **Job log**. **Quick check failed** calls for investigating the drive, files or catalog before relying on the backup. A rescue remains incomplete even if all its sampled files pass.

For a complete comparison, open **Checks & alerts → Full SHA-256 check** and choose **Full check…**. Confirm that you want to read and verify all data once, then select **Start full check**. Keep the drive connected until it finishes. The app checks catalog signatures and reads every retained file revision and paired Home Assistant archive. A file shared by several dates needs to be read only once. It also checks completed rescue sets against their file and archive hashes, including completed supplemental maps. Rescue reports are unsigned. They can reveal damage but cannot establish authenticity. Standalone archives outside the history need separate checks.

Neither check scans or repairs the underlying filesystem like Windows `chkdsk`. Test an actual restore and, where possible, test the system archive on a spare Home Assistant OS installation.

For one file, wait for the app to finish and copy it out of `Aktualni/` or the appropriate `Historie/` folder to a separate location. If a job was interrupted, first let the app reconcile its work or use a known good backup.

- **Recover a copy.** In **Backup history**, choose a backup, select **Restore** and choose one source. Use a separate writable **Share** with enough room. The app writes to a new folder under `restored/`. Compare the recovered files with the originals. This leaves the original source path and schedule unchanged.
- **Replace a data drive.** Follow the procedure below to recover the original directory layout at the root of an empty drive.
- **Replace the system SSD.** [Restore the Home Assistant archive](#replace-the-system-ssd) during onboarding.

If Home Assistant is unavailable, read `Zalohy/Obnova/Postup.txt` on the backup drive. Older disks may also have `ResticBackup/RECOVERY.txt`. Keep a separate copy of the project’s detailed `app/RECOVERY.txt` with your recovery materials.

## Replace a data drive

Use this procedure when a new physical drive needs to take over an existing source path, such as `/media/data4tb`. Keep the backup drive connected. If the original drive is still readable, keep it intact until you have checked the replacement.

1. **Prepare the replacement.** Stop other apps and clients that write to the original or replacement drive. Note the original storage name and usage. Use a preformatted, empty drive with its own filesystem identifier. We recommend ext4. Hidden files count as data. Only an empty `lost+found` directory is allowed.
2. **Mount it temporarily.** In Home Assistant, go to **Settings → System → Storage → Add storage → Local disk**. Select the new partition, give it a temporary name such as `replacement`, select **Share** and leave **Read-only** off. Check that the app sees `/share/replacement`. Keep it out of all source and destination assignments, including paused pairs and waiting sources.
3. **Check the selection.** Select **Replace drive** in **Manage backups** or choose **Restore** in **Backup history** and check **Replace drive**. Choose the original source, the backup version and the new drive. For a backup with multiple sources, the app checks the space required for the selected source alone, plus an allowance for filesystem metadata. Review the paths, date and free space before confirming.
4. **Restore and verify.** Before the first write, the app turns off the entire schedule and saves the replacement state. It blocks all backups and drive configuration changes until you finish or cancel the replacement. This protection survives errors and restarts. The app restores the source at the new drive’s root and compares each file’s SHA-256 digest with the catalog and the bytes read back from disk. The app does not format the drive, delete files or overwrite existing files.
5. **Restore the original path.** Wait for verification to succeed and inspect the files. Keep other writers stopped. In Home Assistant, remove the temporary storage entry. If the old drive has failed permanently, remove its old storage entry as well. A missing drive can be removed from its [repair issue](https://www.home-assistant.io/common-tasks/os/#keeping-a-local-disk-connected). These steps remove the mount registrations. Keep the restored partition and its files intact.
6. **Reconnect the same restored partition.** In [Local disk storage](https://www.home-assistant.io/common-tasks/os/#adding-a-local-disk), use the exact original name and usage. For `/media/data4tb`, choose **Media** and name it `data4tb`. For `/share/photos`, choose **Share** and name it `photos`. Home Assistant tracks the filesystem by its identifier. Reconnecting the old entry alone cannot select a different disk.
7. **Finish the replacement.** Return to Drive Backup. The app checks that the restored volume is now at the original path. Confirm the replacement only when that check passes. Check permissions, file access and any external databases before restarting other apps. Turn the schedule back on manually when ready.

**Drive identification.** On filesystems without a reliable persistent ID available to the app, including exFAT, FAT and F2FS, the review screen explains that the app creates an empty hidden `.ha-restic-volume-…` file after verification. Leave this marker in place. The app checks it after remounting and excludes it from subsequent backups. The app does not add a marker to an existing source during setup. On those original volumes it relies on Home Assistant's storage registration.

**If a step fails or Home Assistant restarts**, keep the backup drive and any restored files intact. Inspect the log and the mounted paths. If the data is complete and only the mount is wrong, correct the mount before finishing. If the restore failed, cancelling the replacement leaves all files in place and the schedule off. Preserve any partial files you need and start again with an empty volume. Never use the backup drive as the replacement.

## Replace the system SSD

Keep a separate copy of a verified system archive from `Zalohy/Home_Assistant/` or the older `ResticBackup/HA/` before a failure. The archive excludes the OS image, boot partitions, existing backup archives, externally mounted volumes and anything an app excludes. Check the original archive selection for `/share` and `/media`. Install Home Assistant OS first, then select **all components included in the partial backup**.

- **Boot from a new SSD.** Disconnect other drives, install Home Assistant OS on the replacement SSD and upload the verified archive during onboarding. You can also restore from a running installation under **Settings → System → Backups**.
- **Boot from SD and store data on a replacement SSD.** Start a fresh Home Assistant OS installation on the SD card. Attach only the empty replacement SSD. In **Settings → System → Storage**, use **Move data disk** to prepare that SSD. This erases the selected drive. After restart, upload the archive under **Settings → System → Backups** and restore all included components. Keep the drive holding your only backup disconnected throughout the move.

Sign in with the original account. Reconnect healthy drives at their original paths and check the app’s settings before enabling automatic backups. Restore the original bind mount for direct USB or verify the CIFS connection where applicable. Check apps, permissions, files and databases. If a data drive failed too, select the version paired with the HA archive and follow [Replace a data drive](#replace-a-data-drive). A standalone HA archive has no guaranteed matching data version, so choose a separate known good data backup and reconcile any differences.

## Updates and local installations

Before updating, let jobs finish and keep an independent copy of the app settings and both complete backup folders if present. In a repository installation, keep the same repository address when updating. For an older Restic configuration follow [Moving from Restic snapshots to file copies](#moving-from-restic-snapshots-to-file-copies).

A local installation (`local_ha_restic`) and a repository installation have separate private settings. To switch, disable scheduling and automatic startup in the local app, then stop it. In the new installation, connect the original backup drive first and use the same paths. Verify the existing backup folders, history and a test restore before removing the old installation. Keep only one scheduler active.

Drive Backup is an independent community app. Existing technical identifiers are retained for in-place updates and Home Assistant automations.
