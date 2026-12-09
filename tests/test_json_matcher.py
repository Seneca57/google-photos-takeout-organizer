"""Unit tests for Google Photos Takeout JSON matching and parsing quirks."""

from __future__ import annotations

import json
from pathlib import Path

from takeout_organizer.json_matcher import (
    match_json_for_media,
    parse_takeout_json,
    scan_takeout_directory,
)


def _write_json(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_standard_and_supplemental_matches(tmp_path: Path) -> None:
    p1 = tmp_path / "IMG_0001.jpg"
    p1.write_bytes(b"fake")
    j1 = _write_json(tmp_path / "IMG_0001.jpg.json", {"title": "IMG_0001.jpg"})

    p2 = tmp_path / "IMG_0002.heic"
    p2.write_bytes(b"fake")
    j2 = _write_json(
        tmp_path / "IMG_0002.heic.supplemental-metadata.json",
        {"title": "IMG_0002.heic"},
    )

    p3 = tmp_path / "IMG_0003.png"
    p3.write_bytes(b"fake")
    j3 = _write_json(
        tmp_path / "IMG_0003.png.supplemental-metadat.json",
        {"title": "IMG_0003.png"},
    )

    p4 = tmp_path / "IMG_0004.webp"
    p4.write_bytes(b"fake")
    j4 = _write_json(
        tmp_path / "IMG_0004.webp.suppl.json",
        {"title": "IMG_0004.webp"},
    )

    assert match_json_for_media(p1)[0] == j1
    assert match_json_for_media(p2)[0] == j2
    assert match_json_for_media(p3)[0] == j3
    assert match_json_for_media(p4)[0] == j4


def test_numbered_duplicates_google_quirk(tmp_path: Path) -> None:
    """IMG_1234(1).jpg MUST match IMG_1234.jpg(1).json (not IMG_1234.jpg.json)."""
    orig = tmp_path / "IMG_1234.jpg"
    dup1 = tmp_path / "IMG_1234(1).jpg"
    dup2 = tmp_path / "IMG_1234(2).jpg"
    for p in (orig, dup1, dup2):
        p.write_bytes(b"fake")

    j_orig = _write_json(tmp_path / "IMG_1234.jpg.json", {"title": "IMG_1234.jpg"})
    j_dup1 = _write_json(tmp_path / "IMG_1234.jpg(1).json", {"title": "IMG_1234.jpg"})
    j_dup2 = _write_json(
        tmp_path / "IMG_1234.jpg.supplemental-metadat(2).json",
        {"title": "IMG_1234.jpg"},
    )

    assert match_json_for_media(orig)[0] == j_orig
    assert match_json_for_media(dup1)[0] == j_dup1
    assert match_json_for_media(dup2)[0] == j_dup2


def test_long_filename_46_to_51_char_truncation(tmp_path: Path) -> None:
    """Google Takeout truncates long filenames + supplemental suffix around 46-51 chars."""
    long_media = tmp_path / "PXL_20240815_143022123_PORTRAIT_ORIGINAL_BURST001.jpg"
    long_media.write_bytes(b"fake")
    # Truncated to 46 chars before .json
    truncated_json = _write_json(
        tmp_path / "PXL_20240815_143022123_PORTRAIT_ORIGINAL_BURST.json",
        {"title": long_media.name},
    )

    hit, reason = match_json_for_media(long_media)
    assert hit == truncated_json
    assert reason != ""


def test_edited_fallback_and_album_metadata_ignored(tmp_path: Path) -> None:
    _write_json(tmp_path / "metadata.json", {"albumData": {"title": "Trip"}})

    edited = tmp_path / "DSC_9001-edited.jpg"
    edited.write_bytes(b"fake")
    base_json = _write_json(
        tmp_path / "DSC_9001.jpg.supplemental-metadata.json",
        {"title": "DSC_9001.jpg"},
    )

    orphan = tmp_path / "UNMATCHED_VIDEO.mp4"
    orphan.write_bytes(b"fake")

    scan = scan_takeout_directory(tmp_path)
    assert scan.total_media == 2
    assert scan.matched_count == 1
    assert scan.unmatched_count == 1

    by_name = {item.source_path.name: item for item in scan.items}
    assert by_name["DSC_9001-edited.jpg"].json_path == base_json
    assert by_name["UNMATCHED_VIDEO.mp4"].json_path is None


def test_parse_takeout_json_geo_zero_and_fields(tmp_path: Path) -> None:
    # Null (0.0, 0.0) in geoData should fall back to valid geoDataExif
    j1 = _write_json(
        tmp_path / "a.jpg.json",
        {
            "title": "a.jpg",
            "description": "Sunset over the bay\nLine 2 & cheers!",
            "photoTakenTime": {"timestamp": "1723732200"},
            "geoData": {"latitude": 0.0, "longitude": 0.0, "altitude": 0.0},
            "geoDataExif": {"latitude": 37.7749, "longitude": -122.4194, "altitude": 15.5},
            "people": [{"name": "Alice"}, {"name": "Bob"}, {"name": "Alice"}],
        },
    )
    meta1 = parse_takeout_json(j1)
    assert meta1.title == "a.jpg"
    assert "Line 2 & cheers!" in meta1.description
    assert meta1.photo_taken_timestamp == 1723732200
    assert meta1.geo is not None
    assert abs(meta1.geo.latitude - 37.7749) < 1e-6
    assert abs(meta1.geo.longitude - (-122.4194)) < 1e-6
    assert meta1.people == ["Alice", "Bob"]

    # Both geoData and geoDataExif are (0.0, 0.0) -> geo must be None
    j2 = _write_json(
        tmp_path / "b.jpg.json",
        {
            "title": "b.jpg",
            "geoData": {"latitude": 0.0, "longitude": 0.0, "altitude": 0.0},
            "geoDataExif": {"latitude": 0.0, "longitude": 0.0, "altitude": 0.0},
        },
    )
    meta2 = parse_takeout_json(j2)
    assert meta2.geo is None
