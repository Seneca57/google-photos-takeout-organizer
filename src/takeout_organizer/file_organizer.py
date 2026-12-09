"""Destination folder hierarchy builder, custom filename generator, collision handler, and safe copy pipeline."""

from __future__ import annotations

import os
import re
import shutil
import stat
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from takeout_organizer.json_matcher import parse_takeout_json
from takeout_organizer.metadata_writer import ExifToolRunner, set_file_timestamps
from takeout_organizer.models import (
    AppSettings,
    CounterScope,
    DateStampOption,
    ExtensionCase,
    FilenameMode,
    FilenameRule,
    MediaItem,
    ProcessResult,
    ProcessStatus,
    RunConfig,
    RunScope,
    RunSummary,
    ScanResult,
    TakeoutMetadata,
    TimezoneMode,
)

ALLOWED_TOKENS: frozenset[str] = frozenset(
    {"YYYY", "MM", "DD", "MonthName", "Album", "Filename", "ext"}
)

_TOKEN_RE = re.compile(r"\{([^{}]+)\}")
_INVALID_WIN_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_WIN_NAMES: frozenset[str] = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)

_MONTH_NAMES: tuple[str, ...] = (
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def sanitize_segment(segment: str, fallback: str = "Unsorted") -> str:
    """Sanitize a single path segment for Windows NTFS compatibility."""
    cleaned = _INVALID_WIN_CHARS_RE.sub("_", segment).strip().rstrip(". ")
    if not cleaned:
        return fallback
    stem_upper = cleaned.split(".")[0].upper()
    if stem_upper in _RESERVED_WIN_NAMES:
        cleaned = f"_{cleaned}"
    return cleaned


def apply_extension_case(ext_with_dot: str, case_mode: ExtensionCase) -> str:
    """Apply configured extension casing (keep, lower, upper)."""
    ext_no_dot = ext_with_dot.lstrip(".")
    if case_mode == ExtensionCase.LOWER:
        return ext_no_dot.lower()
    if case_mode == ExtensionCase.UPPER:
        return ext_no_dot.upper()
    return ext_no_dot


def _format_date_stamp(dt: datetime, option: DateStampOption) -> str:
    if option == DateStampOption.YYYYMMDD:
        return dt.strftime("%Y%m%d")
    if option == DateStampOption.YYYY_MM_DD:
        return dt.strftime("%Y-%m-%d")
    if option == DateStampOption.YYYYMMDD_HHMMSS:
        return dt.strftime("%Y%m%d_%H%M%S")
    return ""


def render_filename_stem(
    rule: FilenameRule,
    original_stem: str,
    dt: datetime,
    sequence_number: int = 1,
) -> str:
    """Expand the {Filename} token according to the active FilenameRule."""
    if rule.mode == FilenameMode.ORIGINAL:
        return sanitize_segment(original_stem, fallback="file")

    sep = _INVALID_WIN_CHARS_RE.sub("", rule.separator)
    prefix = _INVALID_WIN_CHARS_RE.sub("", rule.prefix)
    suffix = _INVALID_WIN_CHARS_RE.sub("", rule.suffix)

    middle_parts: list[str] = []
    stamp = _format_date_stamp(dt, rule.date_stamp)
    if stamp:
        middle_parts.append(stamp)
    if rule.include_original_name and original_stem:
        middle_parts.append(sanitize_segment(original_stem, fallback="file"))
    if rule.use_numbering:
        digits = max(1, min(12, int(rule.digits)))
        middle_parts.append(str(sequence_number).zfill(digits))

    middle = sep.join(middle_parts)

    result = middle
    if prefix:
        if result:
            needs_sep = (
                bool(sep)
                and not prefix.endswith(sep)
                and not prefix.endswith(("_", "-", " "))
                and not result.startswith(("_", "-", " "))
            )
            result = f"{prefix}{sep}{result}" if needs_sep else f"{prefix}{result}"
        else:
            result = prefix

    if suffix:
        if result:
            needs_sep = (
                bool(sep)
                and not suffix.startswith(sep)
                and not suffix.startswith(("_", "-", " "))
                and not result.endswith(("_", "-", " "))
            )
            result = f"{result}{sep}{suffix}" if needs_sep else f"{result}{suffix}"
        else:
            result = suffix

    if not result.strip():
        return sanitize_segment(original_stem, fallback="file")
    return sanitize_segment(result, fallback="file")


def validate_folder_pattern(pattern: str) -> tuple[bool, str]:
    """Validate a custom folder hierarchy template string."""
    stripped = pattern.strip()
    if not stripped:
        return False, "Folder pattern cannot be empty."

    if stripped.startswith(("\\", "/")) or re.match(r"^[A-Za-z]:", stripped):
        return False, "Pattern must be a relative path (no drive letter or leading slash)."

    parts = re.split(r"[\\/]+", stripped)
    if any(p == ".." for p in parts):
        return False, "Pattern cannot contain parent directory traversal ('..')."

    if stripped.count("{") != stripped.count("}"):
        return False, "Pattern has unbalanced curly braces."

    tokens = _TOKEN_RE.findall(stripped)
    unknown = [t for t in tokens if t not in ALLOWED_TOKENS]
    if unknown:
        allowed_str = ", ".join(f"{{{t}}}" for t in sorted(ALLOWED_TOKENS))
        return False, f"Unknown token(s): {', '.join(unknown)}. Allowed: {allowed_str}"

    if "Filename" not in tokens:
        return False, "Pattern should include {Filename}.{ext} at the leaf."

    return True, ""


def render_relative_path(
    pattern: str,
    dt: datetime,
    album: str,
    filename_stem: str,
    ext_with_dot: str,
    extension_case: ExtensionCase = ExtensionCase.KEEP,
) -> Path:
    """Render a relative destination Path from a token pattern and item attributes."""
    ext_no_dot = apply_extension_case(ext_with_dot, extension_case)
    replacements = {
        "YYYY": f"{dt.year:04d}",
        "MM": f"{dt.month:02d}",
        "DD": f"{dt.day:02d}",
        "MonthName": _MONTH_NAMES[dt.month],
        "Album": sanitize_segment(album, fallback="Unsorted"),
        "Filename": sanitize_segment(filename_stem, fallback="file"),
        "ext": sanitize_segment(ext_no_dot, fallback="bin"),
    }

    normalized = pattern.strip().replace("/", "\\")
    raw_segments = [seg for seg in normalized.split("\\") if seg and seg != "."]

    safe_segments: list[str] = []
    for idx, seg in enumerate(raw_segments):
        rendered = _TOKEN_RE.sub(lambda m: replacements.get(m.group(1), m.group(0)), seg)
        is_leaf = idx == len(raw_segments) - 1
        if is_leaf:
            safe_seg = _INVALID_WIN_CHARS_RE.sub("_", rendered).strip().rstrip(" ")
            if not safe_seg:
                safe_seg = f"{replacements['Filename']}.{replacements['ext']}"
        else:
            safe_seg = sanitize_segment(rendered, fallback="Unsorted")
        safe_segments.append(safe_seg)

    return Path(*safe_segments)


def resolve_collision(dest_path: Path, collision_style: str = "_") -> Path:
    """Return a non-colliding path using the configured suffix style (_1, -1, or ' (1)')."""
    if not dest_path.exists():
        return dest_path

    stem = dest_path.stem
    suffix = dest_path.suffix
    parent = dest_path.parent
    counter = 1
    while True:
        if collision_style == " ()":
            name = f"{stem} ({counter}){suffix}"
        elif collision_style == "-":
            name = f"{stem}-{counter}{suffix}"
        else:
            name = f"{stem}_{counter}{suffix}"
        candidate = parent / name
        if not candidate.exists():
            return candidate
        counter += 1


def _timestamp_to_datetime(ts: float, timezone_mode: TimezoneMode) -> datetime:
    if timezone_mode == TimezoneMode.UTC:
        return datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None)
    return datetime.fromtimestamp(ts)


