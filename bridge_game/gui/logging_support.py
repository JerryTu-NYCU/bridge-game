"""User-visible diagnostics for the GUI and frozen desktop builds.

The windowed release has no console to show an import, SDL, or resource
failure.  This module keeps diagnostics outside the repository and exposes a
small platform-neutral hook for the application entry point.  It deliberately
does not serialize game state, hands, skill cards, or opaque tokens.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
import sys


APP_DIRECTORY = "BridgeGame"
LOG_FILENAME = "bridge_game.log"


def user_data_dir() -> Path:
    """Return the per-user writable directory used by the desktop client."""
    if os.name == "nt":
        root = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        return Path(root) / APP_DIRECTORY if root else Path.home() / "AppData" / "Local" / APP_DIRECTORY
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIRECTORY
    root = os.environ.get("XDG_STATE_HOME") or os.environ.get("XDG_CONFIG_HOME")
    return Path(root) / "bridge_game" if root else Path.home() / ".local" / "state" / "bridge_game"


def default_log_path() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / APP_DIRECTORY / LOG_FILENAME
    return user_data_dir() / "logs" / LOG_FILENAME


def configure_gui_logging(path: str | Path | None = None) -> Path | None:
    """Install one UTF-8 file handler and return its path when possible."""
    target = Path(path) if path is not None else default_log_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(target, encoding="utf-8")
    except OSError:
        return None
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler._bridge_game_log_handler = True
    root = logging.getLogger("bridge_game")
    root.setLevel(logging.INFO)
    existing = next(
        (item for item in root.handlers if getattr(item, "_bridge_game_log_handler", False)),
        None,
    )
    if existing is not None and Path(getattr(existing, "baseFilename", "")) == target:
        handler.close()
    else:
        if existing is not None:
            root.removeHandler(existing)
            existing.close()
        root.addHandler(handler)
    return target


def report_startup_error(error: BaseException, log_path: str | Path | None) -> None:
    """Show a concise startup failure without exposing private game data."""
    location = str(log_path) if log_path else "無法建立錯誤紀錄檔"
    message = f"遊戲啟動失敗：{type(error).__name__}\n錯誤紀錄：{location}"
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, "來橋一下", 0x10)
            return
        except Exception:
            pass
    print(message, file=sys.stderr)
