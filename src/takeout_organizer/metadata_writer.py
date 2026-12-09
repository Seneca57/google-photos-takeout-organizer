"""Bundled ExifTool wrapper, metadata embedder, and Windows timestamp updater."""

from __future__ import annotations

import ctypes
import html
import json
import os
import shutil
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from queue import Empty, Queue

from takeout_organizer.models import (
    VIDEO_EXTENSIONS,
    MetadataSelection,
    TakeoutMetadata,
    TimezoneMode,
)

# ExifTool cannot write metadata into Matroska (.mkv) containers.
READ_ONLY_CONTAINERS: frozenset[str] = frozenset({".mkv"})

_DATETIME_READ_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d %H:%M:%S",
    "%Y:%m:%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
)


def locate_exiftool() -> Path:
    """Auto-locate bundled or system exiftool.exe with zero manual configuration."""
    candidates: list[Path] = []

    # 1. PyInstaller frozen bundle (_MEIPASS or adjacent to .exe)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "vendor" / "exiftool" / "exiftool.exe")
        candidates.append(Path(meipass) / "exiftool.exe")

    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "vendor" / "exiftool" / "exiftool.exe")
        candidates.append(exe_dir / "exiftool.exe")

    # 2. Local project vendor directory (running from source)
    project_root = Path(__file__).resolve().parents[2]
    candidates.append(project_root / "vendor" / "exiftool" / "exiftool.exe")

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    # 3. System PATH fallback
    for binary in ("exiftool.exe", "exiftool"):
        found = shutil.which(binary)
        if found:
            return Path(found)

    raise FileNotFoundError(
        "Could not locate exiftool.exe. Run `python scripts/fetch_exiftool.py` "
        "to bundle ExifTool into vendor/exiftool/."
    )


def set_file_timestamps(file_path: Path, timestamp: float) -> None:
    """Update OS file modified, accessed, and (on Windows) creation timestamps."""
    ts = float(timestamp)
    os.utime(file_path, (ts, ts))

    if sys.platform != "win32":
        return

    # Windows FILETIME: 100-nanosecond intervals since 1601-01-01 00:00:00 UTC
    EPOCH_AS_FILETIME = 116444736000000000
    HUNDREDS_OF_NANOSECONDS = 10_000_000
    filetime_int = int(ts * HUNDREDS_OF_NANOSECONDS) + EPOCH_AS_FILETIME

    class FILETIME(ctypes.Structure):
        _fields_ = [
            ("dwLowDateTime", ctypes.c_uint32),
            ("dwHighDateTime", ctypes.c_uint32),
        ]

    ft = FILETIME(
        dwLowDateTime=filetime_int & 0xFFFFFFFF,
        dwHighDateTime=(filetime_int >> 32) & 0xFFFFFFFF,
    )

    kernel32 = ctypes.windll.kernel32
    GENERIC_WRITE = 0x40000000
    FILE_SHARE_READ = 0x00000001
    FILE_SHARE_WRITE = 0x00000002
    OPEN_EXISTING = 3
    FILE_ATTRIBUTE_NORMAL = 0x80
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    # Use \\?\ prefix for long Windows paths
    path_str = str(file_path.resolve())
    if not path_str.startswith("\\\\?\\") and len(path_str) >= 240:
        path_str = f"\\\\?\\{path_str}"

    kernel32.CreateFileW.restype = ctypes.c_void_p
    handle = kernel32.CreateFileW(
        ctypes.c_wchar_p(path_str),
        GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )
    if handle is None or handle == INVALID_HANDLE_VALUE:
        return
    try:
        ft_ptr = ctypes.byref(ft)
        kernel32.SetFileTime(ctypes.c_void_p(handle), ft_ptr, ft_ptr, ft_ptr)
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(handle))


def _escape_et_val(value: str) -> str:
    """Escape a tag value for ExifTool -E argfile mode (safe for newlines and &<>)."""
    normalized = value.replace("\r\n", "\n").replace("\r", "\n")
    return html.escape(normalized, quote=False).replace("\n", "&#xa;")