def generate_live_preview(
    output_root: str | Path | None,
    pattern: str,
    sample_item: MediaItem | None = None,
    filename_rule: FilenameRule | None = None,
    settings: AppSettings | None = None,
) -> tuple[str, str]:
    """Generate a live preview string and caption for the hierarchy builder.

    Returns (preview_path_text, sample_source_note).
    """
    valid, error_msg = validate_folder_pattern(pattern)
    if not valid:
        return f"Invalid pattern: {error_msg}", "Fix the pattern to preview output path"

    rule = filename_rule or FilenameRule()
    cfg_settings = settings or AppSettings()

    if sample_item is not None:
        if sample_item.metadata and sample_item.metadata.effective_timestamp:
            dt = _timestamp_to_datetime(
                sample_item.metadata.effective_timestamp, cfg_settings.timezone_mode
            )
        elif sample_item.source_path.exists():
            dt = _timestamp_to_datetime(
                sample_item.source_path.stat().st_mtime, cfg_settings.timezone_mode
            )
        else:
            dt = datetime(2024, 8, 15, 14, 30, 0)

        stem = render_filename_stem(
            rule=rule,
            original_stem=sample_item.source_path.stem,
            dt=dt,
            sequence_number=rule.start_number,
        )
        rel = render_relative_path(
            pattern=pattern,
            dt=dt,
            album=sample_item.album_name,
            filename_stem=stem,
            ext_with_dot=sample_item.source_path.suffix,
            extension_case=cfg_settings.extension_case,
        )
        note = f"Using real sample: {sample_item.relative_path}"
    else:
        dt = datetime(2024, 8, 15, 14, 30, 0)
        stem = render_filename_stem(
            rule=rule,
            original_stem="IMG_1234",
            dt=dt,
            sequence_number=rule.start_number,
        )
        rel = render_relative_path(
            pattern=pattern,
            dt=dt,
            album="Summer Trip 2024",
            filename_stem=stem,
            ext_with_dot=".jpg",
            extension_case=cfg_settings.extension_case,
        )
        note = "Using example sample (select Input Folder to preview a real file)"

    out_str = str(output_root).strip() if output_root else ""
    if out_str:
        full_preview = str(Path(out_str) / rel)
    else:
        full_preview = str(rel)
    return full_preview, note


