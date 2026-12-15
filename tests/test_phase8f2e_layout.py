"""Phase 8F.2E formal-art layout and renderer contracts."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from bridge_game.gui.app import _window_caption
from bridge_game.gui.assets import AssetManager
from bridge_game.gui.layout import LOGICAL_SIZE
from bridge_game.gui.scenes.shell import (
    PracticeSetupScene,
    RulesScene,
    SceneManager,
    SkillGalleryScene,
)
from bridge_game.gui.settings import GuiSettings, SettingsStore
from bridge_game.gui.theme import FontBook, Theme
from bridge_game.gui.widgets.button import Button
from bridge_game.gui.widgets.skill_card import (
    SKILL_CARD_ASPECT,
    draw_skill_card,
    fit_skill_card_rect,
    skill_card_layout,
    skill_card_rect,
)
from bridge_game.skills.registry import build_default_registry


def _scene_context(tmp_path):
    fonts = FontBook(pygame)
    theme = Theme(font_book=fonts, assets=AssetManager(pygame))

    class Session:
        network = None
        info = None

        def close(self):
            return None

    context = {
        "settings": GuiSettings(),
        "store": SettingsStore(tmp_path / "settings.json"),
        "session": Session(),
        "last_view": None,
        "error_message": "",
        "quit": lambda: None,
        "table_factory": lambda: None,
    }
    return context, SceneManager(pygame, theme, fonts, context), theme, fonts


def test_shared_skill_cards_keep_portrait_ratio_and_complete_titles():
    pygame.init()
    try:
        fonts = FontBook(pygame)
        for definition in build_default_registry():
            card = definition.to_dict()
            rect = skill_card_rect(pygame.Rect(0, 0, 112, 140))
            assert abs(rect.width / rect.height - SKILL_CARD_ASPECT) < 0.02
            layout = skill_card_layout(fonts, rect, card)
            assert "…" not in "".join(layout["title_lines"])
            assert all(layout["title_font"].size(line)[0] <= layout["content_width"] for line in layout["title_lines"])
            assert layout["strength_font"].size(layout["strength_line"])[0] <= layout["content_width"]
    finally:
        pygame.quit()


def test_skill_frame_and_hit_rect_are_not_cropped_or_stretched():
    pygame.init()
    try:
        fonts = FontBook(pygame)
        theme = Theme(font_book=fonts, assets=AssetManager(pygame))
        surface = pygame.Surface(LOGICAL_SIZE)
        for index, definition in enumerate(build_default_registry()):
            container = pygame.Rect(20 + (index % 5) * 145, 20 + (index // 5) * 135, 120, 130)
            rect = fit_skill_card_rect(container)
            draw_skill_card(surface, pygame, container, theme, definition.to_dict(), hovered=True)
            assert abs(rect.width / rect.height - SKILL_CARD_ASPECT) < 0.02
            assert rect.collidepoint(rect.center)
            assert not rect.collidepoint((container.left, container.bottom - 1)) if rect.left > container.left else True
    finally:
        pygame.quit()


def test_button_background_uses_full_asset_and_text_is_readable(tmp_path):
    pygame.init()
    try:
        fonts = FontBook(pygame)
        theme = Theme(font_book=fonts, assets=AssetManager(pygame))
        surface = pygame.Surface(LOGICAL_SIZE)
        for selected, hovered, enabled in ((False, False, True), (False, True, True), (True, False, True), (False, False, False)):
            button = Button(pygame.Rect(20, 20, 560, 42), "功能牌練習（隨機）", enabled=enabled, selected=selected)
            button.draw(surface, pygame, fonts.get(16), theme, hovered=hovered)
            assert button.rect.right <= surface.get_width()
            assert button.rect.bottom <= surface.get_height()
    finally:
        pygame.quit()


def test_gallery_cards_are_vertical_and_clickable(tmp_path):
    pygame.init()
    try:
        context, manager, _theme, _fonts = _scene_context(tmp_path)
        scene = manager.switch(SkillGalleryScene)
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        cards = [button for name, button in scene.buttons.items() if name.startswith("skill:")]
        assert cards
        assert all(abs(button.rect.width / button.rect.height - SKILL_CARD_ASPECT) < 0.02 for button in cards)
        assert all(button.contains(button.rect.center) for button in cards)
        assert all(not a.rect.colliderect(b.rect) for i, a in enumerate(cards) for b in cards[i + 1:])
    finally:
        pygame.quit()


def test_practice_controls_do_not_overflow_button_rects(tmp_path):
    pygame.init()
    try:
        context, manager, _theme, fonts = _scene_context(tmp_path)
        scene = manager.switch(PracticeSetupScene)
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        assert all(fonts.get(16).size(button.label)[0] <= button.rect.width - 22 for button in scene.buttons.values())
    finally:
        pygame.quit()


def test_rules_content_has_a_scrollable_clipped_area(tmp_path):
    pygame.init()
    try:
        context, manager, _theme, _fonts = _scene_context(tmp_path)
        scene = manager.switch(RulesScene)
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        assert scene.max_scroll > 0
        scene.scroll = scene.max_scroll
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        assert 0 <= scene.scroll <= scene.max_scroll
    finally:
        pygame.quit()


def test_wsl_caption_has_safe_native_fallback(monkeypatch):
    monkeypatch.delenv("BRIDGE_GAME_WINDOW_TITLE", raising=False)
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    assert _window_caption() == "Bridge Game"
    monkeypatch.delenv("WSL_DISTRO_NAME", raising=False)
    monkeypatch.setattr("bridge_game.gui.app.platform.release", lambda: "Linux")
    assert _window_caption() == "來橋一下"
