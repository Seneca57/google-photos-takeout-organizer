# Changelog

All notable changes to **Google Photos Takeout Organizer** are documented here.

## [1.0.0] - 2026-12-09

### Added
- **Single-Screen Light-Mode Dashboard (PySide6):** Bold color-coded gradient cards for Sections 1–6 with crisp high-contrast status indicators.
- **Read-Only Source Protection:** Strictly copy-only processing; original Google Photos Takeout files are never modified, moved, or deleted.
- **Multi-Tier Google Takeout JSON Matcher:**
  - Supports standard `.json`, `.supplemental-metadata.json`, truncated suffixes (`.supplemental-metadat.json`, `.suppl.json`, ~46–51 char filename truncation).
  - Handles numbered duplicates accurately (`IMG_1234(1).jpg` -> `IMG_1234.jpg(1).json`).
  - Falls back to base JSON for `-edited` variants and ignores album `metadata.json`.
- **Bundled ExifTool 13.66 Metadata Embedding:**
  - Selective checkboxes for Date/Time Taken (+ Windows OS Created & Modified timestamps via Win32 `SetFileTime`), GPS Coordinates (ignoring `0.0, 0.0` null coordinates), Description/Caption (multi-line & Unicode safe), People/Face Tags, and Original Filename.
  - Persistent `-stay_open True` batch mode supporting `.jpg`, `.jpeg`, `.png`, `.heic`, `.webp`, `.gif`, `.mp4`, `.mov`, and `.mkv`.
- **Destination Folder Hierarchy & Custom `{Filename}` Builder:**
  - Preset templates + custom token pattern (`{YYYY}`, `{MM}`, `{DD}`, `{MonthName}`, `{Album}`, `{Filename}.{ext}`) with Live Path Preview from a real sample file.
  - Dedicated **Define `{Filename}`** dialog supporting fixed prefix/suffix letters, optional date stamp, optional original stem, and configurable `X`-digit sequential numbering (per-folder or global counter).
- **Safe Run Scopes & Activity Log:** Single File Test, 10-File Sample Test (across subfolders), Full Hierarchy Run (unmatched copied via internal EXIF/file modified date as `Copied (No JSON)`), non-overwriting collisions, live progress bar, filterable log table, and CSV export.
- **Settings Menu & Live Font Scaling:** Adjust UI font size (`11–22px`) with presets & keyboard shortcuts (`Ctrl+,`, `Ctrl+=`/`Ctrl+-`/`Ctrl+0`), Local/UTC timezone, extension casing, collision suffix style, and persistent `QSettings`.
- **One-Page Visual Quick-Start Manual:** Print-ready US Letter PDF (`docs/USER_MANUAL.pdf`) with annotated screenshot and callouts (`A`–`H`).
