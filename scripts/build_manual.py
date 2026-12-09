"""Generate a self-contained one-page HTML manual and print-ready US Letter PDF."""

from __future__ import annotations

import base64
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = PROJECT_ROOT / "docs"
RAW_SCREENSHOT = DOCS_DIR / "app_screenshot_raw.png"
OUT_HTML = DOCS_DIR / "USER_MANUAL.html"
OUT_PDF = DOCS_DIR / "USER_MANUAL.pdf"

EDGE_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]


def _svg_callout(
    letter: str,
    bx: int,
    by: int,
    tx: int,
    ty: int,
    r: int = 22,
) -> str:
    """Render a crisp high-contrast crimson callout circle with white halo + leader line."""
    return f"""
    <g>
      <line x1="{bx}" y1="{by}" x2="{tx}" y2="{ty}" stroke="#FFFFFF" stroke-width="7" stroke-linecap="round"/>
      <line x1="{bx}" y1="{by}" x2="{tx}" y2="{ty}" stroke="#DC2626" stroke-width="3.5" stroke-linecap="round"/>
      <circle cx="{tx}" cy="{ty}" r="7" fill="#DC2626" stroke="#FFFFFF" stroke-width="3"/>
      <circle cx="{bx}" cy="{by}" r="{r + 3}" fill="#FFFFFF" opacity="0.96"/>
      <circle cx="{bx}" cy="{by}" r="{r}" fill="#DC2626" stroke="#991B1B" stroke-width="2.5"/>
      <text x="{bx}" y="{by + 8}" text-anchor="middle" fill="#FFFFFF"
            font-family="Segoe UI, Arial, sans-serif" font-size="23" font-weight="800">{letter}</text>
    </g>
    """


