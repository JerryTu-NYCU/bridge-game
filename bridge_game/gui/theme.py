"""Centralized visual theme and font handling for the Pygame client."""

from dataclasses import dataclass
import logging
import os
from pathlib import Path
import sys


LOGICAL_SIZE = (1280, 720)
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class DesignTokens:
    """Shared visual constants used by every GUI scene and widget."""

    background: tuple = (18, 25, 31)
    panel: tuple = (27, 38, 43)
    panel_alt: tuple = (36, 48, 51)
    felt: tuple = (20, 86, 65)
    felt_dark: tuple = (13, 57, 46)
    gold: tuple = (218, 174, 79)
    cream: tuple = (245, 239, 219)
    muted: tuple = (167, 181, 177)
    white: tuple = (250, 250, 247)
    black: tuple = (24, 27, 28)
    red: tuple = (193, 65, 67)
    green: tuple = (67, 199, 143)
    blue: tuple = (83, 163, 222)
    purple: tuple = (184, 111, 218)
    warning: tuple = (238, 181, 77)
    disabled: tuple = (93, 103, 101)
    border: tuple = (77, 103, 95)
    shadow: tuple = (5, 10, 12)
    radius: int = 10
    small_gap: int = 8
    card_radius: int = 7


@dataclass(frozen=True)
class Theme(DesignTokens):
    """Presentation theme plus injected font and optional asset services."""

    font_book: object = None
    assets: object = None


def _bundled_font_paths(assets=None):
    candidates = []
    if assets is not None:
        path = getattr(assets, "font_path", lambda: None)()
        if path is not None:
            candidates.append(path)
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        candidates.append(Path(frozen_root) / "assets" / "fonts" / "NotoSansCJKtc-Regular.otf")
    candidates.append(Path(__file__).resolve().parents[2] / "assets" / "fonts" / "NotoSansCJKtc-Regular.otf")
    return tuple(candidates)


def _candidate_font_paths(assets=None):
    return (
        os.environ.get("BRIDGE_GAME_FONT"),
        *_bundled_font_paths(assets),
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/arphic/uming.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    )


def resolve_font_path(assets=None):
    """Return a usable path, preferring the bundled Traditional Chinese font."""
    for candidate in _candidate_font_paths(assets):
        if candidate and Path(candidate).is_file():
            return str(candidate)
    return None


class FontBook:
    """Small cached font factory shared by all GUI components."""

    def __init__(self, pygame_module, path=None, assets=None):
        self.pygame = pygame_module
        self.path = path or resolve_font_path(assets)
        self._cache = {}

    def get(self, size, bold=False):
        key = (int(size), bool(bold))
        if key not in self._cache:
            if self.path:
                try:
                    self._cache[key] = self.pygame.font.Font(self.path, key[0])
                except (OSError, RuntimeError, pygame_error(self.pygame)):
                    self._cache[key] = self._system_font(key[0], key[1])
            else:
                self._cache[key] = self._system_font(key[0], key[1])
        return self._cache[key]

    def _system_font(self, size, bold):
        return self.pygame.font.SysFont(
            ("microsoftjhenghei", "microsoftyahei", "notosanscjk", "dejavusans", "ubuntu", "sans"),
            size,
            bold=bold,
        )


def pygame_error(pygame_module):
    """Return Pygame's error class without importing Pygame at module import."""
    return getattr(pygame_module, "error", RuntimeError)


def configure_sdl_environment(headless=False):
    """Configure SDL only for an explicitly requested headless process.

    A frozen Windows process normally has neither ``DISPLAY`` nor
    ``WAYLAND_DISPLAY``.  Treating that as evidence of headless execution
    selects SDL's dummy video backend and leaves the application running
    without a visible window.  Desktop mode therefore uses the native Windows
    backend explicitly, while macOS/Linux retain SDL's normal backend choice.
    The environment changes are process-local and are never written to the
    user's system environment.
    """
    if headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"
        return "dummy"

    if sys.platform.startswith("win"):
        os.environ["SDL_VIDEODRIVER"] = "windows"
    elif os.environ.get("SDL_VIDEODRIVER", "").lower() == "dummy":
        # Do not let a test/smoke-test setting leak into a real desktop run.
        # An explicitly selected non-dummy driver remains untouched.
        os.environ.pop("SDL_VIDEODRIVER", None)
    if os.environ.get("SDL_AUDIODRIVER", "").lower() == "dummy":
        os.environ.pop("SDL_AUDIODRIVER", None)
    return os.environ.get("SDL_VIDEODRIVER")


def load_pygame(headless=False):
    """Import Pygame after selecting the requested SDL execution mode."""
    configure_sdl_environment(headless=headless)
    import pygame

    return pygame


def initialize_pygame(headless=False):
    """Initialize Pygame and record the SDL display backend in the log."""
    pygame_module = load_pygame(headless=headless)
    requested_driver = os.environ.get("SDL_VIDEODRIVER", "<SDL default>")
    LOGGER.info(
        "GUI startup: frozen=%s headless=%s SDL_VIDEODRIVER=%s SDL_AUDIODRIVER=%s",
        bool(getattr(sys, "frozen", False)),
        bool(headless),
        requested_driver,
        os.environ.get("SDL_AUDIODRIVER", "<SDL default>"),
    )
    try:
        pygame_module.init()
        # pygame.init() normally initializes the display, but calling the
        # subsystem explicitly makes the startup boundary observable and
        # gives a deterministic failure before any music or scene starts.
        if not pygame_module.display.get_init():
            pygame_module.display.init()
        actual_driver = pygame_module.display.get_driver()
        LOGGER.info(
            "SDL display initialized: result=success driver=%s display_initialized=%s",
            actual_driver,
            pygame_module.display.get_init(),
        )
    except Exception as error:
        LOGGER.exception(
            "SDL display initialized: result=failure requested_driver=%s",
            requested_driver,
        )
        raise RuntimeError("SDL 顯示系統初始化失敗，無法啟動遊戲視窗") from error
    return pygame_module


def create_display_window(pygame_module, size, flags=0):
    """Create a visible desktop window and log its native SDL dimensions."""
    try:
        window = pygame_module.display.set_mode(size, flags)
    except Exception as error:
        LOGGER.exception(
            "SDL display window creation failed: requested_size=%sx%s driver=%s",
            size[0],
            size[1],
            _display_driver(pygame_module),
        )
        raise RuntimeError("SDL 無法建立遊戲視窗，遊戲將停止啟動") from error
    LOGGER.info(
        "SDL display window created: size=%sx%s actual_size=%sx%s driver=%s",
        size[0],
        size[1],
        window.get_width(),
        window.get_height(),
        _display_driver(pygame_module),
    )
    return window


def log_first_frame(pygame_module, *, headless=False):
    """Record the first completed presentation frame for startup diagnostics."""
    LOGGER.info(
        "First frame drawn: status=success headless=%s driver=%s",
        bool(headless),
        _display_driver(pygame_module),
    )


def _display_driver(pygame_module):
    try:
        return pygame_module.display.get_driver()
    except Exception:
        return "<unavailable>"
