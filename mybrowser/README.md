# MyBrowser

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/mybrowser/icon.png" width="28" alt="" align="middle"> &nbsp; **Home Assistant** · `aarch64` · `amd64`

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Setup guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/mybrowser/DOCS.md) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/mybrowser/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/mybrowser/config.yaml) · [Full guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/docs/catalog/mybrowser-guide.md)

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open MyBrowser in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_mybrowser&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open the app and confirm installation in Home Assistant. [Already using the .git URL?](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_mybrowser&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git)

Only add sites and device pages you trust. Review the network settings before hosting a site.

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/mybrowser.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/mybrowser.png" width="780" alt="Illustrated preview of MyBrowser with sample data"></a><br><sub>Illustrated preview with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

A Home Assistant sidebar panel for the original setup pages of your local devices, external websites, and locally hosted projects.

- Pinned, reorderable tabs with web-server availability indicators.
- An explicit edit mode for adding, unpinning, removing, and arranging pages.
- Brave runs inside the add-on; each saved page uses its own browser target.
- Saved but unpinned pages remain in the library.
- LAN access without internet, plus separate read-only historical copies.
- Optional static, npm, and Bun hosting with drag-and-drop uploads and file management.
- Choose English or Czech in **Edit panel**. The built-in guide and gateway messages follow the saved language. Edited sites keep their own content.

Enable **Show in sidebar**, open **Edit panel**, and add a device URL such as `http://device.local/`. The original device page opens below the tab strip. See [DOCS.md](DOCS.md) for configuration, offline limitations, and hosting.

The Brave desktop and login session are shared across viewers. Use one active operator at a time. An offline copy cannot control an unreachable device.
