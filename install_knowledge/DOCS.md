# Private learning feeds on Home Assistant OS

**Companion 1.7.1** · [Android reader 0.7.2](https://github.com/Jirkas-prog/install-knowledge-android) · [Changelog](CHANGELOG.md)

Select Studio, Desk or Dock from the top bar. The selection is local to this browser and does not change phone settings or recommendations.

## First connection

1. Open **Settings → Apps → Install app**. Add the [repository](https://github.com/Jirkas-prog/home-assistant-addons) in the store menu if needed. Install **Install Knowledge the APP**. The first build needs internet access to download the container image and Alpine packages.
2. In **Configuration → Reader accounts**, add an account. Set its ID to `reader`, generate a fresh 48-character alphanumeric token in a password manager and set the allowed folders to `starter`. Leave `ha_user_id`, the legacy token and certificate fields empty for now. Save the settings and start the app. At least one configured account is required at startup.
3. Open the app’s web UI in a trusted Home Assistant session and choose **Explore demo → Connection**. Copy the SHA-256 fingerprint of the Android service certificate. Compare it with the 64 hexadecimal characters after `SHA-256 (DER)` in the app log. Deliver the reader’s own token separately through a secure channel.
4. On Android select Home Assistant, then enter **`https://homeassistant.local:8765`**, your own token and that fingerprint. Enter the base address only. Use your server’s local IP with the verified fingerprint if the name does not resolve. If you mapped another external port, use that port.
5. Sync and open an article. The built-in collection works without any shared folder. Each additional reader should get their own account and token. Use the same account on a person’s other devices to share their server-side history.

For a local development install, copy the complete `install_knowledge` folder into `/local_apps` (formerly `/addons`), check for updates and install it under Local apps. See the [official instructions](https://contributors.home-assistant.io/apps/first-app/).

## Reading in the browser

Open **Install Knowledge → Read with Home Assistant** using a linked account. With a personal reader token, choose **Open my dashboard → Read** over HTTPS. The reader runs inside [Home Assistant Ingress](https://contributors.home-assistant.io/apps/guides/ingress/). For remote use, open Home Assistant through your existing secure connection. Keep the Ingress port private.

- **Read** opens first. Browse the rows sideways or choose **See all** to expand a section. Try **For you**, **New to read**, **Curiosities**, **Everyday life** or **Relationships**. Browsing covers does not register article visits. Open a card to move through that section only. Select the arrow beside the section name or **Read** to return.
- **Feed**, the second icon in the bottom bar, opens all permitted cards in personalised order. It keeps its own place as you explore sections. After reopening the reader, select **Feed** to continue from the last available card in the account history.
- Swipe up for the next card or down to return. You can also use the mouse wheel, arrow keys and on-screen controls. On longer cards, scroll to the end of the text and then swipe again.
- **Library** searches only the folders assigned to this reader. Refresh the library for an updated ranking and reactions received from other clients.
- Rate a card, save it with a heart or try its question. After **Show answer**, choose **I got it wrong** on the left or **I got it right** on the right. Your choice schedules the next review. The reader does not grade your answer automatically.
- **Saved** confirms that the server acknowledged the events. Return to the dashboard with **Dashboard** at the top. A visit to the dashboard or sample alone records no reading activity.

The reader rebuilds reactions, quiz dates and the last opened card from the account’s retained history, limited to 90 days and 50,000 events. The Android app keeps its own local favorites and review calendar. Browser feedback contributes to account history and recommendations. It does not overwrite that local calendar.

Only display preferences persist in browser storage. The current feed, pending events and temporary session stay in memory. A failed save can be retried with the same event IDs. Wait for **Saved** before closing or switching away. Unsaved changes can be lost when the page closes, goes into the background or the session expires. The reader rechecks access when you return.

## Optional reader dashboard in Home Assistant

Open **Install Knowledge the APP → Open web UI** in Home Assistant. The panel runs through Ingress. It adds no host port and makes no changes to the Android API on HTTPS port `8765`. Give each person a separate Home Assistant login and a separate reader account. An administrator manages tokens, folder grants and links in the app’s **Configuration → Reader accounts**. The signed-in web reader records visits and menu choices independently of the measurement setting on Android. Viewing the dashboard or demo records no reading activity.

### Choose how to open the dashboard

- **Explore demo.** Anyone who can open the panel in Home Assistant can explore the bundled `starter` collection without signing in to a reader account. The demo reads no private folders or account history and records no activity. Its progress starts at zero.
- **Link your Home Assistant login.** On the panel’s sign-in screen, expand **How do I link my Home Assistant account?** and copy **your own** Home Assistant user ID. The administrator verifies the owner, enters the 32 lowercase hexadecimal characters in the optional `ha_user_id` field on your reader account, saves and restarts the app. Each Home Assistant ID can appear on at most one reader account. Reopen the panel under that same login and choose **Read with Home Assistant** or **Dashboard with Home Assistant**. Leave the field empty for shared logins. Android still requires the reader token.
- **Use your reader token.** Open Home Assistant over HTTPS in a secure browser context. Enter your personal reader token and choose **Open my dashboard**. Never enter a Home Assistant password or long-lived access token. The panel keeps a temporary session in memory for up to 15 minutes, tied to the current Home Assistant login. Using **Refresh** in the panel leaves the original expiry unchanged. Reloading the page requires signing in again. Sign out when finished, especially on a shared device.

Signing out of the panel leaves your Home Assistant login and any configured link in place. To remove the link, the administrator clears `ha_user_id`, saves and restarts the app. A restart also ends all temporary panel sessions. Keep the reader ID unchanged to preserve its history.

When you return to the panel or a sign-in attempt fails, the panel checks your Home Assistant login and account link again. If the login or linked reader changed, choose how to continue on the sign-in screen.

### Read the report

| Area | What to look for |
| --- | --- |
| Overview | Distinct cards opened, current thumbs and hearts, and self-reported successes out of all answered attempts. A heart and a thumb can apply to the same card. **Up next** lists up to four recommendations. |
| Library | Select a folder to check card counts, topics, tags and study information. The common tags, concept coverage and writing suggestions span all allowed folders. A prerequisite counts as covered if any permitted card teaches that concept. Missing links are suggestions for authors. A reader may already know the material. |
| For you | Up to eight cards in the current server order with a reason for each. The model learns from the intervals between answers on the same card. A first answer supplies no interval. The interval count alone cannot establish forecast accuracy. |
| Connection | Instructions for Android and the certificate fingerprint. Use the host and mapped port reachable from your phone. The Ingress URL and the Home Assistant website certificate are separate from the phone connection. |

The personal report uses only this reader’s currently permitted Home Assistant cards and retained `scope=account` events from the past 90 days. The report omits full article text and raw events. Activity from the phone’s bundled feed, GitHub and NAS does not enter this view. To compare the preview with the phone, sync analytics, refresh the article source on Android, refresh the report and open **Library → For me**. The phone can keep your current card open while applying the new order.

In a secure browser context, open **Connection**, enter the new reader ID and folders and choose **Create draft and token**. This creates a single local YAML entry for `accounts` after validating the ID format and folder list. Save the token in a password manager before leaving this tab. The administrator must confirm the ID is unique and the grants are appropriate, then append the entry without replacing other readers. To rotate a token, change only `token` under the original ID and update the reader’s devices. The change takes effect after saving the options and restarting the app.

## Upgrading from 1.1.0–1.4.0

Update the companion in place, keep account IDs, tokens, folder grants and article IDs, then refresh the Android feed. The database, event format and version 1 feeds remain compatible. Linking a Home Assistant user is optional. Android 0.2.0 receives the order, Android 0.3.0 adds study details and explanations, and Android 0.4.0 also shows a reason on the card. A 1.1.0 server omits those details.

**After a folder change**, refresh the Home Assistant collection on Android and open **Insights → Server history**. In 1.4.0 the Ingress dashboard excluded cards from a revoked folder, but the mobile summary (`GET /v1/summary?scope=account`) could still count that reader’s earlier activity on them. Version 1.4.1 uses current permissions in both places. Only permitted cards contribute to article statistics. A session or day counts when it includes a visit to a permitted card. A topic can still appear in **Menu choices** if another available card uses it.

Revoking folder access leaves the reader’s retained events intact. The phone’s offline upload queue and summaries for the bundled collection, GitHub and NAS are unchanged. Export and deletion still cover the reader’s entire retained history, including events for cards that are no longer available.

Choosing Home Assistant as an article source also pairs analytics. To keep the current starter, GitHub or NAS collection on your phone, use **Settings → Connect analytics** instead. Pairing requires an account with a readable collection. Analytics covers all sources when enabled. Changing your phone's article source leaves the analytics connection in place.

## Accounts and access

Each account has a unique ID, unique secret token and comma-separated list of folders. Use lowercase letters, digits, underscores and dashes for IDs and folders, with a letter or digit first. The limit is 48 characters each, 100 accounts and 32 folder grants per account. A token contains 32–128 ASCII letters, digits, underscores or dashes. Never reuse a Home Assistant API token or include a token in a URL.

| Allowed folders | What the reader can open and search |
| --- | --- |
| `starter` | All 33 Czech cards across 18 subjects |
| `starter-rf` | The 8 advanced RF cards |
| `starter-world` | The other 25 cards |
| `root` | Your original `/share/install_knowledge/feed.json` |
| `science,arts` | Only `science/feed.json` and `arts/feed.json` under `/share/install_knowledge/` |
| `starter-rf,science` | Included RF cards plus your science folder |
| `none` | All article access revoked |

Do not combine `starter` with its subsets. Avoid duplicate folder names. Save and restart after changing accounts, tokens or access. The server rechecks permissions for each feed, search and Home Assistant summary request. Revocation cannot recall copies already downloaded or exported. Losing a phone calls for a new token under the **same ID**. Remove obsolete legacy tokens to prevent reactivation when the account list becomes empty.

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

In Android 0.3.0 or later, expand **Level** beside the skill to inspect the study lists. **Why this card?** shows one reason from the last refresh. The reader might see a general mix (`mix`), a new subject (`discover`), a match to their interests (`interest`), a next step (`advance`), a useful prerequisite (`practice`) or a previously viewed card (`review`). The phone schedules reviews separately. Sync activity, refresh the Home Assistant source and open **Library → For me** to see the order. On Android 0.4.0 you can also use **Refresh articles** in the library. Connecting analytics alone does not reorder an external feed.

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

Run `python -B tests/evaluate_install_knowledge_memory.py` for timed scenarios with the same cards in a single starter folder. For a comparison, pass `--baseline` followed by a trusted copy of the previous release's `ranking.py` with its dependencies alongside it. In the original 1.3.0 test, each of the 24 cards had a turn as the only missed question. After 24 hours it moved from position 24 in 1.2.0 to position 3 in 1.3.0. After five minutes it stayed out of the first five places. In a separate fully visited collection, taking the first suggestion and refreshing every two minutes produced 12 distinct cards in 12 selections. These simulations check behavior. Real retention and usefulness are unmeasured.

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
| 403 | No accessible collection. Check the reader’s folder grants. An account summary also requires at least one accessible card. |
| 404 | Host, mapped port and base URL. Android adds the route. |
| 429 in the panel | Other reports are being prepared. Wait a moment and retry. |
| 503 | Check all granted files, JSON, size limits and free space in the private data directory. If the library cannot be verified, the server withholds the Home Assistant summary. |
| Certificate error | Server name, device clock and fingerprint. Keep TLS verification enabled. |
| Only the demo works | Open the panel from your own Home Assistant login. Both personal sign-in methods require Ingress to supply a valid user ID. Using a reader token does not require saving a link in `ha_user_id`. |
| Token field unavailable | Open Home Assistant over trusted HTTPS or ask the administrator to link your own Home Assistant ID. The Android service certificate alone cannot secure the Home Assistant web page. |
| Linked account unavailable | Verify the ID on your own Ingress sign-in screen. Ask the administrator to check the matching reader, save the options and restart the app. |
| App cannot start | Configure at least one account. Check for duplicate IDs, tokens or Home Assistant user links, invalid folder names and incomplete certificate settings. |
