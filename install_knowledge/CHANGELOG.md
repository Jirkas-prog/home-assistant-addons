# Changelog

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
