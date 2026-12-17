# Zephyr Lab

[Česky](README.cs.md) · [Jirkas-prog on GitHub](https://github.com/Jirkas-prog)

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/zephyr_lab-icon.svg" width="28" alt="" align="middle"> &nbsp; **Home Assistant** · `aarch64`

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Setup guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/zephyr_lab/DOCS.md) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/zephyr_lab/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/zephyr_lab/config.yaml)

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open Zephyr Lab in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_zephyr_lab&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open the app and confirm installation in Home Assistant. [Already using the .git URL?](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_zephyr_lab&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git)

Requires a 64-bit Raspberry Pi running Home Assistant OS. Build the first exercise and run it in QEMU.

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/zephyr_lab.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/zephyr_lab.png" width="780" alt="Illustration of Zephyr Lab with sample data"></a><br><sub>Illustration with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

Edit the [Zephyr OS Labs](https://github.com/lenkakt/zephyr-os-labs) from a tablet, compile them on a 64-bit Raspberry Pi running Home Assistant OS, and run the resulting program in QEMU. Home Assistant Ingress opens the code-server editor with a file explorer and integrated Bash terminal. Projects persist in the app's private configuration volume.

The image includes Zephyr 4.4.2, Zephyr SDK 1.0.1 with ARM and x86 GNU toolchains, and an editable copy of the course exercises. Upstream packages and course sources retain their own licenses and notices. See the [installation and first build guide](DOCS.md).
