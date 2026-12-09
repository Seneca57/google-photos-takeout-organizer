"""End-to-end tests with real ExifTool embedding, hierarchy rules, collisions, and safety."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from datetime import datetime
from pathlib import Path

from PIL import Image

from takeout_organizer.file_organizer import (
    TakeoutOrganizerPipeline,
    generate_live_preview,
    render_filename_stem,
    select_items_for_scope,
    validate_folder_pattern,
)
from takeout_organizer.json_matcher import scan_takeout_directory
from takeout_organizer.metadata_writer import ExifToolRunner
from takeout_organizer.models import (
    AppSettings,
    CounterScope,
    DateStampOption,
    ExtensionCase,
    FilenameMode,
    FilenameRule,
    MetadataSelection,
    ProcessStatus,
    RunConfig,
    RunScope,
)


def _create_jpeg(path: Path, color: str = "red") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 32), color).save(path, "JPEG")


def _create_png(path: Path, color: str = "green") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (32, 32), color).save(path, "PNG")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_folder_pattern_validation_and_preview() -> None:
    ok, err = validate_folder_pattern(r"{YYYY}\{MM}\{Filename}.{ext}")
    assert ok and err == ""

    ok2, err2 = validate_folder_pattern(r"{Album}\{YYYY}\{MonthName}\{DD}\{Filename}.{ext}")
    assert ok2 and err2 == ""

    bad1, _ = validate_folder_pattern(r"{YYYY}\{BadToken}\{Filename}.{ext}")
    assert not bad1

    bad2, _ = validate_folder_pattern(r"..\{YYYY}\{Filename}.{ext}")
    assert not bad2

    preview, note = generate_live_preview(r"D:\Organized", r"{YYYY}\{MM}\{Filename}.{ext}", None)
    assert preview.endswith(r"2024\08\IMG_1234.jpg")
    assert "example" in note.lower()


def test_full_pipeline_exiftool_embedding_and_readonly_source(tmp_path: Path) -> None:
    input_root = tmp_path / "Takeout" / "Google Photos"
    output_root = tmp_path / "Organized"
    album_dir = input_root / "Summer Trip 2024"
    album_dir.mkdir(parents=True)

    # 1. Matched JPEG with full metadata (including multiline description, GPS, people, title)
    photo1 = album_dir / "IMG_1234.jpg"
    _create_jpeg(photo1, "blue")
    # Mark source file read-only on disk to verify safe handling
    os.chmod(photo1, stat.S_IREAD)
    orig_hash = _sha256(photo1)
    orig_mtime = photo1.stat().st_mtime

    ts_taken = int(datetime(2024, 8, 15, 14, 30, 45).timestamp())
    json1 = album_dir / "IMG_1234.jpg.supplemental-metadata.json"
    json1.write_text(
        json.dumps(
            {
                "title": "IMG_1234_ORIGINAL.jpg",
                "description": "Beach sunset & waves\nSecond line <test>",
                "photoTakenTime": {"timestamp": str(ts_taken)},
                "geoData": {
                    "latitude": 34.0195,
                    "longitude": -118.4912,
                    "altitude": 12.0,
                },
                "people": [{"name": "Alice"}, {"name": "Bob"}],
            }
        ),
        encoding="utf-8",
    )

    # 2. Matched PNG with (0.0, 0.0) GPS -> GPS must NOT be written
    photo2 = album_dir / "IMG_5678(1).png"
    _create_png(photo2, "purple")
    json2 = album_dir / "IMG_5678.png(1).json"
    json2.write_text(
        json.dumps(
            {
                "title": "IMG_5678.png",
                "description": "",
                "photoTakenTime": {"timestamp": str(ts_taken)},
                "geoData": {"latitude": 0.0, "longitude": 0.0, "altitude": 0.0},
            }
        ),
        encoding="utf-8",
    )

    # 3. Unmatched JPEG WITH existing internal EXIF date (2022-03-10)
    unmatched_exif = album_dir / "LEGACY_NO_JSON.jpg"
    _create_jpeg(unmatched_exif, "orange")
    with ExifToolRunner() as et:
        et.execute(
            "-overwrite_original",
            "-EXIF:DateTimeOriginal=2022:03:10 09:15:00",
            str(unmatched_exif),
        )

    # 4. Unmatched JPEG with NO EXIF date -> fallback to file modified date
    unmatched_mtime = album_dir / "FALLBACK_MTIME.jpg"
    _create_jpeg(unmatched_mtime, "yellow")
    ts_2021 = datetime(2021, 11, 5, 10, 0, 0).timestamp()
    os.utime(unmatched_mtime, (ts_2021, ts_2021))

    # 5. Collision test: second folder with identical filename and same date
    album2 = input_root / "Backup Album"
    photo_collision = album2 / "IMG_1234.jpg"
    _create_jpeg(photo_collision, "cyan")
    (album2 / "IMG_1234.jpg.json").write_text(
        json.dumps({"title": "IMG_1234.jpg", "photoTakenTime": {"timestamp": str(ts_taken)}}),
        encoding="utf-8",
    )

    try:
        scan = scan_takeout_directory(input_root)
        assert scan.total_media == 5
        assert scan.matched_count == 3
        assert scan.unmatched_count == 2

        config = RunConfig(
            input_root=input_root,
            output_root=output_root,
            metadata=MetadataSelection(
                embed_datetime=True,
                embed_gps=True,
                embed_description=True,
                embed_people=True,
                embed_original_filename=True,
            ),
            folder_pattern=r"{YYYY}\{MM}\{Filename}.{ext}",
            scope=RunScope.FULL,
        )

        results = []
        pipeline = TakeoutOrganizerPipeline()
        summary = pipeline.run(
            config=config,
            scan_result=scan,
            on_item_done=lambda _i, _t, res: results.append(res),
        )

        assert summary.processed == 5
        assert summary.errors == 0
        assert summary.embedded == 3
        assert summary.copied_no_json == 2

        # Verify source photo1 was NEVER modified
        assert _sha256(photo1) == orig_hash
        assert photo1.stat().st_mtime == orig_mtime

        # Verify collision produced BOTH IMG_1234.jpg and IMG_1234_1.jpg
        dest_dir_2024_08 = output_root / "2024" / "08"
        assert (dest_dir_2024_08 / "IMG_1234.jpg").is_file()
        assert (dest_dir_2024_08 / "IMG_1234_1.jpg").is_file()

        # Verify unmatched EXIF date organized into 2022/03
        assert (output_root / "2022" / "03" / "LEGACY_NO_JSON.jpg").is_file()
        # Verify unmatched mtime fallback organized into 2021/11
        assert (output_root / "2021" / "11" / "FALLBACK_MTIME.jpg").is_file()

        # Inspect real embedded EXIF/IPTC/XMP tags on the Summer Trip IMG_1234.jpg
        summer_result = next(
            r for r in results if r.source_path == photo1
        )
        assert summer_result.status == ProcessStatus.EMBEDDED
        assert summer_result.destination_path is not None

        with ExifToolRunner() as et:
            tags = et.read_tags(
                summer_result.destination_path,
                [
                    "DateTimeOriginal",
                    "CreateDate",
                    "ModifyDate",
                    "GPSLatitude",
                    "GPSLongitude",
                    "ImageDescription",
                    "Caption-Abstract",
                    "Description",
                    "PersonInImage",
                    "Keywords",
                    "PreservedFileName",
                    "Title",
                ],
            )
            assert tags["DateTimeOriginal"] == "2024:08:15 14:30:45"
            assert tags["CreateDate"] == "2024:08:15 14:30:45"
            assert abs(float(tags["GPSLatitude"]) - 34.0195) < 1e-4
            assert abs(float(tags["GPSLongitude"]) - (-118.4912)) < 1e-4
            assert tags["ImageDescription"] == "Beach sunset & waves\nSecond line <test>"
            assert tags["Description"] == "Beach sunset & waves\nSecond line <test>"
            assert set(tags["PersonInImage"]) == {"Alice", "Bob"}
            assert set(tags["Keywords"]) == {"Alice", "Bob"}
            assert tags["PreservedFileName"] == "IMG_1234_ORIGINAL.jpg"
            assert tags["Title"] == "IMG_1234_ORIGINAL.jpg"

            # Verify OS modified timestamp matches photoTakenTime
            dest_stat = summer_result.destination_path.stat()
            assert abs(dest_stat.st_mtime - ts_taken) < 2.0

            # Verify PNG with 0.0, 0.0 GPS had NO GPS tags written
            png_result = next(r for r in results if r.source_path == photo2)
            assert png_result.destination_path is not None
            png_tags = et.read_tags(png_result.destination_path, ["GPSLatitude", "GPSLongitude"])
            assert "GPSLatitude" not in png_tags
            assert "GPSLongitude" not in png_tags
    finally:
        # Restore write permission on temp file so pytest cleanup succeeds
        os.chmod(photo1, stat.S_IWRITE | stat.S_IREAD)


def test_run_scopes_single_and_sample10_across_subfolders(tmp_path: Path) -> None:
    input_root = tmp_path / "Takeout"
    for folder_idx in range(4):
        sub = input_root / f"Album_{folder_idx}"
        for img_idx in range(4):
            img = sub / f"img_{folder_idx}_{img_idx}.jpg"
            _create_jpeg(img)
            (sub / f"{img.name}.json").write_text(
                json.dumps({"title": img.name, "photoTakenTime": {"timestamp": "1700000000"}}),
                encoding="utf-8",
            )

    scan = scan_takeout_directory(input_root)
    assert scan.total_media == 16

    single = select_items_for_scope(scan, RunScope.SINGLE_FILE)
    assert len(single) == 1

    sample10 = select_items_for_scope(scan, RunScope.SAMPLE_10)
    assert len(sample10) == 10
    # Must span all 4 subfolders
    sampled_albums = {item.album_name for item in sample10}
    assert len(sampled_albums) == 4

    full = select_items_for_scope(scan, RunScope.FULL)
    assert len(full) == 16


def test_custom_filename_rule_numbering_and_scopes(tmp_path: Path) -> None:
    # Unit test smart separator & fixed letters + X-digit numbering
    dt = datetime(2024, 8, 15, 14, 30, 0)
    rule_no_double_sep = FilenameRule(
        mode=FilenameMode.CUSTOM,
        prefix="Trip_",
        suffix="_hq",
        digits=4,
        start_number=1,
        separator="_",
    )
    assert render_filename_stem(rule_no_double_sep, "IMG_99", dt, 1) == "Trip_0001_hq"

    rule_direct = FilenameRule(
        mode=FilenameMode.CUSTOM,
        prefix="FAM",
        digits=5,
        start_number=10,
        separator="",
    )
    assert render_filename_stem(rule_direct, "IMG_99", dt, 10) == "FAM00010"

    rule_dated = FilenameRule(
        mode=FilenameMode.CUSTOM,
        prefix="VAC",
        date_stamp=DateStampOption.YYYYMMDD,
        digits=3,
        start_number=1,
        separator="-",
    )
    assert render_filename_stem(rule_dated, "IMG_99", dt, 2) == "VAC-20240815-002"

    # End-to-end test: Per-folder counter resets across 2024\07 and 2024\08
    input_root = tmp_path / "Takeout"
    output_root = tmp_path / "OutPerFolder"
    ts_july = int(datetime(2024, 7, 10, 12, 0, 0).timestamp())
    ts_aug = int(datetime(2024, 8, 15, 12, 0, 0).timestamp())

    for name, ts in (
        ("a.JPG", ts_july),
        ("b.JPG", ts_july),
        ("c.JPG", ts_aug),
        ("d.JPG", ts_aug),
    ):
        p = input_root / "Album" / name
        _create_jpeg(p)
        (input_root / "Album" / f"{name}.json").write_text(
            json.dumps({"title": name, "photoTakenTime": {"timestamp": str(ts)}}),
            encoding="utf-8",
        )

    scan = scan_takeout_directory(input_root)
    pipeline = TakeoutOrganizerPipeline()

    # 1. Per-folder numbering + lowercase extension
    per_folder_cfg = RunConfig(
        input_root=input_root,
        output_root=output_root,
        folder_pattern=r"{YYYY}\{MM}\{Filename}.{ext}",
        scope=RunScope.FULL,
        filename_rule=FilenameRule(
            mode=FilenameMode.CUSTOM,
            prefix="FAM_",
            digits=3,
            start_number=1,
            counter_scope=CounterScope.PER_FOLDER,
        ),
        settings=AppSettings(extension_case=ExtensionCase.LOWER),
    )
    summary1 = pipeline.run(per_folder_cfg, scan)
    assert summary1.errors == 0
    assert (output_root / "2024" / "07" / "FAM_001.jpg").is_file()
    assert (output_root / "2024" / "07" / "FAM_002.jpg").is_file()
    assert (output_root / "2024" / "08" / "FAM_001.jpg").is_file()
    assert (output_root / "2024" / "08" / "FAM_002.jpg").is_file()

    # 2. Global continuous numbering across folders
    output_global = tmp_path / "OutGlobal"
    global_cfg = RunConfig(
        input_root=input_root,
        output_root=output_global,
        folder_pattern=r"{YYYY}\{MM}\{Filename}.{ext}",
        scope=RunScope.FULL,
        filename_rule=FilenameRule(
            mode=FilenameMode.CUSTOM,
            prefix="TRIP",
            digits=4,
            start_number=100,
            counter_scope=CounterScope.GLOBAL,
            separator="",
        ),
        settings=AppSettings(extension_case=ExtensionCase.LOWER),
    )
    summary2 = pipeline.run(global_cfg, scan)
    assert summary2.errors == 0
    assert (output_global / "2024" / "07" / "TRIP0100.jpg").is_file()
    assert (output_global / "2024" / "07" / "TRIP0101.jpg").is_file()
    assert (output_global / "2024" / "08" / "TRIP0102.jpg").is_file()
    assert (output_global / "2024" / "08" / "TRIP0103.jpg").is_file()
