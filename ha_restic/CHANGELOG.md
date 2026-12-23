# 0.15.5 · Quick checks and fewer drive wake-ups

- Make **Quick check** the default manual and monthly check. Inspect backup structure, archive headers and small data samples with limited, read-only access. Report incomplete coverage separately.
- Wait for a completed backup after the monthly due time before starting a quick check or test restore. An interrupted or incomplete rescue alone does not start scheduled maintenance.
- Keep **Full SHA-256 check** available by explicit confirmation in **Checks & alerts**. Reading every retained file revision and paired archive can take hours. No full check runs on a timer.
- Limit repeated mount checks during a job to the drives needed for that operation, reducing unrelated automount requests.

# 0.15.4 · Backup availability and SMART results

- Keep an unavailable destination visible even after a SMART poll finishes. Separate missing or partial readings from healthy drives and reported drive problems.
- Show the affected path and explain how to check the existing destination. Direct USB backups no longer suggest changing the disk's usage to Share. Older messages are translated too.

# 0.15.3 · Offline backup drives

- Resume a paused source in a manual plan while the original backup disk is disconnected. The app verifies the connected source and keeps the existing destination identity. Connecting a new destination or enabling the schedule still requires the backup disk.
- Leave monthly verification and test restores pending while all active destinations are disconnected. Daily SMART checks continue.

# 0.15.2 · File dates outside the catalog's integer range

- Preserve original modification and change times to the nanosecond in the backup catalog, including dates outside the signed 64-bit nanosecond range. Existing catalogs remain readable.
- Try the original modification time when copying or restoring a file. If the destination rejects an out-of-range timestamp, retry with the nearest signed 64-bit nanosecond value. Other write errors still stop the copy.

# 0.15.1 · Preserve legacy file names

- Preserve Unicode characters U+0080 through U+009F in file and folder names during backup, verification and restore. An otherwise valid name containing one of these characters could stop a backup before copying began.
- Escape these characters in job messages. Checks for unsafe paths, reserved names, invalid characters and collisions still apply.

# 0.15.0 · Backup management, history and drive status

- See the destination once and expand a source to inspect its full path or change its settings. The Home Assistant archive and the separate Media and Share copies have independent controls.
- Inspect skipped items by cause in backup history. Incomplete copies remain separate from restorable versions. The app reads the report only on request through Ingress.
- Show available space, disk roles and reported SMART health on the drive cards. Unknown measurements stay unknown.
- Follow restores in blue and integrity checks in teal. The panels show measured progress for the current destination, elapsed time, speed, remaining data and an estimate when available. Only verified files count as complete. Integrity totals include system archives and count shared file revisions once.

# 0.14.1 · Live backup progress

- Read progress once in the heading, with the progress bar along the bottom of the panel.
- See copied and remaining bytes and file counts beside elapsed and estimated time. Speed uses recent measurements.
- Count a file after verification. Exclude unchanged files from incremental transfer totals and skipped files from the remaining work. Keep skipped items in the job log and mark incomplete backups explicitly.

# 0.14.0 · Manage backups by destination

- Use **Manage backups** for data sources, the Home Assistant archive, schedule and retention. Use **Drive manager** to connect and inspect physical drives.
- Back up Media and Share as separate sources. New destinations preselect available folders. Existing settings stay unchanged. File copies skip other mounts and symbolic links.
- Configure the contents of the Home Assistant .tar separately. Both shared folders stay outside the archive by default. Direct USB writing and unverified mounts block unsafe selections.
- Follow elapsed time, time left and recent speed in a green progress panel for both regular backups and backups that skip read errors.
- Restore a local folder into a new directory on a separate writable drive.
- Use version 0.14.0 or later for catalogs that contain a local folder.
- Show which sources are being copied to which backup drive when unreadable items are skipped.
- Distinguish copied files from skipped items in the English and Czech progress messages. Clarify that the app copies existing files and never searches for deleted data.
- Keep existing backup paths, reports and restore operations unchanged.

# 0.13.1 · Checks for rescue copies

- Verify finished rescue copies, their Home Assistant archives and completed supplemental file maps during integrity checks.
- Restore random samples even when a rescue is the only copy. A successful check leaves the rescue marked incomplete and outside normal backup history and retention.
- Keep the skipped-file report visible after other checks. Detect missing rescue folders recorded on the system disk.

