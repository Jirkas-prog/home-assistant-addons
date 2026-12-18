# AI Overview for OmniRoute

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/ai_prehled/icon.png" width="28" alt="" align="middle"> &nbsp; **Home Assistant** · `aarch64` · `amd64`

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Setup guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ai_prehled/DOCS.md) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ai_prehled/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/ai_prehled/config.yaml)

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open AI Overview in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_ai_prehled&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open the app and confirm installation in Home Assistant. [Already using the .git URL?](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_ai_prehled&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git)

Connect OmniRoute first. The model view shows remaining quota and the usage view shows token history.

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/ai_prehled.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/ai_prehled.png" width="780" alt="Illustrated preview of AI Overview with sample data"></a><br><sub>Illustrated preview with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

Open **AI Overview** in the Home Assistant sidebar. **Models** shows how much of each model's known quota remains, with a percentage, a visual meter and the next known reset. Open a model to see which account and quota window the number belongs to. Search by model or provider and filter by tool support or quota status.

**Usage** shows input and output token history by day, week, month, year and all time. **Accounts** shows each OmniRoute connection and its quota readings. Switch between English and Czech in the header.

Open **Task results** to read or download Markdown and plain-text files from the Paseo workspace, including chat replies saved while your phone or laptop was disconnected.

The app runs on Home Assistant and keeps its usage history when the browser is closed. See the [installation and data guide](DOCS.md).
