"""Platform-specific writable paths for the GUI desktop runtime.

Path selection is based on ``sys.platform`` only.  This keeps the resolver
deterministic when a test or a frozen runtime supplies a platform-specific
environment on a different host operating system.
"""

import os
from pathlib import Path
import sys


APP_DIRECTORY = "BridgeGame"
SETTINGS_ENVIRONMENT_VARIABLE = "BRIDGE_GAME_SETTINGS_PATH"


def platform_name() -> str:
    """Return the supported desktop platform name for the current runtime."""
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def _first_environment_path(*names: str) -> Path | None:
    for name in names:
        value = os.environ.get(name)
        if value:
            return Path(value)
    return None


def user_data_dir() -> Path:
    """Return the platform's writable application-data directory."""
    platform = platform_name()
    if platform == "windows":
        root = _first_environment_path("LOCALAPPDATA", "APPDATA")
        return root / APP_DIRECTORY if root else Path.home() / "AppData" / "Local" / APP_DIRECTORY
    if platform == "macos":
        return Path.home() / "Library" / "Application Support" / APP_DIRECTORY
    root = _first_environment_path("XDG_STATE_HOME", "XDG_CONFIG_HOME")
    return root / "bridge_game" if root else Path.home() / ".local" / "state" / "bridge_game"


def default_settings_path() -> Path:
    """Return the settings path, honoring the explicit override first."""
    explicit = os.environ.get(SETTINGS_ENVIRONMENT_VARIABLE)
    if explicit:
        return Path(explicit)

    platform = platform_name()
    if platform == "windows":
        root = _first_environment_path("LOCALAPPDATA", "APPDATA")
        root = root or Path.home() / "AppData" / "Local"
        return root / APP_DIRECTORY / "settings.json"
    if platform == "macos":
        return Path.home() / "Library" / "Application Support" / APP_DIRECTORY / "settings.json"
    root = _first_environment_path("XDG_CONFIG_HOME") or Path.home() / ".config"
    return root / "bridge_game" / "settings.json"


def default_log_path() -> Path:
    """Return the platform's user-visible diagnostic log path."""
    if platform_name() == "macos":
        return Path.home() / "Library" / "Logs" / APP_DIRECTORY / "bridge_game.log"
    return user_data_dir() / "logs" / "bridge_game.log"


def is_windows() -> bool:
    """Return whether the current runtime uses Windows conventions."""
    return platform_name() == "windows"
