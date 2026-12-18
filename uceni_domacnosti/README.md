# Teach Your Home

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/uceni_domacnosti/icon.png" width="28" alt="" align="middle"> &nbsp; **Home Assistant** · `aarch64` · `amd64`

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/uceni_domacnosti/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/uceni_domacnosti/config.yaml)

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open Teach Your Home in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_uceni_domacnosti&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open the app and confirm installation in Home Assistant. [Already using the .git URL?](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_uceni_domacnosti&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git)

Select a room and expose its lights to Assist before testing a command.

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/uceni_domacnosti.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/uceni_domacnosti.png" width="780" alt="Illustrated preview of Teach Your Home with sample data"></a><br><sub>Illustrated preview with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

Open **Teach Your Home** in the Home Assistant sidebar to manage a room's lighting commands. Choose English or Czech in the header. Assist recognizes custom commands in Czech only, regardless of the interface language. On a phone the four sections stay at the bottom of the screen. The panel opens with **Commands** on a new device and remembers your last section.

1. In the app settings, configure the room, its spoken names and its lights. Expose the configured lights to Assist.
2. Open **Commands → Add command** or select **Edit** on an existing command. For example, name it *Reading*, use the Czech phrase *večerní čtení v pracovně* (“evening reading in the study”) and select which lights to turn on, turn off or leave as they are. Changing just the display name keeps the spoken command.
3. Review the proposed changes and confirm to publish them to Assist. Search multiple commands by name, phrase or light. Expand **Devices** to edit a command that uses a particular light.
4. In **Teach**, enter a correction in Czech. For example, *Když řeknu večerní čtení v pracovně, rozsviť lampu.* means “When I say ‘evening reading in the study’, turn on the lamp.” Correcting a phrase preserves the command’s name. Review and confirm the proposal.
5. Select **Test** on a saved command to preview its exact phrase and lights. You can also enter a different phrase. The preview leaves the lights in their current state.

**History** shows saved versions. Restoring a version creates a new revision. Assist uses the currently confirmed records.

### Back up or restore

- **Save backup on Home Assistant** keeps one verified SQLite copy in the app’s private storage at `/data/backups/knowledge-manual.sqlite`. Its timestamp, size, revision and active record count remain visible when you reopen the Backups tab. **Update stored copy** replaces the previous manual copy after verification. **Download stored copy** retrieves this exact file. Home Assistant manages separate system backups.

- Expand **Transfer commands with JSON** to download the active commands and device mapping or to import a file using the same mapping. Review a proposed replacement before confirming it. To undo an import, open **History**.
- Expand **Download the database to this device**, then select **Prepare SQLite**. Once the file size appears, select **Save** followed by the filename. The database includes chat, records and revision history. For databases larger than 16 MiB, use the direct download link.
- **Open Home Assistant backups** takes you to the system backup page. Include this app and the Home Assistant configuration when creating a backup for full recovery. These preserve the private database, app options and the managed automation together.

### Configuration

Set `room_name` to the room's display name and add its spoken forms under `room_forms`, such as `pracovna` (“study”) and `pracovně` (the form used in “in the study”). Define six distinct entries in `lights`, using each role from `light_1` through `light_6` once. Each entry has a display `name`, a list of Czech `aliases` including the grammatical forms you use, and one private Home Assistant `entity_id`. Choose individually verified lights that you have explicitly exposed to Assist. The app checks the registry when publishing. The same role must continue to refer to the same light after the first publication.

By default the parser works on Home Assistant. For optional help rephrasing a single instruction, set `llm_base_url` to your OmniRoute app's internal API base URL ending in `/v1` or `/api/v1`. Copy the path used by your OmniRoute installation. Set `llm_model` to a model or routing combo and supply `llm_api_key` if required. When the local parser needs help, the selected provider receives the correction, the room and light names, and the current phrases. The model can prepare a proposal. Publication always requires confirmation.

The app stores its database at `/data/learning.sqlite` inside the app. Existing rules receive names and stable identifiers during upgrade. Restoring version 0 removes the managed automation and returns the phrases to ordinary Assist handling.
