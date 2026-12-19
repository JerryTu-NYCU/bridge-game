# PyInstaller native macOS arm64/x86_64 onedir application bundle.
# Build this spec on the target macOS architecture; it is not a cross-compiler.

from pathlib import Path
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules


SPEC_FILE = Path(SPEC).resolve()
PACKAGING_ROOT = SPEC_FILE.parent
PROJECT_ROOT = SPEC_FILE.parents[2]
ASSET_ROOT = PROJECT_ROOT / "assets"
COMMON_ROOT = PACKAGING_ROOT.parent / "common"
PLAYING_GUIDE = PROJECT_ROOT / "packaging" / "windows" / "PLAYING_GUIDE.txt"
NOTICES = PROJECT_ROOT / "packaging" / "windows" / "THIRD_PARTY_NOTICES.txt"
IMAGEIO_LICENSE = PROJECT_ROOT / "packaging" / "windows" / "licenses" / "imageio-ffmpeg-BSD-2-Clause.txt"
BUILD_INFO = os.environ.get("BRIDGE_GAME_BUILD_INFO")

for required in (
    ASSET_ROOT / "manifest.json",
    ASSET_ROOT / "fonts" / "NotoSansCJKtc-Regular.otf",
    ASSET_ROOT / "fonts" / "OFL-1.1.txt",
    PLAYING_GUIDE,
    NOTICES,
    IMAGEIO_LICENSE,
    COMMON_ROOT / "runtime_validate.py",
):
    if not required.is_file():
        raise RuntimeError(f"Release input is missing: {required}")
if BUILD_INFO and not Path(BUILD_INFO).is_file():
    raise RuntimeError(f"Build metadata not found: {BUILD_INFO}")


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
    datas.append((str(Path(BUILD_INFO)), "."))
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
    [],
    exclude_binaries=True,
    name="BridgeGame",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    contents_directory="_internal",
)
coll = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name="BridgeGame",
)
app = BUNDLE(
    coll,
    name="BridgeGame.app",
    icon=None,
    bundle_identifier="com.bridgegame.laichiaoyixia",
)
