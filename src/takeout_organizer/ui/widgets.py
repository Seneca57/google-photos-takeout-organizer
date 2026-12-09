"""Reusable light-mode UI widgets and high-performance log table model."""

from __future__ import annotations

import csv
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from takeout_organizer.models import ProcessResult, ProcessStatus


class CardWidget(QFrame):
    """Crisp card container with section-specific gradient background and numbered header."""

    def __init__(
        self,
        title: str,
        step_number: str | None = None,
        section_id: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName(f"CardSection{section_id}" if section_id else "Card")
        self.setFrameShape(QFrame.Shape.StyledPanel)

        self.root_layout = QVBoxLayout(self)
        self.root_layout.setContentsMargins(14, 10, 14, 10)
        self.root_layout.setSpacing(7)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        if step_number is not None:
            badge = QLabel(step_number)
            badge.setObjectName(f"StepBadge{section_id}" if section_id else "CardStepBadge")
            header.addWidget(badge)

        title_lbl = QLabel(title)
        title_lbl.setObjectName("CardTitle")
        header.addWidget(title_lbl)
        header.addStretch(1)

        self.header_layout = header
        self.root_layout.addLayout(header)

        self.body_layout = QVBoxLayout()
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(7)
        self.root_layout.addLayout(self.body_layout)


class SummaryItem(QWidget):
    """Compact key/value cell inside the Pre-Run Summary Strip."""

    def __init__(self, key_text: str, value_text: str = "—", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.setSpacing(1)

        self.key_label = QLabel(key_text)
        self.key_label.setObjectName("SummaryKey")
        self.val_label = QLabel(value_text)
        self.val_label.setObjectName("SummaryVal")
        self.val_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        layout.addWidget(self.key_label)
        layout.addWidget(self.val_label)

    def set_value(self, text: str, tooltip: str | None = None) -> None:
        self.val_label.setText(text)
        self.val_label.setToolTip(tooltip if tooltip is not None else text)


class LogTableModel(QAbstractTableModel):
    """Table model storing ProcessResult rows for the filterable execution log."""

    HEADERS = (
        "Status",
        "Source File",
        "Matched JSON",
        "Destination Path",
        "Details / Errors",
    )

    _STATUS_COLORS: dict[ProcessStatus, tuple[QColor, QColor]] = {
        ProcessStatus.EMBEDDED: (QColor("#047857"), QColor("#ECFDF5")),
        ProcessStatus.COPIED_NO_JSON: (QColor("#1D4ED8"), QColor("#EFF6FF")),
        ProcessStatus.WARNING: (QColor("#B45309"), QColor("#FFFBEB")),
        ProcessStatus.ERROR: (QColor("#BE123C"), QColor("#FFF1F2")),
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rows: list[ProcessResult] = []
        self._bold_font = QFont()
        self._bold_font.setBold(True)

    @property
    def rows(self) -> list[ProcessResult]:
        return self._rows

    def clear(self) -> None:
        self.beginResetModel()
        self._rows.clear()
        self.endResetModel()

    def add_result(self, result: ProcessResult) -> None:
        row_idx = len(self._rows)
        self.beginInsertRows(QModelIndex(), row_idx, row_idx)
        self._rows.append(result)
        self.endInsertRows()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self.HEADERS)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.HEADERS[section]
        return None

    def _cell_text(self, row: ProcessResult, col: int) -> str:
        if col == 0:
            return row.status.value
        if col == 1:
            return str(row.source_path)
        if col == 2:
            return row.json_path.name if row.json_path else "—"
        if col == 3:
            return str(row.destination_path) if row.destination_path else "—"
        if col == 4:
            return row.details
        return ""

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = self._rows[index.row()]
        col = index.column()

        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            if col == 2 and role == Qt.ItemDataRole.ToolTipRole and row.json_path:
                return str(row.json_path)
            return self._cell_text(row, col)

        if col == 0:
            fg, bg = self._STATUS_COLORS.get(
                row.status, (QColor("#0F172A"), QColor("#F8FAFC"))
            )
            if role == Qt.ItemDataRole.ForegroundRole:
                return QBrush(fg)
            if role == Qt.ItemDataRole.BackgroundRole:
                return QBrush(bg)
            if role == Qt.ItemDataRole.FontRole:
                return self._bold_font
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return int(Qt.AlignmentFlag.AlignCenter)

        return None

    def export_csv(self, csv_path: Path, visible_rows: list[ProcessResult] | None = None) -> int:
        rows_to_export = visible_rows if visible_rows is not None else self._rows
        with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(self.HEADERS)
            for row in rows_to_export:
                writer.writerow(
                    [
                        row.status.value,
                        str(row.source_path),
                        str(row.json_path) if row.json_path else "",
                        str(row.destination_path) if row.destination_path else "",
                        row.details,
                    ]
                )
        return len(rows_to_export)


class LogFilterProxyModel(QSortFilterProxyModel):
    """Filter execution log rows by Status dropdown and free-text query."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._status_filter: str = "ALL"
        self._search_text: str = ""

    def set_status_filter(self, status_value: str) -> None:
        self.beginFilterChange()
        self._status_filter = status_value
        self.endFilterChange()

    def set_search_text(self, text: str) -> None:
        self.beginFilterChange()
        self._search_text = text.strip().lower()
        self.endFilterChange()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        if not isinstance(model, LogTableModel):
            return True
        row = model.rows[source_row]

        if self._status_filter != "ALL" and row.status.value != self._status_filter:
            return False

        if self._search_text:
            haystack = " ".join(
                [
                    row.status.value,
                    str(row.source_path),
                    str(row.json_path or ""),
                    str(row.destination_path or ""),
                    row.details,
                ]
            ).lower()
            return self._search_text in haystack

        return True

    def get_visible_results(self) -> list[ProcessResult]:
        model = self.sourceModel()
        if not isinstance(model, LogTableModel):
            return []
        results: list[ProcessResult] = []
        for proxy_row in range(self.rowCount()):
            src_idx = self.mapToSource(self.index(proxy_row, 0))
            results.append(model.rows[src_idx.row()])
        return results
