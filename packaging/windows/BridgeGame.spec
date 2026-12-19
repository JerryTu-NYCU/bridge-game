# PyInstaller onedir/windowed specification for the Windows GUI release.
# This file must be executed by Windows PyInstaller; it is not a Linux-to-
# Windows cross-compiler configuration.

from pathlib import Path
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules


SPEC_FILE = Path(SPEC).resolve()
PACKAGING_ROOT = SPEC_FILE.parent
PROJECT_ROOT = SPEC_FILE.parents[2]
ASSET_ROOT = PROJECT_ROOT / "assets"
PLAYING_GUIDE = PACKAGING_ROOT / "PLAYING_GUIDE.txt"
NOTICES = PACKAGING_ROOT / "THIRD_PARTY_NOTICES.txt"
IMAGEIO_LICENSE = PACKAGING_ROOT / "licenses" / "imageio-ffmpeg-BSD-2-Clause.txt"
BUILD_INFO = os.environ.get("BRIDGE_GAME_BUILD_INFO")

if not ASSET_ROOT.is_dir():
    raise RuntimeError(f"Runtime asset directory not found: {ASSET_ROOT}")
if not (ASSET_ROOT / "fonts" / "NotoSansCJKtc-Regular.otf").is_file():
    raise RuntimeError("Bundled Traditional Chinese font is missing from assets/fonts")
if not (ASSET_ROOT / "fonts" / "OFL-1.1.txt").is_file():
    raise RuntimeError("Bundled Noto font license is missing from assets/fonts")
if not PLAYING_GUIDE.is_file() or not NOTICES.is_file() or not IMAGEIO_LICENSE.is_file():
    raise RuntimeError("Release documentation is missing from packaging/windows")


def collect_asset_files(asset_root: Path) -> list[tuple[str, str]]:
    return [
        (
            str(path),
            (Path("assets") / path.relative_to(asset_root).parent).as_posix(),
        )
        for path in asset_root.rglob("*")
        if path.is_file()
    ]


datas = [
    *collect_asset_files(ASSET_ROOT),
    (str(PLAYING_GUIDE), "."),
    (str(NOTICES), "."),
    (str(IMAGEIO_LICENSE), "LICENSES"),
]
if BUILD_INFO:
    build_info_path = Path(BUILD_INFO)
    if not build_info_path.is_file():
        raise RuntimeError(f"Build metadata not found: {build_info_path}")
    datas.append((str(build_info_path), "."))

# imageio-ffmpeg imports lazily from the video fallback.  Collect its package
# data so the Windows wheel's matching FFmpeg executable is available beside
# the frozen application.  The spec runs on Windows, so this is never the
# Linux FFmpeg binary from the WSL development venv.
datas.extend(collect_data_files("imageio_ffmpeg"))
hiddenimports = collect_submodules("imageio_ffmpeg")

analysis = Analysis(
    [str(PROJECT_ROOT / "bridge_game" / "gui" / "__main__.py")],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "tests"],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="BridgeGame",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name="BridgeGame",
)
