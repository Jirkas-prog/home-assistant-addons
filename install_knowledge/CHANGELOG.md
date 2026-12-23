# Changelog

## 1.11.0

- Create and switch reading profiles with separate folder roles, weights, pins, learning settings and visit limits.
- Mix available folders by relative weight or keep the existing study interval. Pin folders above the feed and pause topics for 7 or 30 days.
- Check unopened cards and quiz results by folder in the reader and Studio. Count each answered card once.
- Keep existing accounts and folder grants. An older client can update its six settings without deleting saved profiles. Use Android 0.11.0 for the new controls.

## 1.10.1

- Open a folder from a reader’s account or Library and see which readers have direct or inherited access.
- Find shared sources, built-in samples and editable folders in one view. Rename shared sources without changing file paths, grants or article identifiers.
- Create subfolders from the current folder and return to it after editing permissions.
- Use the Folders panel in the web reader and Android 0.10.1 to read a single collection and set its role in the feed.

## 1.10.0

- Organize reader permissions as a tree. Children covered by a parent stay checked and disabled. Removing the parent restores explicit selections.
- Add a private editor for folders, articles and flashcards. Preview CSV, TSV and JSON imports and check for duplicates before saving.
- Set a study interval, folder roles, repeat limits and a daily refresh time per reader. Keep access to the full library and optionally show favorites beyond the limit.
- Apply current access rights and visit totals to scheduled recommendations. Detailed activity expires as before. Per-card counters and favorites persist until history is erased.
- Keep existing accounts and passwords from 1.9.0. Pair this update with Android 0.10.0.

## 1.9.0

- Open Studio as a Home Assistant administrator. Add and remove users, reset passwords and change folder permissions without restarting the app.
- Switch to a reader's real feed. The default Invisible mode blocks activity and suggestions on the server. Visible mode records them for the selected reader.
- Sign in with Android 0.9.0 using a name and password over HTTPS with SCRAM-SHA-256-PLUS. Pairing codes and old tokens retire with this update.
- Back up first. After migration, set an initial password for each existing reader in Studio. Keep the legacy configuration only until you have verified the imported accounts.
- Includes the feedback features described below.

## 1.8.0

- Send a one-line suggestion from the envelope beside Search, from an article or from a quiz. Closing the form keeps the draft during the session. Cancel discards it. A failed submission can be retried.
- Store suggestions separately for each reader. Android 0.8.0 and the web reader can send them even when phone activity measurement is paused.
- Add authenticated submission and retrieval through `/v1/feedback`. The account can retrieve its own suggestions for accessible articles. Reading history export, erasure and expiry leave suggestions intact.

## 1.7.1

- After revealing a quiz answer, choose **I got it wrong** on the left or **I got it right** on the right. The buttons stay side by side on narrow screens. Both choices keep the existing review schedule rules and event format.
- When the collection refreshes, the reader drops cards that no longer belong to the open section. It keeps the other cards in that selection.

## 1.7.0

- The web reader now opens on **Read**. Browse rows by subject or interest, expand a row with **See all** and open a card to read that section. Browsing covers leaves cards unread.
- **Feed**, the second tab, opens the full ranked collection and keeps its position while you explore a section. Swipe vertically, use the mouse wheel or press the arrow keys to advance one card at a time.
- Expanded the starter collection to 33 Czech cards across 18 subjects, with eight advanced RF cards and 25 other articles. The same starter collection and navigation are available in Android 0.7.0.

## 1.6.1

- Added **Feed** as the second tab in the reader. Switch between vertical scrolling and **Read** on the same card without adding a visit or losing the reading position.
- Record Feed tab selections in the account's menu statistics.

## 1.6.0

- Added an Ingress reader with vertical swiping, mouse wheel and keyboard navigation. Linked users can start reading directly from the sign-in screen. Personal reader tokens also work over HTTPS.
- The web reader uses the account's ranked feed, permitted folders and SQLite history. Reactions, reading time, holds and quiz outcomes appear in the dashboard. The demo remains isolated.
- Restores the most recent card and reactions from retained history. Unsaved events remain in memory. A failed upload can be retried without double counting.
- Kept the Android API, accounts, folder grants and existing port settings unchanged.

## 1.5.0

- Redesigned the Home Assistant panel with three locally selectable appearances, Studio, Desk and Dock. The panel and the Android app use the new two-tone swallow icon.
- All visual assets ship with the add-on. No remote fonts, image requests or new account permissions are required.

## 1.4.1

- Fixed a discrepancy after folder access changed. The Android request `GET /v1/summary?scope=account` could still count the reader’s own activity on removed cards that the Ingress dashboard already excluded. The summary now uses current card permissions for article totals, sessions and days, and filters topic choices against the current library.
- Kept other source summaries and offline uploads unchanged. Export and deletion still cover the reader’s entire retained history across sources and devices, including events for removed cards.
- Refreshed the Ingress sign-in options on return and after an authentication error so changes to the Home Assistant user link take effect in the panel.

## 1.4.0

- Added an optional read-only dashboard through Home Assistant Ingress. The demo uses the bundled starter cards without a reader login, private data or reading history writes.
- Added an optional `ha_user_id` link for one Home Assistant user per reader. Each Home Assistant ID can be used once. Reader tokens also work in a secure browser context through an in-memory session lasting up to 15 minutes.
- Added a progress report for accessible cards, folder and tag coverage, suggestions for missing prerequisites, and a preview of up to eight recommendations with reasons and the count of intervals used by the recall model.
- Added Android connection instructions and the TLS certificate fingerprint. Account and folder management remain in the app options. The Android API, host port, event format and database schema are unchanged.

## 1.3.0

- Learn recall timing for each reader and subject from spaced answers in the permitted collection. Merge rapid corrections and leave the phone's review dates intact.
- Mix due practice into the first 60 recommendations, reserving at least five places in six for fresh material while it lasts. Rotate older visits once the reader finishes the collection.
- Allow a previously viewed prerequisite to return after a later miss. Suppress automatic reviews of articles marked unhelpful.
- Give recent ratings more influence while retaining the full weight of active hearts. Keep all existing identifiers, database tables and API fields.

## 1.2.0

- Added optional study information to version 1 feeds. Each card can describe its difficulty, skill, key concepts, prerequisites and alternative names.
- Extended permission-scoped search to concepts, prerequisites and aliases.
- Separated interest from familiarity. A familiar card with no added value no longer counts as a negative interest signal. An active heart takes priority over a thumb for interest.
- Used up to three recent self-assessed recall attempts per card to suggest a next step or a prerequisite to practise. Reading duration has no effect on ranking.
- Put unseen cards first, favoured prerequisites available in the reader’s own folders and reduced repetition across the first 60 positions. Every fourth position favours less represented subjects.
- Added a reason for each recommendation. Android 0.3.0 displays it in the card detail. Android 0.2.0 still reads the ordered feed.
- Kept account IDs, article identity and the event format compatible with 1.1.0. Existing version 1 feeds can omit study information.

## 1.1.0

- Each authenticated account has its own reading history in the add-on’s private SQLite database. Phones signed in to the same account share that history.
- Offline batches use unique event IDs to avoid duplicates on retry. The server keeps up to 50,000 events per account for up to 90 days.
- Added summaries, paginated export and account-wide history deletion.
- Search uses only the articles available in the authenticated feed. It ignores case and diacritics and returns up to 50 results.
- An included starter feed lets a new installation run without writing to the shared folder.

## 1.0.0

- Introduced the private HTTPS feed for Android.
- Added automatic certificate generation and fingerprint pairing, with support for custom certificates.
- Added bearer authentication, feed validation and conditional requests with ETags.
