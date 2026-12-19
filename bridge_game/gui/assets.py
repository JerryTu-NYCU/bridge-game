"""Portable, cached GUI asset loading with safe programmatic fallbacks.

The asset layer is deliberately presentation-only.  It knows stable resource
names and image files, but never knows game rules, card ownership, or skill
legality.  Renderers decide how to draw a fallback when an optional asset is
missing or damaged.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import sys
from typing import Callable


@dataclass(frozen=True)
class AssetDiagnostic:
    key: str
    path: str
    reason: str


class AssetManager:
    """Resolve, load, scale, and cache optional Pygame images.

    ``root`` is injectable for tests and packaging.  The default is resolved
    from this module's location, never from the process working directory.
    Missing and corrupt images return ``None`` and are diagnosed once per
    asset key/path pair; callers continue with their vector fallback.
    """

    def __init__(self, pygame_module, root: str | Path | None = None, manifest: str | Path | None = None):
        self.pygame = pygame_module
        self.root = Path(root) if root is not None else default_asset_root()
        self.manifest_path = Path(manifest) if manifest is not None else self.root / "manifest.json"
        self._image_cache: dict[tuple[str, tuple[int, int] | None], object | None] = {}
        self._diagnosed: set[tuple[str, str, str]] = set()
        self.diagnostics: list[AssetDiagnostic] = []
        self.manifest = self._read_manifest()

    def _read_manifest(self):
        try:
            with self.manifest_path.open("r", encoding="utf-8") as handle:
                value = json.load(handle)
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as error:
            self._diagnose("manifest", str(self.manifest_path), str(error))
            return {}

    def _diagnose(self, key, path, reason):
        item = (str(key), str(path), str(reason))
        if item in self._diagnosed:
            return
        self._diagnosed.add(item)
        self.diagnostics.append(AssetDiagnostic(*item))

    def relative_path(self, key: str, *, skill_number: int | None = None, card: dict | None = None) -> str | None:
        """Return a manifest-relative path for a stable presentation key."""
        if key.startswith("skill:"):
            number = int(key.split(":", 1)[1])
            return (self.manifest.get("skill_cards") or {}).get(f"{number:02d}")
        if key.startswith("audio.skill:"):
            number = int(key.split(":", 1)[1])
            pattern = (self.manifest.get("assets") or {}).get("audio.skill")
            return pattern.format(skill_number=number) if pattern else None
        if key.startswith("playing:"):
            card = card or {}
            rank = _rank_name(card.get("rank"))
            suit = str(card.get("suit", "unknown")).lower()
            pattern = (self.manifest.get("playing_cards") or {}).get("pattern")
            return pattern.format(rank=rank, suit=suit) if pattern else None
        return (self.manifest.get("assets") or {}).get(key)

    def path_for(self, key: str, *, skill_number: int | None = None, card: dict | None = None) -> Path | None:
        relative = self.relative_path(key, skill_number=skill_number, card=card)
        return self.root / relative if relative else None

    def font_path(self, key: str = "font.traditional_chinese") -> Path | None:
        """Return a registered font path for the shared GUI font service."""
        return self.path_for(key)

    def load_image(
        self,
        key: str,
        size: tuple[int, int] | None = None,
        *,
        skill_number: int | None = None,
        card: dict | None = None,
        fit: str = "contain",
        fallback: Callable[[], object] | None = None,
    ):
        """Load an optional image once and return a size-specific cached copy.

        The fallback callback is called only when this request has no usable
        image.  A caller may return a Pygame Surface; the manager does not
        impose a visual style on that fallback.
        """
        cache_key = (f"{fit}:{key}", tuple(size) if size is not None else None)
        if cache_key in self._image_cache:
            image = self._image_cache[cache_key]
            return image if image is not None else fallback() if fallback else None
        path = self.path_for(key, skill_number=skill_number, card=card)
        image = None
        if path is None:
            self._diagnose(key, "<manifest>", "asset key is not registered")
        elif not path.is_file():
            self._diagnose(key, str(path), "file not found")
        else:
            try:
                image = self.pygame.image.load(str(path))
                display_surface = getattr(getattr(self.pygame, "display", None), "get_surface", lambda: None)()
                if display_surface is not None and hasattr(image, "convert_alpha"):
                    image = image.convert_alpha()
                if size is not None and image.get_size() != tuple(size):
                    image = _scale_surface(self.pygame, image, tuple(max(1, int(value)) for value in size), fit)
            except (OSError, ValueError, RuntimeError, pygame_error(self.pygame)) as error:
                self._diagnose(key, str(path), f"load failed: {error}")
                image = None
        self._image_cache[cache_key] = image
        if image is None and fallback is not None:
            return fallback()
        return image

    def load_skill_illustration(self, skill_number: int, size: tuple[int, int]):
        return self.load_image(f"skill:{int(skill_number):02d}", size, skill_number=skill_number)

    def load_playing_card(self, card: dict, size: tuple[int, int]):
        return self.load_image(f"playing:{card.get('rank')}:{card.get('suit')}", size, card=card)

    def clear_cache(self):
        self._image_cache.clear()

    def exists(self, key: str, *, skill_number: int | None = None, card: dict | None = None) -> bool:
        """Return whether a registered resource exists without decoding it."""
        path = self.path_for(key, skill_number=skill_number, card=card)
        return bool(path and path.is_file())

    def cache_size(self):
        return len(self._image_cache)


def default_asset_root() -> Path:
    """Resolve repository and Windows/macOS PyInstaller assets without cwd."""
    frozen_root = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) or frozen_root:
        if not frozen_root:
            raise RuntimeError("Frozen runtime did not provide sys._MEIPASS")
        frozen = Path(frozen_root)
        candidates = (
            frozen / "assets",
            frozen.parent / "Resources" / "assets",
            frozen.parent.parent / "Resources" / "assets",
        )
        for bundled in candidates:
            if bundled.is_dir():
                return bundled
        raise RuntimeError(f"Frozen runtime assets were not found below {frozen}")
    executable = getattr(sys, "executable", None)
    if executable:
        executable_path = Path(executable)
        candidates = (
            executable_path.parent / "assets",
            executable_path.parent.parent / "Resources" / "assets",
        )
        for bundled in candidates:
            if bundled.is_dir():
                return bundled
    return Path(__file__).resolve().parents[2] / "assets"


def pygame_error(pygame_module):
    """Return Pygame's error class without importing Pygame at module import."""
    return getattr(pygame_module, "error", RuntimeError)


