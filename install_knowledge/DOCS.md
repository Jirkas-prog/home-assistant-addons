# Install Knowledge the APP

**Home Assistant app 1.11.0** · [Android reader 0.11.0](https://github.com/Jirkas-prog/install-knowledge-android) · [Changes](CHANGELOG.md)

## Open Studio

1. Install the app from the [Home Assistant repository](https://github.com/Jirkas-prog/home-assistant-addons), start it and choose **Open Web UI** as a Home Assistant administrator. The Studio opens on **Users**. The Home Assistant login and the reader login are separate.
2. Select **Add user** or **Edit** on a migrated account marked **No password**. Choose a unique name, a password of 12–128 characters and at least one collection. Changes apply immediately. A name can contain spaces and accents. Keep the password in your password manager.
3. On Android select Home Assistant in **Settings**, enter the HTTPS address reachable from the phone (usually `https://homeassistant.local:8765`), then sign in with that reader's name and password. If necessary use the local IP address. Keep the port private on your LAN or VPN.

## Switch between Studio and Reader

Choose the reader in the top bar and switch to **Reader**. **Invisible** opens their real recommendations, permitted folders and previous activity. Browsing in this mode cannot save reading events or feedback. To record activity, switch to **Visible**. Reading time, reactions, quiz answers and suggestions then go to the selected account. Verify the name and mode before interacting. Returning to Studio gives you account controls, statistics, the library, ranking explanations, feedback and settings.

**Read** opens sections. Pick a category for a feed limited to that section. **Feed** scrolls through the full personalized list. The envelope opens a single-line suggestion with its original screen and article context. Close to keep the draft, cancel to discard it or send to save it. A submitted title or topic can disclose a private article. Give only trusted people administrator access.

After revealing a quiz answer, choose **I got it wrong** on the left or **I got it right** on the right. The reading overview shows the **Correct answer rate** and both counts. For example, **Correct 7 · Incorrect 3** means 70% of ten attempts were correct. Before the first attempt, a dash replaces the percentage and both counts are zero.

## Manage folders and access

Open **Folders** or click a folder on a reader’s account. Search by name, parent or source ID. From an editable folder, choose **Subfolder** to create a child. Expand **Readers with access** and choose a reader to edit the relevant permission. An inherited permission points to the parent that grants it.

Use **Rename** to give a shared source or sample a name for everyone. Choose **Restore default name** and save to undo it. Studio keeps the source file, folder ID and reading history intact. Android readers see the new label after refreshing unless they have chosen a personal name on that phone.

## Write and import cards

Studio stores new folders and their articles privately in `/data/accounts.sqlite3`. The built-in collections and shared JSON files stay read-only. Add a folder, choose regular articles or study cards and optionally choose a parent. In a user’s folder list a checked parent grants access to all descendants, including future children. Inherited boxes are checked and disabled. Clearing the parent restores separately selected descendants. A child grant alone gives no access to a sibling.

For a new study card enter a question and an answer. For a regular post add a topic, title, summary, body, question and answer. You may attach up to five HTTPS sources. Use the existing card editor for corrections so the card keeps its identity. Move, rename and delete only your own folders. Only an empty, unassigned folder without children can be removed.

Use **Import** in a study folder to select a file or paste UTF-8 text. From NotebookLM, [download the flashcards as CSV](https://support.google.com/gemininotebook/answer/16958963?hl=en-GB). Other tools can export CSV or tab-separated text. Put the question first and the answer second. An optional first row such as `Question,Answer` or `Front,Back` is supported. Quote commas and multiline fields in CSV. Review the preview and duplicate count, then confirm. A conflicting question or a change to the destination requires a new preview. The input limit is 2 MiB and 1,000 cards. The final phone feed has a separate 4 MiB limit.

For AI-assisted drafting, prepare a prompt with the desired topic, level and count. Copy the prompt into your chosen chat. Check citations and answers before importing the generated JSON. The app does not send your materials or credentials to an external model. A minimal study deck looks like this.

```json
{"version":1,"articles":[{"question":"What unit measures frequency?","answer":"Hertz (Hz)."}]}
```

## Reading profiles, weights and progress

1. In Android, go to **Feed → Folders → Profiles → Create from selection**. Name the copy, for example “Exam prep”. Keep up to 12 profiles including Default. Each remembers its own selection, pins, learning preferences and view limit. Save and switch profiles above the feed.
2. In **Selection**, choose **By weight**. Type a value from 0 to 100 or use the slider. The percentage shows the relative share. Weights of 4, 3, 2 and 1 give the same distribution as 40, 30, 20 and 10. With enough eligible cards, the first ten include four, three, two and one respectively. Other folders take over as each runs out. A weight of zero excludes the folder from suggestions. Study folders participate only with learning on. Select **Intervals** for a fixed number of articles between lessons.
3. Pin up to eight folders above the feed. A pin opens a folder manually, even if skipped. It leaves the automatic selection unchanged.
4. In **Topics**, pause a topic for 7 or 30 days or resume it early. Pauses and the daily refresh time apply across a reader’s profiles for that source. Paused topics remain available in the library.
5. In **Progress**, see unopened cards and quiz accuracy by folder. Each answered card counts once, using its latest answer on this device. If missing, the reader uses the last answer recorded by Home Assistant in the past 90 days.

When reading from Home Assistant, save profiles to the reader account. Refresh the phone after changes in Studio. With other sources, preferences stay on the phone.

In Studio, select a reader and open their feed settings. Saving the administrator form updates that account even while invisible preview is selected. The invisible reader itself is read-only. Studio reports the latest server answer for each card over the past 90 days.

## Feed and learning

In **Settings → Feed and learning**, assign each available folder to **Fun**, **Study** or **Skip**. Enable study and choose 1–50 regular posts before each lesson. For example, 3 gives three articles, one question, then three more articles. A study-only selection works on its own. If the study deck runs out, regular reading continues. Unused lessons remain accessible in the library. On study cards, reveal the answer when ready and grade it yourself.

Choose **Unlimited** or a maximum of 1–100 visits per card. This is a cumulative limit. Opening a card manually also counts, browsing a shelf does not. Raising 1 to 2 lets a once-opened card return. Favorites can be exempt. The limit controls spontaneous recommendations, so you can still find the card yourself. With measurement off the server cannot count unsent visits. The phone can apply its own local history.

With Home Assistant as the source, the server prepares a separate order for each account at a configurable local time (03:00 by default). Changing settings or asking Studio to recalculate takes effect immediately. Refresh the phone to get the latest choices. Time zone, next run and the last calculation belong to that reader’s server profile. The initial counter uses only visits still present during the upgrade. Totals and the last favorite choice survive expiry of individual events. Clearing server history clears them and invalidates the learned order.

## Accounts, migration and access

Existing 1.9.0 accounts, passwords and permissions carry over. Back up before upgrading. When upgrading a legacy token-based installation, check the imported accounts and set their first passwords in Studio.

Account data lives in `/data/accounts.sqlite3`. Legacy import fields are ignored after initialization and can be cleared after verification. Manage readers only in Studio. Renaming a reader retains their history. Resetting a password or removing access revokes the relevant sessions. Removing an account does not transfer its history or suggestions to a new account with the same name. To suspend a reader, clear their folder selection. Offline copies may remain on disconnected phones until they reconnect.

The bundled collections are `starter` (all), `starter-rf` and `starter-world`. Select either the complete set or its parts. A shared `/share/install_knowledge/feed.json` appears as `root`. Additional folders are discovered by their own `feed.json`. Grants control ranking, reader access, search and article-specific summaries. Studio lists up to 100 recent accessible suggestions for the selected reader.

## Add your own articles

Create a folder such as `/share/install_knowledge/science`. Save `feed.json` there and grant `science` to selected accounts. In Windows, the corresponding share is usually `\\homeassistant.local\share\install_knowledge\science\feed.json`. Set separate permissions on the share. The server reads it without modifying it. A mounted share should contain regular files and directories. Symbolic links are refused.

Use the bundled [default-feed.json](default-feed.json) as a format example. Each UTF-8 document has `version` 1 and an `articles` array. Every article needs a stable identifier, topic, title, summary, body, question, answer and one to five HTTPS sources with titles. A card may include up to 12 short printable tags, each up to 48 characters. Keep IDs unique within each folder.

**Article and question identity.** A card has one question. Previous attempts and review dates are associated with the card ID. Retain the ID for corrections, improved wording and updated labels. Issue a new ID when the article teaches a different concept or asks a substantially different question. The source folder identifier contributes to a card’s identity. Changing a display name leaves it intact. The three starter options share the same ID namespace.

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

## Security and troubleshooting

Android uses HTTPS and SCRAM-SHA-256-PLUS bound to the server certificate. The password stays on the device. Each login uses a fresh proof and verifies the server's reply. The resulting device session is revocable and expires after 30 days. The service processes content and analytics to personalize recommendations.

Studio derives the verifier in the browser and encrypts it for the app. **Open Home Assistant over trusted HTTPS.** With plain HTTP, an active attacker could replace the page or the public key. Keep the separate HTTPS service on port 8765 private on your LAN or VPN. The app creates its own certificate by default. To use your own, set both PEM filenames under `/ssl`, for example `fullchain.pem` for `certfile` and `privkey.pem` for `keyfile`. Check the address and sign in again if that certificate changes.

If Studio is unavailable, check your administrator role and use **Open Web UI** in Home Assistant. For phone sign-in errors, check the reader's name, password and folder permissions. After repeated attempts, wait a minute. Check the folder list and the validity of each feed file if articles are missing. Check the selected name and **Visible** mode before recording activity.
