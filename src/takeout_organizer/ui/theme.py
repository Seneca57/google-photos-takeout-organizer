"""Modern, vibrant light-mode QSS theme with dynamic font scaling and bold section gradients."""

from __future__ import annotations

import base64
import sys
import tempfile
from pathlib import Path

_CHECKMARK_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAAAiElEQVR4nO2UQRKAIAzEKP//8zp6VApLy3pq"
    "rgIJiLZWFEUhBgBmz/sf8lmEqeUfoZnJTwCkXBbAyiUBo9178uMBqxsvDcDGe6cDQO4oKp8GMN9wVu4GvBf1"
    "JFm5GzBagI3akbsBbERW/sxZDWAvYkR+01ULHwtgIjKRnR3oSdQnFP4/FEXRSC6v/VgPD6uVqgAAAABJRU5E"
    "rkJggg=="
)


def _resolve_asset_url(filename: str) -> str:
    """Resolve an asset PNG path for Qt QSS url(...) in dev and PyInstaller builds."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "takeout_organizer" / "ui" / "assets" / filename)
    candidates.append(Path(__file__).resolve().parent / "assets" / filename)
    for path in candidates:
        if path.is_file():
            return path.as_posix()

    if filename == "checkmark_white.png":
        cached = Path(tempfile.gettempdir()) / "takeout_organizer_checkmark_white.png"
        if not cached.is_file():
            cached.write_bytes(base64.b64decode(_CHECKMARK_PNG_B64))
        return cached.as_posix()
    return ""


def get_light_stylesheet(base_font_size: int = 14) -> str:
    """Return the vibrant light-mode QSS stylesheet scaled cleanly to base_font_size (px)."""
    fs = max(11, min(22, int(base_font_size)))
    title_fs = fs + 6
    card_title_fs = fs + 2
    small_fs = max(11, fs - 1)
    tiny_fs = max(10, fs - 2)
    table_fs = max(11, fs - 1)
    badge_size = max(22, fs + 10)
    badge_radius = badge_size // 2
    check_size = max(16, min(22, fs + 3))
    input_min_h = max(24, fs + 11)

    check_url = _resolve_asset_url("checkmark_white.png")
    check_rule = f'image: url("{check_url}");' if check_url else ""

    return f"""
QMainWindow, QDialog, QWidget#AppRoot {{
    background-color: #DCE4F0;
    color: #0F172A;
    font-family: "Segoe UI Variable", "Segoe UI", Arial, sans-serif;
    font-size: {fs}px;
}}

QWidget {{
    color: #0F172A;
    font-family: "Segoe UI Variable", "Segoe UI", Arial, sans-serif;
    font-size: {fs}px;
}}

/* Top Menu Bar */
QMenuBar {{
    background-color: #FFFFFF;
    border-bottom: 2px solid #CBD5E1;
    padding: 3px 8px;
    font-size: {fs}px;
}}

QMenuBar::item {{
    background-color: transparent;
    padding: 5px 12px;
    border-radius: 5px;
    color: #0F172A;
    font-weight: 600;
}}

QMenuBar::item:selected {{
    background-color: #DBEAFE;
    color: #1D4ED8;
}}

QMenu {{
    background-color: #FFFFFF;
    border: 1.5px solid #94A3B8;
    border-radius: 7px;
    padding: 4px;
    font-size: {fs}px;
}}

QMenu::item {{
    padding: 6px 24px 6px 14px;
    border-radius: 5px;
}}

QMenu::item:selected {{
    background-color: #DBEAFE;
    color: #1D4ED8;
}}

QMenu::separator {{
    height: 1px;
    background-color: #CBD5E1;
    margin: 4px 8px;
}}

/* Header */
QLabel#AppTitle {{
    font-size: {title_fs}px;
    font-weight: 800;
    color: #0F172A;
}}

QLabel#AppSubtitle {{
    font-size: {small_fs}px;
    font-weight: 500;
    color: #334155;
}}

/* Default Card & Punchy Distinct Gradient Section Cards */
QFrame#Card {{
    background-color: #FFFFFF;
    border: 1.5px solid #CBD5E1;
    border-radius: 11px;
}}

/* Section 1: Rich Cobalt / Ocean Blue */
QFrame#CardSection1 {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #BFDBFE, stop:0.5 #DBEAFE, stop:1 #93C5FD);
    border: 2px solid #2563EB;
    border-radius: 11px;
}}

/* Section 2: Rich Royal Violet */
QFrame#CardSection2 {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #DDD6FE, stop:0.5 #EDE9FE, stop:1 #C4B5FD);
    border: 2px solid #7C3AED;
    border-radius: 11px;
}}