# 0.13.0 · Checks, alerts and rescue copies

- Added monthly integrity checks, verified test restores of random files and daily SMART readings from assigned Home Assistant sensors.
- Added persistent Home Assistant notifications for backup failures and warnings. The app now requests administrator-level Core API access through Supervisor.
- Added a manual rescue copy for readable data and a system archive. Skipped paths are listed separately. A rescue stays outside complete backup history and retention.
- Added Czech and English controls and tests for scheduling, delivery, drive identity, failure handling and recovery.

# 0.12.0 · Drive Backup

- Rename the app to Drive Backup. Existing app, sensor and storage identifiers stay the same.
- Use only the built-in file copy engine. The image contains no Restic executable. Use a separate Restic installation if you need to open a previous repository.
- Pause schedules on migration. Before the first file backup, confirm the destination, capacity and access to unencrypted data. Existing repositories are never automatically converted or pruned.
- Verify copied bytes on disk, keep dated versions of changed and deleted files and restore an entire source at a chosen date. Recheck large changes before proceeding.
- Recover interrupted multi-drive operations from signed journals. Keep the latest completed generation for each source under space pressure.

# 0.11.0 · Experimental local build

- New backups store ordinary, uncompressed and unencrypted data files under `Zalohy/`. Copy individual files out of `Aktualni/` and find displaced files in `Historie/`. Use the app to restore a whole source for a selected date.
- Existing Restic configurations pause scheduling until you confirm **Switch to file copies**. The schedule remains off after confirmation. Allow space for a complete first copy beside the original `ResticBackup/`. Older signed pairs remain available for verification and restore.
- Protect every destination. The recovery key and passwordless Home Assistant archives are readable on disk. Keep an independent backup and a secure copy of the key elsewhere.
- Pair one verified system archive with all enabled source versions on a destination using signed catalogs. A verified standalone archive can still recover Home Assistant after a file-copy failure. It does not appear as a complete pair.
- Check SHA-256 by reading back copied files. **Verify backups** checks retained file versions, paired system archives and older Restic data. Review unexpectedly large changes before retrying.
- Apply retention to completed file pairs only. Under space pressure, eligible older pairs may be removed before the next backup succeeds. Each source’s latest complete copy stays protected. Keep catalogs and work files intact after interruption.

# 0.10.1

- Open **Job log** after an incomplete backup to see the reported causes, error counts, example paths and any partial snapshot ID. A failed space estimate is labelled separately. The details stay in memory until the next job or app restart.
- Incomplete snapshots remain outside verified history. No source paths are automatically excluded.

# 0.10.0

- See elapsed time, recent speed, transferred or processed bytes and estimated time remaining for each operation. Restic waits for a complete scan before showing an estimate.
- Manage sources, destinations and system archive storage together in **Backup plan**. Check exact paths, enabled sources and the next scheduled run.
- Choose weekdays, local start time, free space reserve and daily and weekly retention. Existing schedules and the default seven daily and four weekly copies are preserved. Saving rules does not delete backups.
- Wait for active jobs to finish before upgrading.

# 0.9.0

- Write native Home Assistant archives to a USB Backup mount alongside Restic data snapshots. Requires an administrator-managed local bind mount. Samba can serve computers independently.
- Check the physical USB partition, filesystem ID and both paths before starting. Block missing or mismatched targets without switching to local staging. Preserve unrelated archives and previous settings.
- Add USB setup and verification in English and Czech. Existing local and CIFS installations retain their current settings.

# 0.8.0

- **Backup coverage changed.** New system archives in both modes use Supervisor's partial backup with Core, its database, all installed apps, local apps and SSL. They exclude `/share` and `/media`. Restic still protects assigned, enabled drives. Back up other shared files and media separately. Existing backups stay intact during the update.
- Write the Home Assistant archive directly to a dedicated CIFS backup folder on the existing local Share. Follow the English or Czech guide for each destination after all running jobs finish.
- Run the archive and snapshot concurrently after direct storage checks. Track both parts separately. If one fails, a successful part remains available for manual recovery. Only confirmed pairs enter backup history. Local mode keeps the previous sequential workflow.
- Verify the folder through Supervisor before every export. Reject incorrect destinations, insufficient space, incomplete exports and existing files. Never switch to the SSD automatically when direct writing is configured.
- Keep Restic cache and temporary files on the destination. Leave Samba, disk mounts, existing archives and network credentials under the owner's control.
- Existing installations keep local archive staging until configured. No change to pairing or optional MQTT settings is required.

