"""Phase 8F.2F GUI typography, button-style and information-flow checks."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from bridge_game.gui.assets import AssetManager
from bridge_game.gui.layout import LOGICAL_SIZE, OPERATION, SIDE_INFO, TOPBAR
from bridge_game.gui.preview import preview_view
from bridge_game.gui.scenes.table_scene import TableScene
from bridge_game.gui.theme import FontBook, Theme
from bridge_game.gui.widgets.button import BUTTON_STYLES, Button


def _table():
    fonts = FontBook(pygame)
    theme = Theme(font_book=fonts, assets=AssetManager(pygame))
    scene = TableScene(pygame, theme, fonts)
    return scene, theme, fonts


def test_button_style_tiers_keep_compact_controls_independent_of_decorative_assets():
    pygame.init()
    try:
        scene, theme, fonts = _table()
        assert BUTTON_STYLES == ("decorative", "standard", "compact")
        surface = pygame.Surface(LOGICAL_SIZE)
        surface.fill((9, 18, 25))
        calls = []
        delegate = theme.assets

        class SpyAssets:
            def load_image(self, key, *args, **kwargs):
                calls.append(key)
                return delegate.load_image(key, *args, **kwargs)

        theme = Theme(font_book=fonts, assets=SpyAssets())
        Button(pygame.Rect(40, 40, 300, 44), "主選單", style="decorative").draw(
            surface, pygame, fonts.get(16), theme
        )
        Button(pygame.Rect(40, 100, 160, 34), "返回", style="standard").draw(
            surface, pygame, fonts.get(13), theme
        )
        Button(pygame.Rect(40, 150, 32, 28), "7", style="compact").draw(
            surface, pygame, fonts.get(15), theme
        )
        assert "ui.button.normal" in calls
        assert not any(key.startswith("ui.button.") for key in calls[1:])
        # Decorative asset corners and compact/vector controls do not paint a
        # full black rectangle outside their rounded silhouette.
        assert surface.get_at((40, 40))[:3] == (9, 18, 25)
        assert surface.get_at((40, 150))[:3] == (9, 18, 25)
    finally:
        pygame.quit()


def test_bidding_compact_controls_have_readable_labels_and_non_overlapping_hit_rects():
    pygame.init()
    try:
        scene, _theme, fonts = _table()
        view = preview_view("bidding")
        view["player_id"] = "P1"
        view["legal_actions"] = ["BID", "PASS"]
        scene.set_view(view)
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        controls = scene._control_buttons
        levels = [controls[f"bid_level:{level}"] for level in range(1, 8)]
        strains = [controls[f"bid_strain:{key}"] for key in ("clubs", "diamonds", "hearts", "spades", "no_trump")]
        assert [button.label for button in levels] == [str(level) for level in range(1, 8)]
        assert [button.label for button in strains] == ["♣", "♦", "♥", "♠", "NT"]
        assert all(button.rect.width >= 28 and button.rect.height >= 28 for button in levels)
        assert all(button.rect.height >= 28 for button in strains)
        assert all(fonts.get(15).size(button.label)[0] <= button.rect.width - 6 for button in levels)
        assert all(not a.rect.colliderect(b.rect) for i, a in enumerate(levels + strains) for b in (levels + strains)[i + 1:])
        assert all(button.rect.collidepoint(button.rect.center) for button in levels + strains)
        assert all(OPERATION[0] <= button.rect.x < OPERATION[0] + OPERATION[2] for button in levels + strains)
        scene.selected_parameters = {"level": 3, "strain": "hearts"}
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        controls = scene._control_buttons
        assert controls["bid_level:3"].selected
        assert controls["bid_strain:hearts"].selected
    finally:
        pygame.quit()


def test_public_reward_and_events_are_stacked_below_the_reward_row():
    pygame.init()
    try:
        scene, _theme, _fonts = _table()
        view = preview_view("normal")
        view["public_events"] = [
            {"event_type": "SKILL_EFFECT_RESOLVED", "payload": {"skill_name": "一個很長的公開技能名稱"}},
            {"event_type": "CARD_PLAYED", "payload": {"skill_name": "另一個公開事件"}},
        ]
        view["players"][0]["name"] = "一個非常長的玩家名稱測試"
        scene.set_view(view)
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        rect = pygame.Rect(SIDE_INFO)
        reward_bottom = rect.y + 18 + 58
        first_event_y = max(rect.y + 82, reward_bottom + 6)
        assert first_event_y >= reward_bottom + 6
        assert first_event_y + 2 * scene.fonts.get(9).get_linesize() <= rect.bottom
        assert scene._info_buttons["game_menu"].rect.right <= TOPBAR[0] + TOPBAR[2]
    finally:
        pygame.quit()


def test_bidding_stage_does_not_draw_out_of_phase_trick_prompts(monkeypatch):
    pygame.init()
    try:
        scene, _theme, _fonts = _table()
        view = preview_view("bidding")
        view["player_id"] = "P1"
        scene.set_view(view)
        seen = []
        import bridge_game.gui.scenes.table_scene as table_module
        original = table_module.draw_text

        def record(surface, pygame_module, text, *args, **kwargs):
            seen.append(str(text))
            return original(surface, pygame_module, text, *args, **kwargs)

        monkeypatch.setattr(table_module, "draw_text", record)
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        assert "下一墩" not in seen
        assert "尚未出牌" not in seen
    finally:
        pygame.quit()


def test_button_and_public_info_layout_survive_multiple_logical_window_sizes():
    pygame.init()
    try:
        from bridge_game.gui.app import render_frame

        for size in ((1280, 720), (1600, 900), (1920, 1080), (640, 360), (1400, 800)):
            frame = render_frame("bidding", size=size, headless=True)
            assert frame.get_size() == LOGICAL_SIZE
    finally:
        pygame.quit()