/* Section 3: Rich Emerald / Jade Green */
QFrame#CardSection3 {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #A7F3D0, stop:0.5 #D1FAE5, stop:1 #6EE7B7);
    border: 2px solid #059669;
    border-radius: 11px;
}}

/* Section 4: Rich Golden Amber / Marigold */
QFrame#CardSection4 {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #FDE68A, stop:0.5 #FEF3C7, stop:1 #FCD34D);
    border: 2px solid #D97706;
    border-radius: 11px;
}}

/* Section 5: Rich Teal / Turquoise */
QFrame#CardSection5 {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #99F6E4, stop:0.5 #CCFBF1, stop:1 #5EEAD4);
    border: 2px solid #0D9488;
    border-radius: 11px;
}}

/* Section 6 (Log Area): Bold Steel-Slate */
QFrame#CardSectionLog {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #CBD5E1, stop:0.5 #E2E8F0, stop:1 #94A3B8);
    border: 2px solid #334155;
    border-radius: 11px;
}}

/* Bold Solid Step Badges with High-Contrast White Numbers */
QLabel#CardStepBadge, QLabel#StepBadge1 {{
    background-color: #1D4ED8;
    color: #FFFFFF;
    border: 1px solid #1E40AF;
    border-radius: {badge_radius}px;
    font-size: {small_fs}px;
    font-weight: 800;
    min-width: {badge_size}px;
    max-width: {badge_size}px;
    min-height: {badge_size}px;
    max-height: {badge_size}px;
    qproperty-alignment: AlignCenter;
}}

QLabel#StepBadge2 {{
    background-color: #6D28D9;
    color: #FFFFFF;
    border: 1px solid #5B21B6;
    border-radius: {badge_radius}px;
    font-size: {small_fs}px;
    font-weight: 800;
    min-width: {badge_size}px;
    max-width: {badge_size}px;
    min-height: {badge_size}px;
    max-height: {badge_size}px;
    qproperty-alignment: AlignCenter;
}}

QLabel#StepBadge3 {{
    background-color: #047857;
    color: #FFFFFF;
    border: 1px solid #065F46;
    border-radius: {badge_radius}px;
    font-size: {small_fs}px;
    font-weight: 800;
    min-width: {badge_size}px;
    max-width: {badge_size}px;
    min-height: {badge_size}px;
    max-height: {badge_size}px;
    qproperty-alignment: AlignCenter;
}}

QLabel#StepBadge4 {{
    background-color: #B45309;
    color: #FFFFFF;
    border: 1px solid #92400E;
    border-radius: {badge_radius}px;
    font-size: {small_fs}px;
    font-weight: 800;
    min-width: {badge_size}px;
    max-width: {badge_size}px;
    min-height: {badge_size}px;
    max-height: {badge_size}px;
    qproperty-alignment: AlignCenter;
}}

QLabel#StepBadge5 {{
    background-color: #0F766E;
    color: #FFFFFF;
    border: 1px solid #115E59;
    border-radius: {badge_radius}px;
    font-size: {small_fs}px;
    font-weight: 800;
    min-width: {badge_size}px;
    max-width: {badge_size}px;
    min-height: {badge_size}px;
    max-height: {badge_size}px;
    qproperty-alignment: AlignCenter;
}}

QLabel#StepBadgeLog {{
    background-color: #1E293B;
    color: #FFFFFF;
    border: 1px solid #0F172A;
    border-radius: {badge_radius}px;
    font-size: {small_fs}px;
    font-weight: 800;
    min-width: {badge_size}px;
    max-width: {badge_size}px;
    min-height: {badge_size}px;
    max-height: {badge_size}px;
    qproperty-alignment: AlignCenter;
}}

QLabel#CardTitle {{
    font-size: {card_title_fs}px;
    font-weight: 800;
    color: #0F172A;
}}

QLabel#FieldLabel {{
    font-size: {small_fs}px;
    font-weight: 700;
    color: #0F172A;
}}

QLabel#MutedHint {{
    font-size: {small_fs}px;
    font-weight: 500;
    color: #1E293B;
}}

QLabel#CheckboxSubtext {{
    font-size: {small_fs}px;
    color: #1E293B;
    padding-left: {check_size + 10}px;
}}

/* Inputs, Combos, SpinBoxes — Crisp White Surfaces Popping off Rich Gradients */
QLineEdit, QComboBox, QSpinBox {{
    background-color: #FFFFFF;
    border: 1.5px solid #94A3B8;
    border-radius: 6px;
    padding: 4px 9px;
    min-height: {input_min_h}px;
    color: #0F172A;
    font-size: {fs}px;
    selection-background-color: #2563EB;
    selection-color: #FFFFFF;
}}

QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{
    border-color: #475569;
}}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border: 2px solid #1D4ED8;
    background-color: #FFFFFF;
}}

QLineEdit#MonoInput {{
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: {fs}px;
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QComboBox QAbstractItemView {{
    background-color: #FFFFFF;
    border: 1.5px solid #64748B;
    selection-background-color: #DBEAFE;
    selection-color: #1D4ED8;
    font-size: {fs}px;
    outline: none;
}}

/* GroupBox inside Dialogs */
QGroupBox {{
    background-color: #FFFFFF;
    border: 1.5px solid #94A3B8;
    border-radius: 9px;
    margin-top: 12px;
    padding: 14px 12px 10px 12px;
    font-weight: 700;
    font-size: {fs}px;
    color: #0F172A;
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 1px 8px;
    background-color: #1E293B;
    color: #FFFFFF;
    border-radius: 4px;
}}

/* Checkboxes */
QCheckBox {{
    spacing: 8px;
    font-size: {fs}px;
    font-weight: 700;
    color: #0F172A;
}}

QCheckBox::indicator {{
    width: {check_size}px;
    height: {check_size}px;
    border-radius: 4px;
    border: 2px solid #475569;
    background-color: #FFFFFF;
}}

QCheckBox::indicator:hover {{
    border-color: #1D4ED8;
}}

QCheckBox::indicator:checked {{
    background-color: #1D4ED8;
    border-color: #1D4ED8;
    {check_rule}
}}

QCheckBox#ReadOnlyToggle {{
    font-size: {small_fs}px;
    font-weight: 700;
    color: #065F46;
}}

QCheckBox#ReadOnlyToggle::indicator:checked {{
    background-color: #059669;
    border-color: #059669;
    {check_rule}
}}

/* Radio Buttons for Run Scope */
QRadioButton#ScopeRadio {{
    background-color: #FFFFFF;
    border: 1.5px solid #D97706;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: {fs}px;
    font-weight: 600;
    color: #0F172A;
    spacing: 8px;
}}

QRadioButton#ScopeRadio:hover {{
    border-color: #92400E;
    background-color: #FFFBEB;
}}

QRadioButton#ScopeRadio:checked {{
    background-color: #FFFFFF;
    border: 2.5px solid #1D4ED8;
    color: #1E3A8A;
}}

QRadioButton#ScopeRadio::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 8px;
    border: 2px solid #64748B;
    background-color: #FFFFFF;
}}

QRadioButton#ScopeRadio::indicator:checked {{
    width: 8px;
    height: 8px;
    border-radius: 9px;
    border: 5px solid #1D4ED8;
    background-color: #FFFFFF;
}}

/* Buttons */
QPushButton {{
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1.5px solid #64748B;
    border-radius: 7px;
    padding: 5px 12px;
    font-size: {fs}px;
    font-weight: 700;
    min-height: {input_min_h}px;
}}

QPushButton:hover {{
    background-color: #F1F5F9;
    border-color: #1E293B;
}}

QPushButton:pressed {{
    background-color: #DBEAFE;
}}

QPushButton:disabled {{
    background-color: #E2E8F0;
    color: #94A3B8;
    border-color: #CBD5E1;
}}

QPushButton#PrimaryButton {{
    background-color: #1D4ED8;
    color: #FFFFFF;
    border: 1.5px solid #1E3A8A;
    padding: 5px 18px;
}}

QPushButton#PrimaryButton:hover {{
    background-color: #1E40AF;
}}

QPushButton#PrimaryButton:pressed {{
    background-color: #1E3A8A;
}}

QPushButton#PrimaryButton:disabled {{
    background-color: #93C5FD;
    border-color: #60A5FA;
    color: #FFFFFF;
}}

QPushButton#AccentEmeraldButton {{
    background-color: #047857;
    color: #FFFFFF;
    border: 1.5px solid #065F46;
    padding: 4px 12px;
    font-size: {small_fs}px;
}}

QPushButton#AccentEmeraldButton:hover {{
    background-color: #065F46;
}}

QPushButton#DangerButton {{
    background-color: #FFE4E6;
    color: #9F1239;
    border: 1.5px solid #F43F5E;
}}

QPushButton#DangerButton:hover {{
    background-color: #FECDD3;
}}

QPushButton#DangerButton:disabled {{
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #CBD5E1;
}}

QPushButton#TokenChip {{
    background-color: #FFFFFF;
    color: #065F46;
    border: 1.5px solid #059669;
    border-radius: 5px;
    padding: 2px 7px;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: {small_fs}px;
    font-weight: 700;
    min-height: 20px;
}}

