#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
COMMON_VALIDATOR="$PROJECT_ROOT/packaging/common/runtime_validate.py"
PYTHON_COMMAND="${PYTHON:-python3}"
APP_PATH="$SCRIPT_DIR/dist/BridgeGame.app"
ZIP_PATH=""

usage() {
    echo "Usage: $0 [--app PATH] [--zip PATH] [--python PATH]" >&2
}
while (($#)); do
    case "$1" in
        --app) APP_PATH="$2"; shift 2 ;;
        --zip) ZIP_PATH="$2"; shift 2 ;;
        --python) PYTHON_COMMAND="$2"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) usage; exit 2 ;;
    esac
done

TEMP_ROOT=""
cleanup() { if [[ -n "$TEMP_ROOT" ]]; then rm -rf "$TEMP_ROOT"; fi; }
trap cleanup EXIT
if [[ -n "$ZIP_PATH" ]]; then
    if [[ ! -f "$ZIP_PATH" ]]; then
        echo "ZIP artifact was not found: $ZIP_PATH" >&2
        exit 1
    fi
    TEMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/BridgeGame-smoke.XXXXXX")"
    unzip -q "$ZIP_PATH" -d "$TEMP_ROOT"
    APP_PATH="$TEMP_ROOT/BridgeGame.app"
fi
APP_PATH="$(cd "$APP_PATH" && pwd)"
EXECUTABLE="$APP_PATH/Contents/MacOS/BridgeGame"
if [[ ! -x "$EXECUTABLE" ]]; then
    echo "Missing executable in app bundle: $EXECUTABLE" >&2
    exit 1
fi

"$PYTHON_COMMAND" "$COMMON_VALIDATOR" --bundle "$APP_PATH" --platform macos
SMOKE_ROOT="${TEMP_ROOT:-$(mktemp -d "${TMPDIR:-/tmp}/BridgeGame-smoke.XXXXXX")}"
if [[ -z "$TEMP_ROOT" ]]; then TEMP_ROOT="$SMOKE_ROOT"; fi
SCREENSHOT="$SMOKE_ROOT/menu.png"
(
    cd "$SMOKE_ROOT"
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
        "$EXECUTABLE" --menu --headless --screenshot "$SCREENSHOT"
)
if [[ ! -s "$SCREENSHOT" ]]; then
    echo "Frozen macOS app did not produce a menu screenshot." >&2
    exit 1
fi
echo "macOS frozen smoke test passed after app extraction: $APP_PATH"
