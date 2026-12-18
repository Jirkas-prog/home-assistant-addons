# Czech This View Publisher

[More projects](https://github.com/Jirkas-prog)

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/reality_twins-icon.svg" width="28" alt="" align="middle"> &nbsp; **Home Assistant** · `aarch64` · `amd64`

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Setup guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/reality_twins/DOCS.md) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/reality_twins/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/reality_twins/config.yaml)

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open Czech This View Publisher in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_reality_twins&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open the app and confirm installation in Home Assistant. [Already using the .git URL?](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_reality_twins&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git) Keep that address and update the existing installation.

New installations start paused. Review the calendar and photo queue before enabling publishing.

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/reality_twins.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/reality_twins.png" width="780" alt="App preview of Czech This View Publisher with sample data"></a><br><sub>App preview with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

A Home Assistant app for a numbered Instagram photo queue. A timed event in a selected Home Assistant calendar publishes the next post. Dragging a card changes the order and renames its image and caption together: `0001__example.jpg` + `0001__example.txt`.

- Home Assistant Ingress interface with saved English/Czech language selection.
- Folder scanning, validated paired image/TXT upload, full-image previews, caption editing and keyboard-accessible ordering.
- Existing Home Assistant calendars, plus an optional internal schedule.
- Publish the next queued post immediately as an extra post, without changing calendar times or the scheduler's paused/enabled state.
- Sign in on the real Instagram website in an app-owned browser, with local photo upload and no public domain requirement.
- Complete Instagram verification in that browser and reuse its private profile after restart.
- Choose a mounted import folder; stable photo/TXT pairs are copied into the queue once, without changing source files.
- Optional official Instagram API connection for Creator and Business accounts.
- Persistent publication history, crash recovery and manual review of ambiguous results.
- Optional companion Stories with a full-post card on a gradient background, editable English labels and a read-only preview.
- Add `/nostory` to an event's description to skip its Story while publishing the feed post normally.
- Create a missing Story for an already-published post from History, with a separate receipt and no repeated feed publication.

Install from [Jirkas-prog/home-assistant-addons](https://github.com/Jirkas-prog/home-assistant-addons), then select **Czech This View Publisher** in the Home Assistant app store. The app starts empty with publishing paused.

Open **Settings → Instagram → Open Instagram sign-in**, complete the real Instagram page, then verify the displayed account. The browser runs inside the app, so the same private session is available for scheduled posts. The dashboard and browser view stay behind Home Assistant Ingress. Instagram may request further verification or change its web interface. See [setup, calendar and recovery instructions](DOCS.md).

The navy-to-teal interface supports desktop and narrow screens. **Publish next now** sends one extra post without moving calendar events. Companion Stories use the same private browser session and have their own result in History. Existing direct/API connections remain advanced alternatives for feed posts. The technical slug, calendar, queue and existing `reality_twins` data paths remain unchanged. Automated tests cover queue integrity, scheduling, authorization and simulated publishing; they do not establish that a real account login or publication has been verified.

Use **CS / EN** in the header to change the interface language. The choice is saved in this browser and reused by the sign-in view. Captions, filenames and Instagram’s own page are not translated. See [language settings](DOCS.md#interface-language) and [updates, backups and removal](DOCS.md#backups-updates-and-removal).
