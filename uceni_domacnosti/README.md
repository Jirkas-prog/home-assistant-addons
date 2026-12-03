# Teach your home

Open **Naučit domácnost** in the Home Assistant sidebar to manage a room's lighting commands. In **Knowledge**, each record has a display name, the Czech phrase spoken to Assist and a separate action for each configured light. Choose **Čeština** or **English** in the header.

1. In the app settings, configure the room, its spoken names and its lights. Expose the configured lights to Assist.
2. In **Knowledge**, add a record or open **Edit** on an existing one. For example, name it *Reading*, use the phrase *večerní čtení v pracovně* and select which lights to turn on, turn off or leave as they are. Changing just the display name keeps the spoken command.
3. Review the proposed changes and confirm to publish them to Assist. Search by record name, phrase or light. Expand **Devices** to see a light's Home Assistant entity, spoken aliases and the records that use it.
4. In **Chat**, use the Czech example or describe a correction, such as “Když řeknu večerní čtení v pracovně, rozsviť lampu.” A correction to an existing phrase preserves its record name. Review the proposal and confirm.
5. Test a phrase inside the app to preview the affected lights. The preview leaves their current state intact. The native sentence parser is also available in Home Assistant under **Settings → Tools → Assist**.

**History** shows saved versions. Restoring a version creates a new revision. Assist uses the currently confirmed records.

### Back up or restore

- **Save backup on Home Assistant** keeps one verified SQLite copy in the app’s private storage at `/data/backups/knowledge-manual.sqlite`. Its timestamp, size, revision and active record count remain visible when you reopen the Backups tab. **Update stored copy** replaces the previous manual copy after verification. **Download stored copy** retrieves this exact file. Home Assistant manages separate system backups.

- **Backups → Download JSON** saves the active record names, spoken phrases, light assignments and the device mapping used by the export. Import the file on the same mapping, review the proposed replacement and confirm. To undo an import, open **History**.
- In **Backups**, select **Prepare SQLite**. Once the file size appears, select **Save** followed by the filename to save the database to your device. It contains chat, records and revision history and can be opened in a SQLite viewer. For databases larger than 16 MiB, use **Direct SQLite download for large databases**. Both downloads use the signed-in Home Assistant session.
- **Open Home Assistant backups** takes you to the system backup page. Include this app and the Home Assistant configuration when creating a backup for full recovery. These preserve the private database, app options and the managed automation together.

### Configuration

Set `room_name` to the room's display name and add its spoken forms under `room_forms`, such as `pracovna` and `pracovně`. Define six distinct entries in `lights`, using each role from `light_1` through `light_6` once. Each entry has a display `name`, a list of Czech `aliases` including the grammatical forms you use, and one private Home Assistant `entity_id`. Choose individually verified lights that you have explicitly exposed to Assist. The app checks the registry when publishing. The same role must continue to refer to the same light after the first publication.

By default the parser works on Home Assistant. For optional help rephrasing a single instruction, set `llm_base_url` to your OmniRoute app's internal API base URL ending in `/v1` or `/api/v1`. Copy the path used by your OmniRoute installation. Set `llm_model` to a model or routing combo and supply `llm_api_key` if required. When the local parser needs help, the selected provider receives the correction, the room and light names, and the current phrases. The model can prepare a proposal. Publication always requires confirmation.

The app stores its database at `/data/learning.sqlite` inside the app. Existing rules receive names and stable identifiers during upgrade. Restoring version 0 removes the managed automation and returns the phrases to ordinary Assist handling.
