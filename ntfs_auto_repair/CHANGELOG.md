# Changelog

## 1.5.1

- Start a configured app after all required partitions pass their checks even when Supervisor reports an error from a previous run.
- Send at most one start request per app per host boot, including after a timeout or an Automatic NTFS Repair restart. Report a startup error only after a start attempt.
- Update the version shown in the sidebar panel.

## 1.5.0

- Add [optional automatic mirror repair](DOCS.md#automatic-mirror-repair) for an outdated `$MFTMirr` after MFT growth. Require an exact mismatch in records 0 and 3, an empty journal and independent layout checks on an unmounted volume.
- Keep this permission off by default. In **Actions**, confirm the full UUID and accept the write risk separately for each device ID, UUID and partition size. Permission can also be revoked offline.
- Warn that automatic repair can start immediately. Save the original boot sector and table headers in `/data/mirror-recovery/` before invoking `ntfsfix -d`, which can empty the journal and change volume flags. Keep a separate full image for recovery.
- Verify the result before allowing dependent apps to start. Block further automatic writes and the affected startup rules after an unverified attempt. Show the outcome in English and Czech.

## 1.4.0

- Add a manual deep NTFS check using ntfsprogs-plus 1.0.0. Review directory and MFT sequence mismatches, affected paths and progress in English or Czech.
- Offer an explicit, backup-confirmed repair only for verified reciprocal references. Check the same device, rescan before writing and verify again afterwards. Leave ambiguous entries alone.
- Keep deep operations separate from automatic startup. Retain the outcome of an interrupted check across app restarts while the same device remains connected.
- Preserve existing selections, automatic maintenance, startup rules and history. No additional device permissions are required.

## 1.3.0

- Add **After checks**. Choose installed Home Assistant apps and the NTFS partitions each one requires. Existing installations have no rules until you add them.
- Request a start only after every required partition passes a check or verified repair. Show missing disks, failed checks and conflicting boot settings in the panel.
- Remember each start request across app updates and restarts until the next host boot. Never stop an app or change its own boot switch.
- This version requests the Supervisor manager role for app discovery and startup. Review the [configuration and rollback steps](DOCS.md#after-checks) before switching a dependent app to manual startup.

## 1.2.0

- Redesign the standalone panel with a sidebar, volume cards, keyboard search, mobile navigation and expandable settings.
- Browse the latest 250 checks with volume, action and text filters. Open the built-in help for explanations and recovery steps in English and Czech.
- Confirm the exact volume before a repair. Reject an outdated confirmation after reconnecting a disk and protect edits from conflicting changes in another window.
- Keep existing device access, automatic maintenance, preferences and history.

## 1.1.2

- Added English and Czech labels for app settings in Home Assistant.

## 1.1.1

- Recognize an isolated mismatch in the mirror of NTFS volume record 3 during automatic and manual checks.
- Verify exclusive access again before repair, then check read/write mountability and the dirty flag before reporting success.

## 1.1.0

- Add an English and Czech ingress interface for disk selection, manual operations, history and preferences.
- Configure multiple USB NTFS partitions through Supervisor device permissions. New installations start with an empty selection.
- Retain up to 250 results and show disconnected selections.
- Add an original disk-and-shield app icon.

## 1.0.0

- Initial local version with startup checks and basic NTFS recovery.
