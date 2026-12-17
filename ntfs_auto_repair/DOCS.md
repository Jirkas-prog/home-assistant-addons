# Operating guide

1. Open **Disks**, select the USB NTFS partitions to manage and save. Home Assistant recreates the app container to grant access to those devices. The app reconnects automatically.
2. On **Overview**, open a volume card to see the last recorded check, capacity, UUID and device path. A USB connection alone does not indicate that a volume is mounted. Disconnected selections remain listed and can be removed. Device discovery reads kernel and udev metadata without opening the volume.
3. In **Actions**, select a saved, connected partition. **Check** reports its condition. **Check and repair** runs a basic NTFS repair if needed. Unmount a shared volume in its storage manager before a manual check. The app skips a busy volume and never unmounts active shares.
4. Open **History** to filter the latest 250 results by volume, action or text. The search at the top of the panel also finds disks by label, model and UUID. Use Ctrl+K or Command+K to focus it.
5. In **App settings**, expand **Language** or **Automatic repair**, then save. Preferences, selected volumes and results persist across upgrades. Enabling automatic repair can start a check immediately.
6. Open **Help** for setup instructions and common results. NTFS Repair runs independently of Immich Expander.

## Startup and recovery

With Start on boot enabled, the app starts in the Supervisor initialization phase. It runs one check for each selected, connected volume and checks reconnected devices. It verifies the device identity, filesystem type and UUID before a repair. Mounted partitions, hibernated volumes and disks containing a Home Assistant OS partition are excluded from repair. Device access is limited to the configured partition paths.

An unclean NTFS shutdown or a dirty flag can trigger `ntfsfix -d`. This may reset the NTFS journal. The app checks read/write mountability again and records the result. Hardware faults and extensive filesystem corruption may require Windows disk checking or recovery. A successful basic check cannot verify the contents of every file.

The app also recognizes an isolated difference in the mirror of NTFS volume record 3. It first runs a read-only simulation and requires both tables to be readable. An unknown diagnostic stops the repair. After writing, the app verifies read/write mountability and checks that the dirty flag is clear.

Configure network shares and mounting in your storage manager, such as Samba NAS 2. This app handles disk checks and repairs only. If the storage manager already has the disk mounted, the history shows **In use · skipped**.

## Migrating a local installation

Stop the old installation and disable its Start on boot switch when switching to this repository. Open **Disks** in the new installation and select the volumes again. Local and repository installations have distinct Supervisor storage.
