"""Google Photos Takeout recursive scanner, sidecar JSON matcher, and parser."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Callable

from takeout_organizer.models import (
    SUPPORTED_MEDIA_EXTENSIONS,
    GeoCoordinates,
    MediaItem,
    ScanResult,
    TakeoutMetadata,
)

# Full Google Takeout supplemental suffix introduced in 2024/2025 exports.
SUPPLEMENTAL_SUFFIX = "supplemental-metadata"

# All prefixes from "supplemental-metadata" down to "s" (longest first).
_SUPPLEMENTAL_PREFIXES: tuple[str, ...] = tuple(
    SUPPLEMENTAL_SUFFIX[:i] for i in range(len(SUPPLEMENTAL_SUFFIX), 0, -1)
)

# Matches trailing numbered duplicate like "IMG_1234(1)" -> base="IMG_1234", dup="(1)"
_NUMBERED_DUP_RE = re.compile(r"^(?P<base>.+?)(?P<dup>\(\d+\))$")

# Matches common Google Photos edited filename suffixes (English + common locales)
_EDITED_SUFFIX_RE = re.compile(
    r"^(?P<base>.+?)(?:[-_](?:edited|editado|modifié|bearbeitet|modificato|bewerkt|edit))$",
    re.IGNORECASE,
)

# Folder/album metadata JSON files that must never be matched to a photo/video
_IGNORED_JSON_NAMES: frozenset[str] = frozenset(
    {
        "metadata.json",
        "shared_album_comments.json",
        "user-generated-memory-titles.json",
        "print-subscriptions.json",
    }
)


def _is_media_json(path: Path) -> bool:
    """Return True if a JSON file is a candidate media sidecar (not album metadata)."""
    name_lower = path.name.lower()
    if not name_lower.endswith(".json"):
        return False
    if name_lower in _IGNORED_JSON_NAMES:
        return False
    return True


def _extract_geo(data: dict) -> GeoCoordinates | None:
    """Extract valid non-zero GPS coordinates from geoData or geoDataExif."""
    for key in ("geoData", "geoDataExif"):
        block = data.get(key)
        if not isinstance(block, dict):
            continue
        try:
            lat = float(block.get("latitude", 0.0) or 0.0)
            lon = float(block.get("longitude", 0.0) or 0.0)
            alt = float(block.get("altitude", 0.0) or 0.0)
        except (TypeError, ValueError):
            continue
        coords = GeoCoordinates(latitude=lat, longitude=lon, altitude=alt)
        if coords.is_valid:
            return coords
    return None


def _extract_timestamp(data: dict, key: str) -> int | None:
    block = data.get(key)
    if not isinstance(block, dict):
        return None
    raw = block.get("timestamp")
    if raw is None or raw == "":
        return None
    try:
        value = int(float(str(raw).strip()))
        return value if value > 0 else None
    except (TypeError, ValueError):
        return None


def parse_takeout_json(json_path: Path) -> TakeoutMetadata:
    """Parse a Google Photos Takeout sidecar JSON file into TakeoutMetadata."""
    raw_text = json_path.read_text(encoding="utf-8-sig")
    data = json.loads(raw_text)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {json_path.name}")

    title = str(data.get("title") or "").strip()
    description = str(data.get("description") or "").strip()
    photo_taken_ts = _extract_timestamp(data, "photoTakenTime")
    creation_ts = _extract_timestamp(data, "creationTime")
    geo = _extract_geo(data)

    people: list[str] = []
    raw_people = data.get("people")
    if isinstance(raw_people, list):
        seen_people: set[str] = set()
        for entry in raw_people:
            if isinstance(entry, dict):
                name = str(entry.get("name") or "").strip()
            elif isinstance(entry, str):
                name = entry.strip()
            else:
                name = ""
            if name and name not in seen_people:
                seen_people.add(name)
                people.append(name)

    return TakeoutMetadata(
        title=title,
        description=description,
        photo_taken_timestamp=photo_taken_ts,
        creation_timestamp=creation_ts,
        geo=geo,
        people=people,
        raw_json_path=json_path,
    )


class _DirectoryJsonIndex:
    """Pre-indexed view of all candidate sidecar JSON files within one directory."""

    def __init__(self, json_files: list[Path]) -> None:
        self.by_lower_name: dict[str, Path] = {}
        self.by_lower_stem: dict[str, Path] = {}
        self._title_index: dict[str, list[Path]] | None = None

        for path in sorted(json_files, key=lambda p: p.name.lower()):
            if not _is_media_json(path):
                continue
            low_name = path.name.lower()
            self.by_lower_name[low_name] = path
            # Strip trailing ".json"
            self.by_lower_stem[low_name[:-5]] = path

    def _ensure_title_index(self) -> dict[str, list[Path]]:
        """Lazily read JSON 'title' fields in this directory for fallback matching."""
        if self._title_index is not None:
            return self._title_index
        index: dict[str, list[Path]] = {}
        for path in self.by_lower_name.values():
            try:
                raw = json.loads(path.read_text(encoding="utf-8-sig"))
                if not isinstance(raw, dict):
                    continue
                # Skip album metadata JSONs that somehow have a different filename
                if "albumData" in raw and "photoTakenTime" not in raw:
                    continue
                title = str(raw.get("title") or "").strip().lower()
                if title:
                    index.setdefault(title, []).append(path)
            except Exception:  # noqa: BLE001
                continue
        self._title_index = index
        return index

    def _match_for_stem_and_ext(
        self, stem: str, ext: str
    ) -> tuple[Path, str] | None:
        """Run multi-tier matching for a given media stem and extension."""
        stem_l = stem.lower()
        ext_l = ext.lower()
        full_name = f"{stem_l}{ext_l}"

        dup_match = _NUMBERED_DUP_RE.match(stem_l)
        base_no_dup = dup_match.group("base") if dup_match else None
        dup_token = dup_match.group("dup") if dup_match else ""

        # --- Tier 1A: Numbered duplicate Google quirk ---
        # e.g., IMG_1234(1).jpg -> IMG_1234.jpg(1).json
        # or IMG_1234.jpg.supplemental-metadata(1).json / truncated suffix + (1).json
        if base_no_dup and dup_token:
            base_with_ext = f"{base_no_dup}{ext_l}"
            exact_dup_candidates = [
                (f"{base_with_ext}{dup_token}.json", "numbered-duplicate"),
                (f"{base_with_ext}.{SUPPLEMENTAL_SUFFIX}{dup_token}.json", "numbered-duplicate-supplemental"),
            ]
            for cand, reason in exact_dup_candidates:
                hit = self.by_lower_name.get(cand)
                if hit:
                    return hit, reason

            # Truncated supplemental prefixes with duplicate marker:
            # IMG_1234.jpg.supplemental-metadat(1).json ... IMG_1234.jpg.s(1).json
            for prefix in _SUPPLEMENTAL_PREFIXES[1:]:
                cand = f"{base_with_ext}.{prefix}{dup_token}.json"
                hit = self.by_lower_name.get(cand)
                if hit:
                    return hit, "numbered-duplicate-truncated"

            # Also handle trailing dot truncation before dup: base.ext.(1).json
            hit = self.by_lower_name.get(f"{base_with_ext}.{dup_token}.json")
            if hit:
                return hit, "numbered-duplicate-truncated"

            # Truncation of the base+ext itself around 46-51 chars before (N).json
            # e.g. very_long_name_...jpg -> very_long_name_...(1).json
            full_supp_no_dup = f"{base_with_ext}.{SUPPLEMENTAL_SUFFIX}"
            for cut in range(44, 53):
                for source_str in (full_supp_no_dup, base_with_ext):
                    if len(source_str) >= cut:
                        truncated_stem = source_str[:cut].rstrip(".")
                        for cand_stem in (
                            f"{truncated_stem}{dup_token}",
                            f"{source_str[:cut]}{dup_token}",
                        ):
                            hit = self.by_lower_stem.get(cand_stem)
                            if hit:
                                return hit, "numbered-duplicate-truncated"

        # --- Tier 1B: Standard exact & supplemental-metadata matches ---
        direct_candidates = [
            (f"{full_name}.json", "exact"),
            (f"{full_name}.{SUPPLEMENTAL_SUFFIX}.json", "supplemental"),
        ]
        for cand, reason in direct_candidates:
            hit = self.by_lower_name.get(cand)
            if hit:
                return hit, reason

        # Truncated supplemental suffixes:
        # filename.ext.supplemental-metadat.json ... filename.ext.suppl.json ... filename.ext.s.json
        for prefix in _SUPPLEMENTAL_PREFIXES[1:]:
            cand = f"{full_name}.{prefix}.json"
            hit = self.by_lower_name.get(cand)
            if hit:
                return hit, "truncated-supplemental"

        # Trailing dot truncation: filename.ext..json
        hit = self.by_lower_name.get(f"{full_name}..json")
        if hit:
            return hit, "truncated-supplemental"

        # Extension omitted in JSON (seen occasionally when ext is dropped or replaced)
        if not dup_token:
            hit = self.by_lower_name.get(f"{stem_l}.json")
            if hit:
                return hit, "stem-only"

        # --- Tier 2: Google Takeout ~46-51 char filename truncation ---
        # Google truncates `filename.ext` or `filename.ext.supplemental-metadata`
        # to ~46 chars (sometimes 45-52 depending on export era / UTF-8 bytes) before `.json`.
        full_with_supp = f"{full_name}.{SUPPLEMENTAL_SUFFIX}"
        for cut in range(44, 53):
            for source_str in (full_with_supp, full_name):
                if len(source_str) >= cut:
                    exact_cut = source_str[:cut]
                    stripped_cut = exact_cut.rstrip(".")
                    for cand_stem in (exact_cut, stripped_cut):
                        hit = self.by_lower_stem.get(cand_stem)
                        if hit:
                            return hit, "truncated-length"

        # Also check if any JSON stem in this directory is a prefix of `full_with_supp`
        # of length >= 44 (covers exact Google byte/char truncation variations).
        if len(full_name) >= 44 or len(full_with_supp) >= 46:
            best_hit: Path | None = None
            best_len = 0
            for json_stem, json_path in self.by_lower_stem.items():
                if dup_token:
                    # If media has (N), require JSON stem to end with (N)
                    if not json_stem.endswith(dup_token):
                        continue
                    core = json_stem[: -len(dup_token)]
                    compare_target = f"{base_no_dup}{ext_l}.{SUPPLEMENTAL_SUFFIX}"
                else:
                    # Do not steal a numbered duplicate JSON for the non-duplicate media file
                    if _NUMBERED_DUP_RE.match(json_stem):
                        continue
                    core = json_stem
                    compare_target = full_with_supp

                if len(core) >= 44 and compare_target.startswith(core):
                    if len(core) > best_len:
                        best_len = len(core)
                        best_hit = json_path
            if best_hit is not None:
                return best_hit, "truncated-prefix"

        # --- Tier 3: JSON `title` field match in same directory ---
        title_index = self._ensure_title_index()
        if dup_token and base_no_dup:
            # For IMG_1234(1).jpg, JSON title is usually "IMG_1234.jpg" and JSON filename ends with (1).json
            base_title = f"{base_no_dup}{ext_l}"
            for candidate in title_index.get(base_title, []):
                if candidate.stem.lower().endswith(dup_token):
                    return candidate, "json-title-duplicate"
        else:
            candidates = title_index.get(full_name, [])
            for candidate in candidates:
                if not _NUMBERED_DUP_RE.match(candidate.stem.lower()):
                    return candidate, "json-title"
            if len(candidates) == 1:
                return candidates[0], "json-title"

        return None

    def match(self, media_path: Path) -> tuple[Path | None, str]:
        """Find the best matching Google Takeout sidecar JSON for media_path."""
        if not self.by_lower_name:
            return None, ""

        stem = media_path.stem
        ext = media_path.suffix

        hit = self._match_for_stem_and_ext(stem, ext)
        if hit is not None:
            return hit

        # --- Tier 4: `-edited` suffix fallback ---
        edited_match = _EDITED_SUFFIX_RE.match(stem)
        if edited_match:
            original_stem = edited_match.group("base")
            hit = self._match_for_stem_and_ext(original_stem, ext)
            if hit is not None:
                return hit[0], f"edited-fallback ({hit[1]})"

        return None, ""


def match_json_for_media(
    media_path: Path, directory_json_files: list[Path] | None = None
) -> tuple[Path | None, str]:
    """Convenience helper to match a single media file against JSONs in its folder."""
    if directory_json_files is None:
        directory_json_files = [
            p
            for p in media_path.parent.iterdir()
            if p.is_file() and p.suffix.lower() == ".json"
        ]
    index = _DirectoryJsonIndex(directory_json_files)
    return index.match(media_path)


def scan_takeout_directory(
    input_root: Path,
    progress_callback: Callable[[int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> ScanResult:
    """Recursively scan a Takeout directory and match all media files to sidecar JSONs.

    Source directory is accessed strictly read-only.
    """
    root = Path(input_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Input directory does not exist: {root}")

    items: list[MediaItem] = []
    total_jsons = 0
    scanned_dirs = 0

    for dirpath, dirnames, filenames in os.walk(root):
        if cancel_check and cancel_check():
            break

        # Sort deterministically so scans and sample selections are reproducible
        dirnames.sort(key=str.lower)
        filenames.sort(key=str.lower)

        current_dir = Path(dirpath)
        scanned_dirs += 1

        media_files: list[Path] = []
        json_files: list[Path] = []

        for name in filenames:
            ext = os.path.splitext(name)[1].lower()
            if ext == ".json":
                json_files.append(current_dir / name)
            elif ext in SUPPORTED_MEDIA_EXTENSIONS:
                media_files.append(current_dir / name)

        total_jsons += len(json_files)
        if not media_files:
            continue

        index = _DirectoryJsonIndex(json_files)
        album_name = current_dir.name if current_dir != root else root.name

        for media_path in media_files:
            if cancel_check and cancel_check():
                break
            json_path, reason = index.match(media_path)
            rel_path = media_path.relative_to(root)
            items.append(
                MediaItem(
                    source_path=media_path,
                    relative_path=rel_path,
                    album_name=album_name,
                    json_path=json_path,
                    match_reason=reason,
                )
            )

        if progress_callback:
            progress_callback(len(items), str(current_dir.relative_to(root)))

    # Pick a sample item for live preview (prefer first matched item with parseable JSON)
    sample_item: MediaItem | None = None
    for item in items:
        if item.json_path is not None:
            try:
                item.metadata = parse_takeout_json(item.json_path)
            except Exception:  # noqa: BLE001
                item.metadata = None
            sample_item = item
            break
    if sample_item is None and items:
        sample_item = items[0]

    return ScanResult(
        input_root=root,
        items=items,
        json_files_found=total_jsons,
        sample_item=sample_item,
    )


def quick_find_sample_item(input_root: Path, max_dirs: int = 40) -> MediaItem | None:
    """Fast shallow scan to grab one real media+JSON sample for live path preview."""
    root = Path(input_root)
    if not root.is_dir():
        return None

    fallback_unmatched: MediaItem | None = None
    dirs_checked = 0

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort(key=str.lower)
        filenames.sort(key=str.lower)
        dirs_checked += 1
        if dirs_checked > max_dirs:
            break

        current_dir = Path(dirpath)
        media_files = [
            current_dir / n
            for n in filenames
            if os.path.splitext(n)[1].lower() in SUPPORTED_MEDIA_EXTENSIONS
        ]
        if not media_files:
            continue
        json_files = [
            current_dir / n
            for n in filenames
            if n.lower().endswith(".json")
        ]
        index = _DirectoryJsonIndex(json_files)
        album_name = current_dir.name if current_dir != root else root.name

        for media_path in media_files:
            json_path, reason = index.match(media_path)
            item = MediaItem(
                source_path=media_path,
                relative_path=media_path.relative_to(root),
                album_name=album_name,
                json_path=json_path,
                match_reason=reason,
            )
            if json_path is not None:
                try:
                    item.metadata = parse_takeout_json(json_path)
                except Exception:  # noqa: BLE001
                    item.metadata = None
                return item
            if fallback_unmatched is None:
                fallback_unmatched = item

    return fallback_unmatched