def _rank_name(rank):
    return {14: "A", 11: "J", 12: "Q", 13: "K"}.get(rank, str(rank))


def _scale_surface(pygame_module, image, size, fit):
    """Scale without distortion; support cover, contain, and nine-slice UI art."""
    target_width, target_height = size
    source_width, source_height = image.get_size()
    if source_width <= 0 or source_height <= 0:
        return image
    if fit == "nine_slice":
        return _nine_slice(pygame_module, image, size)
    if fit == "cover":
        scale = max(target_width / source_width, target_height / source_height)
    else:
        scale = min(target_width / source_width, target_height / source_height)
    scaled_size = (max(1, round(source_width * scale)), max(1, round(source_height * scale)))
    scaled = pygame_module.transform.smoothscale(image, scaled_size)
    if fit == "cover":
        left = max(0, (scaled.get_width() - target_width) // 2)
        top = max(0, (scaled.get_height() - target_height) // 2)
        return scaled.subsurface((left, top, target_width, target_height)).copy()
    result = pygame_module.Surface(size, pygame_module.SRCALPHA)
    result.blit(scaled, ((target_width - scaled.get_width()) // 2, (target_height - scaled.get_height()) // 2))
    return result


def _nine_slice(pygame_module, image, size, border=18):
    """Resize a framed UI image while preserving its four decorative corners."""
    target_width, target_height = size
    source_width, source_height = image.get_size()
    edge_x = min(border, max(1, source_width // 3), max(1, target_width // 3))
    edge_y = min(border, max(1, source_height // 3), max(1, target_height // 3))
    source_mid_width = max(1, source_width - edge_x * 2)
    source_mid_height = max(1, source_height - edge_y * 2)
    target_mid_width = max(1, target_width - edge_x * 2)
    target_mid_height = max(1, target_height - edge_y * 2)
    result = pygame_module.Surface(size, pygame_module.SRCALPHA)

    def blit_part(source_rect, target_rect):
        part = image.subsurface(source_rect)
        if part.get_size() != target_rect.size:
            part = pygame_module.transform.smoothscale(part, target_rect.size)
        result.blit(part, target_rect)

    left = edge_x
    right = source_width - edge_x
    top = edge_y
    bottom = source_height - edge_y
    target_left = edge_x
    target_right = target_width - edge_x
    target_top = edge_y
    target_bottom = target_height - edge_y
    blit_part((0, 0, edge_x, edge_y), pygame_module.Rect(0, 0, edge_x, edge_y))
    blit_part((right, 0, edge_x, edge_y), pygame_module.Rect(target_right, 0, edge_x, edge_y))
    blit_part((0, bottom, edge_x, edge_y), pygame_module.Rect(0, target_bottom, edge_x, edge_y))
    blit_part((right, bottom, edge_x, edge_y), pygame_module.Rect(target_right, target_bottom, edge_x, edge_y))
    blit_part((left, 0, source_mid_width, edge_y), pygame_module.Rect(target_left, 0, target_mid_width, edge_y))
    blit_part((left, bottom, source_mid_width, edge_y), pygame_module.Rect(target_left, target_bottom, target_mid_width, edge_y))
    blit_part((0, top, edge_x, source_mid_height), pygame_module.Rect(0, target_top, edge_x, target_mid_height))
    blit_part((right, top, edge_x, source_mid_height), pygame_module.Rect(target_right, target_top, edge_x, target_mid_height))
    blit_part((left, top, source_mid_width, source_mid_height), pygame_module.Rect(target_left, target_top, target_mid_width, target_mid_height))
    return result
