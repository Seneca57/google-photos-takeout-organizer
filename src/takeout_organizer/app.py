"""Application entry point for Google Photos Takeout Metadata & Organizer."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from takeout_organizer.ui.main_window import MainWindow
from takeout_organizer.ui.theme import get_light_stylesheet


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("Google Photos Takeout Organizer")
    app.setOrganizationName("TakeoutOrganizer")
    app.setStyle("Fusion")
    default_font = QFont("Segoe UI")
    default_font.setPixelSize(14)
    app.setFont(default_font)
    app.setStyleSheet(get_light_stylesheet(14))

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
