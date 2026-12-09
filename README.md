# Google Photos Takeout Organizer

[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%2010%2F11%20(64--bit)-0078D4?style=flat-square&logo=windows)](https://github.com/Seneca57/google-photos-takeout-organizer/releases/latest)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-059669?style=flat-square)](LICENSE)
[![Download Release](https://img.shields.io/github/v/release/Seneca57/google-photos-takeout-organizer?label=Download&style=flat-square&color=1D4ED8)](https://github.com/Seneca57/google-photos-takeout-organizer/releases/latest)

A standalone, bright, color-coded Windows desktop application (Python + PySide6 + bundled ExifTool) that parses **Google Photos Takeout** exports, embeds `.json` sidecar metadata directly into copies of your photos and videos, and organizes them into a customizable folder and filename hierarchy — **strictly read-only on your original Takeout files** (e.g.: MyPhotos\2008\02\DAD-2008-02-001.JPG, where MYPHOTOS can be any direction to place that \YEAR\MONTH hierarchy into, and DAD is any text you want in front of data and numbering info.

I created this because my Google space was running out and I want all my photos organized on a local drive (backed up) where I've tagged people, events and location using Photoshop Elements.  It supports a **custom naming convention** for the destination files with **auto-numbering**.  The one page manual has a screenshot and callouts to make you an expert in 2 minutes!

---

## One-Click Download (No Python or ExifTool Setup Required)

Grab the ready-to-run portable Windows executable and 1-page Quick-Start PDF Manual directly from the **[Latest GitHub Release (v1.0.0)](https://github.com/Seneca57/google-photos-takeout-organizer/releases/latest)**:

- **`TakeoutPhotosOrganizer.exe`** — Portable single-file Windows desktop app with ExifTool bundled inside. Double-click to launch; no installation or CLI setup needed.
- **`TakeoutPhotosOrganizer_Manual.pdf`** — Print-ready 1-page visual Quick-Start Manual with annotated screenshot and callouts (`A`–`H`). *(Also available directly in [`docs/USER_MANUAL.pdf`](docs/USER_MANUAL.pdf)).*

![Google Photos Takeout Organizer Dashboard](docs/app_screenshot_raw.png)

---

## What It Does

Google Photos Takeout strips or separates important photo metadata (original capture timestamps, GPS coordinates, captions, people tags) into companion `.json` sidecar files with notoriously quirky truncated filenames. **Google Photos Takeout Organizer** solves this cleanly in a single-screen dashboard:

1. **Read-Only Source Protection (Section 1):** Recursively scans your extracted Takeout folder without ever altering, moving, or deleting source files. Every photo/video is copied to your chosen Output Root Directory first.
2. **Selective Metadata Embedding (Section 2):** Choose exactly which JSON fields to write via bundled ExifTool:
   - **Date / Time Taken** *(default: on)* — `photoTakenTime` -> EXIF `DateTimeOriginal`, `CreateDate`, `ModifyDate`, QuickTime keys for `.mp4`/`.mov`, plus Windows OS **Created** & **Modified** file timestamps.
   - **GPS Coordinates** *(default: on)* — `geoData` / `geoDataExif` -> EXIF & XMP GPS Latitude/Longitude/Altitude (automatically ignores Google's `0.0, 0.0` null coordinates).
   - **Description / Caption** *(default: on)* — `description` -> EXIF `ImageDescription`, IPTC `Caption-Abstract`, XMP `Description` (multi-line & Unicode safe).
   - **People / Face Tags** *(default: off)* — `people` -> XMP `PersonInImage` and IPTC `Keywords`.
   - **Original Filename** *(default: off)* — `title` -> XMP `PreservedFileName` and `Title`.
3. **Destination Folder Hierarchy & Custom `{Filename}` Builder (Section 3):**
   - Preset templates + editable custom token pattern supporting `{YYYY}`, `{MM}`, `{DD}`, `{MonthName}`, `{Album}`, and `{Filename}.{ext}` (default: `{YYYY}\{MM}\{Filename}.{ext}`).
   - Click **`Define {Filename}...`** (`Ctrl+Shift+F`) to open a dedicated naming dialog supporting fixed prefix/suffix letters, optional date stamp, optional original stem, and configurable `X`-digit sequential numbering (`1`–`8` digits, custom start number, per-folder reset or global continuous counter).
   - **Live Path Preview** renders the exact output path using a real sample file from your Takeout folder.
4. **Safe Test-First Run Scopes (Section 4):**
   - **Single File Test** — Processes 1 matched media + JSON pair.
   - **10-File Sample Test** — Processes 10 matched pairs distributed across subfolders.
   - **Full Hierarchy Run** — Processes all discovered media files (unmatched files are copied using internal EXIF date or file modified date fallback and logged as `Copied (No JSON)`).
5. **Pre-Run Summary, Real-Time Log & CSV Export (Sections 5 & 6):**
   - Live summary strip showing all active settings, **Scan Input Folder** counts (Total / Matched / Unmatched), **Start Run**, **Cancel**, and **Open Output Folder**.
   - Filterable activity log (`Status`, `Source File`, `Matched JSON`, `Destination Path`, `Details / Errors`) with one-click **Export CSV**.
6. **Settings Menu & Live Font Scaling (`Ctrl+,`):**
   - Scale the entire interface from `11px` to `22px` via slider, quick presets, **Settings -> Quick Font Size**, or keyboard shortcuts (`Ctrl+=` / `Ctrl+-` / `Ctrl+0`).
   - Configure Local vs. UTC timezone, extension casing (`keep`, `.jpg`, `.JPG`), collision suffix style (`_1`, `-1`, ` (1)`), auto-scrolling log, and remembered folder paths.

---

## System Requirements

| Mode | Requirements |
|---|---|
| **Portable `.exe` (Recommended)** | Windows 10 or Windows 11 (64-bit). No Python, Perl, or ExifTool installation required. |
| **Running / Building from Source** | Windows 10/11 (64-bit), Python 3.12+ (or [`uv`](https://docs.astral.sh/uv/)), internet access once to fetch standalone ExifTool. |

### Supported Media Formats & Google Takeout Quirks

- **Formats:** `.jpg`, `.jpeg`, `.png`, `.heic`, `.webp`, `.gif`, `.mp4`, `.mov`, `.mkv` *(MKV containers are read-only in ExifTool, so copies receive updated OS timestamps cleanly without errors).*
- **Smart JSON Matching:**
  - Standard `filename.ext.json` and modern `filename.ext.supplemental-metadata.json`.
  - Truncated suffixes (`.supplemental-metadat.json`, `.suppl.json`, and ~46–51 character filename truncation).
  - Numbered duplicates: `IMG_1234(1).jpg` accurately matches `IMG_1234.jpg(1).json` (and supplemental/truncated variants).
  - `-edited` variant fallback and automatic exclusion of album-level `metadata.json`.
  - Non-overwriting collision resolution (`_1`, `_2`, etc.) in the output directory.

---

## How to Use the Application & PDF Manual

Open the 1-page illustrated **[User Manual PDF (`docs/USER_MANUAL.pdf`)](docs/USER_MANUAL.pdf)** alongside the app for visual callouts (`A`–`H`) of every control:

1. **Extract** your Google Photos Takeout `.zip` archive(s) to a local folder.
2. **Launch** `TakeoutPhotosOrganizer.exe` and select your **Takeout Input Root** and a separate **Output Root Directory** (Section 1).
3. **Review** metadata checkboxes (Section 2), folder hierarchy template, and optional **`Define {Filename}...`** rule (Section 3). Check the **Live Path Preview** to confirm folder depth and naming.
4. **Click `Scan Input Folder`** to inspect matched vs. unmatched media counts.
5. **Run a quick test first** (`Single File Test` or `10-File Sample Test`), click **`Open Output Folder`** to inspect the results, then switch to **`Full Hierarchy Run`** and click **`Start Run`**.

### Keyboard Shortcuts

| Action | Shortcut |
|---|---|
| Open Settings & Font Size | `Ctrl+,` |
| Define `{Filename}` Rule | `Ctrl+Shift+F` |
| Increase / Decrease / Reset Font Size | `Ctrl+=` / `Ctrl+-` / `Ctrl+0` |

---

## Running & Building from Source

```powershell
# 1. Clone the repository
git clone https://github.com/Seneca57/google-photos-takeout-organizer.git
cd google-photos-takeout-organizer

# 2. Install Python 3.12 dependencies with uv
uv sync --python 3.12 --extra dev

# 3. Download & bundle standalone Windows ExifTool into vendor/exiftool/
uv run python scripts/fetch_exiftool.py

# 4. Run the desktop app
uv run takeout-organizer

# 5. Run the unit, end-to-end ExifTool, and UI test suite
uv run pytest -v
```

### Build the Portable Windows `.exe` & One-Page PDF Manual

```powershell
# Build dist\TakeoutPhotosOrganizer.exe with ExifTool bundled inside
.\build.ps1

# Regenerate docs\USER_MANUAL.pdf, docs\USER_MANUAL.html, and preview PNGs
uv run python scripts/build_manual.py --capture
```

---

## Project Architecture

```text
src/takeout_organizer/
├── app.py               # Application entry point
├── models.py            # Dataclasses, enums, presets, and configuration models
├── json_matcher.py      # Recursive Takeout scanner, multi-tier JSON matcher, and parser
├── metadata_writer.py   # ExifTool auto-locator, persistent stay_open runner, Win32 SetFileTime
├── file_organizer.py    # Hierarchy template engine, custom filename numbering, safe copy pipeline
└── ui/
    ├── theme.py         # Bold gradient light-mode QSS stylesheet with dynamic font scaling
    ├── widgets.py       # Section cards, summary strip, and filterable log table model
    ├── dialogs.py       # Settings dialog and Define {Filename} dialog
    ├── worker.py        # Non-blocking QThread scan & run workers with cancellation
    └── main_window.py   # Single-screen configuration dashboard
scripts/
├── fetch_exiftool.py    # Downloads & extracts official 64-bit Windows ExifTool
└── build_manual.py      # Generates the 1-page annotated HTML, PNG, and PDF user manual
docs/
└── USER_MANUAL.pdf      # Print-ready 1-page Quick-Start Manual with callouts
tests/                   # Unit, end-to-end ExifTool, and PySide6 UI tests
```

## License

Released under the [MIT License](LICENSE). Bundled ExifTool is created by Phil Harvey and distributed under its own Artistic/GPL license.
