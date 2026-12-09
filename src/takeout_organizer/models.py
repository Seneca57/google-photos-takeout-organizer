"""Core data models and constants for Google Photos Takeout Organizer."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

SUPPORTED_MEDIA_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".png",
        ".heic",
        ".webp",
        ".gif",
        ".mp4",
        ".mov",
        ".mkv",
    }
)

VIDEO_EXTENSIONS: frozenset[str] = frozenset({".mp4", ".mov", ".mkv"})

DEFAULT_FOLDER_PATTERN: str = r"{YYYY}\{MM}\{Filename}.{ext}"

FOLDER_PATTERN_PRESETS: list[tuple[str, str]] = [
    ("Year / Month (Default)", r"{YYYY}\{MM}\{Filename}.{ext}"),
    ("Year / Month / Day", r"{YYYY}\{MM}\{DD}\{Filename}.{ext}"),
    ("Year / Month Name", r"{YYYY}\{MM} - {MonthName}\{Filename}.{ext}"),
    ("Album / Year / Month", r"{Album}\{YYYY}\{MM}\{Filename}.{ext}"),
    ("Album / Filename", r"{Album}\{Filename}.{ext}"),
    ("Year / Album / Filename", r"{YYYY}\{Album}\{Filename}.{ext}"),
]


class RunScope(str, Enum):
    SINGLE_FILE = "single"
    SAMPLE_10 = "sample10"
    FULL = "full"

    @property
    def display_name(self) -> str:
        return {
            RunScope.SINGLE_FILE: "Single File Test",
            RunScope.SAMPLE_10: "10-File Sample Test",
            RunScope.FULL: "Full Hierarchy Run",
        }[self]


class ProcessStatus(str, Enum):
    EMBEDDED = "Embedded"
    COPIED_NO_JSON = "Copied (No JSON)"
    WARNING = "Copied (Warning)"
    ERROR = "Error"


class FilenameMode(str, Enum):
    ORIGINAL = "original"
    CUSTOM = "custom"


class CounterScope(str, Enum):
    PER_FOLDER = "per_folder"
    GLOBAL = "global"


class DateStampOption(str, Enum):
    NONE = "none"
    YYYYMMDD = "yyyymmdd"
    YYYY_MM_DD = "yyyy-mm-dd"
    YYYYMMDD_HHMMSS = "yyyymmdd_hhmmss"


class ExtensionCase(str, Enum):
    KEEP = "keep"
    LOWER = "lower"
    UPPER = "upper"


class TimezoneMode(str, Enum):
    LOCAL = "local"
    UTC = "utc"


@dataclass
class FilenameRule:
    """Controls how the {Filename} token is expanded during organization."""

    mode: FilenameMode = FilenameMode.ORIGINAL
    prefix: str = "IMG_"
    suffix: str = ""
    include_original_name: bool = False
    date_stamp: DateStampOption = DateStampOption.NONE
    use_numbering: bool = True
    digits: int = 4
    start_number: int = 1
    counter_scope: CounterScope = CounterScope.PER_FOLDER
    separator: str = "_"

    def summary_label(self) -> str:
        if self.mode == FilenameMode.ORIGINAL:
            return "Original filename"
        parts: list[str] = []
        if self.prefix:
            parts.append(f'"{self.prefix}"')
        if self.date_stamp != DateStampOption.NONE:
            parts.append(self.date_stamp.value.upper())
        if self.include_original_name:
            parts.append("OrigName")
        if self.use_numbering:
            sample_num = str(self.start_number).zfill(max(1, self.digits))
            parts.append(f"{sample_num} ({self.digits}d)")
        if self.suffix:
            parts.append(f'"{self.suffix}"')
        return "Custom: " + (" + ".join(parts) if parts else "Original")


@dataclass
class AppSettings:
    """User-configurable application settings persisted via QSettings."""

    font_size: int = 14
    remember_paths: bool = True
    auto_scroll_log: bool = True
    timezone_mode: TimezoneMode = TimezoneMode.LOCAL
    collision_style: str = "_"  # "_", "-", or " ()"
    extension_case: ExtensionCase = ExtensionCase.KEEP


@dataclass
class MetadataSelection:
    embed_datetime: bool = True
    embed_gps: bool = True
    embed_description: bool = True
    embed_people: bool = False
    embed_original_filename: bool = False

    @property
    def selected_count(self) -> int:
        return sum(
            [
                self.embed_datetime,
                self.embed_gps,
                self.embed_description,
                self.embed_people,
                self.embed_original_filename,
            ]
        )

    @property
    def selected_labels(self) -> list[str]:
        labels: list[str] = []
        if self.embed_datetime:
            labels.append("Date/Time")
        if self.embed_gps:
            labels.append("GPS")
        if self.embed_description:
            labels.append("Description")
        if self.embed_people:
            labels.append("People")
        if self.embed_original_filename:
            labels.append("Original Filename")
        return labels


@dataclass(frozen=True)
class GeoCoordinates:
    latitude: float
    longitude: float
    altitude: float = 0.0

    @property
    def is_valid(self) -> bool:
        """Return False for Google Takeout's (0.0, 0.0) null coordinates."""
        return not (abs(self.latitude) < 1e-9 and abs(self.longitude) < 1e-9)


@dataclass
class TakeoutMetadata:
    title: str = ""
    description: str = ""
    photo_taken_timestamp: int | None = None
    creation_timestamp: int | None = None
    geo: GeoCoordinates | None = None
    people: list[str] = field(default_factory=list)
    raw_json_path: Path | None = None

    @property
    def effective_timestamp(self) -> int | None:
        if self.photo_taken_timestamp and self.photo_taken_timestamp > 0:
            return self.photo_taken_timestamp
        if self.creation_timestamp and self.creation_timestamp > 0:
            return self.creation_timestamp
        return None


@dataclass
class MediaItem:
    source_path: Path
    relative_path: Path
    album_name: str
    json_path: Path | None = None
    match_reason: str = ""
    metadata: TakeoutMetadata | None = None

    @property
    def has_json(self) -> bool:
        return self.json_path is not None


@dataclass
class ScanResult:
    input_root: Path
    items: list[MediaItem]
    json_files_found: int = 0
    sample_item: MediaItem | None = None

    @property
    def total_media(self) -> int:
        return len(self.items)

    @property
    def matched_count(self) -> int:
        return sum(1 for item in self.items if item.has_json)

    @property
    def unmatched_count(self) -> int:
        return sum(1 for item in self.items if not item.has_json)


@dataclass
class RunConfig:
    input_root: Path
    output_root: Path
    metadata: MetadataSelection = field(default_factory=MetadataSelection)
    folder_pattern: str = DEFAULT_FOLDER_PATTERN
    scope: RunScope = RunScope.SINGLE_FILE
    filename_rule: FilenameRule = field(default_factory=FilenameRule)
    settings: AppSettings = field(default_factory=AppSettings)


@dataclass
class ProcessResult:
    status: ProcessStatus
    source_path: Path
    json_path: Path | None
    destination_path: Path | None
    details: str
    match_reason: str = ""
    fields_written: list[str] = field(default_factory=list)


@dataclass
class RunSummary:
    total_planned: int = 0
    processed: int = 0
    embedded: int = 0
    copied_no_json: int = 0
    warnings: int = 0
    errors: int = 0
    cancelled: bool = False
    elapsed_seconds: float = 0.0
