# Zephyr Lab

[Jirkas-prog on GitHub](https://github.com/Jirkas-prog)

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

## First build

Installation downloads the editor, Zephyr tools and emulator. Allow several gigabytes of free space. Start the app and open its web interface.

1. In Explorer, open the context menu for `zephyr-os-labs/hello` and choose **Build and Run**.
2. Select the `qemu_cortex_m3` board. When the build finishes, look for the program's message in the terminal.
3. To quit QEMU, press **Ctrl+A**, then **X**.

In the command palette, run **Configure Display Language**, choose Czech or English and reload the editor. The same browser profile remembers your selection. Project menus, task progress messages and the Markdown reader follow the editor language. The compiler and your program control the language of their own output.

With a Markdown file open, tap **Preview** in the status bar to read it. Tap **Code** to return to the source. On a phone, tap **Files** to open the project tree. On a tablet, the tree appears alongside the editor.

## Data and updates

Projects live in the app's configuration volume at `/config/workspace`. Editor preferences and build results are stored in `/data/student`. Back up the app in Home Assistant before updating. Restore that backup to roll back to the saved version. Before uninstalling, export any projects you want to keep.

See the [Zephyr OS Labs course repository](https://github.com/lenkakt/zephyr-os-labs) for the exercises and their license.
