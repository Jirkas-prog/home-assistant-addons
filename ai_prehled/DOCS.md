# Installation

1. Add the [Home Assistant add-on repository](https://github.com/Jirkas-prog/home-assistant-addons) in the app store.
2. Select **AI přehled**, install it, select **Start**, and enable **Show in sidebar**. Open the sidebar entry as a Home Assistant administrator.
3. Use **Day**, **Week**, **Month**, **Year** or **All time** to select a chart. The date field lets you inspect an earlier period. Weeks begin on Monday, in the Europe/Prague time zone.

## Data sources

### Task results

Open **Task results** to browse Markdown and TXT files in `/share/AI_workspace`. The **Chat replies** folder shows exports saved by Paseo in `Odpovedi`. Search matches names in the current folder. Select a file to read its text or download the original. Previews display up to 64 KiB. Subfolders, including project folders created by your agent, are navigable.

The app mounts Home Assistant's share read-only. AppArmor limits workspace access to directories and text documents inside AI_workspace. The file browser omits hidden names, agent instructions, symbolic links and files with multiple hard links. Files are served through the app's Ingress connection. The app reads results on demand.

### Usage statistics

The app reads the accounting database of the OmniRoute app (`db21ed7f_omniroute`) every minute. It stores a separate usage history in its private data volume. The app needs read-only access to the app configuration volume. Its AppArmor profile limits access to the OmniRoute ledger and the optional Paseo usage files. No API key is required.

Account cards show the latest quota snapshot, observation time and reset time supplied by the provider through OmniRoute. A missing percentage or reset appears as unavailable. Selecting a past date changes the usage history; quotas always show the latest observation.

The Cloudflare Workers AI card also lists the free daily allocation of 10,000 Neurons for Free and Paid plans. It displays the daily 00:00 UTC reset in Prague time and links to account statistics for actual Neuron usage. [Cloudflare Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)

## Optional OpenCode mode tracking

The bundled `usage-modes.mjs` plugin records the session ID, timestamp and request mode for the `omniroute` provider. Place it in the Paseo app configuration folder under `opencode/` and register its file URL in the OpenCode plugin list. Keep the two generated files, `usage-modes.tsv` and `usage-catalog.json`, alongside it. The collector reads these from the Paseo app with slug `b498db88_paseo`.

The plugin marks the `build` and `plan` agents as agentic and the `rozhovor` chat agent as text. Traffic without a recorded mode is shown as unclassified and still counts toward totals. The model catalog reports tool capability independently of the mode used for a request.

## Gemini project limits

In Google AI Studio, open **Rate Limit**, select the project backing your OmniRoute key, and read the RPM, input TPM and RPD ceilings for each model. In the app configuration, add a `gemini_limits` entry for each model. Copy the connection ID from the matching Gemini connection in OmniRoute. Give the observation date as `YYYY-MM-DD`. Project-specific values stay on your Home Assistant.

The card shows the saved limits and verification date separately from live quota usage. Update the values if the project's tier or limits change. The daily reset follows midnight in the America/Los_Angeles time zone. Multiple keys for the same project share its limits. [Gemini API rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
