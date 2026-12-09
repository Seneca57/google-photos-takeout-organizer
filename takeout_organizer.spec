# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec to build a standalone portable Windows .exe with bundled ExifTool."""

from pathlib import Path

project_root = Path(SPECPATH)
vendor_exiftool = project_root / "vendor" / "exiftool"
assets_dir = project_root / "src" / "takeout_organizer" / "ui" / "assets"

datas = []
if (assets_dir / "checkmark_white.png").is_file():
    datas.append((str(assets_dir / "checkmark_white.png"), "takeout_organizer/ui/assets"))

# Bundle exiftool.exe and its entire exiftool_files/ Perl runtime directory
if (vendor_exiftool / "exiftool.exe").is_file():
    datas.append((str(vendor_exiftool / "exiftool.exe"), "vendor/exiftool"))
if (vendor_exiftool / "exiftool_files").is_dir():
    datas.append((str(vendor_exiftool / "exiftool_files"), "vendor/exiftool/exiftool_files"))

excludes = [
    "PySide6.QtWebEngine",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtBluetooth",
    "PySide6.QtPositioning",
    "PySide6.QtSensors",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtXml",
    "PySide6.QtNetwork",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtPrintSupport",
    "PySide6.QtSvg",
    "PIL",
    "pytest",
    "tkinter",
]

a = Analysis(
    [str(project_root / "src" / "takeout_organizer" / "app.py")],
    pathex=[str(project_root / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="TakeoutPhotosOrganizer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
