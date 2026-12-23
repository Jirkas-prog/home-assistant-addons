# Install Knowledge the APP

**Home Assistant app 1.5.0** · [Android reader 0.5.0](https://github.com/Jirkas-prog/install-knowledge-android)

Select Studio, Desk or Dock from the top bar. The selection is local to this browser and does not change phone settings or recommendations.

Host learning cards and individual reading histories on Home Assistant OS. Give each reader a separate token and grant access to specific folders. The companion searches and ranks only the cards that reader can access.

1. Add the [Home Assistant apps repository](https://github.com/Jirkas-prog/home-assistant-addons) and install **Install Knowledge the APP**.
2. Create a reader account with a random token and the folder `starter`. Save and start the app.
3. Select **Open web UI → Explore demo**. Under **Connection**, check the certificate fingerprint against the app log. Enter the HTTPS address, personal token and fingerprint on Android.

![Install Knowledge dashboard showing sample recommendations and coverage](https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/install_knowledge.png)

## Reader dashboard

Open the [Home Assistant Ingress](https://contributors.home-assistant.io/apps/guides/ingress/) panel to see your progress over the last 90 days. Browse folder statistics, look for missing prerequisites and see why each of the next eight cards was picked. Viewing the dashboard leaves your history unchanged. The demo reads only the built-in collection.

Use your reader token over HTTPS for a 15-minute session. Alternatively, an administrator can link your verified Home Assistant user ID to exactly one reader in the app options. The panel checks the account link again when you return to the panel or authentication fails. Only an administrator can edit permissions. The phone keeps using port 8765 and its own token.

## Reading on Android

On Android, refresh the feed and open a card to see **Why this card?** Expand **Level** to see the skill, concepts, prerequisites and alternative names when provided. Search can find those terms, including abbreviations.

Open **Library → For me** after syncing. A missed answer can bring back a helpful prerequisite. The original question can return the next day. As the companion learns from spaced answers, well-remembered cards can wait longer. While new material lasts, at most one place in six goes to a review in the first 60 cards. The Android review calendar stays on the phone.

Each reader's model runs on your server and uses only their permitted cards. Reading duration has no effect on recommendations. Keep the existing account and card IDs when updating.

**After a folder change**, refresh the feed and open **Insights → Server history**. In 1.4.0, activity on removed cards could still affect the phone’s totals even though the dashboard already excluded it. Version 1.4.1 restricts the Home Assistant summary to available cards and topics. Sessions and days count only if the reader visited an available card. Other sources and the phone’s offline queue are unchanged. Export and deletion still cover all retained events for this reader.

[Setup, article format, privacy and troubleshooting](DOCS.md) · [Changes in 1.5.0](CHANGELOG.md)

The server supports 64-bit ARM and x86-64. The app reads `/share` and `/ssl` and writes only to its private data directory. It needs no Home Assistant API permissions. Use a trusted network or VPN.
