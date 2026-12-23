# Changelog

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
