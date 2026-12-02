# Teach your home

Open **Naučit domácnost** in the Home Assistant sidebar to teach Czech voice commands for a configured room. Choose **Čeština** or **English** in the header. The app remembers the interface language on this device.

1. In the app settings, configure the room, its spoken names and its lights. Expose the configured lights to Assist.
2. In **Chat**, choose **Insert Czech example** to start with a phrase and a light from your settings. Edit the command or describe a correction in Czech. For example, “Když řeknu večerní čtení v pracovně, rozsviť lampu.” For a draft with one phrase, you can follow up with “Ne, raději rozsviť hlavní světlo.” Use the room and light names from your configuration.
3. Choose **Prepare draft**. Review every phrase and the lights listed under **Turn on** and **Turn off**. **Confirm and save** applies the rules to the managed Home Assistant automation.
4. Open **Rules** and enter a phrase to see the lights it matches. This dry test leaves the lights in their current state. To check how the installed Home Assistant conversation agent interprets the same phrase, use **Settings → Tools → Assist**.

**History** shows saved versions. Open one and select **Prepare restore** to review its rules. Confirm the draft to make that version's rules active again.

### Configuration

Set `room_name` to the room's display name and add its spoken forms under `room_forms`, such as `pracovna` and `pracovně`. Define six distinct entries in `lights`, using each role from `light_1` through `light_6` once. Each entry has a display `name`, a list of Czech `aliases` including the grammatical forms you use, and one private Home Assistant `entity_id`. Choose individually verified lights that you have explicitly exposed to Assist. The app checks the registry when publishing. The same role must continue to refer to the same light after the first publication.

By default the parser works on Home Assistant. For optional help rephrasing a single instruction, set `llm_base_url` to your OmniRoute app's internal API base URL ending in `/v1` or `/api/v1`. Copy the path used by your OmniRoute installation. Set `llm_model` to a model or routing combo and supply `llm_api_key` if required. When the local parser needs help, the selected provider receives the correction, the room and light names, and the current phrases. The model can prepare a proposal. Publication always requires confirmation.

The app stores chat and rule history in its private data. Include the app in a Home Assistant backup to preserve both. Assist runs the confirmed rules through one managed automation. Restoring version 0 removes that automation and returns the phrases to ordinary Assist handling.
