# Private learning feeds on Home Assistant OS

**Companion 1.3.0** · [Android reader 0.3.0](https://github.com/Jirkas-prog/install-knowledge-android) · [Changelog](CHANGELOG.md)

## First connection

1. Open **Settings → Apps → Install app**. Add the [repository](https://github.com/Jirkas-prog/home-assistant-addons) in the store menu if needed. Install **Install Knowledge the APP**. The first build needs internet access to download the container image and Alpine packages.
2. In **Configuration → Reader accounts**, add an account. Set its ID to `reader`, generate a fresh 48-character alphanumeric token in a password manager and set the allowed folders to `starter`. Leave the legacy token and certificate fields empty. Save the settings and start the app.
3. In the trusted Home Assistant interface open this app’s log. Copy the 64 hexadecimal characters shown after `SHA-256 (DER)`. The log contains the certificate fingerprint. You supply the personal token separately.
4. On Android select Home Assistant, then enter **`https://homeassistant.local:8765`**, your own token and that fingerprint. Enter the base address only. Use your server’s local IP with the verified fingerprint if the name does not resolve. If you mapped another external port, use that port.
5. Sync and open an article. The built-in collection works without any shared folder. Each additional reader should get their own account and token. Use the same account on a person’s other devices to share their server-side history.

For a local development install, copy the complete `install_knowledge` folder into `/local_apps` (formerly `/addons`), check for updates and install it under Local apps. See the [official instructions](https://contributors.home-assistant.io/apps/first-app/).

## Upgrading from 1.1.0 or 1.2.0

Update the companion in place, keep the same account IDs and folder grants, then refresh the Android feed. The database and event format are unchanged. Existing version 1 feeds still work. Android 0.2.0 receives the new order without showing the reasons or searching the new study fields. Android 0.3.0 (version code 3) shows these details when supplied. A 1.1.0 server omits them.

Choosing Home Assistant as an article source also pairs analytics. To keep the current starter, GitHub or NAS collection on your phone, use **Settings → Connect analytics** instead. Pairing requires an account with a readable collection. Analytics covers all sources when enabled. Changing your phone's article source leaves the analytics connection in place.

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

Use the bundled [default-feed.json](default-feed.json) as a format example. Each UTF-8 document has `version` 1 and an `articles` array. Every article needs a stable identifier, topic, title, summary, body, question, answer and one to five HTTPS sources with titles. A card may include up to 12 short printable tags, each up to 48 characters. Keep IDs unique within each folder.

**Article and question identity.** A card has one question. Previous attempts and review dates are associated with the card ID. Retain the ID for corrections, improved wording and updated labels. Issue a new ID when the article teaches a different concept or asks a substantially different question. A custom folder name forms part of the delivered ID, so moving a card changes its identity. The three starter options share the same ID namespace.

Each source document and the assembled feed, including recommendation details, must fit within 4 MiB. The server also limits the sum of input file sizes to 8 MiB per assembly. The assembled feed may contain at most 1,000 articles. Upload under a temporary name and rename in place to avoid partial reads. A subsequent sync reads the new file without restarting the server.

### Optional study information

A version 1 article can include this fragment. Keep the existing question, answer and source fields.

```json
{
  "tags": ["astronomy", "measurement", "geometry"],
  "learning": {
    "level": 2,
    "skill": "calculate",
    "concepts": ["annual parallax", "distance in parsecs"],
    "prerequisites": ["unit conversion"],
    "aliases": ["stellar parallax", "pc", "mas"]
  }
}
```

Omit `learning` entirely or supply exactly these five fields.

| Field | Allowed values |
| --- | --- |
| `level` | Integer 1 for an introduction, 2 for applying basics or working through several steps, 3 for specialist prerequisites |
| `skill` | One of `interpret`, `calculate`, `diagnose`, `compare`, `explain`, `design` |
| `concepts` | 1–3 terms the reader will learn |
| `prerequisites` | 0–3 terms the reader should already know |
| `aliases` | 0–4 alternative names, translations or abbreviations for search |

Use `[]` for unused lists. Each label must be printable text of 1–48 characters. The [validator](metadata.py) rejects duplicates within a study list after normalizing Unicode, case and whitespace. A concept cannot be its own prerequisite. Use identical terms when one article teaches another's prerequisite. The distinction between concepts and alternative names draws on the [W3C SKOS Primer](https://www.w3.org/TR/skos-primer/). The server creates `recommendation` when it serves the feed.

## Recommendations and search

In Android 0.3.0, expand **Level** beside the skill to inspect the study lists. **Why this card?** shows one reason from the last refresh. The reader might see a general mix (`mix`), a new subject (`discover`), a match to their interests (`interest`), a next step (`advance`), a useful prerequisite (`practice`) or a previously viewed card (`review`). The phone schedules reviews separately. Sync activity, refresh the Home Assistant source and open **Library → For me** to see the order. The reader can reopen your last card. Connecting analytics alone does not reorder an external feed.

The [ranking code](ranking.py) reads only the current account’s retained events for accessible Home Assistant cards. It separates interest and familiarity.

- **Interest.** A small logistic regression model uses topics, folders, skills, concepts and tags. A concept that is also a tag counts once. Green up (`kp`) is positive and red up (`np`) is a stronger positive. Red down (`nn`) is negative. Green down (`kn`) means familiar material without new value and does not penalize the subject. An active heart replaces the thumb for interest with the strongest positive signal. The extra weight of a thumb halves every 30 days above a 25% floor. Active hearts keep their full weight until removed or expired.
- **Familiarity.** On cards with `learning`, the latest three distinct self-assessed recall attempts per card take precedence over a familiarity rating. From newest to oldest, their weights are 1, 0.4 and 0.16. Successful and missed attempts have opposite signs. Before any attempt, `kn` and `kp` indicate prior knowledge. After a miss, the companion may offer another card explaining a prerequisite. [Research on adaptive practice](https://eric.ed.gov/?id=ED506305) inspired this separate rule. The companion uses its own weights and does not implement Performance Factors Analysis.
- **Recall over time.** The [memory model](memory_model.py) estimates the chance of a successful recall after a gap of `t` days as `2^(-t/h)`. The half-life `h` starts at twice the Android interval. A small online regression adjusts it for this reader and topic. The first answer anchors the clock. Later answers train the model in timestamp order. Corrections on the same card less than six hours apart count as one attempt, using the final answer. Visits, reading time, holds and thumbs never supply recall labels. The approach draws on [Settles and Meeder's half-life regression](https://aclanthology.org/P16-1174/). The parameters and decision rules here are specific to this app.
- **Timing.** After a miss, the original question can reappear alongside new cards after one day. After successive correct answers, the minimum gaps are 1, 3, 7, 14 and 30 days. With at least four observed gaps and estimated recall above 76%, the server can defer a successful card up to twice its interval. The estimate uses the available history, so a phone with older or unsynced attempts can have a different date. A new visit suppresses automatic resurfacing for six hours. Both thumbs down suppress it until changed or expired. A previously read prerequisite can return after a later miss, once per miss, if there is no positive evidence for that concept.
- **Order.** As long as fresh cards remain, one review can appear at position 3 and every sixth place after that through the first 60. Empty review slots go to new material. When every card has been seen, the server prioritizes due practice and rotates older visits. All allowed cards remain available. The [diversity pass](https://developers.google.com/machine-learning/recommendation/dnn/re-ranking) balances folders, limits repeated topics and concepts, and gives less represented topics a chance every fourth position.

The server checks folder access before ranking and search. `GET /v1/search?q=IM3` accepts a nonblank query of up to 128 characters and returns at most 50 matches in feed order. Search covers title, summary, body, topic, folder, tags, concepts, prerequisites and aliases. It ignores case and diacritics. Aliases affect search only. The Android library searches the downloaded collection locally without sending the query to the companion.

### Reproduce the ordering checks

From the repository root, run `python -B tests/evaluate_install_knowledge.py`. The [scenario runner](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/tests/evaluate_install_knowledge.py) splits the bundled articles into RF and other subjects. It checks which topics appear first and whether each available prerequisite comes before the next lesson. It then starts each example with a fresh simulated history, records a visit and one recall outcome, and reports the position of the related article. It never opens a reader database.

In the 24-card collection for 1.3.0, the first twelve positions cover nine subjects. Across five linked pairs, all five follow-ups after a success and all five foundations after a miss were in the first three positions. These checks cover known relationships in the sample. Evaluating usefulness for real readers needs independent feedback.

Run `python -B tests/evaluate_install_knowledge_memory.py` for timed scenarios with the same cards in a single starter folder. For a comparison, pass `--baseline` followed by a trusted copy of the previous release's `ranking.py` with its dependencies alongside it. Each of the 24 cards had a turn as the only missed question. After 24 hours it moved from position 24 in 1.2.0 to position 3 in 1.3.0. After five minutes it stayed out of the first five places. In a separate fully visited collection, taking the first suggestion and refreshing every two minutes produced 12 distinct cards in 12 selections. These simulations check behavior. Real retention and usefulness are unmeasured.

The same script also scores each forecast **before** learning the corresponding answer. It compares a fixed half-life with an adaptive one on the same simulated histories for 240 readers. The histories follow an independent hyperbolic forgetting curve. A lower mean squared error (Brier score) is better.

| Simulated recall | Forecasts | Fixed | Adaptive |
| --- | ---: | ---: | ---: |
| Short retention | 13,766 | 0.27602 | 0.24933 |
| Medium retention | 6,318 | 0.21988 | 0.22302 |
| Long retention | 3,214 | 0.16944 | 0.14610 |
| Varies by subject | 7,738 | 0.24538 | 0.23581 |

The adaptive estimate was slightly worse for medium retention. These are checks of two settings of the new model. Version 1.2.0 did not forecast recall.

## Reading data and privacy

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