def build_html() -> str:
    b64_img = base64.b64encode(RAW_SCREENSHOT.read_bytes()).decode("ascii")

    # ViewBox matches app_screenshot_raw.png exactly: 1400 x 1185
    callouts_svg = "\n".join(
        [
            # A: Settings button & top menu
            _svg_callout("A", 1180, 22, 1292, 56),
            # B: Source/Dest & Read-Only Lock
            _svg_callout("B", 385, 368, 250, 314),
            # C: Metadata Embedding Checkboxes (placed in open bottom-right of Card 2)
            _svg_callout("C", 1345, 346, 1180, 286),
            # D: Define {Filename}... button
            _svg_callout("D", 686, 498, 636, 456),
            # E: Live Path Preview (placed in open white space right of preview path)
            _svg_callout("E", 610, 635, 420, 635),
            # F: Run Scope Selector (placed cleanly below tip text on right)
            _svg_callout("F", 1345, 638, 1275, 562),
            # G: Scan & Start Run buttons
            _svg_callout("G", 805, 800, 862, 800),
            # H: Filter, Activity Log & Export CSV
            _svg_callout("H", 1345, 1020, 1300, 948),
        ]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Google Photos Takeout Organizer — One-Page User Manual</title>
<style>
  @page {{
    size: letter portrait;
    margin: 0.25in;
  }}
  * {{
    box-sizing: border-box;
    margin: 0;
    padding: 0;
    -webkit-print-color-adjust: exact !important;
    print-color-adjust: exact !important;
  }}
  body {{
    font-family: "Segoe UI Variable", "Segoe UI", Arial, sans-serif;
    color: #0F172A;
    background: #FFFFFF;
    width: 8.0in;
    margin: 0 auto;
    font-size: 8.8pt;
    line-height: 1.24;
  }}
  .page {{
    display: flex;
    flex-direction: column;
    gap: 6pt;
    height: 10.45in;
    overflow: hidden;
  }}

  /* Header Banner */
  .header {{
    background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 62%, #0F766E 100%);
    color: #FFFFFF;
    border-radius: 8px;
    padding: 7pt 12pt;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }}
  .header h1 {{
    font-size: 13pt;
    font-weight: 800;
    letter-spacing: -0.2px;
  }}
  .header .sub {{
    font-size: 8pt;
    color: #CBD5E1;
    margin-top: 1.5pt;
  }}
  .header-badges {{
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    gap: 2.5pt;
  }}
  .pill {{
    background: rgba(255, 255, 255, 0.16);
    border: 1px solid rgba(255, 255, 255, 0.35);
    border-radius: 99px;
    padding: 1.5pt 7.5pt;
    font-size: 7.3pt;
    font-weight: 700;
    color: #FFFFFF;
    white-space: nowrap;
  }}
  .pill-safe {{
    background: #059669;
    border-color: #6EE7B7;
  }}

  /* Annotated Screenshot Hero */
  .hero-wrap {{
    background: #F1F5F9;
    border: 1.5px solid #94A3B8;
    border-radius: 8px;
    padding: 4pt;
    text-align: center;
  }}
  .hero-svg {{
    width: 100%;
    height: auto;
    max-height: 4.72in;
    display: block;
    margin: 0 auto;
    border-radius: 4px;
  }}

  /* Callout Legend Grid */
  .legend-title {{
    font-size: 8.2pt;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    color: #1E293B;
    margin-bottom: -2pt;
  }}
  .callouts-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 4.5pt 7pt;
  }}
  .callout-card {{
    display: flex;
    align-items: flex-start;
    gap: 6pt;
    background: #F8FAFC;
    border: 1px solid #CBD5E1;
    border-left: 3.5px solid #DC2626;
    border-radius: 5.5px;
    padding: 3.8pt 6pt;
  }}
  .c-badge {{
    flex: 0 0 15.5pt;
    height: 15.5pt;
    border-radius: 50%;
    background: #DC2626;
    color: #FFFFFF;
    font-size: 8.2pt;
    font-weight: 800;
    display: flex;
    align-items: center;
    justify-content: center;
    margin-top: 1pt;
  }}
  .c-body strong {{
    font-size: 8.2pt;
    color: #0F172A;
    display: block;
    margin-bottom: 0.5pt;
  }}
  .c-body p {{
    font-size: 7.45pt;
    color: #334155;
    line-height: 1.22;
  }}
  code {{
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 7.3pt;
    background: #E2E8F0;
    color: #0F172A;
    padding: 0.5pt 2.5pt;
    border-radius: 3px;
  }}

  /* Bottom 3-Column Quick Reference Strip */
  .bottom-grid {{
    display: grid;
    grid-template-columns: 1.15fr 1.25fr 0.85fr;
    gap: 7pt;
    margin-top: auto;
  }}
  .info-box {{
    border-radius: 7px;
    padding: 5.5pt 7.5pt;
    border: 1.2px solid #94A3B8;
  }}
  .box-steps {{
    background: #EFF6FF;
    border-color: #3B82F6;
  }}
  .box-quirks {{
    background: #ECFDF5;
    border-color: #10B981;
  }}
  .box-keys {{
    background: #FEFCE8;
    border-color: #D97706;
  }}
  .info-box h3 {{
    font-size: 8.1pt;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.4px;
    margin-bottom: 3pt;
    color: #0F172A;
  }}
  .info-box ol, .info-box ul {{
    margin-left: 11pt;
    font-size: 7.5pt;
    color: #1E293B;
    line-height: 1.28;
  }}
  .info-box li {{
    margin-bottom: 1.5pt;
  }}
  .shortcut-row {{
    display: flex;
    justify-content: space-between;
    font-size: 7.5pt;
    margin-bottom: 2pt;
    color: #1E293B;
  }}
  kbd {{
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 7.1pt;
    font-weight: 700;
    background: #FFFFFF;
    border: 1px solid #B45309;
    border-radius: 3px;
    padding: 0.5pt 3.5pt;
    color: #92400E;
  }}
