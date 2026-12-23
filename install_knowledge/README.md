# Install Knowledge the APP

Host learning cards and per-account reading history on Home Assistant OS. Each person gets a separate token and a list of allowed folders. The server ranks only the cards in that list. Search respects the same permissions.

1. Add the [Home Assistant apps repository](https://github.com/Jirkas-prog/home-assistant-addons) and install **Install Knowledge the APP**.
2. Create a reader account with a random token and the folder `starter`. Save and start the app.
3. In Android, enter the HTTPS address, personal token and the SHA-256 fingerprint from the Home Assistant app log.

[Setup, custom folders, data retention and troubleshooting](DOCS.md)

The server supports 64-bit ARM and x86-64. The app reads `/share` and `/ssl` and writes only to its private data directory. It needs no Home Assistant API permissions. Use a trusted network or VPN.