def select_items_for_scope(scan_result: ScanResult, scope: RunScope) -> list[MediaItem]:
    """Select media items to process according to the chosen RunScope."""
    if scope == RunScope.FULL:
        return list(scan_result.items)

    matched = [item for item in scan_result.items if item.has_json]

    if scope == RunScope.SINGLE_FILE:
        if matched:
            return [matched[0]]
        return scan_result.items[:1]

    if scope == RunScope.SAMPLE_10:
        if not matched:
            return scan_result.items[:10]
        by_folder: dict[Path, list[MediaItem]] = defaultdict(list)
        for item in matched:
            by_folder[item.source_path.parent].append(item)

        folders = sorted(by_folder.keys(), key=lambda p: str(p).lower())
        selected: list[MediaItem] = []
        idx = 0
        while len(selected) < 10:
            added_any = False
            for folder in folders:
                bucket = by_folder[folder]
                if idx < len(bucket):
                    selected.append(bucket[idx])
                    added_any = True
                    if len(selected) >= 10:
                        break
            if not added_any:
                break
            idx += 1
        return selected

    return list(scan_result.items)


def _paths_overlap_unsafe(input_root: Path, output_root: Path) -> bool:
    """Return True if output_root is identical to or inside input_root."""
    inp = input_root.resolve()
    out = output_root.resolve()
    if inp == out:
        return True
    try:
        out.relative_to(inp)
        return True
    except ValueError:
        return False


class _SequenceTracker:
    """Tracks sequential numbers globally or per destination folder."""

    def __init__(self, rule: FilenameRule) -> None:
        self.rule = rule
        self._global_next = rule.start_number
        self._folder_next: dict[Path, int] = {}

    def next_for_folder(self, folder: Path) -> int:
        if self.rule.counter_scope == CounterScope.GLOBAL:
            val = self._global_next
            self._global_next += 1
            return val
        key = folder.resolve()
        val = self._folder_next.get(key, self.rule.start_number)
        self._folder_next[key] = val + 1
        return val


