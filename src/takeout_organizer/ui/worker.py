"""Background QThread workers for non-blocking scanning and Takeout processing."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from takeout_organizer.file_organizer import TakeoutOrganizerPipeline
from takeout_organizer.json_matcher import scan_takeout_directory
from takeout_organizer.models import (
    MediaItem,
    ProcessResult,
    RunConfig,
    RunSummary,
    ScanResult,
)


class ScanWorker(QThread):
    """Recursively scans Takeout input root without blocking the Qt UI thread."""

    progress = Signal(int, str)  # (media_count_so_far, current_relative_folder)
    finished_scan = Signal(object)  # ScanResult
    failed = Signal(str)

    def __init__(self, input_root: Path) -> None:
        super().__init__()
        self.input_root = input_root
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            result = scan_takeout_directory(
                self.input_root,
                progress_callback=lambda count, folder: self.progress.emit(count, folder),
                cancel_check=self._cancel_event.is_set,
            )
            self.finished_scan.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class OrganizeWorker(QThread):
    """Runs copy + ExifTool metadata embedding in the background with cancellation."""

    item_started = Signal(int, int, str)  # (index, total, relative_source_path)
    item_finished = Signal(int, int, object)  # (index, total, ProcessResult)
    finished_run = Signal(object)  # RunSummary
    failed = Signal(str)

    def __init__(
        self,
        config: RunConfig,
        scan_result: ScanResult | None = None,
        exiftool_path: Path | None = None,
    ) -> None:
        super().__init__()
        self.config = config
        self.scan_result = scan_result
        self.exiftool_path = exiftool_path
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            scan_res = self.scan_result
            if scan_res is None or scan_res.input_root.resolve() != self.config.input_root.resolve():
                self.item_started.emit(0, 0, "Scanning input folder...")
                scan_res = scan_takeout_directory(
                    self.config.input_root,
                    cancel_check=self._cancel_event.is_set,
                )

            if self._cancel_event.is_set():
                self.finished_run.emit(RunSummary(cancelled=True))
                return

            pipeline = TakeoutOrganizerPipeline(exiftool_path=self.exiftool_path)
            summary = pipeline.run(
                config=self.config,
                scan_result=scan_res,
                on_item_start=self._on_start,
                on_item_done=self._on_done,
                cancel_check=self._cancel_event.is_set,
            )
            self.finished_run.emit(summary)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))

    def _on_start(self, idx: int, total: int, item: MediaItem) -> None:
        self.item_started.emit(idx, total, str(item.relative_path))

    def _on_done(self, idx: int, total: int, result: ProcessResult) -> None:
        self.item_finished.emit(idx, total, result)
