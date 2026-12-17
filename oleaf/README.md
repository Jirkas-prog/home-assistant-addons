# O-Leaf

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/oleaf/icon.png" width="28" alt="" align="middle"> &nbsp; **Home Assistant** · `aarch64` · `amd64` · **Experimental**

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Setup guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/oleaf/DOCS.md) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/oleaf/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/oleaf/config.yaml) · [Czech guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/docs/catalog/oleaf-cs.md)

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open O-Leaf in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_oleaf&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open the app and confirm installation in Home Assistant. [Already using the .git URL?](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_oleaf&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git)

The first build downloads TeX Live. Once built, the editor and compiler work offline.

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/oleaf.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/oleaf.png" width="780" alt="App preview of O-Leaf with sample data"></a><br><sub>App preview with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

## Your first document

Open O-Leaf from the Home Assistant sidebar. Create a private project, import a ZIP or choose a project folder under `/media` or `/share`. Select the main TeX file and compile to see the PDF next to the source.

The editor saves shared files in place. Back up your sources before editing. [Read the setup and migration guide](DOCS.md#existing-installations) before moving from a local installation.

## Workspace

Use the project tree to edit UTF-8 text files, inspect PDFs and images, and play audio or video. SyncTeX helps you move between the source and the compiled page. Choose a default folder in settings or keep the project in private app storage.

The first build requires internet access. After installation, editing and compilation run locally.

## Language and updates

Version **0.9.0** includes **Čeština / English** in the top bar. The choice is saved in this browser independently of Home Assistant's language. Existing profiles remain in Czech until you choose otherwise. Changing language saves pending edits and reopens the current project; TeX, filenames and compiler output stay unchanged.

Update this app through the Home Assistant app store using its existing repository registration. Back up the app and shared project folders first. Settings, accounts and projects remain in their current locations. [Backup, restore and uninstall](DOCS.md#updates-and-removal).

O-Leaf is experimental. Compile trusted projects and keep backups of source files. Third-party components retain their own licenses. [Other projects](https://github.com/Jirkas-prog).
