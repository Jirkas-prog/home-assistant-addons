# Automatic NTFS Repair operating guide

1. Open **Disks**, select the USB NTFS partitions to manage and save. Home Assistant recreates the app container to grant access to those devices. The app reconnects automatically.
2. On **Overview**, open a volume card to see the last recorded check, capacity, UUID and device path. A USB connection alone does not indicate that a volume is mounted. Disconnected selections remain listed and can be removed. Device discovery reads kernel and udev metadata without opening the volume.
3. In **Actions**, select a saved, connected partition. **Basic check** tests mountability and volume flags. **Basic repair** can correct a limited set of problems using `ntfsfix`. For directory and MFT reference errors, use **Deep NTFS check**. Unmount a shared volume in its storage manager before a manual check. The app skips a busy volume and never unmounts active shares.
4. Open **History** to filter the latest 250 results by volume, action or text. The search at the top of the panel also finds disks by label, model and UUID. Use Ctrl+K or Command+K to focus it.
5. In **App settings**, expand **Language** or **Automatic repair**, then save. Preferences, selected volumes and results persist across upgrades. Enabling automatic repair can start a check immediately.
6. Open **Help** for setup instructions and common results. The app runs independently of Immich Expander.

## Automatic mirror repair

Version 1.5.0 adds a separate permission for one specific mismatch between the master file table (`$MFT`) and its mirror (`$MFTMirr`). It is **off by default** for every volume, including previously selected volumes. The [existing basic repair](#startup-and-recovery) still handles an isolated difference in record 3. An ordinary basic repair does not grant permission to repair records 0 and 3 together.

**A write can start immediately after the check.** Save readable data and make a verified image of the entire partition on a separate physical drive first. The app asks you to accept the risk and cannot verify that you have an image. Without one, a failed or interrupted repair can leave you with no way to recover the original volume. If the disk disconnects or reports hardware errors, leave the option off and arrange imaging or professional recovery.

### Grant or revoke permission

1. If you want time to review the setup, pause **App settings → Automatic repair** first. This also pauses startup through **After checks**. Stop transfers, unmount the volume in its storage manager and keep the USB device connected. The app skips mounted or busy volumes and never forces an unmount.
2. In **Actions**, select the saved, connected partition. Check its device path, UUID and capacity. Permission applies only to the selected device's `/dev/disk/by-id/` path, NTFS volume UUID and partition size. A label alone cannot identify the volume.
3. Switch on **Automatic `$MFT` and `$MFTMirr` repair**. Read the warning, explicitly accept the risk of metadata changes, journal clearing and data loss, then type the complete UUID exactly as shown. Choose **Allow repair**. A change to the selected connection or saved settings invalidates the confirmation.
4. If **Automatic repair** is already on, the app can check the volume and write immediately. If paused, the same can happen when you turn it back on. Review the result in **History** before allowing other software to use the drive.
5. To revoke permission, switch the option off in **Actions**. For a disconnected volume, use **Disable repair** under the disconnected volumes list. Revoking permission prevents future automatic repairs of this mismatch. It cannot undo a write or change the separate basic repair policy.

### What the app checks and changes

The app requires an exact read-only diagnostic from `ntfs-3g.probe` and `ntfsfix -n`. Under exclusive access it checks the device identity, both boot sectors and the first four records in each table. The supported NTFS 3.1 layout has 512-byte sectors, 4 KiB clusters and 1 KiB file records. Only records **0 and 3** may differ.

- Record 0 must show that the primary MFT grew and the mirror still describes its earlier layout. The app checks allocation maps, cluster ranges and live record headers in the extension.
- Record 3 must differ only in the dirty flag. The primary flags must be `0x0001` or `0x0081`.
- The NTFS transaction journal (`$LogFile`) must already be empty. Every byte must be `0xff`. The app does not replay pending transactions.

Before the first possible write, the app saves a JSON file in its private `/data/mirror-recovery/` directory and reads it back. It contains the device identity, size, offsets, the original 512-byte boot sector and the first 4 KiB from each table. **These blocks cannot replace a full image.** They contain no backup of your file contents or full journal and provide no automatic rollback.

The installed `ntfsfix -d` performs the write. It can update the mirror, empty `$LogFile` and clear volume flags, including the dirty bit. The additional `0x0080` flag may also be cleared. The app rechecks the device, both tables, boot sector, allocation layout, empty journal and read/write mountability. It accepts only matching records with final volume flags `0x0000` or `0x0080`. Success cannot guarantee directory integrity, file contents or hardware health.

### Interpreting the result

| History result | What to do |
| --- | --- |
| Records 0 and 3 differ (`mirror_extended`) | The diagnostic matches. Review the volume and protect the data before deciding whether to grant permission. The full safety checks still have to pass. |
| Correct copy uncertain (`mirror_unsafe`) | The app declined the automatic write. Preserve the volume and seek independent recovery advice. |
| Repaired and verified (`mirror_restored`) | The post-repair checks passed. Check the files you depend on and keep the independent image. |
| Result unverified (`mirror_interrupted`) | Changes may already be on disk. Further automatic writes and startup of dependent apps through **After checks** are blocked. Stop writes, preserve the volume and metadata copy, and arrange independent verification before attempting recovery. |

The app records a safety block before the first possible write and removes it when verification succeeds (`mirror_restored`). If the result is unverified, the block survives app restarts and USB reconnection. A basic check cannot clear it. After independent repair, keep the volume unmounted and run a new read-only [Deep NTFS check](#deep-ntfs-check). A clean result (`deep_clean`) clears the block. The app also refuses manual basic and reference repairs while this block is active.

## Deep NTFS check

1. Protect readable files on another physical device first. If the disk disconnects repeatedly or reports physical I/O errors, avoid repeated scans and arrange a sector image or professional recovery.
2. Stop writes and unmount the partition using its storage manager. Keep the USB device connected. Verify the partition UUID, label and capacity in **Actions**. A dirty, hibernated or busy volume must be resolved separately. The app never forces an unmount.
3. Choose **Deep NTFS check**. The app holds exclusive access and runs a read-only build of [ntfsck](https://github.com/ntfsprogs-plus/ntfsprogs-plus) on the selected partition. It checks NTFS metadata, including directory indexes and MFT sequence numbers. Allow time for large volumes. One pass has a 12-hour time limit. Closing the page does not stop the job.
4. Review the report. An index can point to record 580 with sequence 4 when that record now has sequence 3. Following that reference without further checks could expose a different file. The report lists up to 32 affected paths with record numbers where available. Related metadata problems can increase the total error count. The check cannot verify file contents, recover deleted data, assess hardware health or replay the Windows transaction log.

### Repair verified references

This manual operation can damage data if interrupted. An independent, tested backup is required. The button appears for 30 minutes after a completed scan only when all findings are eligible sequence mismatches. Reconnecting the disk, another deep check or an app restart invalidates the plan. To proceed, select the same partition, confirm the independent backup and type the UUID.

The app compares a new scan with the original plan under an exclusive lock. For each candidate it rechecks the index key, the target record, the name and the parent reference in the target's NTFS file name attribute. It excludes ambiguous links, system files, reparse points, other errors and findings beyond the report limit. It updates only the sequence part of an existing reference. It never uses automatic `ntfsck -p`, deletes an index entry or resets the journal in this operation.

After writing, the app repeats the scan and basic check. An interrupted or failed write can leave some changes applied. Stop further writes, preserve the disk and inspect the backup before retrying. If repair is unavailable, do not force the sequence number. Consider a separate recovery image or [Windows disk checking](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/chkdsk) after securing data.

The current report, paths and one-use plan are held in memory. Only the result and normal volume details appear in history. An unsuccessful or interrupted deep operation prevents automatic repair and dependent app startup for that connection until a successful deep check or verified repair. Reconnecting normally starts the basic-check workflow again. The separate [safety block after an unverified mirror repair](#interpreting-the-result) persists across reconnection. A basic pass is not proof of directory integrity.

### Checker source

The image includes the original ntfsprogs-plus 1.0.0 source archive, license files, local changes and build instructions in `/usr/share/ntfsck/`. The build verifies the archive SHA-256 before extraction. The local GPL-2.0-only changes add structured diagnostics and a separate, restricted reference writer. The normal NTFS utilities still come from Alpine's ntfs-3g-progs package.

## Startup and recovery

With **Start on boot** enabled, the app starts in the Supervisor initialization phase. With **Automatic repair** on, it checks each selected, connected volume and checks reconnected devices. Granting [automatic mirror repair](#automatic-mirror-repair) can trigger another check. It verifies the device identity, filesystem type and UUID before a repair. Mounted partitions, hibernated volumes and disks containing a Home Assistant OS partition are excluded from repair. Device access is limited to the configured partition paths.

An unclean NTFS shutdown or a dirty flag can trigger `ntfsfix -d`. This may reset the NTFS journal. The app checks read/write mountability again and records the result. Hardware faults and extensive filesystem corruption may require Windows disk checking or recovery. A successful basic check cannot verify the contents of every file.

The app also recognizes an isolated difference in the mirror of NTFS volume record 3. It first runs a read-only simulation and requires both tables to be readable. An unknown diagnostic stops the repair. After writing, the app verifies read/write mountability and checks that the dirty flag is clear.

Configure network shares and mounting in your storage manager, such as Samba NAS 2. If the storage manager already has a disk mounted, the history shows **In use · skipped**. The earlier initialization phase by itself cannot guarantee that a check finishes before another app starts.

## After checks

1. Enable **Start on boot** for Automatic NTFS Repair, select the required partitions and enable **Automatic repair**. Keep independent access to Home Assistant available in case a drive fails.
2. In **After checks**, select an installed app, add a rule, select one or more partitions and save. Repeat for other apps. Each rule is independent. A missing optional drive can be left out of the rule.
3. In Home Assistant, turn off **Start on boot** for the target app. Leave it running. Remove any competing automation that starts it or mounts the same drive. Check that the warning disappears in Automatic NTFS Repair. Until then, the app may start too soon.
4. On the next host boot, Automatic NTFS Repair asks Supervisor to start the target app once every required volume is clean or has passed verification after repair. Checks use the saved device ID and UUID and must match the current USB connection. A missing partition keeps the rule waiting. An in-use, hibernated or unreadable volume blocks that rule. Check **History**, correct the problem, then check the unmounted volume again. If a device was absent when Supervisor granted access, you may need to restart Automatic NTFS Repair after reconnecting it.

Supervisor can report an error from the target app's previous run. For example, Samba may still show an error after a host restart. Once all required partitions pass, Automatic NTFS Repair sends one start request for a stopped app or an app in that error state. If the target reports an error after the request, review its log in Home Assistant before starting it manually.

The app does not force a mount, stop running services or override a manual stop after handoff. A restart of Automatic NTFS Repair alone does not count as a new host boot. If the Supervisor response is lost, check the target in Home Assistant before starting it manually. A confirmed start does not prove that the target has finished mounting the disk. Manual starts and other automations can bypass this order.

**Permissions.** Supervisor grants the manager role across apps. Automatic NTFS Repair requests this role to list installed apps, check their startup settings and start selected targets. It does not expose a general Supervisor proxy. Rules are empty by default. System-managed apps and Automatic NTFS Repair itself cannot be selected.

**Undo.** Re-enable **Start on boot** for the target app before deleting its rule, disabling automatic repair, downgrading or uninstalling Automatic NTFS Repair. Removing a rule does not change the target's settings.

## Migrating a local installation

Stop the old installation and disable its Start on boot switch when switching to this repository. Open **Disks** in the new installation and select the volumes again. Local and repository installations have distinct Supervisor storage.