class TakeoutOrganizerPipeline:
    """Orchestrates safe copy-only organization and ExifTool metadata embedding."""

    def __init__(self, exiftool_path: Path | None = None) -> None:
        self.exiftool_path = exiftool_path

    def run(
        self,
        config: RunConfig,
        scan_result: ScanResult,
        on_item_start: Callable[[int, int, MediaItem], None] | None = None,
        on_item_done: Callable[[int, int, ProcessResult], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> RunSummary:
        """Execute the configured run scope safely without ever modifying source files."""
        start_time = time.monotonic()

        valid_pattern, pattern_err = validate_folder_pattern(config.folder_pattern)
        if not valid_pattern:
            raise ValueError(pattern_err)

        if not config.input_root.is_dir():
            raise FileNotFoundError(f"Input directory does not exist: {config.input_root}")

        if _paths_overlap_unsafe(config.input_root, config.output_root):
            raise ValueError(
                "Output Root Directory cannot be the same as or inside the Takeout Input Root."
            )

        config.output_root.mkdir(parents=True, exist_ok=True)
        items_to_process = select_items_for_scope(scan_result, config.scope)

        summary = RunSummary(total_planned=len(items_to_process))
        if not items_to_process:
            summary.elapsed_seconds = time.monotonic() - start_time
            return summary

        seq_tracker = _SequenceTracker(config.filename_rule)

        with ExifToolRunner(self.exiftool_path) as exiftool:
            for idx, item in enumerate(items_to_process, start=1):
                if cancel_check and cancel_check():
                    summary.cancelled = True
                    break

                if on_item_start:
                    on_item_start(idx, len(items_to_process), item)

                result = self._process_single_item(item, config, exiftool, seq_tracker)
                summary.processed += 1
                if result.status == ProcessStatus.EMBEDDED:
                    summary.embedded += 1
                elif result.status == ProcessStatus.COPIED_NO_JSON:
                    summary.copied_no_json += 1
                elif result.status == ProcessStatus.WARNING:
                    summary.warnings += 1
                elif result.status == ProcessStatus.ERROR:
                    summary.errors += 1

                if on_item_done:
                    on_item_done(idx, len(items_to_process), result)

        summary.elapsed_seconds = time.monotonic() - start_time
        return summary

    def _determine_date_for_unmatched(
        self,
        source_path: Path,
        exiftool: ExifToolRunner,
        timezone_mode: TimezoneMode,
    ) -> tuple[datetime, str]:
        """Resolve date for an unmatched media file: internal EXIF date -> file mtime."""
        internal_dt = exiftool.read_internal_date(source_path)
        if internal_dt is not None:
            return internal_dt, "internal EXIF/QuickTime date"
        mtime = os.path.getmtime(source_path)
        return _timestamp_to_datetime(mtime, timezone_mode), "file modified date fallback"

    def _process_single_item(
        self,
        item: MediaItem,
        config: RunConfig,
        exiftool: ExifToolRunner,
        seq_tracker: _SequenceTracker,
    ) -> ProcessResult:
        dest_path: Path | None = None
        try:
            metadata: TakeoutMetadata | None = None
            date_source_note = ""
            resolved_dt: datetime | None = None
            tz_mode = config.settings.timezone_mode

            if item.json_path is not None:
                metadata = parse_takeout_json(item.json_path)
                if metadata.effective_timestamp is not None:
                    resolved_dt = _timestamp_to_datetime(
                        metadata.effective_timestamp, tz_mode
                    )
                    date_source_note = "JSON photoTakenTime"
                else:
                    resolved_dt, date_source_note = self._determine_date_for_unmatched(
                        item.source_path, exiftool, tz_mode
                    )
            else:
                resolved_dt, date_source_note = self._determine_date_for_unmatched(
                    item.source_path, exiftool, tz_mode
                )

            # Determine destination parent folder first so per-folder numbering scopes cleanly
            probe_rel = render_relative_path(
                pattern=config.folder_pattern,
                dt=resolved_dt,
                album=item.album_name,
                filename_stem=item.source_path.stem,
                ext_with_dot=item.source_path.suffix,
                extension_case=config.settings.extension_case,
            )
            target_folder = config.output_root / probe_rel.parent
            seq_num = seq_tracker.next_for_folder(target_folder)

            final_stem = render_filename_stem(
                rule=config.filename_rule,
                original_stem=item.source_path.stem,
                dt=resolved_dt,
                sequence_number=seq_num,
            )
            rel_dest = render_relative_path(
                pattern=config.folder_pattern,
                dt=resolved_dt,
                album=item.album_name,
                filename_stem=final_stem,
                ext_with_dot=item.source_path.suffix,
                extension_case=config.settings.extension_case,
            )
            planned_dest = config.output_root / rel_dest
            planned_dest.parent.mkdir(parents=True, exist_ok=True)
            dest_path = resolve_collision(
                planned_dest, collision_style=config.settings.collision_style
            )
            renamed_for_collision = dest_path != planned_dest

            # Safe copy only — original source file is never altered or moved
            shutil.copy2(item.source_path, dest_path)
            try:
                os.chmod(dest_path, stat.S_IWRITE | stat.S_IREAD)
            except OSError:
                pass

            if metadata is None:
                set_file_timestamps(dest_path, resolved_dt.timestamp())
                detail_parts = [f"Organized using {date_source_note}"]
                if renamed_for_collision:
                    detail_parts.append(f"collision renamed to {dest_path.name}")
                return ProcessResult(
                    status=ProcessStatus.COPIED_NO_JSON,
                    source_path=item.source_path,
                    json_path=None,
                    destination_path=dest_path,
                    details="; ".join(detail_parts),
                    match_reason="none",
                )

            fields_written, warnings = exiftool.embed_metadata(
                dest_path=dest_path,
                metadata=metadata,
                selection=config.metadata,
                timezone_mode=tz_mode,
            )

            detail_parts: list[str] = []
            if fields_written:
                detail_parts.append(f"Embedded: {', '.join(fields_written)}")
            else:
                detail_parts.append("Copied (no applicable selected metadata in JSON)")
            if item.match_reason:
                detail_parts.append(f"match: {item.match_reason}")
            if renamed_for_collision:
                detail_parts.append(f"collision renamed to {dest_path.name}")
            if warnings:
                detail_parts.append(" | ".join(warnings))

            status = ProcessStatus.WARNING if warnings else ProcessStatus.EMBEDDED
            return ProcessResult(
                status=status,
                source_path=item.source_path,
                json_path=item.json_path,
                destination_path=dest_path,
                details="; ".join(detail_parts),
                match_reason=item.match_reason,
                fields_written=fields_written,
            )

        except Exception as exc:  # noqa: BLE001
            return ProcessResult(
                status=ProcessStatus.ERROR,
                source_path=item.source_path,
                json_path=item.json_path,
                destination_path=dest_path,
                details=f"Error: {exc}",
                match_reason=item.match_reason,
            )
