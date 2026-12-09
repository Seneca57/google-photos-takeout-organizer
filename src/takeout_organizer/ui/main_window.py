"""Single-screen configuration dashboard for Google Photos Takeout Organizer."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QFont, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from takeout_organizer import __version__
from takeout_organizer.file_organizer import (
    generate_live_preview,
    validate_folder_pattern,
)
from takeout_organizer.json_matcher import quick_find_sample_item
from takeout_organizer.metadata_writer import ExifToolRunner, locate_exiftool
from takeout_organizer.models import (
    DEFAULT_FOLDER_PATTERN,
    FOLDER_PATTERN_PRESETS,
    AppSettings,
    CounterScope,
    DateStampOption,
    ExtensionCase,
    FilenameMode,
    FilenameRule,
    MediaItem,
    MetadataSelection,
    ProcessResult,
    ProcessStatus,
    RunConfig,
    RunScope,
    RunSummary,
    ScanResult,
    TimezoneMode,
)
from takeout_organizer.ui.dialogs import FilenameDefinitionDialog, SettingsDialog
from takeout_organizer.ui.theme import get_light_stylesheet
from takeout_organizer.ui.widgets import (
    CardWidget,
    LogFilterProxyModel,
    LogTableModel,
    SummaryItem,
)
from takeout_organizer.ui.worker import OrganizeWorker, ScanWorker


def _shorten_path(path_text: str, max_len: int = 36) -> str:
    text = path_text.strip()
    if not text:
        return "Not selected"
    if len(text) <= max_len:
        return text
    return f"{text[:15]}...{text[-(max_len - 18):]}"


class MainWindow(QMainWindow):
    """Main single-screen light-mode configuration dashboard."""

    def __init__(self, load_persisted_settings: bool = True) -> None:
        super().__init__()
        self.setWindowTitle("Google Photos Takeout Metadata & Organizer")
        self.resize(1380, 990)
        self.setMinimumSize(1120, 860)

        self._qsettings = QSettings("TakeoutOrganizer", "GooglePhotosTakeoutOrganizer")
        self._app_settings = (
            self._load_app_settings() if load_persisted_settings else AppSettings()
        )
        self._filename_rule = (
            self._load_filename_rule() if load_persisted_settings else FilenameRule()
        )

        self._scan_result: ScanResult | None = None
        self._sample_item: MediaItem | None = None
        self._scan_worker: ScanWorker | None = None
        self._run_worker: OrganizeWorker | None = None
        self._exiftool_path: Path | None = None
        self._syncing_preset = False

        # Debounce quick sample discovery when user types an input path
        self._sample_timer = QTimer(self)
        self._sample_timer.setSingleShot(True)
        self._sample_timer.setInterval(350)
        self._sample_timer.timeout.connect(self._refresh_sample_from_input)

        self._build_menu_bar()
        self._build_ui()
        self._apply_app_settings(self._app_settings, persist=False)

        if load_persisted_settings and self._app_settings.remember_paths:
            saved_in = str(self._qsettings.value("paths/input_root", "") or "")
            saved_out = str(self._qsettings.value("paths/output_root", "") or "")
            if saved_in and Path(saved_in).is_dir():
                self.input_path_edit.setText(saved_in)
            if saved_out:
                self.output_path_edit.setText(saved_out)

        self._check_exiftool_status()
        self._refresh_live_state()

    # ------------------------------------------------------------------
    # Settings Persistence
    # ------------------------------------------------------------------
    def _load_app_settings(self) -> AppSettings:
        def _enum_val(enum_cls, raw, default):
            try:
                return enum_cls(str(raw))
            except ValueError:
                return default

        return AppSettings(
            font_size=max(
                11, min(22, int(self._qsettings.value("ui/font_size", 14) or 14))
            ),
            remember_paths=str(
                self._qsettings.value("general/remember_paths", "true")
            ).lower()
            == "true",
            auto_scroll_log=str(
                self._qsettings.value("general/auto_scroll_log", "true")
            ).lower()
            == "true",
            timezone_mode=_enum_val(
                TimezoneMode,
                self._qsettings.value("org/timezone_mode", TimezoneMode.LOCAL.value),
                TimezoneMode.LOCAL,
            ),
            collision_style=str(
                self._qsettings.value("org/collision_style", "_") or "_"
            ),
            extension_case=_enum_val(
                ExtensionCase,
                self._qsettings.value("org/extension_case", ExtensionCase.KEEP.value),
                ExtensionCase.KEEP,
            ),
        )

    @staticmethod
    def _as_str(val) -> str:
        return val.value if isinstance(val, Enum) else str(val)

    def _save_app_settings(self, settings: AppSettings) -> None:
        self._qsettings.setValue("ui/font_size", int(settings.font_size))
        self._qsettings.setValue("general/remember_paths", bool(settings.remember_paths))
        self._qsettings.setValue("general/auto_scroll_log", bool(settings.auto_scroll_log))
        self._qsettings.setValue("org/timezone_mode", self._as_str(settings.timezone_mode))
        self._qsettings.setValue("org/collision_style", str(settings.collision_style))
        self._qsettings.setValue("org/extension_case", self._as_str(settings.extension_case))
        self._qsettings.sync()

    def _load_filename_rule(self) -> FilenameRule:
        def _enum_val(enum_cls, raw, default):
            try:
                return enum_cls(str(raw))
            except ValueError:
                return default

        return FilenameRule(
            mode=_enum_val(
                FilenameMode,
                self._qsettings.value("filename/mode", FilenameMode.ORIGINAL.value),
                FilenameMode.ORIGINAL,
            ),
            prefix=str(self._qsettings.value("filename/prefix", "IMG_") or ""),
            suffix=str(self._qsettings.value("filename/suffix", "") or ""),
            include_original_name=str(
                self._qsettings.value("filename/include_original", "false")
            ).lower()
            == "true",
            date_stamp=_enum_val(
                DateStampOption,
                self._qsettings.value(
                    "filename/date_stamp", DateStampOption.NONE.value
                ),
                DateStampOption.NONE,
            ),
            use_numbering=str(
                self._qsettings.value("filename/use_numbering", "true")
            ).lower()
            == "true",
            digits=max(1, min(8, int(self._qsettings.value("filename/digits", 4) or 4))),
            start_number=max(
                0, int(self._qsettings.value("filename/start_number", 1) or 1)
            ),
            counter_scope=_enum_val(
                CounterScope,
                self._qsettings.value(
                    "filename/counter_scope", CounterScope.PER_FOLDER.value
                ),
                CounterScope.PER_FOLDER,
            ),
            separator=str(self._qsettings.value("filename/separator", "_")),
        )

    def _save_filename_rule(self, rule: FilenameRule) -> None:
        self._qsettings.setValue("filename/mode", self._as_str(rule.mode))
        self._qsettings.setValue("filename/prefix", str(rule.prefix))
        self._qsettings.setValue("filename/suffix", str(rule.suffix))
        self._qsettings.setValue("filename/include_original", bool(rule.include_original_name))
        self._qsettings.setValue("filename/date_stamp", self._as_str(rule.date_stamp))
        self._qsettings.setValue("filename/use_numbering", bool(rule.use_numbering))
        self._qsettings.setValue("filename/digits", int(rule.digits))
        self._qsettings.setValue("filename/start_number", int(rule.start_number))
        self._qsettings.setValue("filename/counter_scope", self._as_str(rule.counter_scope))
        self._qsettings.setValue("filename/separator", str(rule.separator))
        self._qsettings.sync()

    # ------------------------------------------------------------------
    # Menu Bar & Dialog Launchers
    # ------------------------------------------------------------------
    def _build_menu_bar(self) -> None:
        menu_bar = self.menuBar()

        # File Menu
        file_menu = menu_bar.addMenu("&File")
        act_in = QAction("Select Takeout Input Folder...", self)
        act_in.triggered.connect(self._browse_input_folder)
        act_out = QAction("Select Output Root Folder...", self)
        act_out.triggered.connect(self._browse_output_folder)
        act_export = QAction("Export Activity Log to CSV...", self)
        act_export.triggered.connect(self._export_log_csv)
        act_exit = QAction("Exit", self)
        act_exit.setShortcut(QKeySequence.StandardKey.Quit)
        act_exit.triggered.connect(self.close)

        file_menu.addAction(act_in)
        file_menu.addAction(act_out)
        file_menu.addSeparator()
        file_menu.addAction(act_export)
        file_menu.addSeparator()
        file_menu.addAction(act_exit)

        # Settings Menu
        settings_menu = menu_bar.addMenu("&Settings")

        act_prefs = QAction("Preferences && Font Size...", self)
        act_prefs.setShortcut("Ctrl+,")
        act_prefs.triggered.connect(self._open_settings_dialog)

        act_filename = QAction("Define {Filename} Naming Rule...", self)
        act_filename.setShortcut("Ctrl+Shift+F")
        act_filename.triggered.connect(self._open_filename_dialog)

        font_submenu = settings_menu.addMenu("Quick Font Size")
        for label, px in (
            ("Compact (12 px)", 12),
            ("Standard (14 px)", 14),
            ("Large (16 px)", 16),
            ("Extra Large (18 px)", 18),
            ("Jumbo (20 px)", 20),
        ):
            act_px = QAction(label, self)
            act_px.triggered.connect(lambda _checked=False, v=px: self._set_font_size(v))
            font_submenu.addAction(act_px)

        act_inc_font = QAction("Increase Font Size", self)
        act_inc_font.setShortcut(QKeySequence("Ctrl+="))
        act_inc_font.triggered.connect(lambda _checked=False: self._adjust_font_size(1))

        act_dec_font = QAction("Decrease Font Size", self)
        act_dec_font.setShortcut(QKeySequence("Ctrl+-"))
        act_dec_font.triggered.connect(lambda _checked=False: self._adjust_font_size(-1))

        act_reset_font = QAction("Reset Font Size (14 px)", self)
        act_reset_font.setShortcut(QKeySequence("Ctrl+0"))
        act_reset_font.triggered.connect(lambda _checked=False: self._set_font_size(14))

        settings_menu.insertAction(font_submenu.menuAction(), act_prefs)
        settings_menu.insertAction(font_submenu.menuAction(), act_filename)
        settings_menu.insertSeparator(font_submenu.menuAction())
        settings_menu.addSeparator()
        settings_menu.addAction(act_inc_font)
        settings_menu.addAction(act_dec_font)
        settings_menu.addAction(act_reset_font)

        # Help Menu
        help_menu = menu_bar.addMenu("&Help")
        act_about = QAction("About Google Photos Takeout Organizer", self)
        act_about.triggered.connect(self._show_about_dialog)
        help_menu.addAction(act_about)

    def _adjust_font_size(self, delta: int) -> None:
        self._set_font_size(self._app_settings.font_size + delta)

    def _set_font_size(self, new_size: int) -> None:
        clamped = max(11, min(22, int(new_size)))
        self._app_settings.font_size = clamped
        self._apply_app_settings(self._app_settings, persist=True)

    def _apply_app_settings(
        self, settings: AppSettings, persist: bool = True
    ) -> None:
        self._app_settings = settings
        if persist:
            self._save_app_settings(settings)

        app = QApplication.instance()
        if app is not None:
            app_font = QFont("Segoe UI")
            app_font.setPixelSize(settings.font_size)
            app.setFont(app_font)
            app.setStyleSheet(get_light_stylesheet(settings.font_size))

        # Keep table rows comfortably sized for the active font size
        if hasattr(self, "log_table"):
            self.log_table.verticalHeader().setDefaultSectionSize(
                max(28, settings.font_size + 15)
            )
        if hasattr(self, "settings_btn"):
            self.settings_btn.setText(f"Settings ({settings.font_size}px)")
        if hasattr(self, "preview_path_label"):
            self._refresh_live_state()
        if hasattr(self, "_content_widget") and self._content_widget is not None:
            for child in self._content_widget.findChildren(QWidget):
                child.updateGeometry()
            self._content_widget.updateGeometry()
            if self._content_widget.layout() is not None:
                self._content_widget.layout().invalidate()
                self._content_widget.layout().activate()
        self.update()

    def _open_settings_dialog(self) -> None:
        dlg = SettingsDialog(
            current_settings=self._app_settings,
            on_apply=lambda updated: self._apply_app_settings(updated, persist=True),
            parent=self,
        )
        dlg.exec()

    def _open_filename_dialog(self) -> None:
        sample_stem = "IMG_1234"
        sample_ext = ".jpg"
        sample_dt = datetime(2024, 8, 15, 14, 30, 0)
        if self._sample_item is not None:
            sample_stem = self._sample_item.source_path.stem
            sample_ext = self._sample_item.source_path.suffix
            if (
                self._sample_item.metadata
                and self._sample_item.metadata.effective_timestamp
            ):
                sample_dt = datetime.fromtimestamp(
                    self._sample_item.metadata.effective_timestamp
                )
            elif self._sample_item.source_path.exists():
                sample_dt = datetime.fromtimestamp(
                    self._sample_item.source_path.stat().st_mtime
                )

        dlg = FilenameDefinitionDialog(
            current_rule=self._filename_rule,
            sample_original_stem=sample_stem,
            sample_ext=sample_ext,
            sample_dt=sample_dt,
            extension_case=self._app_settings.extension_case,
            parent=self,
        )
        if dlg.exec() == FilenameDefinitionDialog.DialogCode.Accepted:
            self._filename_rule = dlg.get_rule()
            self._save_filename_rule(self._filename_rule)
            self._refresh_live_state()

    def _show_about_dialog(self) -> None:
        QMessageBox.information(
            self,
            "About Google Photos Takeout Organizer",
            f"Google Photos Takeout Organizer v{__version__}\n\n"
            "Parses Google Photos Takeout exports, embeds JSON sidecar metadata via "
            "bundled ExifTool, and organizes copies into a customizable folder and "
            "filename structure.\n\n"
            "Source Protection: Original Takeout files are strictly read-only and are "
            "never modified or deleted.",
        )

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.setCentralWidget(scroll)

        root = QWidget()
        root.setObjectName("AppRoot")
        self._content_widget = root
        scroll.setWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 10, 14, 12)
        outer.setSpacing(10)

        outer.addLayout(self._build_header())

        # Top 2-column Configuration Grid
        grid = QGridLayout()
        grid.setHorizontalSpacing(11)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(0, 11)
        grid.setColumnStretch(1, 10)

        grid.addWidget(self._build_source_dest_card(), 0, 0)
        grid.addWidget(self._build_metadata_card(), 0, 1)
        grid.addWidget(self._build_hierarchy_card(), 1, 0)
        grid.addWidget(self._build_scope_card(), 1, 1)

        outer.addLayout(grid)
        outer.addWidget(self._build_summary_and_actions_card())
        outer.addWidget(self._build_progress_and_log_card(), stretch=1)

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(2, 0, 2, 2)
        row.setSpacing(10)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        title = QLabel("Google Photos Takeout Organizer")
        title.setObjectName("AppTitle")
        subtitle = QLabel(
            "Embed JSON sidecar metadata into media copies and organize into a clean folder hierarchy"
        )
        subtitle.setObjectName("AppSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)

        row.addLayout(title_col)
        row.addStretch(1)

        self.exiftool_badge = QLabel("Checking ExifTool...")
        self.exiftool_badge.setObjectName("BadgeNeutral")
        row.addWidget(self.exiftool_badge)

        self.readonly_header_badge = QLabel("Source Protection: Read-Only Copy Mode")
        self.readonly_header_badge.setObjectName("BadgeGreen")
        self.readonly_header_badge.setToolTip(
            "Your original Takeout folder is strictly read-only. "
            "Files are only copied to the Output Root Directory before embedding metadata."
        )
        row.addWidget(self.readonly_header_badge)

        self.settings_btn = QPushButton(f"Settings ({self._app_settings.font_size}px)")
        self.settings_btn.setToolTip("Adjust font size and application preferences (Ctrl+,)")
        self.settings_btn.clicked.connect(self._open_settings_dialog)
        row.addWidget(self.settings_btn)
        return row

    def _build_source_dest_card(self) -> CardWidget:
        card = CardWidget(
            "Source & Destination Folders", step_number="1", section_id="1"
        )
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        # Input Root
        in_lbl = QLabel("Takeout Input Root (scanned recursively)")
        in_lbl.setObjectName("FieldLabel")
        card.body_layout.addWidget(in_lbl)

        in_row = QHBoxLayout()
        in_row.setSpacing(8)
        self.input_path_edit = QLineEdit()
        self.input_path_edit.setPlaceholderText(r"e.g. D:\Exports\Takeout\Google Photos")
        self.input_path_edit.textChanged.connect(self._on_input_path_changed)
        self.browse_input_btn = QPushButton("Browse...")
        self.browse_input_btn.clicked.connect(self._browse_input_folder)
        in_row.addWidget(self.input_path_edit, stretch=1)
        in_row.addWidget(self.browse_input_btn)
        card.body_layout.addLayout(in_row)

        # Output Root
        out_lbl = QLabel("Output Root Directory (organized copies written here)")
        out_lbl.setObjectName("FieldLabel")
        card.body_layout.addWidget(out_lbl)

        out_row = QHBoxLayout()
        out_row.setSpacing(8)
        self.output_path_edit = QLineEdit()
        self.output_path_edit.setPlaceholderText(r"e.g. D:\Photos\Organized")
        self.output_path_edit.textChanged.connect(self._refresh_live_state)
        self.browse_output_btn = QPushButton("Browse...")
        self.browse_output_btn.clicked.connect(self._browse_output_folder)
        out_row.addWidget(self.output_path_edit, stretch=1)
        out_row.addWidget(self.browse_output_btn)
        card.body_layout.addLayout(out_row)

        # Read-Only Assurance Banner + Locked Toggle
        banner = QFrame()
        banner.setObjectName("SafetyBanner")
        banner_layout = QHBoxLayout(banner)
        banner_layout.setContentsMargins(10, 6, 10, 6)
        banner_layout.setSpacing(8)

        self.readonly_toggle = QCheckBox("Read-Only Source Mode")
        self.readonly_toggle.setObjectName("ReadOnlyToggle")
        self.readonly_toggle.setChecked(True)
        self.readonly_toggle.clicked.connect(lambda: self.readonly_toggle.setChecked(True))
        self.readonly_toggle.setToolTip(
            "Source files are strictly read-only. This application never modifies, moves, or deletes Takeout files."
        )

        assurance_lbl = QLabel("Source files are never modified or deleted")
        assurance_lbl.setStyleSheet("color: #065F46;")

        banner_layout.addWidget(self.readonly_toggle)
        banner_layout.addStretch(1)
        banner_layout.addWidget(assurance_lbl)
        card.body_layout.addWidget(banner)
        card.body_layout.addStretch(1)

        return card

    def _build_metadata_card(self) -> CardWidget:
        card = CardWidget(
            "Metadata Embedding Selector", step_number="2", section_id="2"
        )
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        card.body_layout.setSpacing(5)

        self.meta_count_badge = QLabel("3 of 5 selected")
        self.meta_count_badge.setObjectName("BadgePurple")
        card.header_layout.addWidget(self.meta_count_badge)

        self.meta_checkboxes: list[QCheckBox] = []

        def add_option(title: str, subtitle: str, checked: bool) -> QCheckBox:
            wrap = QVBoxLayout()
            wrap.setContentsMargins(0, 0, 0, 4)
            wrap.setSpacing(3)
            cb = QCheckBox(title)
            cb.setChecked(checked)
            cb.toggled.connect(self._refresh_live_state)
            sub = QLabel(subtitle)
            sub.setObjectName("CheckboxSubtext")
            sub.setWordWrap(True)
            wrap.addWidget(cb)
            wrap.addWidget(sub)
            card.body_layout.addLayout(wrap)
            self.meta_checkboxes.append(cb)
            return cb

        self.cb_datetime = add_option(
            "Date / Time Taken",
            "photoTakenTime -> EXIF DateTimeOriginal/CreateDate/ModifyDate, QuickTime & OS timestamps",
            checked=True,
        )
        self.cb_gps = add_option(
            "GPS Coordinates",
            "geoData / geoDataExif -> EXIF & XMP GPS Lat/Lon/Alt (ignores 0.0, 0.0 null coords)",
            checked=True,
        )
        self.cb_description = add_option(
            "Description / Caption",
            "description -> EXIF ImageDescription, IPTC Caption-Abstract, XMP Description",
            checked=True,
        )
        self.cb_people = add_option(
            "People / Face Tags",
            "people -> XMP PersonInImage & IPTC Keywords",
            checked=False,
        )
        self.cb_filename = add_option(
            "Original Filename",
            "title -> XMP PreservedFileName & Title",
            checked=False,
        )

        return card

    def _build_hierarchy_card(self) -> CardWidget:
        card = CardWidget(
            "Destination Folder Hierarchy Builder", step_number="3", section_id="3"
        )
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        # Active {Filename} rule badge + button in card header
        self.filename_rule_badge = QLabel("Original filename")
        self.filename_rule_badge.setObjectName("BadgeGreen")
        self.define_filename_btn = QPushButton("Define {Filename}...")
        self.define_filename_btn.setObjectName("AccentEmeraldButton")
        self.define_filename_btn.setToolTip(
            "Define custom fixed letters and X-digit sequential numbering for {Filename}"
        )
        self.define_filename_btn.clicked.connect(self._open_filename_dialog)
        card.header_layout.addWidget(self.filename_rule_badge)
        card.header_layout.addWidget(self.define_filename_btn)

        # Preset dropdown
        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        preset_lbl = QLabel("Preset Template")
        preset_lbl.setObjectName("FieldLabel")
        self.preset_combo = QComboBox()
        for label, pattern in FOLDER_PATTERN_PRESETS:
            self.preset_combo.addItem(f"{label}  —  {pattern}", pattern)
        self.preset_combo.addItem("Custom Pattern", None)
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)

        preset_row.addWidget(preset_lbl)
        preset_row.addWidget(self.preset_combo, stretch=1)
        card.body_layout.addLayout(preset_row)

        # Editable custom token pattern field
        pattern_row = QHBoxLayout()
        pattern_row.setSpacing(8)
        pattern_lbl = QLabel("Folder Pattern")
        pattern_lbl.setObjectName("FieldLabel")
        self.pattern_edit = QLineEdit(DEFAULT_FOLDER_PATTERN)
        self.pattern_edit.setObjectName("MonoInput")
        self.pattern_edit.textChanged.connect(self._on_pattern_text_changed)
        pattern_row.addWidget(pattern_lbl)
        pattern_row.addWidget(self.pattern_edit, stretch=1)
        card.body_layout.addLayout(pattern_row)

        # Token helper chips
        chips_row = QHBoxLayout()
        chips_row.setSpacing(5)
        chips_lbl = QLabel("Tokens:")
        chips_lbl.setObjectName("MutedHint")
        chips_row.addWidget(chips_lbl)
        for token in ("{YYYY}", "{MM}", "{DD}", "{MonthName}", "{Album}", r"{Filename}.{ext}"):
            btn = QPushButton(token)
            btn.setObjectName("TokenChip")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, t=token: self._insert_token(t))
            chips_row.addWidget(btn)
        chips_row.addStretch(1)
        card.body_layout.addLayout(chips_row)

        # Live Path Preview Box
        self.preview_box = QFrame()
        self.preview_box.setObjectName("PreviewBox")
        self.preview_box.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum
        )
        pv_layout = QVBoxLayout(self.preview_box)
        pv_layout.setContentsMargins(10, 8, 10, 9)
        pv_layout.setSpacing(4)

        pv_header = QHBoxLayout()
        pv_title = QLabel("LIVE PATH PREVIEW")
        pv_title.setObjectName("SummaryKey")
        self.preview_sample_note = QLabel("")
        self.preview_sample_note.setObjectName("MutedHint")
        pv_header.addWidget(pv_title)
        pv_header.addStretch(1)
        pv_header.addWidget(self.preview_sample_note)
        pv_layout.addLayout(pv_header)

        self.preview_path_label = QLabel("")
        self.preview_path_label.setObjectName("PreviewPath")
        self.preview_path_label.setWordWrap(True)
        self.preview_path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        pv_layout.addWidget(self.preview_path_label)

        card.body_layout.addWidget(self.preview_box)
        return card

    def _build_scope_card(self) -> CardWidget:
        card = CardWidget("Run Scope Selector", step_number="4", section_id="4")
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.scope_group = QButtonGroup(self)

        self.rb_single = QRadioButton(
            "Single File Test  —  Processes 1 matched media + JSON pair"
        )
        self.rb_single.setObjectName("ScopeRadio")
        self.rb_single.setChecked(True)

        self.rb_sample10 = QRadioButton(
            "10-File Sample Test  —  Processes 10 matched pairs across subfolders"
        )
        self.rb_sample10.setObjectName("ScopeRadio")

        self.rb_full = QRadioButton(
            "Full Hierarchy Run  —  Processes all files (unmatched copied via EXIF/mtime)"
        )
        self.rb_full.setObjectName("ScopeRadio")

        for rb in (self.rb_single, self.rb_sample10, self.rb_full):
            self.scope_group.addButton(rb)
            rb.toggled.connect(self._refresh_live_state)
            card.body_layout.addWidget(rb)

        scope_hint = QLabel(
            "Tip: Run a Single File Test or 10-File Sample first to inspect embedded metadata, custom filenames, and folder depth before running the full archive."
        )
        scope_hint.setObjectName("MutedHint")
        scope_hint.setWordWrap(True)
        card.body_layout.addWidget(scope_hint)
        card.body_layout.addStretch(1)

        return card

    def _build_summary_and_actions_card(self) -> CardWidget:
        card = CardWidget(
            "Pre-Run Summary & Execution Controls", step_number="5", section_id="5"
        )
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        # Live Summary Strip
        strip = QFrame()
        strip.setObjectName("SummaryStrip")
        strip_layout = QHBoxLayout(strip)
        strip_layout.setContentsMargins(8, 5, 8, 5)
        strip_layout.setSpacing(8)

        self.sum_input = SummaryItem("Input Root", "Not selected")
        self.sum_output = SummaryItem("Output Root", "Not selected")
        self.sum_meta = SummaryItem("Metadata", "3 of 5 selected")
        self.sum_pattern = SummaryItem("Folder Pattern", DEFAULT_FOLDER_PATTERN)
        self.sum_filename = SummaryItem("{Filename} Rule", "Original filename")
        self.sum_scope = SummaryItem("Run Scope", RunScope.SINGLE_FILE.display_name)

        for idx, item in enumerate(
            (
                self.sum_input,
                self.sum_output,
                self.sum_meta,
                self.sum_pattern,
                self.sum_filename,
                self.sum_scope,
            )
        ):
            if idx > 0:
                sep = QFrame()
                sep.setFrameShape(QFrame.Shape.VLine)
                sep.setStyleSheet("color: #B6E4EE;")
                strip_layout.addWidget(sep)
            strip_layout.addWidget(item, stretch=1)

        card.body_layout.addWidget(strip)

        # Scan stats pills + Action buttons
        action_row = QHBoxLayout()
        action_row.setSpacing(8)

        self.stat_total_pill = QLabel("Total Media: —")
        self.stat_total_pill.setObjectName("BadgeNeutral")
        self.stat_matched_pill = QLabel("Matched JSON: —")
        self.stat_matched_pill.setObjectName("BadgeGreen")
        self.stat_unmatched_pill = QLabel("Unmatched: —")
        self.stat_unmatched_pill.setObjectName("BadgeAmber")

        action_row.addWidget(self.stat_total_pill)
        action_row.addWidget(self.stat_matched_pill)
        action_row.addWidget(self.stat_unmatched_pill)
        action_row.addStretch(1)

        self.scan_btn = QPushButton("Scan Input Folder")
        self.scan_btn.clicked.connect(self._start_scan)

        self.run_btn = QPushButton("Start Run")
        self.run_btn.setObjectName("PrimaryButton")
        self.run_btn.clicked.connect(self._start_run)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("DangerButton")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel_active_task)

        self.open_output_btn = QPushButton("Open Output Folder")
        self.open_output_btn.clicked.connect(self._open_output_folder)

        action_row.addWidget(self.scan_btn)
        action_row.addWidget(self.run_btn)
        action_row.addWidget(self.cancel_btn)
        action_row.addWidget(self.open_output_btn)

        card.body_layout.addLayout(action_row)
        return card

    def _build_progress_and_log_card(self) -> CardWidget:
        card = CardWidget(
            "Execution Progress & Activity Log", step_number="6", section_id="Log"
        )
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        # Live Run Counters in card header
        self.run_counts_label = QLabel("Ready")
        self.run_counts_label.setObjectName("BadgeNeutral")
        card.header_layout.addWidget(self.run_counts_label)

        # Progress bar + current file readout
        prog_row = QHBoxLayout()
        prog_row.setSpacing(10)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedWidth(260)

        self.current_file_label = QLabel("Select Input and Output folders to begin.")
        self.current_file_label.setObjectName("MutedHint")
        self.current_file_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )

        prog_row.addWidget(self.progress_bar)
        prog_row.addWidget(self.current_file_label, stretch=1)
        card.body_layout.addLayout(prog_row)

        # Filter Toolbar + CSV Export
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)

        filter_lbl = QLabel("Filter Status:")
        filter_lbl.setObjectName("FieldLabel")
        self.status_filter_combo = QComboBox()
        self.status_filter_combo.addItem("All Statuses", "ALL")
        for status in ProcessStatus:
            self.status_filter_combo.addItem(status.value, status.value)
        self.status_filter_combo.currentIndexChanged.connect(self._on_log_filter_changed)

        self.search_log_edit = QLineEdit()
        self.search_log_edit.setPlaceholderText(
            "Search log by source file, matched JSON, destination path, or details..."
        )
        self.search_log_edit.textChanged.connect(self._on_log_filter_changed)

        self.export_csv_btn = QPushButton("Export CSV...")
        self.export_csv_btn.setEnabled(False)
        self.export_csv_btn.clicked.connect(self._export_log_csv)

        filter_row.addWidget(filter_lbl)
        filter_row.addWidget(self.status_filter_combo)
        filter_row.addWidget(self.search_log_edit, stretch=1)
        filter_row.addWidget(self.export_csv_btn)
        card.body_layout.addLayout(filter_row)

        # Filterable Log Table
        self.log_model = LogTableModel(self)
        self.log_proxy = LogFilterProxyModel(self)
        self.log_proxy.setSourceModel(self.log_model)

        self.log_table = QTableView()
        self.log_table.setMinimumHeight(145)
        self.log_table.setModel(self.log_proxy)
        self.log_table.setAlternatingRowColors(True)
        self.log_table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.log_table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.log_table.setSortingEnabled(False)
        self.log_table.verticalHeader().setVisible(False)
        self.log_table.verticalHeader().setDefaultSectionSize(
            max(25, self._app_settings.font_size + 13)
        )

        header = self.log_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.log_table.setColumnWidth(1, 260)
        self.log_table.setColumnWidth(2, 210)
        self.log_table.setColumnWidth(3, 280)

        card.body_layout.addWidget(self.log_table, stretch=1)
        return card

    # ------------------------------------------------------------------
    # State & Config Helpers
    # ------------------------------------------------------------------
    def _check_exiftool_status(self) -> None:
        try:
            self._exiftool_path = locate_exiftool()
            with ExifToolRunner(self._exiftool_path) as et:
                ver = et.get_version()
            self.exiftool_badge.setText(f"ExifTool {ver} Ready")
            self.exiftool_badge.setObjectName("BadgeGreen")
            self.exiftool_badge.setToolTip(f"Using ExifTool at: {self._exiftool_path}")
        except Exception as exc:  # noqa: BLE001
            self._exiftool_path = None
            self.exiftool_badge.setText("ExifTool Not Found")
            self.exiftool_badge.setObjectName("BadgeRed")
            self.exiftool_badge.setToolTip(str(exc))
        self.exiftool_badge.style().unpolish(self.exiftool_badge)
        self.exiftool_badge.style().polish(self.exiftool_badge)

    def get_metadata_selection(self) -> MetadataSelection:
        return MetadataSelection(
            embed_datetime=self.cb_datetime.isChecked(),
            embed_gps=self.cb_gps.isChecked(),
            embed_description=self.cb_description.isChecked(),
            embed_people=self.cb_people.isChecked(),
            embed_original_filename=self.cb_filename.isChecked(),
        )

    def get_selected_scope(self) -> RunScope:
        if self.rb_sample10.isChecked():
            return RunScope.SAMPLE_10
        if self.rb_full.isChecked():
            return RunScope.FULL
        return RunScope.SINGLE_FILE

    def _on_input_path_changed(self) -> None:
        self._scan_result = None
        self.stat_total_pill.setText("Total Media: —")
        self.stat_matched_pill.setText("Matched JSON: —")
        self.stat_unmatched_pill.setText("Unmatched: —")
        self._sample_timer.start()
        self._refresh_live_state()

    def _refresh_sample_from_input(self) -> None:
        raw = self.input_path_edit.text().strip()
        if raw and Path(raw).is_dir():
            self._sample_item = quick_find_sample_item(Path(raw))
        else:
            self._sample_item = None
        self._refresh_live_state()

    def _on_preset_changed(self, index: int) -> None:
        if self._syncing_preset:
            return
        pattern = self.preset_combo.itemData(index)
        if pattern:
            self._syncing_preset = True
            self.pattern_edit.setText(pattern)
            self._syncing_preset = False
            self._refresh_live_state()

    def _on_pattern_text_changed(self, text: str) -> None:
        if not self._syncing_preset:
            self._syncing_preset = True
            matched_idx = self.preset_combo.count() - 1
            for i in range(self.preset_combo.count() - 1):
                if self.preset_combo.itemData(i) == text.strip():
                    matched_idx = i
                    break
            self.preset_combo.setCurrentIndex(matched_idx)
            self._syncing_preset = False
        self._refresh_live_state()

    def _insert_token(self, token: str) -> None:
        cursor_pos = self.pattern_edit.cursorPosition()
        current = self.pattern_edit.text()
        updated = current[:cursor_pos] + token + current[cursor_pos:]
        self.pattern_edit.setText(updated)
        self.pattern_edit.setCursorPosition(cursor_pos + len(token))
        self.pattern_edit.setFocus()

    def _refresh_live_state(self) -> None:
        in_text = self.input_path_edit.text().strip()
        out_text = self.output_path_edit.text().strip()
        pattern = self.pattern_edit.text().strip()
        meta = self.get_metadata_selection()
        scope = self.get_selected_scope()
        fn_summary = self._filename_rule.summary_label()

        # Metadata count badge & Filename rule badge
        self.meta_count_badge.setText(f"{meta.selected_count} of 5 selected")
        self.filename_rule_badge.setText(fn_summary)
        self.filename_rule_badge.setObjectName(
            "BadgeBlue"
            if self._filename_rule.mode == FilenameMode.CUSTOM
            else "BadgeGreen"
        )
        self.filename_rule_badge.style().unpolish(self.filename_rule_badge)
        self.filename_rule_badge.style().polish(self.filename_rule_badge)

        # Live path preview (reflects both Folder Pattern and {Filename} Rule!)
        valid, _err = validate_folder_pattern(pattern)
        preview_text, sample_note = generate_live_preview(
            output_root=out_text or None,
            pattern=pattern,
            sample_item=self._sample_item,
            filename_rule=self._filename_rule,
            settings=self._app_settings,
        )
        self.preview_path_label.setText(preview_text)
        self.preview_path_label.setObjectName("PreviewPath" if valid else "PreviewError")
        self.preview_path_label.style().unpolish(self.preview_path_label)
        self.preview_path_label.style().polish(self.preview_path_label)
        self.preview_sample_note.setText(sample_note)

        # Pre-run summary strip
        self.sum_input.set_value(_shorten_path(in_text), in_text or "No input folder selected")
        self.sum_output.set_value(_shorten_path(out_text), out_text or "No output folder selected")
        labels_str = ", ".join(meta.selected_labels) if meta.selected_labels else "None"
        self.sum_meta.set_value(f"{meta.selected_count} of 5 fields", labels_str)
        self.sum_pattern.set_value(pattern or "—", pattern)
        self.sum_filename.set_value(fn_summary, fn_summary)
        self.sum_scope.set_value(scope.display_name, scope.display_name)

        # Enable/disable buttons if no worker active
        busy = self._is_busy()
        self.scan_btn.setEnabled(not busy and bool(in_text))
        self.run_btn.setEnabled(
            not busy
            and bool(in_text)
            and bool(out_text)
            and valid
            and self._exiftool_path is not None
        )
        self.cancel_btn.setEnabled(busy)

    def _is_busy(self) -> bool:
        return (self._scan_worker is not None and self._scan_worker.isRunning()) or (
            self._run_worker is not None and self._run_worker.isRunning()
        )

    def _set_controls_locked(self, locked: bool) -> None:
        for widget in (
            self.input_path_edit,
            self.browse_input_btn,
            self.output_path_edit,
            self.browse_output_btn,
            self.cb_datetime,
            self.cb_gps,
            self.cb_description,
            self.cb_people,
            self.cb_filename,
            self.preset_combo,
            self.pattern_edit,
            self.define_filename_btn,
            self.rb_single,
            self.rb_sample10,
            self.rb_full,
        ):
            widget.setEnabled(not locked)
        self._refresh_live_state()

    # ------------------------------------------------------------------
    # Actions: Browse, Scan, Run, Cancel, Open Output, Export CSV
    # ------------------------------------------------------------------
    def _browse_input_folder(self) -> None:
        start_dir = self.input_path_edit.text().strip() or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Google Photos Takeout Input Root", start_dir
        )
        if chosen:
            self.input_path_edit.setText(str(Path(chosen)))

    def _browse_output_folder(self) -> None:
        start_dir = self.output_path_edit.text().strip() or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Output Root Directory", start_dir
        )
        if chosen:
            self.output_path_edit.setText(str(Path(chosen)))

    def _start_scan(self) -> None:
        raw_in = self.input_path_edit.text().strip()
        if not raw_in or not Path(raw_in).is_dir():
            QMessageBox.warning(
                self,
                "Invalid Input Folder",
                "Please select an existing Takeout Input Root directory.",
            )
            return

        self.progress_bar.setRange(0, 0)
        self.current_file_label.setText("Scanning Takeout folder recursively...")
        self.run_counts_label.setText("Scanning...")

        self._scan_worker = ScanWorker(Path(raw_in))
        self._scan_worker.progress.connect(self._on_scan_progress)
        self._scan_worker.finished_scan.connect(self._on_scan_finished)
        self._scan_worker.failed.connect(self._on_worker_failed)
        self._scan_worker.finished.connect(self._on_worker_cleanup)
        self._scan_worker.start()
        self._set_controls_locked(True)

    def _on_scan_progress(self, count: int, rel_folder: str) -> None:
        self.current_file_label.setText(f"Scanning ({count:,} media files found)... {rel_folder}")

    def _on_scan_finished(self, result: ScanResult) -> None:
        self._scan_result = result
        if result.sample_item is not None:
            self._sample_item = result.sample_item

        self.stat_total_pill.setText(f"Total Media: {result.total_media:,}")
        self.stat_matched_pill.setText(f"Matched JSON: {result.matched_count:,}")
        self.stat_unmatched_pill.setText(f"Unmatched: {result.unmatched_count:,}")

        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100 if result.total_media > 0 else 0)
        self.current_file_label.setText(
            f"Scan complete: {result.total_media:,} media files "
            f"({result.matched_count:,} matched JSON, {result.unmatched_count:,} unmatched)."
        )
        self.run_counts_label.setText(f"Scanned {result.total_media:,} files")
        self._refresh_live_state()

    def _start_run(self) -> None:
        in_path = Path(self.input_path_edit.text().strip())
        out_path = Path(self.output_path_edit.text().strip())
        pattern = self.pattern_edit.text().strip()

        if not in_path.is_dir():
            QMessageBox.warning(
                self, "Invalid Input Folder", "Takeout Input Root does not exist."
            )
            return

        valid, err = validate_folder_pattern(pattern)
        if not valid:
            QMessageBox.warning(self, "Invalid Folder Pattern", err)
            return

        try:
            out_path.resolve().relative_to(in_path.resolve())
            QMessageBox.warning(
                self,
                "Unsafe Output Directory",
                "Output Root Directory cannot be the same as or inside the Takeout Input Root.",
            )
            return
        except ValueError:
            pass

        if self._app_settings.remember_paths:
            self._qsettings.setValue("paths/input_root", str(in_path))
            self._qsettings.setValue("paths/output_root", str(out_path))

        config = RunConfig(
            input_root=in_path,
            output_root=out_path,
            metadata=self.get_metadata_selection(),
            folder_pattern=pattern,
            scope=self.get_selected_scope(),
            filename_rule=self._filename_rule,
            settings=self._app_settings,
        )

        self.log_model.clear()
        self.export_csv_btn.setEnabled(False)
        self.progress_bar.setRange(0, 0)
        self.current_file_label.setText("Preparing run...")
        self.run_counts_label.setText("Running...")

        self._run_worker = OrganizeWorker(
            config=config,
            scan_result=self._scan_result,
            exiftool_path=self._exiftool_path,
        )
        self._run_worker.item_started.connect(self._on_run_item_started)
        self._run_worker.item_finished.connect(self._on_run_item_finished)
        self._run_worker.finished_run.connect(self._on_run_finished)
        self._run_worker.failed.connect(self._on_worker_failed)
        self._run_worker.finished.connect(self._on_worker_cleanup)
        self._run_worker.start()
        self._set_controls_locked(True)

    def _on_run_item_started(self, idx: int, total: int, rel_path: str) -> None:
        if total <= 0:
            self.progress_bar.setRange(0, 0)
            self.current_file_label.setText(rel_path)
            return
        self.progress_bar.setRange(0, total)
        self.progress_bar.setValue(idx - 1)
        self.current_file_label.setText(f"[{idx:,}/{total:,}] Processing: {rel_path}")

    def _on_run_item_finished(self, idx: int, total: int, result: ProcessResult) -> None:
        self.log_model.add_result(result)
        self.export_csv_btn.setEnabled(True)
        if total > 0:
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(idx)
        if self._app_settings.auto_scroll_log:
            self.log_table.scrollToBottom()

    def _on_run_finished(self, summary: RunSummary) -> None:
        self.progress_bar.setRange(0, max(summary.total_planned, 1))
        self.progress_bar.setValue(summary.processed if summary.total_planned else 0)

        status_word = "Cancelled" if summary.cancelled else "Completed"
        self.run_counts_label.setText(
            f"{status_word}: {summary.embedded:,} embedded · "
            f"{summary.copied_no_json:,} no JSON · "
            f"{summary.warnings:,} warnings · {summary.errors:,} errors"
        )
        if summary.errors > 0:
            self.run_counts_label.setObjectName("BadgeRed")
        elif summary.warnings > 0 or summary.cancelled:
            self.run_counts_label.setObjectName("BadgeAmber")
        else:
            self.run_counts_label.setObjectName("BadgeGreen")
        self.run_counts_label.style().unpolish(self.run_counts_label)
        self.run_counts_label.style().polish(self.run_counts_label)

        self.current_file_label.setText(
            f"{status_word} {summary.processed:,} of {summary.total_planned:,} file(s) "
            f"in {summary.elapsed_seconds:.1f}s. Source files were not modified."
        )
        self.export_csv_btn.setEnabled(self.log_model.rowCount() > 0)

    def _on_worker_failed(self, error_message: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.current_file_label.setText(f"Failed: {error_message}")
        self.run_counts_label.setText("Error")
        self.run_counts_label.setObjectName("BadgeRed")
        self.run_counts_label.style().unpolish(self.run_counts_label)
        self.run_counts_label.style().polish(self.run_counts_label)
        QMessageBox.critical(self, "Operation Failed", error_message)

    def _on_worker_cleanup(self) -> None:
        if self._scan_worker and not self._scan_worker.isRunning():
            self._scan_worker.deleteLater()
            self._scan_worker = None
        if self._run_worker and not self._run_worker.isRunning():
            self._run_worker.deleteLater()
            self._run_worker = None
        self._set_controls_locked(False)

    def _cancel_active_task(self) -> None:
        if self._scan_worker and self._scan_worker.isRunning():
            self._scan_worker.cancel()
            self.current_file_label.setText("Cancelling scan...")
        if self._run_worker and self._run_worker.isRunning():
            self._run_worker.cancel()
            self.current_file_label.setText("Cancelling after current file finishes...")
        self.cancel_btn.setEnabled(False)

    def _open_output_folder(self) -> None:
        raw_out = self.output_path_edit.text().strip()
        if not raw_out:
            QMessageBox.information(
                self, "No Output Folder", "Please select an Output Root Directory first."
            )
            return
        out_path = Path(raw_out)
        if not out_path.exists():
            QMessageBox.information(
                self,
                "Folder Not Created Yet",
                f"Output folder does not exist yet:\n{out_path}\n\nClick 'Start Run' to create it.",
            )
            return
        if sys.platform == "win32":
            os.startfile(str(out_path))
        else:
            subprocess.Popen(["xdg-open", str(out_path)])

    def _on_log_filter_changed(self) -> None:
        status_val = self.status_filter_combo.currentData() or "ALL"
        self.log_proxy.set_status_filter(status_val)
        self.log_proxy.set_search_text(self.search_log_edit.text())

    def _export_log_csv(self) -> None:
        if self.log_model.rowCount() == 0:
            QMessageBox.information(
                self, "Nothing to Export", "Run an operation first to populate the activity log."
            )
            return
        default_dir = self.output_path_edit.text().strip() or str(Path.home())
        default_file = str(Path(default_dir) / "takeout_organizer_log.csv")
        csv_file, _ = QFileDialog.getSaveFileName(
            self, "Export Activity Log to CSV", default_file, "CSV Files (*.csv)"
        )
        if not csv_file:
            return
        try:
            visible = self.log_proxy.get_visible_results()
            written = self.log_model.export_csv(Path(csv_file), visible_rows=visible)
            QMessageBox.information(
                self,
                "CSV Exported",
                f"Exported {written:,} log row(s) to:\n{csv_file}",
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "CSV Export Failed", str(exc))

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._app_settings.remember_paths:
            self._qsettings.setValue("paths/input_root", self.input_path_edit.text().strip())
            self._qsettings.setValue("paths/output_root", self.output_path_edit.text().strip())
        if self._scan_worker and self._scan_worker.isRunning():
            self._scan_worker.cancel()
            self._scan_worker.wait(3000)
        if self._run_worker and self._run_worker.isRunning():
            self._run_worker.cancel()
            self._run_worker.wait(5000)
        super().closeEvent(event)