QPushButton#TokenChip:hover {{
    background-color: #059669;
    color: #FFFFFF;
}}

/* High-Contrast Status Pills & Badges */
QLabel#BadgeGreen {{
    background-color: #D1FAE5;
    color: #065F46;
    border: 1.5px solid #059669;
    border-radius: 11px;
    padding: 3px 10px;
    font-size: {small_fs}px;
    font-weight: 700;
}}

QLabel#BadgeBlue {{
    background-color: #DBEAFE;
    color: #1E40AF;
    border: 1.5px solid #2563EB;
    border-radius: 11px;
    padding: 3px 10px;
    font-size: {small_fs}px;
    font-weight: 700;
}}

QLabel#BadgePurple {{
    background-color: #FFFFFF;
    color: #5B21B6;
    border: 1.5px solid #7C3AED;
    border-radius: 11px;
    padding: 3px 10px;
    font-size: {small_fs}px;
    font-weight: 700;
}}

QLabel#BadgeAmber {{
    background-color: #FEF3C7;
    color: #92400E;
    border: 1.5px solid #D97706;
    border-radius: 11px;
    padding: 3px 10px;
    font-size: {small_fs}px;
    font-weight: 700;
}}

QLabel#BadgeRed {{
    background-color: #FFE4E6;
    color: #9F1239;
    border: 1.5px solid #E11D48;
    border-radius: 11px;
    padding: 3px 10px;
    font-size: {small_fs}px;
    font-weight: 700;
}}

QLabel#BadgeNeutral {{
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1.5px solid #475569;
    border-radius: 11px;
    padding: 3px 10px;
    font-size: {small_fs}px;
    font-weight: 700;
}}

/* Read-only Banner inside Card 1 */
QFrame#SafetyBanner {{
    background-color: #FFFFFF;
    border: 1.5px solid #059669;
    border-radius: 7px;
}}

/* Live Path Preview Box */
QFrame#PreviewBox {{
    background-color: #FFFFFF;
    border: 1.5px solid #059669;
    border-radius: 7px;
}}

QLabel#PreviewPath {{
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: {fs}px;
    font-weight: 700;
    color: #0F172A;
}}

QLabel#PreviewError {{
    font-size: {small_fs}px;
    font-weight: 700;
    color: #BE123C;
}}

/* Pre-run Summary Strip */
QFrame#SummaryStrip {{
    background-color: #FFFFFF;
    border: 1.5px solid #0D9488;
    border-radius: 8px;
}}

QLabel#SummaryKey {{
    font-size: {tiny_fs}px;
    font-weight: 800;
    color: #0F766E;
    text-transform: uppercase;
}}

QLabel#SummaryVal {{
    font-size: {fs}px;
    font-weight: 700;
    color: #0F172A;
}}

/* Progress Bar */
QProgressBar {{
    background-color: #FFFFFF;
    border: 1px solid #64748B;
    border-radius: 6px;
    height: {max(16, fs + 4)}px;
    text-align: center;
    font-size: {tiny_fs}px;
    font-weight: 800;
    color: #0F172A;
}}

QProgressBar::chunk {{
    background-color: #2563EB;
    border-radius: 5px;
}}

/* Slider in Settings Dialog */
QSlider::groove:horizontal {{
    height: 7px;
    background: #CBD5E1;
    border-radius: 3px;
}}

QSlider::sub-page:horizontal {{
    background: #1D4ED8;
    border-radius: 3px;
}}

QSlider::handle:horizontal {{
    background: #FFFFFF;
    border: 2.5px solid #1D4ED8;
    width: 17px;
    height: 17px;
    margin: -6px 0;
    border-radius: 9px;
}}

/* Log Table */
QTableView {{
    background-color: #FFFFFF;
    alternate-background-color: #F1F5F9;
    border: 1.5px solid #475569;
    border-radius: 7px;
    gridline-color: #CBD5E1;
    selection-background-color: #BFDBFE;
    selection-color: #0F172A;
    font-size: {table_fs}px;
    outline: none;
}}

QHeaderView::section {{
    background-color: #1E293B;
    color: #FFFFFF;
    font-size: {small_fs}px;
    font-weight: 700;
    padding: 6px 8px;
    border: none;
    border-right: 1px solid #475569;
    border-bottom: 1px solid #0F172A;
}}

QTableView::item {{
    padding: 4px 8px;
}}

QScrollBar:vertical {{
    background: #CBD5E1;
    width: 11px;
    border-radius: 5px;
}}

QScrollBar::handle:vertical {{
    background: #64748B;
    border-radius: 5px;
    min-height: 24px;
}}

QScrollBar::handle:vertical:hover {{
    background: #334155;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
"""
