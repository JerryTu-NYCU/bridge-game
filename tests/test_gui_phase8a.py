import os

import pygame

from bridge_game.gui.app import create_scene, render_frame
from bridge_game.gui.layout import ACTION_PANEL, HAND, SKILLS, TABLE, Viewport, player_panel_rects, trick_card_rects
from bridge_game.gui.preview import PREVIEW_NAMES, preview_view
from bridge_game.gui.theme import LOGICAL_SIZE, FontBook, Theme
from bridge_game.gui.view_model import GuiViewModel, relative_seat_map
from bridge_game.gui.widgets.button import Button
from bridge_game.gui.widgets.card import draw_card
from bridge_game.gui.widgets.skill_card import draw_skill_tooltip, skill_card_layout
from bridge_game.skills.registry import build_default_registry


def test_gui_module_and_headless_surface():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    try:
        surface = render_frame("normal", headless=True)
        assert surface.get_size() == LOGICAL_SIZE
        assert surface.get_at((10, 10))[:3] != (0, 0, 0)
    finally:
        pygame.quit()


def test_viewport_scales_and_converts_mouse_coordinates():
    viewport = Viewport((1920, 1080))
    assert viewport.scale == 1.5
    assert viewport.to_window((0, 0)) == (0, 0)
    assert viewport.to_logical(viewport.to_window((640, 360))) == (640.0, 360.0)
    smaller = Viewport((1000, 700))
    point = smaller.to_window((640, 360))
    assert abs(smaller.to_logical(point)[0] - 640) < 1
    assert abs(smaller.to_logical(point)[1] - 360) < 1


def test_button_hit_testing_and_card_states():
    pygame.init()
    try:
        surface = pygame.Surface(LOGICAL_SIZE)
        fonts = FontBook(pygame)
        theme = Theme(font_book=fonts)
        button = Button(pygame.Rect(20, 20, 120, 40), "測試")
        assert button.contains((30, 30))
        assert not button.contains((0, 0))
        button.draw(surface, pygame, fonts.get(16), theme, hovered=True)
        draw_card(surface, pygame, pygame.Rect(20, 80, 70, 90), theme, {"suit": "Hearts", "rank": 14}, legal=True, hovered=True)
        draw_card(surface, pygame, pygame.Rect(20, 180, 70, 90), theme, {"suit": "Spades", "rank": 13}, selected=True)
        draw_card(surface, pygame, pygame.Rect(100, 80, 70, 90), theme, hidden=True, legal=True)
        draw_card(surface, pygame, pygame.Rect(180, 80, 70, 90), theme, face_down=True)
        assert surface.get_bounding_rect().width > 0
    finally:
        pygame.quit()


def test_relative_positions_follow_authorized_seat_ids():
    view = preview_view("normal")
    assert relative_seat_map(view)["bottom"]["player_id"] == "P3"
    swapped = preview_view("swapped_seats")
    assert relative_seat_map(swapped)["bottom"]["player_id"] == "P4"
    assert relative_seat_map(swapped)["left"]["player_id"] == "P1"


def test_flash_adapter_does_not_need_or_decode_real_card_faces():
    vm = GuiViewModel.from_player_view(preview_view("flash"))
    assert vm.flash_active
    assert all(card.get("hidden") for card in vm.own_cards)
    assert all("suit" not in card and "rank" not in card for card in vm.own_cards)
    assert vm.card_is_legal(vm.own_cards[0])
    assert not vm.card_is_legal(vm.own_cards[1])


def test_server_hand_order_and_team_labels_are_preserved():
    shuffled = GuiViewModel.from_player_view(preview_view("shuffled"))
    assert [card.get("rank") for card in shuffled.own_cards] == [3, 10, 7, 2, 12, 5, 14]
    relative = shuffled.relative_players
    assert relative["bottom"]["team_id"] == "T0"
    assert relative["top"]["team_id"] == "T0"
    assert relative["left"]["team_id"] == "T1"
    assert relative["right"]["team_id"] == "T1"


def test_player_panels_and_trick_cards_do_not_collide():
    panels = player_panel_rects(TABLE)
    tricks = trick_card_rects(TABLE)
    panel_rects = {name: pygame.Rect(rect) for name, rect in panels.items()}
    trick_rects = {name: pygame.Rect(rect) for name, rect in tricks.items()}
    for panel in panel_rects.values():
        for trick in trick_rects.values():
            assert not panel.colliderect(trick)
    assert len({tuple(rect) for rect in panel_rects.values()}) == 4
    action = pygame.Rect(ACTION_PANEL)
    assert not action.colliderect(pygame.Rect(HAND))
    assert not action.colliderect(pygame.Rect(SKILLS))