# 0.7.0

- Discover local drives while the panel is open. Explain why a detected volume is missing from the destination list and update the open picker when it becomes available.
- Review an existing partition and connect it as a writable Share through Supervisor. This requires the manager role. The app does not format, repartition, unmount or move the system disk.
- Walk through Home Assistant recovery on a replacement system disk or an SD installation with external data storage.

# 0.6.0

- Added the Restic Backup integration for Home Assistant. It polls the app locally every 15 seconds and offers 12 read-only entities without a broker or Core API permissions for the app.
- Added an integration ZIP download in App settings, automatic discovery and manual pairing with a host and token shown on demand.
- Made MQTT optional and off by default for new installations. If you already use MQTT, disable it before pairing the integration to avoid duplicates. The app tries once to remove its own retained discovery announcements when you disable MQTT.

# 0.5.0

- Added 12 read-only sensors and binary sensors for Home Assistant dashboards and automations through MQTT Discovery.
- The new `mqtt_enabled` option defaults to on. The app uses Supervisor’s optional local MQTT service and needs no Home Assistant Core API access. Backup and recovery remain available without MQTT.
- MQTT carries operational status and discovery metadata only. Files, archive contents, paths and recovery keys stay out of messages.

# 0.4.1

- Updated the sidebar, mobile navigation, settings and light and dark themes. DM Sans is bundled locally.
- Search sections and backup history with Ctrl+K or Cmd+K. Search ignores accents.
- The recovery page now separates file restores, drive replacement and Home Assistant recovery. Storage operations and safeguards are unchanged.

# 0.4.0

- Added an experimental data drive replacement workflow in **Drive manager** and **Backup history**. Choose a source, backup version and empty replacement drive. The app checks the selected source's space requirements and allows room for filesystem metadata before asking for confirmation.
- Replacement restores files to the drive root with verification and no overwrites. It disables the schedule and blocks backups and drive changes through errors and restarts. After remounting the restored volume at the original path, confirm its identity in the app and re-enable the schedule manually.
- Cancelling a failed replacement preserves the files and leaves the schedule off. Ordinary recovery to a new folder under `restored/` and system recovery from a Home Assistant archive remain available.

# 0.3.1

- Fixed discovery in the Home Assistant app store by using the supported `experimental` stage for this beta.
- Save a data drive in the setup guide before connecting a destination. The schedule stays off and no repository is created until you choose a destination and confirm it.

# 0.3.0

- Added **Drive manager** in Czech and English. Add, pause, resume or remove source and destination pairs without deleting existing backups. Save a source without a destination until a backup drive is available.
- Each active destination receives its own full Home Assistant archive and one Restic snapshot of the active sources assigned to it. Restore one source at a time from a combined snapshot. Existing single-drive backups remain readable.
- Added the optional Supervisor setting `initial_source` with English and Czech help. It preselects one mounted source on first startup if no settings exist. It cannot authorize or start a backup.
- Keep seven daily and four weekly versions per source and destination. When space runs low, protect the most recent complete copy of each source.
- Marked this release as beta. Protect each destination and test both Home Assistant and file recovery before relying on it.

# 0.2.0

- Added a Czech and English first-time setup guide with Restic status, source and destination selection, scheduling and a review of passwordless recovery.
- Setup initializes or checks the repository and offers an immediate first backup after success. The suggested daily schedule is enabled at 01:00 local time with a 50 GB reserve. The first scheduled run waits for the next future occurrence.
- Updated the Ingress dashboard, backup history, verification and restore controls. The setup guide remains available in Settings.
- Restic 0.20.0 is installed automatically in the app image after SHA-256 verification. No host installation is required.
- Local development build. Keep an independent backup and test both recovery paths on spare hardware.

# 0.1.0

- English and Czech controls, scheduling, recovery instructions and progress in Home Assistant Ingress.
- Separate native HA archives and versioned data backups with restic 0.20.0.
- Retention for seven daily and four weekly backups, with oldest-first cleanup under space pressure.
- Check stored data and recover into a new folder or the root of an empty replacement drive.
- Development build for local testing. Validate recovery on a spare HAOS installation before relying on it.