class ExifToolRunner:
    """Persistent ExifTool (-stay_open True) process for fast, safe batch operations."""

    def __init__(self, exiftool_path: Path | None = None) -> None:
        self.exiftool_path = exiftool_path or locate_exiftool()
        self._proc: subprocess.Popen[bytes] | None = None
        self._seq: int = 0
        self._stderr_queue: Queue[str] = Queue()
        self._stderr_thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def start(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return

        creationflags = 0
        if sys.platform == "win32":
            creationflags = subprocess.CREATE_NO_WINDOW

        self._stderr_queue = Queue()
        self._proc = subprocess.Popen(
            [str(self.exiftool_path), "-stay_open", "True", "-@", "-"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=creationflags,
        )
        self._stderr_thread = threading.Thread(
            target=self._drain_stderr, args=(self._proc,), daemon=True
        )
        self._stderr_thread.start()

    def _drain_stderr(self, proc: subprocess.Popen[bytes]) -> None:
        assert proc.stderr is not None
        while True:
            line = proc.stderr.readline()
            if not line:
                break
            self._stderr_queue.put(line.decode("utf-8", errors="replace").rstrip("\r\n"))

    def close(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.poll() is None and proc.stdin is not None:
                proc.stdin.write(b"-stay_open\nFalse\n")
                proc.stdin.flush()
                proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass

    def __enter__(self) -> "ExifToolRunner":
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def execute(self, *args: str) -> tuple[str, str]:
        """Run one ExifTool command in stay_open mode and return (stdout, stderr)."""
        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                self.start()

            assert self._proc is not None
            assert self._proc.stdin is not None
            assert self._proc.stdout is not None

            self._seq += 1
            seq = self._seq
            stdout_sentinel = f"{{ready{seq}}}"
            stderr_sentinel = f"__ET_STDERR_READY_{seq}__"

            cmd_lines = [
                *args,
                "-echo4",
                stderr_sentinel,
                f"-execute{seq}",
            ]
            payload = ("\n".join(cmd_lines) + "\n").encode("utf-8")
            self._proc.stdin.write(payload)
            self._proc.stdin.flush()

            stdout_lines: list[str] = []
            while True:
                raw_line = self._proc.stdout.readline()
                if not raw_line:
                    break
                text = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
                if text == stdout_sentinel:
                    break
                stdout_lines.append(text)

            stderr_lines: list[str] = []
            while True:
                try:
                    err_line = self._stderr_queue.get(timeout=5.0)
                except Empty:
                    break
                if err_line == stderr_sentinel:
                    break
                if err_line:
                    stderr_lines.append(err_line)

            return "\n".join(stdout_lines), "\n".join(stderr_lines)

    def get_version(self) -> str:
        stdout, _ = self.execute("-ver")
        return stdout.strip()

    def read_internal_date(self, file_path: Path) -> datetime | None:
        """Read internal EXIF/QuickTime date from a media file (read-only)."""
        stdout, _ = self.execute(
            "-j",
            "-s",
            "-charset",
            "filename=UTF8",
            "-d",
            "%Y-%m-%d %H:%M:%S",
            "-DateTimeOriginal",
            "-CreateDate",
            "-MediaCreateDate",
            "-TrackCreateDate",
            "-ModifyDate",
            str(file_path),
        )
        if not stdout.strip():
            return None
        try:
            records = json.loads(stdout)
            if not records or not isinstance(records, list):
                return None
            record = records[0]
        except Exception:  # noqa: BLE001
            return None

        for tag in (
            "DateTimeOriginal",
            "CreateDate",
            "MediaCreateDate",
            "TrackCreateDate",
            "ModifyDate",
        ):
            val = record.get(tag)
            if not val or not isinstance(val, str):
                continue
            cleaned = val.strip().split("+")[0].split("Z")[0].strip()
            if cleaned.startswith("0000"):
                continue
            for fmt in _DATETIME_READ_FORMATS:
                try:
                    dt = datetime.strptime(cleaned, fmt)
                    if dt.year >= 1970:
                        return dt
                except ValueError:
                    continue
        return None

    def read_tags(self, file_path: Path, tags: list[str] | None = None) -> dict:
        """Read metadata tags as a dict (useful for verification & tests)."""
        args = ["-j", "-s", "-n", "-charset", "filename=UTF8"]
        if tags:
            args.extend(f"-{t}" for t in tags)
        args.append(str(file_path))
        stdout, _ = self.execute(*args)
        if not stdout.strip():
            return {}
        data = json.loads(stdout)
        return data[0] if isinstance(data, list) and data else {}

    def embed_metadata(
        self,
        dest_path: Path,
        metadata: TakeoutMetadata,
        selection: MetadataSelection,
        timezone_mode: TimezoneMode = TimezoneMode.LOCAL,
    ) -> tuple[list[str], list[str]]:
        """Embed selected Takeout metadata into dest_path (a copy, never source).

        Returns (fields_written, warnings).
        """
        ext = dest_path.suffix.lower()
        is_video = ext in VIDEO_EXTENSIONS
        fields_written: list[str] = []
        warnings: list[str] = []

        effective_ts = metadata.effective_timestamp

        # Matroska (.mkv) is read-only in ExifTool; still apply OS timestamps safely
        if ext in READ_ONLY_CONTAINERS:
            if selection.embed_datetime and effective_ts is not None:
                set_file_timestamps(dest_path, effective_ts)
                fields_written.append("OS Timestamps")
            warnings.append(
                "MKV container does not support ExifTool metadata writing; file copied safely."
            )
            return fields_written, warnings

        args: list[str] = [
            "-overwrite_original",
            "-m",
            "-E",
            "-charset",
            "filename=UTF8",
            "-charset",
            "utf8",
            "-charset",
            "iptc=UTF8",
        ]

        if is_video:
            args.extend(["-api", "QuickTimeUTC=1"])

        # 1. Date/Time Taken
        if selection.embed_datetime and effective_ts is not None:
            utc_dt = datetime.fromtimestamp(effective_ts, tz=timezone.utc)
            if timezone_mode == TimezoneMode.UTC:
                display_dt = utc_dt
                display_tz_str = utc_dt.strftime("%Y:%m:%d %H:%M:%S+00:00")
            else:
                display_dt = datetime.fromtimestamp(effective_ts).astimezone()
                raw_tz = display_dt.strftime("%Y:%m:%d %H:%M:%S%z")
                display_tz_str = (
                    f"{raw_tz[:-2]}:{raw_tz[-2:]}" if len(raw_tz) >= 5 else raw_tz
                )
            display_str = display_dt.strftime("%Y:%m:%d %H:%M:%S")
            utc_str = utc_dt.strftime("%Y:%m:%d %H:%M:%S")

            if is_video:
                args.extend(
                    [
                        f"-QuickTime:CreateDate={utc_str}",
                        f"-QuickTime:ModifyDate={utc_str}",
                        f"-QuickTime:TrackCreateDate={utc_str}",
                        f"-QuickTime:TrackModifyDate={utc_str}",
                        f"-QuickTime:MediaCreateDate={utc_str}",
                        f"-QuickTime:MediaModifyDate={utc_str}",
                        f"-Keys:CreationDate={display_tz_str}",
                        f"-XMP:DateTimeOriginal={display_str}",
                        f"-XMP:CreateDate={display_str}",
                    ]
                )
            else:
                args.extend(
                    [
                        f"-EXIF:DateTimeOriginal={display_str}",
                        f"-EXIF:CreateDate={display_str}",
                        f"-EXIF:ModifyDate={display_str}",
                        f"-XMP:DateTimeOriginal={display_str}",
                        f"-XMP:CreateDate={display_str}",
                        f"-XMP:ModifyDate={display_str}",
                    ]
                )
            fields_written.append("Date/Time")

        # 2. GPS Coordinates (ignore 0.0, 0.0)
        if selection.embed_gps and metadata.geo is not None and metadata.geo.is_valid:
            lat = metadata.geo.latitude
            lon = metadata.geo.longitude
            alt = metadata.geo.altitude
            lat_ref = "N" if lat >= 0 else "S"
            lon_ref = "E" if lon >= 0 else "W"
            alt_ref = "0" if alt >= 0 else "1"

            if is_video:
                args.extend(
                    [
                        f"-Keys:GPSCoordinates={lat:.6f}, {lon:.6f}, {alt:.2f}",
                        f"-UserData:GPSCoordinates={lat:.6f}, {lon:.6f}, {alt:.2f}",
                        f"-XMP:GPSLatitude={lat:.8f}",
                        f"-XMP:GPSLongitude={lon:.8f}",
                    ]
                )
            else:
                args.extend(
                    [
                        f"-EXIF:GPSLatitude={abs(lat):.8f}",
                        f"-EXIF:GPSLatitudeRef={lat_ref}",
                        f"-EXIF:GPSLongitude={abs(lon):.8f}",
                        f"-EXIF:GPSLongitudeRef={lon_ref}",
                        f"-EXIF:GPSAltitude={abs(alt):.2f}",
                        f"-EXIF:GPSAltitudeRef={alt_ref}",
                        f"-XMP:GPSLatitude={lat:.8f}",
                        f"-XMP:GPSLongitude={lon:.8f}",
                        f"-XMP:GPSAltitude={abs(alt):.2f}",
                        f"-XMP:GPSAltitudeRef={alt_ref}",
                    ]
                )
            fields_written.append("GPS")

        # 3. Description / Caption
        if selection.embed_description and metadata.description:
            desc = _escape_et_val(metadata.description)
            if is_video:
                args.extend(
                    [
                        f"-QuickTime:Description={desc}",
                        f"-Keys:Description={desc}",
                        f"-XMP:Description={desc}",
                    ]
                )
            else:
                args.extend(
                    [
                        f"-EXIF:ImageDescription={desc}",
                        f"-IPTC:Caption-Abstract={desc}",
                        f"-XMP:Description={desc}",
                    ]
                )
            fields_written.append("Description")

        # 4. People / Face Tags
        if selection.embed_people and metadata.people:
            for person in metadata.people:
                safe_person = _escape_et_val(person)
                args.append(f"-XMP:PersonInImage-={safe_person}")
                args.append(f"-XMP:PersonInImage+={safe_person}")
                if not is_video:
                    args.append(f"-IPTC:Keywords-={safe_person}")
                    args.append(f"-IPTC:Keywords+={safe_person}")
                else:
                    args.append(f"-XMP:Subject-={safe_person}")
                    args.append(f"-XMP:Subject+={safe_person}")
            fields_written.append(f"People ({len(metadata.people)})")

        # 5. Original Filename
        if selection.embed_original_filename and metadata.title:
            safe_title = _escape_et_val(metadata.title)
            args.extend(
                [
                    f"-XMP:PreservedFileName={safe_title}",
                    f"-XMP:Title={safe_title}",
                ]
            )
            fields_written.append("Original Filename")

        # Execute ExifTool only if we have at least one metadata tag to write
        if fields_written:
            args.append(str(dest_path))
            stdout, stderr = self.execute(*args)

            if stderr:
                for line in stderr.splitlines():
                    cleaned = line.strip()
                    if not cleaned:
                        continue
                    if cleaned.lower().startswith("error:"):
                        # Handle extension mismatch (e.g., PNG saved as .jpg in Takeout)
                        if "not a valid" in cleaned.lower() or "looks more like" in cleaned.lower():
                            warnings.append(cleaned)
                        else:
                            raise RuntimeError(cleaned)
                    elif cleaned.lower().startswith("warning:"):
                        # Ignore harmless ExifTool tag-not-supported warnings for GIF/PNG/MP4
                        if "minor" not in cleaned.lower():
                            warnings.append(cleaned)

            if "0 image files updated" in stdout and "1 image files unchanged" not in stdout:
                if not warnings:
                    warnings.append(stdout.strip() or "ExifTool did not update file.")

        # Apply OS file creation/modified timestamps AFTER ExifTool finishes writing
        if selection.embed_datetime and effective_ts is not None:
            set_file_timestamps(dest_path, effective_ts)

        return fields_written, warnings
