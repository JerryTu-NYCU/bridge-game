"""Centralized visual theme and font handling for the Pygame client."""

from dataclasses import dataclass
import os
from pathlib import Path
import sys


LOGICAL_SIZE = (1280, 720)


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


def load_pygame(headless=False):
    """Import Pygame and make screenshot mode usable without a display."""
    if headless and not os.environ.get("SDL_VIDEODRIVER"):
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    elif (
        not os.environ.get("SDL_VIDEODRIVER")
        and not os.environ.get("DISPLAY")
        and not os.environ.get("WAYLAND_DISPLAY")
    ):
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    import pygame

    return pygame
