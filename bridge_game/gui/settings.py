"""Small, defensive user-settings store for the GUI shell.

The game state never enters this file.  Settings are presentation preferences
and are intentionally kept outside the repository so a packaged Windows build
can replace the path without changing the game client.
"""

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import sys
import tempfile


WINDOW_SIZES = ((1280, 720), (1600, 900), (1920, 1080))
ANIMATION_SPEEDS = ("normal", "fast", "off")
BOT_SPEEDS = ("slow", "normal", "fast")


@dataclass
class GuiSettings:
    player_name: str = "Human"
    window_width: int = 1280
    window_height: int = 720
    fullscreen: bool = False
    animation_speed: str = "normal"
    bot_speed: str = "normal"
    music_volume: float = 0.32
    sfx_volume: float = 0.55
    muted: bool = False
    last_host: str = "127.0.0.1"
    last_port: int = 8765

    @property
    def window_size(self):
        return self.window_width, self.window_height

    def normalized(self):
        data = asdict(self)
        name = str(data.get("player_name") or "Human").strip()
        data["player_name"] = name[:32] or "Human"
        size = (int(data.get("window_width", 1280)), int(data.get("window_height", 720)))
        if size not in WINDOW_SIZES:
            size = WINDOW_SIZES[0]
        data["window_width"], data["window_height"] = size
        data["fullscreen"] = bool(data.get("fullscreen", False))
        if data.get("animation_speed") not in ANIMATION_SPEEDS:
            data["animation_speed"] = "normal"
        if data.get("bot_speed") not in BOT_SPEEDS:
            data["bot_speed"] = "normal"
        try:
            data["music_volume"] = max(0.0, min(1.0, float(data.get("music_volume", 0.32))))
        except (TypeError, ValueError):
            data["music_volume"] = 0.32
        try:
            data["sfx_volume"] = max(0.0, min(1.0, float(data.get("sfx_volume", 0.55))))
        except (TypeError, ValueError):
            data["sfx_volume"] = 0.55
        data["muted"] = bool(data.get("muted", False))
        data["last_host"] = str(data.get("last_host") or "127.0.0.1").strip()[:255]
        try:
            port = int(data.get("last_port", 8765))
        except (TypeError, ValueError):
            port = 8765
        data["last_port"] = port if 1 <= port <= 65535 else 8765
        return GuiSettings(**data)


def default_settings_path():
    explicit = os.environ.get("BRIDGE_GAME_SETTINGS_PATH")
    if explicit:
        return Path(explicit)
    if os.name == "nt":
        root_value = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        root = Path(root_value) if root_value else Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    app_directory = "BridgeGame" if sys.platform == "darwin" else "bridge_game"
    return root / app_directory / "settings.json"


class SettingsStore:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else default_settings_path()

    def load(self):
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                raw = json.load(handle)
            if not isinstance(raw, dict):
                raise ValueError("settings must be a JSON object")
            return GuiSettings(**{key: value for key, value in raw.items() if key in GuiSettings.__dataclass_fields__}).normalized()
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return GuiSettings()

    def save(self, settings):
        if not isinstance(settings, GuiSettings):
            raise TypeError("settings must be GuiSettings")
        normalized = settings.normalized()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Replace a file atomically; this also avoids leaving half-written JSON
        # after a process interruption.
        fd, temporary = tempfile.mkstemp(prefix=".settings-", suffix=".json", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(asdict(normalized), handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            os.replace(temporary, self.path)
        finally:
            try:
                Path(temporary).unlink()
            except FileNotFoundError:
                pass
        return normalized