</style>
</head>
<body>
<div class="page">

  <div class="header">
    <div>
      <h1>Google Photos Takeout Organizer &mdash; Quick-Start Manual</h1>
      <div class="sub">Embed Takeout JSON sidecar metadata into media copies &amp; organize into custom folders and filenames</div>
    </div>
    <div class="header-badges">
      <span class="pill pill-safe">&#128274; Read-Only Source Guarantee</span>
      <span class="pill">Windows Portable EXE &middot; Bundled ExifTool 13.66</span>
    </div>
  </div>

  <div class="hero-wrap">
    <svg class="hero-svg" viewBox="0 0 1400 1185" xmlns="http://www.w3.org/2000/svg">
      <image href="data:image/png;base64,{b64_img}" x="0" y="0" width="1400" height="1185"/>
      {callouts_svg}
    </svg>
  </div>

  <div class="legend-title">Interface Callouts &amp; Controls</div>
  <div class="callouts-grid">
    <div class="callout-card">
      <div class="c-badge">A</div>
      <div class="c-body">
        <strong>Settings Menu &amp; Live Font Scaling</strong>
        <p>Adjust UI font size (<code>11&ndash;22px</code>) via the <b>Settings</b> button, <b>Settings &rarr; Quick Font Size</b>, or presets. Also configures Local/UTC timezone, extension case, collision suffix, and saved paths.</p>
      </div>
    </div>
    <div class="callout-card">
      <div class="c-badge">B</div>
      <div class="c-body">
        <strong>Source, Output &amp; Read-Only Source Lock (Section 1)</strong>
        <p>Pick your extracted Takeout root (scanned recursively) and a separate Output folder. Source files are strictly copied first and <b>never modified or deleted</b>.</p>
      </div>
    </div>
    <div class="callout-card">
      <div class="c-badge">C</div>
      <div class="c-body">
        <strong>Metadata Embedding Selector (Section 2)</strong>
        <p>Choose which JSON fields to write: <b>Date/Time</b> (+ OS Created/Modified timestamps), <b>GPS</b> (ignores <code>0.0, 0.0</code>), <b>Description</b>, optional <b>People</b> tags, and <b>Original Filename</b>.</p>
      </div>
    </div>
    <div class="callout-card">
      <div class="c-badge">D</div>
      <div class="c-body">
        <strong>Define <code>{{Filename}}</code> Dialog (Section 3)</strong>
        <p>Keep original names or open the 2nd dialog to build custom names with fixed prefix/suffix letters, optional date stamp, and <code>X</code>-digit numbering (per-folder or global counter).</p>
      </div>
    </div>
    <div class="callout-card">
      <div class="c-badge">E</div>
      <div class="c-body">
        <strong>Folder Pattern &amp; Live Path Preview (Section 3)</strong>
        <p>Pick a preset or click token chips (<code>{{YYYY}}</code>, <code>{{MM}}</code>, <code>{{DD}}</code>, <code>{{MonthName}}</code>, <code>{{Album}}</code>). Preview renders live using a real sample from your Input folder.</p>
      </div>
    </div>
    <div class="callout-card">
      <div class="c-badge">F</div>
      <div class="c-body">
        <strong>Run Scope Selector (Section 4)</strong>
        <p>Start safely with <b>Single File Test</b> (1 pair) or <b>10-File Sample Test</b> (10 pairs across subfolders) before running <b>Full Hierarchy Run</b> on the entire archive.</p>
      </div>
    </div>
    <div class="callout-card">
      <div class="c-badge">G</div>
      <div class="c-body">
        <strong>Pre-Run Summary &amp; Action Bar (Section 5)</strong>
        <p>Review all active settings at a glance. Click <b>Scan Input Folder</b> to verify matched vs. unmatched counts, then <b>Start Run</b>, <b>Cancel</b> anytime, or <b>Open Output Folder</b>.</p>
      </div>
    </div>
    <div class="callout-card">
      <div class="c-badge">H</div>
      <div class="c-body">
        <strong>Live Progress, Filterable Log &amp; CSV Export (Section 6)</strong>
        <p>Monitor live progress and color-coded statuses (<b>Embedded</b>, <b>Copied (No JSON)</b>, <b>Warning</b>, <b>Error</b>). Filter by status or search text, and export visible rows with <b>Export CSV</b>.</p>
      </div>
    </div>
  </div>

  <div class="bottom-grid">
    <div class="info-box box-steps">
      <h3>Recommended 4-Step Workflow</h3>
      <ol>
        <li>Select <b>Takeout Input Root</b> &amp; <b>Output Root</b> (Section 1).</li>
        <li>Verify metadata checkboxes, folder pattern &amp; optional <code>{{Filename}}</code> rule (Sections 2&ndash;3).</li>
        <li>Click <b>Scan Input Folder</b>, run a <b>Single File</b> or <b>10-File Sample Test</b>, and check Output.</li>
        <li>Switch to <b>Full Hierarchy Run</b> and click <b>Start Run</b>.</li>
      </ol>
    </div>
    <div class="info-box box-quirks">
      <h3>Smart Takeout Matching &amp; Formats</h3>
      <ul>
        <li><b>Formats:</b> <code>.jpg .jpeg .png .heic .webp .gif .mp4 .mov .mkv</code></li>
        <li><b>JSON Quirks:</b> Matches <code>.supplemental-metadata.json</code>, truncated 46&ndash;51 char names, <code>IMG(1).jpg &rarr; IMG.jpg(1).json</code>, &amp; <code>-edited</code> files.</li>
        <li><b>Safety:</b> Unmatched media copied via EXIF/file date (<code>Copied (No JSON)</code>); collisions append <code>_1</code>, <code>_2</code> without overwriting.</li>
      </ul>
    </div>
    <div class="info-box box-keys">
      <h3>Keyboard Shortcuts</h3>
      <div class="shortcut-row"><span>Open Settings</span><kbd>Ctrl+,</kbd></div>
      <div class="shortcut-row"><span>Define Filename</span><kbd>Ctrl+Shift+F</kbd></div>
      <div class="shortcut-row"><span>Larger Font</span><kbd>Ctrl+=</kbd></div>
      <div class="shortcut-row"><span>Smaller Font</span><kbd>Ctrl+-</kbd></div>
      <div class="shortcut-row"><span>Reset Font</span><kbd>Ctrl+0</kbd></div>
    </div>
  </div>

