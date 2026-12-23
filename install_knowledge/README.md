# Install Knowledge the APP

**Home Assistant app 1.9.0** · [Android reader 0.9.0](https://github.com/Jirkas-prog/install-knowledge-android) · [Changes](CHANGELOG.md)

## Open Studio

1. Install the app from the [Home Assistant repository](https://github.com/Jirkas-prog/home-assistant-addons), start it and choose **Open Web UI** as a Home Assistant administrator. The Studio opens on **Users**. The Home Assistant login and the reader login are separate.
2. Select **Add user** or **Edit** on a migrated account marked **No password**. Choose a unique name, a password of 12–128 characters and at least one collection. Changes apply immediately. A name can contain spaces and accents. Keep the password in your password manager.
3. On Android select Home Assistant in **Settings**, enter the HTTPS address reachable from the phone (usually `https://homeassistant.local:8765`), then sign in with that reader's name and password. If necessary use the local IP address. Keep the port private on your LAN or VPN.

![Install Knowledge web reader in Home Assistant with sample reading recommendations](https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/install_knowledge.png)

## Switch between Studio and Reader

Choose the reader in the top bar and switch to **Reader**. **Invisible** opens their real recommendations, permitted folders and previous activity. Browsing in this mode cannot save reading events or feedback. To record activity, switch to **Visible**. Reading time, reactions, quiz answers and suggestions then go to the selected account. Verify the name and mode before interacting. Returning to Studio gives you account controls, statistics, the library, ranking explanations, feedback and settings.

**Read** opens sections. Pick a category for a feed limited to that section. **Feed** scrolls through the full personalized list. The envelope opens a single-line suggestion with its original screen and article context. Close to keep the draft, cancel to discard it or send to save it. A submitted title or topic can disclose a private article. Give only trusted people administrator access.

## Accounts, migration and access

Back up the app before upgrading. Sync pending phone activity first. On first startup Studio imports legacy names and grants once. Check access and set each reader's first password in Studio. The previous phone credentials stop working. Upgrading the phone can clear the old server connection, downloaded private feed, pending events and draft. Keep a copy of anything still needed before upgrading.

Account data lives in `/data/accounts.sqlite3`. Legacy import fields are ignored after initialization and can be cleared after verification. Manage readers only in Studio. Renaming a reader retains their history. Resetting a password or removing access revokes the relevant sessions. Removing an account does not transfer its history or suggestions to a new account with the same name. To suspend a reader, clear their folder selection. Offline copies may remain on disconnected phones until they reconnect.

The bundled collections are `starter` (all), `starter-rf` and `starter-world`. Select either the complete set or its parts. A shared `/share/install_knowledge/feed.json` appears as `root`. Additional folders are discovered by their own `feed.json`. Grants control ranking, reader access, search and article-specific summaries. Studio lists up to 100 recent accessible suggestions for the selected reader.

[Setup, article format and troubleshooting](DOCS.md)
