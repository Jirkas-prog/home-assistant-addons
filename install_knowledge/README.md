# Install Knowledge the APP

**Home Assistant app 1.11.0** · [Android reader 0.11.0](https://github.com/Jirkas-prog/install-knowledge-android) · [Changes](CHANGELOG.md)

## Open Studio

1. Install the app from the [Home Assistant repository](https://github.com/Jirkas-prog/home-assistant-addons), start it and choose **Open Web UI** as a Home Assistant administrator. The Studio opens on **Users**. The Home Assistant login and the reader login are separate.
2. Select **Add user** or **Edit** on a migrated account marked **No password**. Choose a unique name, a password of 12–128 characters and at least one collection. Changes apply immediately. A name can contain spaces and accents. Keep the password in your password manager.
3. On Android select Home Assistant in **Settings**, enter the HTTPS address reachable from the phone (usually `https://homeassistant.local:8765`), then sign in with that reader's name and password. If necessary use the local IP address. Keep the port private on your LAN or VPN.

![Install Knowledge web reader in Home Assistant with sample reading recommendations](https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/install_knowledge.png)

## Switch between Studio and Reader

Choose the reader in the top bar and switch to **Reader**. **Invisible** opens their real recommendations, permitted folders and previous activity. Browsing in this mode cannot save reading events or feedback. To record activity, switch to **Visible**. Reading time, reactions, quiz answers and suggestions then go to the selected account. Verify the name and mode before interacting. Returning to Studio gives you account controls, statistics, the library, ranking explanations, feedback and settings.

**Read** opens sections. Pick a category for a feed limited to that section. **Feed** scrolls through the full personalized list. The envelope opens a single-line suggestion with its original screen and article context. Close to keep the draft, cancel to discard it or send to save it. A submitted title or topic can disclose a private article. Give only trusted people administrator access.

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

[Setup, article format and troubleshooting](DOCS.md)
