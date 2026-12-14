"""Phase 8F.1 asset and visual-contract regression tests."""

import json
import os
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.gui.assets import AssetManager
from bridge_game.gui.theme import FontBook, Theme
from bridge_game.gui.widgets.card import draw_card
from bridge_game.gui.widgets.skill_card import draw_skill_card


def _write_manifest(root, assets=None):
    root.mkdir(parents=True, exist_ok=True)
    manifest = {
        "version": 1,
        "assets": assets or {},
        "skill_cards": {"01": "cards/skills/skill_01.png", "13": "cards/skills/skill_13.png"},
        "playing_cards": {"pattern": "cards/playing/card_{rank}_{suit}.png"},
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def _save_surface(path, size=(24, 32), color=(220, 80, 70, 255)):
    path.parent.mkdir(parents=True, exist_ok=True)
    image = pygame.Surface(size, pygame.SRCALPHA)
    image.fill(color)
    pygame.image.save(image, path)


def test_asset_manager_is_cwd_independent_and_caches_scaled_images(tmp_path, monkeypatch):
    pygame.init()
    try:
        root = tmp_path / "assets"
        _write_manifest(root, {"logo": "logo.png"})
        _save_surface(root / "logo.png")
        manager = AssetManager(pygame, root=root)
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        monkeypatch.chdir(elsewhere)

        first = manager.load_image("logo", (48, 64))
        second = manager.load_image("logo", (48, 64))
        assert first is second
        assert first.get_size() == (48, 64)
        assert manager.cache_size() == 1
    finally:
        pygame.quit()


def test_asset_manager_preserves_aspect_ratio_for_contain_and_cover(tmp_path):
    pygame.init()
    try:
        root = tmp_path / "assets"
        _write_manifest(root, {"wide": "wide.png"})
        _save_surface(root / "wide.png", size=(80, 40))
        manager = AssetManager(pygame, root=root)
        contained = manager.load_image("wide", (40, 40), fit="contain")
        covered = manager.load_image("wide", (40, 40), fit="cover")
        assert contained.get_size() == (40, 40)
        assert covered.get_size() == (40, 40)
        # Contain leaves transparent side bands; cover fills the requested box.
        assert contained.get_at((0, 0)).a == 0
        assert covered.get_at((0, 20)).a == 255
    finally:
        pygame.quit()


def test_missing_and_corrupt_assets_use_fallback_and_diagnose_once(tmp_path):
    pygame.init()
    try:
        root = tmp_path / "assets"
        _write_manifest(root, {"missing": "missing.png", "broken": "broken.png"})
        (root / "broken.png").write_bytes(b"not a png")
        manager = AssetManager(pygame, root=root)
        fallback = pygame.Surface((10, 10), pygame.SRCALPHA)
        assert manager.load_image("missing", (10, 10), fallback=lambda: fallback) is fallback
        assert manager.load_image("missing", (10, 10), fallback=lambda: fallback) is fallback
        assert manager.load_image("broken", (10, 10), fallback=lambda: fallback) is fallback
        assert len(manager.diagnostics) == 2
    finally:
        pygame.quit()


def test_skill_and_playing_card_names_are_stable_and_skill_13_is_shared(tmp_path):
    _write_manifest(tmp_path)
    manager = AssetManager(pygame, root=tmp_path)
    assert manager.relative_path("skill:13") == "cards/skills/skill_13.png"
    assert manager.relative_path("skill:01") == "cards/skills/skill_01.png"
    assert manager.relative_path("playing:14:Hearts", card={"rank": 14, "suit": "Hearts"}) == "cards/playing/card_A_hearts.png"


def test_renderers_keep_vector_fallbacks_when_assets_are_absent(tmp_path):
    pygame.init()
    try:
        fonts = FontBook(pygame)
        theme = Theme(font_book=fonts, assets=AssetManager(pygame, root=tmp_path / "assets"))
        surface = pygame.Surface((500, 300))
        draw_card(surface, pygame, pygame.Rect(10, 10, 70, 90), theme, {"rank": 14, "suit": "Spades"}, legal=True)
        draw_skill_card(
            surface,
            pygame,
            pygame.Rect(100, 10, 180, 84),
            theme,
            {"skill_number": 13, "name": "我想不到其他功能牌了", "strength": 2, "effect_summary": "本輪個人分數倍率"},
            enabled=True,
        )
        assert surface.get_bounding_rect().width > 0
    finally:
        pygame.quit()
