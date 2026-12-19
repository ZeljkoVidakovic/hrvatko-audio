# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the standalone Windows build of Hrvatko MP3 Downloader."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files

ROOT = Path(SPECPATH).resolve()
ICON_PATH = (ROOT / "hrvatko" / "assets" / "app.ico").resolve()
if not ICON_PATH.is_file():
    raise SystemExit(f"Windows build icon is missing: {ICON_PATH}")

datas, binaries, hiddenimports = collect_all("PySide6")
datas.append(("hrvatko/assets", "hrvatko/assets"))
datas.extend(collect_data_files("certifi"))
hiddenimports.extend(["certifi", "truststore", "hrvatko.net"])

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="HrvatkoMP3Downloader",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON_PATH),
)
