# Automatic NTFS Repair for Home Assistant

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/ntfs_auto_repair/icon.png" width="28" alt="" align="middle"> &nbsp; **Home Assistant** · `aarch64` · `amd64`

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Setup guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ntfs_auto_repair/DOCS.md) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ntfs_auto_repair/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ntfs_auto_repair/config.yaml)

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open Automatic NTFS Repair in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_ntfs_auto_repair&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open the app and confirm installation in Home Assistant. [Already using the .git URL?](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_ntfs_auto_repair&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git)

Back up the drive and check the selected partition before running a repair.

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/ntfs_auto_repair.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/ntfs_auto_repair.png" width="780" alt="App preview of Automatic NTFS Repair with sample data"></a><br><sub>App preview with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

Automatic NTFS Repair is a standalone Home Assistant app. Use the sidebar to select external USB NTFS partitions, review recent checks and run a manual check or repair. Search by disk label, model or UUID with Ctrl+K or Command+K. The interface and built-in help are available in English and Czech.

On the overview, each card shows the USB connection, capacity when available and the last recorded result. Open **History** to filter up to 250 events. In **App settings**, expand **Automatic repair** or **Language** to review and save your preferences.

Version 1.5.0 adds [automatic mirror repair](DOCS.md#automatic-mirror-repair) for a specific case where `$MFTMirr` is out of date after the master file table grows. The option is **off by default**. In **Actions**, each selected volume needs separate permission for a mismatch in records 0 and 3. Mounted volumes are skipped.

**Protect your data first.** With automatic repair on, granting permission can trigger an immediate check and write. The repair can overwrite NTFS metadata, clear the journal and change volume flags. Make a verified image on a separate drive before granting permission. The app saves only a few metadata blocks. Recovery is never guaranteed.

Use **Actions → Deep NTFS check** to inspect directory indexes and master file table (MFT) references on an unmounted volume. This manual check uses a read-only build of [ntfsck from ntfsprogs-plus](https://github.com/ntfsprogs-plus/ntfsprogs-plus). The separate [verified reference repair](DOCS.md#deep-ntfs-check) requires an independent backup and explicit confirmation. Both operations are excluded from automatic maintenance.

Install **Automatic NTFS Repair** from this repository in the Home Assistant app store, enable **Start on boot**, then open the web UI. The initial selection is empty. See [the operating guide](DOCS.md) for setup and recovery behavior.

Use **After checks** to start a storage app only when its required partitions have passed verification. A previous app error still allows one start request per host boot. This uses the Supervisor manager role. Save a rule before disabling the target app's own automatic start. See [setup and rollback](DOCS.md#after-checks).
