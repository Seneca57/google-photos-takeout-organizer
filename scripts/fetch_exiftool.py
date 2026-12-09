"""Download and extract the official standalone Windows ExifTool binary into vendor/exiftool."""

from __future__ import annotations

import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VENDOR_DIR = PROJECT_ROOT / "vendor" / "exiftool"
EXIFTOOL_EXE = VENDOR_DIR / "exiftool.exe"

VERSION_URL = "https://exiftool.org/ver.txt"
USER_AGENT = "TakeoutPhotosOrganizer-Builder/1.0"


def _fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8").strip()


def _download_file(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp, dest.open("wb") as out:
        shutil.copyfileobj(resp, out)


def ensure_exiftool(force: bool = False) -> Path:
    """Ensure vendor/exiftool/exiftool.exe (and exiftool_files) exist."""
    if EXIFTOOL_EXE.exists() and not force:
        print(f"ExifTool already present at {EXIFTOOL_EXE}")
        return EXIFTOOL_EXE

    version = _fetch_text(VERSION_URL)
    print(f"Latest ExifTool version: {version}")

    candidate_urls = [
        f"https://exiftool.org/exiftool-{version}_64.zip",
        f"https://sourceforge.net/projects/exiftool/files/exiftool-{version}_64.zip/download",
        f"https://exiftool.org/exiftool-{version}_32.zip",
    ]

    with tempfile.TemporaryDirectory(prefix="exiftool_dl_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        zip_path = tmp_path / f"exiftool-{version}.zip"

        last_error: Exception | None = None
        for url in candidate_urls:
            try:
                print(f"Downloading {url} ...")
                _download_file(url, zip_path)
                if zip_path.stat().st_size > 100_000:
                    break
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                print(f"  Failed ({exc}), trying next mirror...")
        else:
            raise RuntimeError(f"Could not download ExifTool {version}: {last_error}")

        extract_dir = tmp_path / "extracted"
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)

        # Official Windows zip has exiftool(-k).exe + exiftool_files/ inside a subfolder
        exe_candidates = list(extract_dir.rglob("exiftool*.exe"))
        if not exe_candidates:
            raise RuntimeError("No exiftool*.exe found inside downloaded archive.")
        source_exe = exe_candidates[0]
        source_root = source_exe.parent

        if VENDOR_DIR.exists():
            shutil.rmtree(VENDOR_DIR)
        VENDOR_DIR.mkdir(parents=True, exist_ok=True)

        shutil.copy2(source_exe, EXIFTOOL_EXE)

        exiftool_files_src = source_root / "exiftool_files"
        if exiftool_files_src.is_dir():
            shutil.copytree(exiftool_files_src, VENDOR_DIR / "exiftool_files")

        readme_src = source_root / "README.txt"
        if readme_src.is_file():
            shutil.copy2(readme_src, VENDOR_DIR / "README.txt")

    print(f"Bundled ExifTool {version} -> {EXIFTOOL_EXE}")
    return EXIFTOOL_EXE


if __name__ == "__main__":
    force_flag = "--force" in sys.argv[1:]
    ensure_exiftool(force=force_flag)
