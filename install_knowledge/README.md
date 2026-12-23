# Install Knowledge the APP

**Home Assistant app 1.2.0** · [Android reader 0.3.0](https://github.com/Jirkas-prog/install-knowledge-android)

Host learning cards and individual reading histories on Home Assistant OS. Give each reader a separate token and grant access to specific folders. The companion searches and ranks only the cards that reader can access.

1. Add the [Home Assistant apps repository](https://github.com/Jirkas-prog/home-assistant-addons) and install **Install Knowledge the APP**.
2. Create a reader account with a random token and the folder `starter`. Save and start the app.
3. In Android, enter the HTTPS address, personal token and the SHA-256 fingerprint from the Home Assistant app log.

On Android, refresh the feed and open a card to see **Why this card?** Expand **Level** to see the skill, concepts, prerequisites and alternative names when provided. Search can find those terms, including abbreviations.

The companion uses the reader's feedback and up to three recent recall attempts per card. Reading duration has no effect on recommendations. Android 0.2.0 receives the same order without the new explanations. Keep your existing account and card IDs when updating.

[Setup, article format, privacy and troubleshooting](DOCS.md) · [Changes in 1.2.0](CHANGELOG.md)

The server supports 64-bit ARM and x86-64. The app reads `/share` and `/ssl` and writes only to its private data directory. It needs no Home Assistant API permissions. Use a trusted network or VPN.
