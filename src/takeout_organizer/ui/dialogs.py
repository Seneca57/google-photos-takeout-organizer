"""Settings Dialog and custom {Filename} Definition Dialog."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from takeout_organizer.file_organizer import apply_extension_case, render_filename_stem
from takeout_organizer.models import (
    AppSettings,
    CounterScope,
    DateStampOption,
    ExtensionCase,
    FilenameMode,
    FilenameRule,
    TimezoneMode,
)


class SettingsDialog(QDialog):
    """Application settings dialog (font size, timezone, extension case, collisions, UX)."""

    def __init__(
        self,
        current_settings: AppSettings,
        on_apply: Callable[[AppSettings], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Application Settings")
        self.setModal(True)
        self.setMinimumWidth(560)

        self._initial_settings = replace(current_settings)
        self._on_apply = on_apply
        self._build_ui()
        self._load_settings(current_settings)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)

        # --- Appearance & Readability ---
        ui_group = QGroupBox("Appearance && Readability")
        ui_layout = QVBoxLayout(ui_group)
        ui_layout.setSpacing(8)

        size_row = QHBoxLayout()
        size_row.setSpacing(10)
        size_lbl = QLabel("Interface Font Size:")
        size_lbl.setObjectName("FieldLabel")

        self.font_slider = QSlider(Qt.Orientation.Horizontal)
        self.font_slider.setRange(11, 22)
        self.font_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.font_slider.setTickInterval(1)

        self.font_spin = QSpinBox()
        self.font_spin.setRange(11, 22)
        self.font_spin.setSuffix(" px")
        self.font_spin.setFixedWidth(92)

        self.font_slider.valueChanged.connect(self.font_spin.setValue)
        self.font_spin.valueChanged.connect(self.font_slider.setValue)
        self.font_spin.valueChanged.connect(self._update_font_preview)

        size_row.addWidget(size_lbl)
        size_row.addWidget(self.font_slider, stretch=1)
        size_row.addWidget(self.font_spin)
        ui_layout.addLayout(size_row)

        # Quick size presets (apply immediately to slider/spinbox AND live app preview!)
        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        preset_lbl = QLabel("Quick presets:")
        preset_lbl.setObjectName("MutedHint")
        preset_row.addWidget(preset_lbl)
        for label, px in (
            ("Compact (12px)", 12),
            ("Standard (14px)", 14),
            ("Large (16px)", 16),
            ("XL (19px)", 19),
        ):
            btn = QPushButton(label)
            btn.clicked.connect(lambda _checked=False, v=px: self._select_preset_font(v))
            preset_row.addWidget(btn)
        preset_row.addStretch(1)
        ui_layout.addLayout(preset_row)

        self.font_preview_label = QLabel(
            "Sample text: 2024\\08\\IMG_1234.jpg — Easy to read on high-DPI displays."
        )
        self.font_preview_label.setWordWrap(True)
        ui_layout.addWidget(self.font_preview_label)
        layout.addWidget(ui_group)

        # --- Organization & Naming Preferences ---
        org_group = QGroupBox("Organization && Metadata Preferences")
        org_form = QFormLayout(org_group)
        org_form.setSpacing(8)
        org_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.tz_combo = QComboBox()
        self.tz_combo.addItem("Local System Time (Recommended)", TimezoneMode.LOCAL.value)
        self.tz_combo.addItem("UTC (Coordinated Universal Time)", TimezoneMode.UTC.value)
        org_form.addRow("Date/Time Timezone:", self.tz_combo)

        self.ext_case_combo = QComboBox()
        self.ext_case_combo.addItem("Keep Original (.jpg / .JPG)", ExtensionCase.KEEP.value)
        self.ext_case_combo.addItem("Force Lowercase (.jpg)", ExtensionCase.LOWER.value)
        self.ext_case_combo.addItem("Force Uppercase (.JPG)", ExtensionCase.UPPER.value)
        org_form.addRow("File Extension Case:", self.ext_case_combo)

        self.collision_combo = QComboBox()
        self.collision_combo.addItem("Underscore suffix (_1, _2)", "_")
        self.collision_combo.addItem("Hyphen suffix (-1, -2)", "-")
        self.collision_combo.addItem("Parentheses suffix ( (1), (2))", " ()")
        org_form.addRow("Collision Suffix Style:", self.collision_combo)
        layout.addWidget(org_group)

        # --- General Behavior ---
        gen_group = QGroupBox("General Behavior")
        gen_layout = QVBoxLayout(gen_group)
        gen_layout.setSpacing(6)

        self.remember_paths_cb = QCheckBox(
            "Remember last selected Input && Output folders on startup"
        )
        self.auto_scroll_cb = QCheckBox(
            "Auto-scroll the Activity Log to the newest entry during runs"
        )
        gen_layout.addWidget(self.remember_paths_cb)
        gen_layout.addWidget(self.auto_scroll_cb)
        layout.addWidget(gen_group)

        # --- Dialog Footer Buttons ---
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.reset_btn = QPushButton("Reset to Defaults")
        self.reset_btn.clicked.connect(self._reset_defaults)

        self.apply_btn = QPushButton("Apply")
        self.apply_btn.clicked.connect(self._apply_now)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.reject)

        self.ok_btn = QPushButton("Save && Close")
        self.ok_btn.setObjectName("PrimaryButton")
        self.ok_btn.clicked.connect(self._save_and_close)

        btn_row.addWidget(self.reset_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.apply_btn)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.ok_btn)
        layout.addLayout(btn_row)

    def _select_preset_font(self, px: int) -> None:
        self.font_spin.setValue(px)
        self._apply_now()

    def _load_settings(self, settings: AppSettings) -> None:
        self.font_spin.setValue(max(11, min(22, settings.font_size)))
        self._update_font_preview(self.font_spin.value())

        idx = self.tz_combo.findData(settings.timezone_mode.value)
        if idx >= 0:
            self.tz_combo.setCurrentIndex(idx)

        idx = self.ext_case_combo.findData(settings.extension_case.value)
        if idx >= 0:
            self.ext_case_combo.setCurrentIndex(idx)

        idx = self.collision_combo.findData(settings.collision_style)
        if idx >= 0:
            self.collision_combo.setCurrentIndex(idx)

        self.remember_paths_cb.setChecked(settings.remember_paths)
        self.auto_scroll_cb.setChecked(settings.auto_scroll_log)

    def _update_font_preview(self, px: int) -> None:
        self.font_preview_label.setStyleSheet(
            f"background-color: #F8FAFC; border: 1px solid #94A3B8; border-radius: 6px; "
            f"padding: 8px 10px; font-size: {px}px; font-weight: 600; color: #0F172A;"
        )

    def get_settings(self) -> AppSettings:
        tz_raw = str(self.tz_combo.currentData() or TimezoneMode.LOCAL.value)
        ext_raw = str(self.ext_case_combo.currentData() or ExtensionCase.KEEP.value)
        coll_raw = str(self.collision_combo.currentData() or "_")
        return AppSettings(
            font_size=int(self.font_spin.value()),
            remember_paths=self.remember_paths_cb.isChecked(),
            auto_scroll_log=self.auto_scroll_cb.isChecked(),
            timezone_mode=TimezoneMode(tz_raw),
            collision_style=coll_raw,
            extension_case=ExtensionCase(ext_raw),
        )

    def _reset_defaults(self) -> None:
        self._load_settings(AppSettings())
        self._apply_now()

    def _apply_now(self) -> None:
        if self._on_apply:
            self._on_apply(self.get_settings())
        self.adjustSize()

    def _save_and_close(self) -> None:
        self._apply_now()
        self.accept()


class FilenameDefinitionDialog(QDialog):
    """Second definition dialog controlling how {Filename} expands during runs."""

    def __init__(
        self,
        current_rule: FilenameRule,
        sample_original_stem: str = "IMG_1234",
        sample_ext: str = ".jpg",
        sample_dt: datetime | None = None,
        extension_case: ExtensionCase = ExtensionCase.KEEP,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Define {Filename} Naming Rule")
        self.setModal(True)
        self.setMinimumWidth(580)

        self._sample_stem = sample_original_stem or "IMG_1234"
        self._sample_ext = sample_ext or ".jpg"
        self._sample_dt = sample_dt or datetime(2024, 8, 15, 14, 30, 0)
        self._ext_case = extension_case

        self._build_ui()
        self._load_rule(current_rule)
        self._refresh_preview()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)

        intro = QLabel(
            "Configure what the {Filename} token resolves to when files are copied to the Output Root."
        )
        intro.setObjectName("MutedHint")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        # --- Mode Selection ---
        mode_group = QGroupBox("Filename Mode")
        mode_layout = QVBoxLayout(mode_group)
        mode_layout.setSpacing(6)

        self.mode_btn_group = QButtonGroup(self)
        self.rb_original = QRadioButton(
            "Keep Original Source Filename (e.g., IMG_1234.jpg)"
        )
        self.rb_custom = QRadioButton(
            "Custom Filename Pattern (Fixed Letters + Sequential Numbering)"
        )
        self.mode_btn_group.addButton(self.rb_original)
        self.mode_btn_group.addButton(self.rb_custom)
        self.rb_original.toggled.connect(self._on_mode_changed)

        mode_layout.addWidget(self.rb_original)
        mode_layout.addWidget(self.rb_custom)
        layout.addWidget(mode_group)

        # --- Custom Builder Controls ---
        self.custom_group = QGroupBox("Custom {Filename} Builder")
        form = QFormLayout(self.custom_group)
        form.setSpacing(9)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.prefix_edit = QLineEdit()
        self.prefix_edit.setPlaceholderText("e.g., Trip_  or  FAM-  or  IMG")
        self.prefix_edit.textChanged.connect(self._refresh_preview)
        form.addRow("Fixed Prefix Letters:", self.prefix_edit)

        self.date_stamp_combo = QComboBox()
        self.date_stamp_combo.addItem("None", DateStampOption.NONE.value)
        self.date_stamp_combo.addItem(
            "YYYYMMDD (e.g., 20240815)", DateStampOption.YYYYMMDD.value
        )
        self.date_stamp_combo.addItem(
            "YYYY-MM-DD (e.g., 2024-08-15)", DateStampOption.YYYY_MM_DD.value
        )
        self.date_stamp_combo.addItem(
            "YYYYMMDD_HHMMSS (e.g., 20240815_143000)",
            DateStampOption.YYYYMMDD_HHMMSS.value,
        )
        self.date_stamp_combo.currentIndexChanged.connect(self._refresh_preview)
        form.addRow("Optional Date Stamp:", self.date_stamp_combo)

        self.include_orig_cb = QCheckBox(
            "Also keep original filename stem inside custom name"
        )
        self.include_orig_cb.toggled.connect(self._refresh_preview)
        form.addRow("", self.include_orig_cb)

        # Sequential numbering controls
        self.use_numbering_cb = QCheckBox("Enable sequential numbering")
        self.use_numbering_cb.toggled.connect(self._on_numbering_toggled)
        form.addRow("Numbering:", self.use_numbering_cb)

        num_row = QHBoxLayout()
        num_row.setSpacing(10)

        digits_lbl = QLabel("Digits:")
        self.digits_spin = QSpinBox()
        self.digits_spin.setRange(1, 8)
        self.digits_spin.setValue(4)
        self.digits_spin.setToolTip("Zero-padded width (e.g., 4 digits -> 0001, 0002)")
        self.digits_spin.valueChanged.connect(self._refresh_preview)

        start_lbl = QLabel("Start at:")
        self.start_spin = QSpinBox()
        self.start_spin.setRange(0, 999999)
        self.start_spin.setValue(1)
        self.start_spin.valueChanged.connect(self._refresh_preview)

        num_row.addWidget(digits_lbl)
        num_row.addWidget(self.digits_spin)
        num_row.addWidget(start_lbl)
        num_row.addWidget(self.start_spin)
        num_row.addStretch(1)
        form.addRow("", num_row)

        self.scope_combo = QComboBox()
        self.scope_combo.addItem(
            "Reset per destination folder (0001 in each folder)",
            CounterScope.PER_FOLDER.value,
        )
        self.scope_combo.addItem(
            "Continuous across entire run (0001, 0002, ...)",
            CounterScope.GLOBAL.value,
        )
        self.scope_combo.currentIndexChanged.connect(self._refresh_preview)
        form.addRow("Counter Scope:", self.scope_combo)

        self.suffix_edit = QLineEdit()
        self.suffix_edit.setPlaceholderText("Optional trailing letters (e.g., _archive)")
        self.suffix_edit.textChanged.connect(self._refresh_preview)
        form.addRow("Fixed Suffix Letters:", self.suffix_edit)

        self.sep_combo = QComboBox()
        self.sep_combo.addItem("Underscore (_)", "_")
        self.sep_combo.addItem("Hyphen (-)", "-")
        self.sep_combo.addItem("Space ( )", " ")
        self.sep_combo.addItem("None (direct join, e.g. IMG0001)", "")
        self.sep_combo.currentIndexChanged.connect(self._refresh_preview)
        form.addRow("Part Separator:", self.sep_combo)

        layout.addWidget(self.custom_group)

        # --- Live 3-File Preview ---
        pv_frame = QFrame()
        pv_frame.setObjectName("PreviewBox")
        pv_layout = QVBoxLayout(pv_frame)
        pv_layout.setContentsMargins(12, 9, 12, 9)
        pv_layout.setSpacing(4)

        pv_hdr = QLabel("LIVE {Filename}.{ext} PREVIEW (FIRST 3 FILES)")
        pv_hdr.setObjectName("SummaryKey")
        self.preview_label = QLabel("")
        self.preview_label.setObjectName("PreviewPath")
        self.preview_label.setWordWrap(True)
        self.preview_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        pv_layout.addWidget(pv_hdr)
        pv_layout.addWidget(self.preview_label)
        layout.addWidget(pv_frame)

        # --- Dialog Footer ---
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        reset_btn = QPushButton("Reset to Original")
        reset_btn.clicked.connect(lambda: self._load_rule(FilenameRule()))

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)

        ok_btn = QPushButton("Apply {Filename} Rule")
        ok_btn.setObjectName("PrimaryButton")
        ok_btn.clicked.connect(self.accept)

        btn_row.addWidget(reset_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

    def _load_rule(self, rule: FilenameRule) -> None:
        self.rb_original.setChecked(rule.mode == FilenameMode.ORIGINAL)
        self.rb_custom.setChecked(rule.mode == FilenameMode.CUSTOM)
        self.prefix_edit.setText(rule.prefix)
        self.suffix_edit.setText(rule.suffix)
        self.include_orig_cb.setChecked(rule.include_original_name)

        idx = self.date_stamp_combo.findData(rule.date_stamp.value)
        if idx >= 0:
            self.date_stamp_combo.setCurrentIndex(idx)

        self.use_numbering_cb.setChecked(rule.use_numbering)
        self.digits_spin.setValue(max(1, min(8, rule.digits)))
        self.start_spin.setValue(max(0, rule.start_number))

        idx = self.scope_combo.findData(rule.counter_scope.value)
        if idx >= 0:
            self.scope_combo.setCurrentIndex(idx)

        idx = self.sep_combo.findData(rule.separator)
        if idx >= 0:
            self.sep_combo.setCurrentIndex(idx)

        self._on_mode_changed()
        self._on_numbering_toggled()
        self._refresh_preview()

    def _on_mode_changed(self) -> None:
        is_custom = self.rb_custom.isChecked()
        self.custom_group.setEnabled(is_custom)
        self._refresh_preview()

    def _on_numbering_toggled(self) -> None:
        enabled = self.use_numbering_cb.isChecked()
        self.digits_spin.setEnabled(enabled)
        self.start_spin.setEnabled(enabled)
        self.scope_combo.setEnabled(enabled)
        self._refresh_preview()

    def get_rule(self) -> FilenameRule:
        date_raw = str(self.date_stamp_combo.currentData() or DateStampOption.NONE.value)
        scope_raw = str(self.scope_combo.currentData() or CounterScope.PER_FOLDER.value)
        sep_raw = self.sep_combo.currentData()
        return FilenameRule(
            mode=FilenameMode.CUSTOM if self.rb_custom.isChecked() else FilenameMode.ORIGINAL,
            prefix=self.prefix_edit.text(),
            suffix=self.suffix_edit.text(),
            include_original_name=self.include_orig_cb.isChecked(),
            date_stamp=DateStampOption(date_raw),
            use_numbering=self.use_numbering_cb.isChecked(),
            digits=int(self.digits_spin.value()),
            start_number=int(self.start_spin.value()),
            counter_scope=CounterScope(scope_raw),
            separator="" if sep_raw is None else str(sep_raw),
        )

    def _refresh_preview(self) -> None:
        rule = self.get_rule()
        ext = apply_extension_case(self._sample_ext, self._ext_case)
        if rule.mode == FilenameMode.ORIGINAL:
            self.preview_label.setText(
                f"{self._sample_stem}.{ext}   (source filenames kept as-is)"
            )
            return

        samples = [
            f"{render_filename_stem(rule, self._sample_stem, self._sample_dt, rule.start_number + i)}.{ext}"
            for i in range(3)
        ]
        self.preview_label.setText("   ·   ".join(samples))
