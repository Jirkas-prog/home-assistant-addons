# Changelog

## 1.2.1

- Added English and Czech labels for app settings in Home Assistant.
- Clarify in both languages that custom voice commands currently use Czech. Switching the interface language does not translate saved commands.

## 1.2.0

- Switch between Commands, Teach, History and Backups using the mobile navigation bar. The app remembers your last section on this device.
- Test a saved command with one tap or edit it from a linked device. The test previews the affected lights.
- Find the on-device backup in the main view and expand the JSON, SQLite download or system backup section as needed.

## 1.1.2

- Save a verified database copy directly on Home Assistant. The Backups tab shows its timestamp, size, revision and active record count, and lets you update or download the stored file.

## 1.1.1

- Prepare a SQLite backup in the Backups tab and see its verified file size before saving. The app shows download errors and offers a retry. Large files can be downloaded directly.

## 1.1.0

- Browse and search named lighting records in the app. Edit a record's name, spoken command and the action for each light.
- View the configured devices, their spoken aliases and the commands that use them.
- Export the active records as JSON and review an import before applying it. Home Assistant backups include the database with its saved conversations and revision history.
- Upgrade existing rules and revisions in place. Chat corrections keep a record's name and identity.

## 1.0.1

- Accept both internal OmniRoute API base paths, `/v1` and `/api/v1`, when starting the optional model-assisted parser.

## 1.0.0

- Teach Czech lighting commands through a mobile-friendly chat with Czech and English controls.
- Review the lights affected by each phrase, confirm a draft, or discard it.
- Test saved commands without switching lights and restore a previous rule set from history.