def test_all_25_skill_text_lines_fit_the_shared_card_width():
    pygame.init()
    try:
        fonts = FontBook(pygame)
        for definition in build_default_registry():
            card = definition.to_dict()
            layout = skill_card_layout(fonts, pygame.Rect(0, 0, 180, 84), card)
            title_font = fonts.get(13, bold=True)
            body_font = fonts.get(11)
            assert len(layout["title_lines"]) <= 2
            assert all(title_font.size(line)[0] <= layout["content_width"] for line in layout["title_lines"])
            assert body_font.size(layout["strength_line"])[0] <= layout["content_width"]
            assert all(layout["summary_font"].size(line)[0] <= layout["content_width"] for line in layout["summary_lines"])
    finally:
        pygame.quit()


def test_cjk_and_mixed_text_wrap_by_rendered_width():
    pygame.init()
    try:
        from bridge_game.gui.widgets.panel import wrap_text

        font = FontBook(pygame).get(12)
        lines = wrap_text(font, "Flash 下一墩將普通手牌遮蔽為白牌並以 token 選牌", 120)
        assert len(lines) > 1
        assert all(font.size(line)[0] <= 120 for line in lines)
    finally:
        pygame.quit()


def test_skill_tooltip_is_clamped_inside_the_window():
    pygame.init()
    try:
        surface = pygame.Surface(LOGICAL_SIZE)
        fonts = FontBook(pygame)
        theme = Theme(font_book=fonts)
        card = preview_view("normal")["skill_hand"][1]
        anchor = pygame.Rect(1200, 650, 70, 40)
        tooltip = draw_skill_tooltip(surface, pygame, theme, anchor, card)
        assert tooltip.left >= 0
        assert tooltip.top >= 0
        assert tooltip.right <= surface.get_width()
        assert tooltip.bottom <= surface.get_height()
    finally:
        pygame.quit()


def test_swapped_seat_layout_still_uses_the_same_non_overlapping_geometry():
    panels = player_panel_rects(TABLE)
    tricks = trick_card_rects(TABLE)
    for panel in panels.values():
        for trick in tricks.values():
            assert not pygame.Rect(panel).colliderect(pygame.Rect(trick))


def test_all_preview_sizes_keep_a_logical_canvas():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    try:
        for size in ((1280, 720), (1600, 900), (1920, 1080), (800, 600)):
            scene, _, viewport = create_scene(pygame, "swapped_seats", size)
            surface = pygame.Surface(LOGICAL_SIZE)
            scene.draw(surface)
            assert viewport.scale > 0
            assert surface.get_size() == LOGICAL_SIZE
    finally:
        pygame.quit()


def test_all_preview_scenes_render_complete_surfaces():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    try:
        for name in PREVIEW_NAMES:
            surface = render_frame(name, headless=True)
            assert surface.get_size() == LOGICAL_SIZE
            assert surface.get_bounding_rect().width > 0
    finally:
        pygame.quit()


def test_resizable_scene_uses_logical_canvas():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    try:
        scene, _, viewport = create_scene(pygame, "normal", (1600, 900))
        surface = pygame.Surface(LOGICAL_SIZE)
        scene.draw(surface)
        assert viewport.scale == 1.25
        assert viewport.to_logical((800, 450)) == (640.0, 360.0)
    finally:
        pygame.quit()


def test_mouse_coordinates_select_only_a_hand_card():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    try:
        scene, _, _ = create_scene(pygame, "normal", LOGICAL_SIZE)
        surface = pygame.Surface(LOGICAL_SIZE)
        scene.draw(surface)
        actual_card_point = scene._hand_rects[0].center
        assert scene.update_hover(actual_card_point) == 0
        assert scene.handle_mouse(actual_card_point, pressed=True) == {
            "type": "SELECT_CARD",
            "index": 0,
        }
        # The former Phase 8A strip is now felt background, not an invisible
        # compatibility hit target.
        assert scene.update_hover((52, 510)) is None
        assert scene.handle_mouse((52, 510), pressed=True) is None
        assert scene.handle_mouse((10, 10), pressed=True) is None
    finally:
        pygame.quit()
