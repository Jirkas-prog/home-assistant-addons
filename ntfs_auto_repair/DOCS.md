# Automatic NTFS Repair operating guide

1. Open **Disks**, select the USB NTFS partitions to manage and save. Home Assistant recreates the app container to grant access to those devices. The app reconnects automatically.
2. On **Overview**, open a volume card to see the last recorded check, capacity, UUID and device path. A USB connection alone does not indicate that a volume is mounted. Disconnected selections remain listed and can be removed. Device discovery reads kernel and udev metadata without opening the volume.
3. In **Actions**, select a saved, connected partition. **Check** reports its condition. **Check and repair** runs a basic NTFS repair if needed. Unmount a shared volume in its storage manager before a manual check. The app skips a busy volume and never unmounts active shares.
4. Open **History** to filter the latest 250 results by volume, action or text. The search at the top of the panel also finds disks by label, model and UUID. Use Ctrl+K or Command+K to focus it.
5. In **App settings**, expand **Language** or **Automatic repair**, then save. Preferences, selected volumes and results persist across upgrades. Enabling automatic repair can start a check immediately.
6. Open **Help** for setup instructions and common results. The app runs independently of Immich Expander.

## Startup and recovery

With Start on boot enabled, the app starts in the Supervisor initialization phase. It runs one check for each selected, connected volume and checks reconnected devices. It verifies the device identity, filesystem type and UUID before a repair. Mounted partitions, hibernated volumes and disks containing a Home Assistant OS partition are excluded from repair. Device access is limited to the configured partition paths.

An unclean NTFS shutdown or a dirty flag can trigger `ntfsfix -d`. This may reset the NTFS journal. The app checks read/write mountability again and records the result. Hardware faults and extensive filesystem corruption may require Windows disk checking or recovery. A successful basic check cannot verify the contents of every file.

The app also recognizes an isolated difference in the mirror of NTFS volume record 3. It first runs a read-only simulation and requires both tables to be readable. An unknown diagnostic stops the repair. After writing, the app verifies read/write mountability and checks that the dirty flag is clear.

Configure network shares and mounting in your storage manager, such as Samba NAS 2. If the storage manager already has a disk mounted, the history shows **In use · skipped**. The earlier initialization phase by itself cannot guarantee that a check finishes before another app starts.

## After checks

1. Enable **Start on boot** for Automatic NTFS Repair, select the required partitions and enable **Automatic repair**. Keep independent access to Home Assistant available in case a drive fails.
2. In **After checks**, select an installed app, add a rule, select one or more partitions and save. Repeat for other apps. Each rule is independent. A missing optional drive can be left out of the rule.
3. In Home Assistant, turn off **Start on boot** for the target app. Leave it running. Remove any competing automation that starts it or mounts the same drive. Check that the warning disappears in Automatic NTFS Repair. Until then, the app may start too soon.
4. On the next host boot, Automatic NTFS Repair asks Supervisor to start the target app once every required volume is clean or has passed verification after repair. Checks use the saved device ID and UUID and must match the current USB connection. A missing partition keeps the rule waiting. An in-use, hibernated or unreadable volume blocks that rule. Check **History**, correct the problem, then check the unmounted volume again. If a device was absent when Supervisor granted access, you may need to restart Automatic NTFS Repair after reconnecting it.

The app does not force a mount, stop running services or override a manual stop after handoff. A restart of Automatic NTFS Repair alone does not count as a new host boot. If the Supervisor response is lost, check the target in Home Assistant before starting it manually. A confirmed start does not prove that the target has finished mounting the disk. Manual starts and other automations can bypass this order.

**Permissions.** Supervisor grants the manager role across apps. Automatic NTFS Repair requests this role to list installed apps, check their startup settings and start selected targets. It does not expose a general Supervisor proxy. Rules are empty by default. System-managed apps and Automatic NTFS Repair itself cannot be selected.

**Undo.** Re-enable **Start on boot** for the target app before deleting its rule, disabling automatic repair, downgrading or uninstalling Automatic NTFS Repair. Removing a rule does not change the target's settings.

## Migrating a local installation

Stop the old installation and disable its Start on boot switch when switching to this repository. Open **Disks** in the new installation and select the volumes again. Local and repository installations have distinct Supervisor storage.
