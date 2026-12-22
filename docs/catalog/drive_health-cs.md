# Drive Health

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/drive_health/icon.png" width="28" alt="" align="middle"> &nbsp; **Home Assistant OS** · `aarch64` · `amd64` · **Experimental** · v0.1.0

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Setup guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/drive_health/DOCS.md) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/drive_health/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/drive_health/config.yaml)

Check SMART results, temperature and operating hours for selected physical drives. Connect the optional MQTT problem sensor to Drive Backup. The dashboard supports English and Czech.

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open Drive Health in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_drive_health&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open the app. If your repository address ends in `.git`, keep it and use [this link to open Drive Health](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_drive_health&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git).

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/drive_health.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/drive_health.png" width="780" alt="Drive Health with sample SMART readings for selected disks"></a><br><sub>App preview with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

## Get started

1. Keep Protection mode enabled. Drive Health requests `SYS_RAWIO` for SMART commands on explicitly configured devices. Review this permission before installing.
2. Open **Configuration**, add whole physical drives and give them short display names. Save and restart Drive Health.
3. Check model and capacity on the dashboard. A sleeping, unsupported or inaccessible drive may have no reading. Unknown results must be investigated separately.
4. For Home Assistant sensors, enable MQTT discovery with a local Supervisor-managed broker. Assign the SMART problem sensor to the corresponding drive in Drive Backup.

See the [operating guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/drive_health/DOCS.md) for permissions, supported devices, data handling, backups, drive replacement and tests.
