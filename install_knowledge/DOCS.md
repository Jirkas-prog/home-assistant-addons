# Private learning feeds on Home Assistant OS

## First connection

1. Open **Settings → Apps → Install app**. Add the [repository](https://github.com/Jirkas-prog/home-assistant-addons) in the store menu if needed. Install **Install Knowledge the APP**. The first build needs internet access to download the container image and Alpine packages.
2. In **Configuration → Reader accounts**, add an account. Set its ID to `reader`, generate a fresh 48-character alphanumeric token in a password manager and set the allowed folders to `starter`. Leave the legacy token and certificate fields empty. Save the settings and start the app.
3. In the trusted Home Assistant interface open this app’s log. Copy the 64 hexadecimal characters shown after `SHA-256 (DER)`. The log contains the certificate fingerprint. You supply the personal token separately.
4. On Android select Home Assistant, then enter **`https://homeassistant.local:8765`**, your own token and that fingerprint. Enter the base address only. Use your server’s local IP with the verified fingerprint if the name does not resolve. If you mapped another external port, use that port.
5. Sync and open an article. The built-in collection works without any shared folder. Each additional reader should get their own account and token. Use the same account on a person’s other devices to share their server-side history.

For a local development install, copy the complete `install_knowledge` folder into `/local_apps` (formerly `/addons`), check for updates and install it under Local apps. See the [official instructions](https://contributors.home-assistant.io/apps/first-app/).

## Accounts and access

Each account has a unique ID, unique secret token and comma-separated list of folders. Use lowercase letters, digits, underscores and dashes for IDs and folders, with a letter or digit first. The limit is 48 characters each, 100 accounts and 32 folder grants per account. A token contains 32–128 ASCII letters, digits, underscores or dashes. Never reuse a Home Assistant API token or include a token in a URL.

| Allowed folders | What the reader can open and search |
| --- | --- |
| `starter` | All included cards |
| `starter-rf` | Advanced RF cards from the starter collection |
| `starter-world` | Other starter topics |
| `root` | Your original `/share/install_knowledge/feed.json` |
| `science,arts` | Only `science/feed.json` and `arts/feed.json` under `/share/install_knowledge/` |
| `starter-rf,science` | Included RF cards plus your science folder |
| `none` | All article access revoked |

Do not combine `starter` with its subsets. Avoid duplicate folder names. Save and restart after changing accounts, tokens or access. The server rechecks permissions on every feed and search request. Revocation cannot recall copies already downloaded or exported. Losing a phone calls for a new token under the **same ID**. Remove obsolete legacy tokens to prevent reactivation when the account list becomes empty.

The account ID determines ownership of the history. Changing it starts a separate history. Never reuse an ID for a different person. If necessary, erase the original user’s history from a signed-in device before removing that account. A legacy single token is accepted only when the account list is empty, with the original `root` folder and account ID `owner`.

## Add your own articles

Create a folder such as `/share/install_knowledge/science`. Save `feed.json` there and grant `science` to selected accounts. In Windows, the corresponding share is usually `\\homeassistant.local\share\install_knowledge\science\feed.json`. Set separate permissions on the share. The server reads it without modifying it. A mounted share should contain regular files and directories. Symbolic links are refused.

Use the bundled `default-feed.json` as a format example. Each UTF-8 document has `version` 1 and an `articles` array. Every article needs a stable identifier, topic, title, summary, body, question, answer and one to five HTTPS sources with titles. A card may include up to 12 short printable tags, each up to 48 characters. Keep IDs stable for edits, use a new ID for a new article and keep each ID unique within its folder. The server namespaces the delivered identifiers by folder.

Each source document and the assembled feed must fit within 4 MiB. The assembled feed may contain at most 1,000 articles. Upload under a temporary name and rename in place to avoid partial reads. A subsequent sync reads the new file without restarting the server.

## Recommendations, search and privacy

The server filters by folder before ranking and search. A small local model estimates relevance using feedback on topics, folders and tags. Explicit votes and hearts supply preference signals. Previously seen cards receive a lower priority and the feed mixes topics. The model learns from the current account and ignores articles outside its grants. Clearing the history removes these signals. Search ignores case and diacritics and checks the title, summary, body, topic, tags and folder. Server search returns at most 50 matches in feed order.

The add-on stores events in `/data/analytics.sqlite3`. Records include timestamps, a random event ID, a session ID, a feed scope, an article ID, the action and label, visibility and interaction times, scroll depth and feed position. Duration measures behavior and cannot establish comprehension. Server summaries use the server’s local calendar. The database holds up to **90 days or 50,000 events per account**, whichever limit is reached first. Pruning runs on startup, hourly and during analytics requests. Duplicate event IDs are ignored on retries. Old queued events outside retention are skipped.

Export and deletion operate on **all devices and feeds for the authenticated account**. The phone must reach the server for server-side changes. Account deletion from the configuration alone leaves its history until expiry. Protect Home Assistant backups separately. They can include the private key, account settings and reading history. Erasing live data leaves existing backups intact. Back up your shared library separately.

## Certificates and troubleshooting

Keep the service on your LAN or private VPN. Do not forward port 8765 to the public internet. The automatically generated private identity in `/data/identity.pem` lasts 730 days. Restart during its final seven days or after expiry to generate a replacement. Recheck the new fingerprint through the trusted Home Assistant interface before updating the phone. Reinstalling without app data also changes the identity.

For a certificate trusted by Android, configure both PEM filenames under `/ssl`, for example `fullchain.pem` and `privkey.pem`. Use the DNS name on the certificate, leave the phone’s fingerprint field empty for system trust and restart after renewal. Never copy a private key to a phone.

| Symptom | Check |
| --- | --- |
| 401 | Token, account ID and saved configuration. After token rotation, reconnect the correct account. |
| 403 | No accessible collection. Verify the reader’s folder grants. |
| 404 | Host, mapped port and base URL. Android adds the route. |
| 503 | Readability of all granted files, valid JSON, limits and free space in the private data directory. |
| Certificate error | Server name, device clock and fingerprint. Keep TLS verification enabled. |
| App cannot start | Configure at least one account. Check for duplicate IDs or tokens, invalid folder names and incomplete certificate settings. |