</div>
</body>
</html>
"""


def capture_app_screenshot() -> None:
    """Render a clean 1400x1185 screenshot of the live PySide6 dashboard."""
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    from takeout_organizer.models import (
        AppSettings,
        FilenameMode,
        FilenameRule,
        ProcessResult,
        ProcessStatus,
    )
    from takeout_organizer.ui.main_window import MainWindow
    from takeout_organizer.ui.theme import get_light_stylesheet

    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    f = QFont("Segoe UI")
    f.setPixelSize(14)
    app.setFont(f)
    app.setStyleSheet(get_light_stylesheet(14))

    win = MainWindow(load_persisted_settings=False)
    win._apply_app_settings(AppSettings(font_size=14), persist=False)
    win._filename_rule = FilenameRule(
        mode=FilenameMode.CUSTOM, prefix="Trip_", digits=4, start_number=1
    )
    win.input_path_edit.setText(r"D:\Exports\Takeout\Google Photos")
    win.output_path_edit.setText(r"D:\Photos\Organized")
    win.stat_total_pill.setText("Total Media: 1,428")
    win.stat_matched_pill.setText("Matched JSON: 1,392")
    win.stat_unmatched_pill.setText("Unmatched: 36")
    win.progress_bar.setRange(0, 100)
    win.progress_bar.setValue(72)
    win.current_file_label.setText(
        "[10/10] Completed 10-File Sample Test in 1.4s. Source files were not modified."
    )
    win.run_counts_label.setText(
        "Completed: 8 embedded · 1 no JSON · 1 warning · 0 errors"
    )
    win.run_counts_label.setObjectName("BadgeGreen")
    win.run_counts_label.style().unpolish(win.run_counts_label)
    win.run_counts_label.style().polish(win.run_counts_label)
    win.export_csv_btn.setEnabled(True)

    sample_rows = [
        ProcessResult(
            ProcessStatus.EMBEDDED,
            Path(r"D:\Exports\Takeout\Google Photos\Summer 2024\IMG_1234.jpg"),
            Path(r"D:\Exports\Takeout\Google Photos\Summer 2024\IMG_1234.jpg.supplemental-metadata.json"),
            Path(r"D:\Photos\Organized\2024\08\Trip_0001.jpg"),
            "Embedded: Date/Time, GPS, Description; match: supplemental",
        ),
        ProcessResult(
            ProcessStatus.EMBEDDED,
            Path(r"D:\Exports\Takeout\Google Photos\Summer 2024\IMG_1234(1).jpg"),
            Path(r"D:\Exports\Takeout\Google Photos\Summer 2024\IMG_1234.jpg(1).json"),
            Path(r"D:\Photos\Organized\2024\08\Trip_0002.jpg"),
            "Embedded: Date/Time, GPS; match: numbered-duplicate",
        ),
        ProcessResult(
            ProcessStatus.COPIED_NO_JSON,
            Path(r"D:\Exports\Takeout\Google Photos\Imports\DSC_0411.jpg"),
            None,
            Path(r"D:\Photos\Organized\2022\03\Trip_0001.jpg"),
            "Organized using internal EXIF/QuickTime date",
        ),
        ProcessResult(
            ProcessStatus.WARNING,
            Path(r"D:\Exports\Takeout\Google Photos\Clips\VID_9001.mkv"),
            Path(r"D:\Exports\Takeout\Google Photos\Clips\VID_9001.mkv.suppl.json"),
            Path(r"D:\Photos\Organized\2023\11\Trip_0001.mkv"),
            "Embedded: OS Timestamps; MKV container is read-only in ExifTool",
        ),
    ]
    for r in sample_rows:
        win.log_model.add_result(r)

    win._refresh_live_state()
    win.resize(1400, 1185)
    win.ensurePolished()
    win.grab().save(str(RAW_SCREENSHOT))
    win.close()
    print(f"Captured screenshot -> {RAW_SCREENSHOT}")


def main() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    if "--capture" in sys.argv[1:] or not RAW_SCREENSHOT.is_file():
        capture_app_screenshot()

    html = build_html()
    OUT_HTML.write_text(html, encoding="utf-8")
    print(f"Wrote self-contained HTML -> {OUT_HTML}")

    edge = next((p for p in EDGE_CANDIDATES if p.is_file()), None)
    if edge is None:
        raise FileNotFoundError("Microsoft Edge not found for PDF export.")

    html_uri = OUT_HTML.resolve().as_uri()
    cmd = [
        str(edge),
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={OUT_PDF.resolve()}",
        html_uri,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0 or not OUT_PDF.is_file():
        raise RuntimeError(f"Edge PDF export failed ({res.returncode}): {res.stderr}")
    print(f"Wrote 1-page PDF -> {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes)")

    dist_dir = PROJECT_ROOT / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(OUT_PDF, dist_dir / "TakeoutPhotosOrganizer_Manual.pdf")

    # Also capture a crisp high-res PNG render of the exact 1-page layout
    out_png = DOCS_DIR / "USER_MANUAL_one_page.png"
    cmd_png = [
        str(edge),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--force-device-scale-factor=2",
        "--window-size=816,1056",
        f"--screenshot={out_png.resolve()}",
        html_uri,
    ]
    res2 = subprocess.run(cmd_png, capture_output=True, text=True, check=False)
    if res2.returncode == 0 and out_png.is_file():
        print(f"Wrote high-res PNG -> {out_png} ({out_png.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
