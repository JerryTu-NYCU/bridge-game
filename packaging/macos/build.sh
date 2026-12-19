#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
BUILD_ROOT="$SCRIPT_DIR/build"
DIST_ROOT="$SCRIPT_DIR/dist"
RELEASE_ROOT="$SCRIPT_DIR/release"
SPEC_PATH="$SCRIPT_DIR/BridgeGame.spec"
DEPENDENCY_FILE="$SCRIPT_DIR/requirements-build.txt"
COMMON_VALIDATOR="$PROJECT_ROOT/packaging/common/runtime_validate.py"
VERSION="$(tr -d '[:space:]' < "$PROJECT_ROOT/packaging/RELEASE_VERSION")"
PYTHON_COMMAND="${PYTHON:-python3}"
TARGET_ARCH="$(uname -m)"
SKIP_INSTALL=0
CLEAN=0

usage() {
    echo "Usage: $0 [--python PATH] [--arch arm64|x86_64] [--skip-install] [--clean]" >&2
}

while (($#)); do
    case "$1" in
        --python) PYTHON_COMMAND="$2"; shift 2 ;;
        --arch) TARGET_ARCH="$2"; shift 2 ;;
        --skip-install) SKIP_INSTALL=1; shift ;;
        --clean) CLEAN=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) usage; exit 2 ;;
    esac
done

if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "This script requires a native macOS runner; Linux/WSL cannot build a macOS app." >&2
    exit 1
fi
if [[ "$TARGET_ARCH" != "arm64" && "$TARGET_ARCH" != "x86_64" ]]; then
    echo "Unsupported macOS target architecture: $TARGET_ARCH" >&2
    exit 1
fi
ACTUAL_ARCH="$($PYTHON_COMMAND -c 'import platform; print(platform.machine())')"
if [[ "$ACTUAL_ARCH" != "$TARGET_ARCH" ]]; then
    echo "Python architecture $ACTUAL_ARCH does not match requested target $TARGET_ARCH." >&2
    exit 1
fi

if ((CLEAN)); then
    rm -rf "$BUILD_ROOT" "$DIST_ROOT" "$RELEASE_ROOT"
fi
mkdir -p "$BUILD_ROOT" "$DIST_ROOT" "$RELEASE_ROOT"

if ((SKIP_INSTALL == 0)); then
    "$PYTHON_COMMAND" -m pip install -r "$DEPENDENCY_FILE"
fi
"$PYTHON_COMMAND" -m PyInstaller --version >/dev/null

HEAD="$(git -C "$PROJECT_ROOT" rev-parse HEAD)"
DIRTY="false"
if [[ -n "$(git -C "$PROJECT_ROOT" status --porcelain)" ]]; then DIRTY="true"; fi
PYTHON_VERSION="$($PYTHON_COMMAND --version 2>&1)"
PYINSTALLER_VERSION="$($PYTHON_COMMAND -m PyInstaller --version 2>&1)"
DEPENDENCY_VERSIONS="$($PYTHON_COMMAND -c 'from importlib.metadata import version; print("pygame: " + version("pygame")); print("imageio-ffmpeg: " + version("imageio-ffmpeg"))')"
BUILD_INFO="$BUILD_ROOT/BUILD_INFO.txt"
cat > "$BUILD_INFO" <<EOF
Bridge Game 《來橋一下》
Release version: $VERSION
Application: BridgeGame.app
Target: macOS $TARGET_ARCH
Git HEAD: $HEAD
Working tree dirty at build time: $DIRTY
Build UTC: $(date -u +%Y-%m-%dT%H:%M:%SZ)
$PYTHON_VERSION
PyInstaller: $PYINSTALLER_VERSION
$DEPENDENCY_VERSIONS
Packaging mode: onedir / windowed / app bundle
macOS app and ZIP must be smoke-tested on macOS before distribution.
EOF

export BRIDGE_GAME_BUILD_INFO="$BUILD_INFO"
"$PYTHON_COMMAND" -m PyInstaller --clean --noconfirm \
    --distpath "$DIST_ROOT" \
    --workpath "$BUILD_ROOT/pyinstaller" \
    "$SPEC_PATH"

APP_PATH="$DIST_ROOT/BridgeGame.app"
EXECUTABLE="$APP_PATH/Contents/MacOS/BridgeGame"
if [[ ! -x "$EXECUTABLE" ]]; then
    echo "PyInstaller did not produce executable $EXECUTABLE" >&2
    exit 1
fi

PYGAME_LICENSE="$($PYTHON_COMMAND -c 'import os; os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"; import pathlib, pygame; print(pathlib.Path(pygame.__file__).parent / "docs" / "generated" / "LGPL.txt")')"
if [[ ! -f "$PYGAME_LICENSE" ]]; then
    echo "Pygame LGPL notice was not found in the selected macOS wheel: $PYGAME_LICENSE" >&2
    exit 1
fi
RUNTIME_ROOT="$APP_PATH/Contents/Resources"
mkdir -p "$RUNTIME_ROOT/LICENSES"
cp "$PYGAME_LICENSE" "$RUNTIME_ROOT/LICENSES/pygame-LGPL.txt"
cp "$BUILD_INFO" "$RUNTIME_ROOT/BUILD_INFO.txt"

"$PYTHON_COMMAND" "$COMMON_VALIDATOR" --bundle "$APP_PATH" --platform macos
FILE_INFO="$(file "$EXECUTABLE")"
if [[ "$TARGET_ARCH" == "arm64" && "$FILE_INFO" != *arm64* ]]; then
    echo "Frozen executable is not arm64: $FILE_INFO" >&2
    exit 1
fi
if [[ "$TARGET_ARCH" == "x86_64" && "$FILE_INFO" != *x86_64* ]]; then
    echo "Frozen executable is not x86_64: $FILE_INFO" >&2
    exit 1
fi

ZIP_NAME="BridgeGame-${VERSION}-macos-${TARGET_ARCH}.zip"
ZIP_PATH="$RELEASE_ROOT/$ZIP_NAME"
rm -f "$ZIP_PATH" "$ZIP_PATH.sha256"
ditto -c -k --sequesterRsrc --keepParent "$APP_PATH" "$ZIP_PATH"
HASH="$(shasum -a 256 "$ZIP_PATH" | awk '{print $1}')"
printf '%s  %s\n' "$HASH" "$ZIP_NAME" > "$ZIP_PATH.sha256"

echo "macOS $TARGET_ARCH app bundle: $APP_PATH"
echo "ZIP: $ZIP_PATH"
echo "SHA-256: $HASH"
echo "Next step: run smoke_test.sh --zip $ZIP_PATH on macOS."
