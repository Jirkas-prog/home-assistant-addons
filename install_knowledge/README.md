# Install Knowledge the APP

**Home Assistant app 1.7.1** · [Android reader 0.7.2](https://github.com/Jirkas-prog/install-knowledge-android)

Open **Read** to pick a section, or choose **Feed** to scroll through the entire collection. The built-in library contains 33 Czech cards across 18 subjects, including eight on advanced RF engineering.

Host learning cards and individual reading histories on Home Assistant OS. Give each reader a separate token and grant access to specific folders. The companion searches and ranks only the cards that reader can access.

1. Add the [Home Assistant apps repository](https://github.com/Jirkas-prog/home-assistant-addons) and install **Install Knowledge the APP**.
2. Create a reader account with a random token and the folder `starter`. Save and start the app.
3. Select **Open web UI**. For browser reading, sign in with the reader token over HTTPS and choose **Open my dashboard → Read**. For Android setup, choose **Explore demo → Connection**, check the certificate fingerprint against the app log and enter the HTTPS address, personal token and fingerprint on Android.

![Install Knowledge web reader in Home Assistant with sample reading recommendations](https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/install_knowledge.png)

## Reading in the browser

Open **Install Knowledge → Read with Home Assistant** using a linked account. With a personal reader token, choose **Open my dashboard → Read** over HTTPS. The reader runs inside [Home Assistant Ingress](https://contributors.home-assistant.io/apps/guides/ingress/). For remote use, open Home Assistant through your existing secure connection. Keep the Ingress port private.

The reader opens on **Read**, with rows such as **For you**, **New to read** and individual subjects. Browse the covers without marking the articles as read. Select a card to move vertically through just that row. The arrow beside the section name takes you back. **Feed**, the second icon in the bottom bar, opens the full collection in personalised order and keeps its own position while you explore other rows.

Use a touchscreen, the mouse wheel or arrow keys to advance. After **Show answer**, assess your response with **I got it wrong** on the left or **I got it right** on the right. Wait for **Saved** before closing so your activity reaches the account. Choose **Studio**, **Desk** or **Dock** in the top bar. The browser remembers its own appearance independently of Android.

## Reader dashboard

Open the [Home Assistant Ingress](https://contributors.home-assistant.io/apps/guides/ingress/) panel to see your progress over the last 90 days. Browse folder statistics, look for missing prerequisites and see why each of the next eight cards was picked. Viewing the dashboard leaves your history unchanged. The demo reads only the built-in collection.

Use your reader token over HTTPS for a 15-minute session. Alternatively, an administrator can link your verified Home Assistant user ID to exactly one reader in the app options. The panel checks the account link again when you return to the panel or authentication fails. Only an administrator can edit permissions. The phone keeps using port 8765 and its own token.

## Reading on Android

On Android, refresh the feed and open a card to see **Why this card?** Expand **Level** to see the skill, concepts, prerequisites and alternative names when provided. Search can find those terms, including abbreviations.

Open **Library → For me** after syncing. A missed answer can bring back a helpful prerequisite. The original question can return the next day. As the companion learns from spaced answers, well-remembered cards can wait longer. While new material lasts, at most one place in six goes to a review in the first 60 cards. The Android review calendar stays on the phone.

Each reader's model runs on your server and uses only their permitted cards. Reading duration has no effect on recommendations. Keep the existing account and card IDs when updating.

**After a folder change**, refresh the feed and open **Insights → Server history**. In 1.4.0, activity on removed cards could still affect the phone’s totals even though the dashboard already excluded it. Version 1.4.1 restricts the Home Assistant summary to available cards and topics. Sessions and days count only if the reader visited an available card. Other sources and the phone’s offline queue are unchanged. Export and deletion still cover all retained events for this reader.

[Setup, article format, privacy and troubleshooting](DOCS.md) · [Changes in 1.7.1](CHANGELOG.md)

The server supports 64-bit ARM and x86-64. The app reads `/share` and `/ssl` and writes only to its private data directory. It needs no Home Assistant API permissions. Use a trusted network or VPN.
