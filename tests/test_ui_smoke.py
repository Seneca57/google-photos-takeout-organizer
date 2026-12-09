"""Headless UI smoke tests verifying defaults, Settings/Filename dialogs, live preview, and CSV export."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from takeout_organizer.models import (
    DEFAULT_FOLDER_PATTERN,
    AppSettings,
    FilenameMode,
    FilenameRule,
    ProcessResult,
    ProcessStatus,
)
from takeout_organizer.ui.dialogs import FilenameDefinitionDialog, SettingsDialog
from takeout_organizer.ui.main_window import MainWindow
from takeout_organizer.ui.theme import get_light_stylesheet


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
        app.setStyle("Fusion")
        app.setStyleSheet(get_light_stylesheet(13))
    return app


def test_mainwindow_defaults_settings_and_live_preview(tmp_path: Path) -> None:
    _get_app()
    win = MainWindow(load_persisted_settings=False)
    try:
        # Default checkboxes match specification
        assert win.cb_datetime.isChecked() is True
        assert win.cb_gps.isChecked() is True
        assert win.cb_description.isChecked() is True
        assert win.cb_people.isChecked() is False
        assert win.cb_filename.isChecked() is False
        assert win.readonly_toggle.isChecked() is True

        # Default hierarchy pattern
        assert win.pattern_edit.text() == DEFAULT_FOLDER_PATTERN
        assert "2024\\08\\IMG_1234.jpg" in win.preview_path_label.text()

        # Font size adjustment updates stylesheet & button label
        win._apply_app_settings(AppSettings(font_size=16), persist=False)
        assert "16px" in win.settings_btn.text()

        # Custom {Filename} rule flows directly into live path preview & summary strip
        win._filename_rule = FilenameRule(
            mode=FilenameMode.CUSTOM,
            prefix="Vac_",
            digits=4,
            start_number=1,
        )
        win._refresh_live_state()
        assert "2024\\08\\Vac_0001.jpg" in win.preview_path_label.text()
        assert "Custom:" in win.sum_filename.val_label.text()

        # Summary strip updates when toggling metadata
        win.cb_people.setChecked(True)
        assert "4 of 5" in win.meta_count_badge.text()
        assert "4 of 5" in win.sum_meta.val_label.text()

        # Log filtering and CSV export
        win.log_model.add_result(
            ProcessResult(
                status=ProcessStatus.EMBEDDED,
                source_path=Path("C:/in/a.jpg"),
                json_path=Path("C:/in/a.jpg.json"),
                destination_path=Path("C:/out/2024/08/Vac_0001.jpg"),
                details="Embedded: Date/Time, GPS",
            )
        )
        win.log_model.add_result(
            ProcessResult(
                status=ProcessStatus.COPIED_NO_JSON,
                source_path=Path("C:/in/b.jpg"),
                json_path=None,
                destination_path=Path("C:/out/2024/08/Vac_0002.jpg"),
                details="Organized using file modified date fallback",
            )
        )

        assert win.log_proxy.rowCount() == 2
        win.status_filter_combo.setCurrentText(ProcessStatus.COPIED_NO_JSON.value)
        assert win.log_proxy.rowCount() == 1

        csv_out = tmp_path / "log.csv"
        written = win.log_model.export_csv(csv_out, win.log_proxy.get_visible_results())
        assert written == 1
        assert "Copied (No JSON)" in csv_out.read_text(encoding="utf-8-sig")
    finally:
        win.close()


def test_settings_and_filename_dialogs() -> None:
    from takeout_organizer.models import CounterScope, DateStampOption, ExtensionCase, TimezoneMode

    _get_app()
    win = MainWindow(load_persisted_settings=False)
    try:
        # Full round-trip Save & Close with real _apply_app_settings(persist=True)
        sdlg = SettingsDialog(
            current_settings=win._app_settings,
            on_apply=lambda s: win._apply_app_settings(s, persist=True),
            parent=win,
        )
        sdlg._select_preset_font(16)
        assert win._app_settings.font_size == 16
        assert "16px" in win.settings_btn.text()

        sdlg.font_spin.setValue(18)
        sdlg._save_and_close()
        assert sdlg.result() == SettingsDialog.DialogCode.Accepted
        assert win._app_settings.font_size == 18
        assert isinstance(win._app_settings.timezone_mode, TimezoneMode)
        assert isinstance(win._app_settings.extension_case, ExtensionCase)

        # Direct menu font adjustment helpers
        win._adjust_font_size(1)
        assert win._app_settings.font_size == 19
        win._set_font_size(14)
        assert win._app_settings.font_size == 14
        sdlg.close()

        # FilenameDefinitionDialog full round-trip + save persistence
        fdlg = FilenameDefinitionDialog(current_rule=FilenameRule(), parent=win)
        fdlg.rb_custom.setChecked(True)
        fdlg.prefix_edit.setText("FAMILY_")
        fdlg.digits_spin.setValue(5)
        fdlg.start_spin.setValue(42)
        rule = fdlg.get_rule()
        assert rule.mode == FilenameMode.CUSTOM
        assert rule.prefix == "FAMILY_"
        assert rule.digits == 5
        assert rule.start_number == 42
        assert isinstance(rule.date_stamp, DateStampOption)
        assert isinstance(rule.counter_scope, CounterScope)
        assert "FAMILY_00042.jpg" in fdlg.preview_label.text()
        assert "FAMILY_00044.jpg" in fdlg.preview_label.text()
        win._save_filename_rule(rule)
        fdlg.close()
    finally:
        win.close()
