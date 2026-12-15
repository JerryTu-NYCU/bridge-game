"""Phase 8F.1.12 tabletop layout and operation-rail regressions."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.gui.app import create_scene
from bridge_game.gui.layout import OPERATION, TABLE, TableLayout, Viewport, trick_card_rects, trick_pile_rects
from bridge_game.gui.preview import preview_view
from bridge_game.gui.theme import LOGICAL_SIZE


def _scene(view):
    pygame.init()
    scene, _, _ = create_scene(pygame, "normal")
    scene.set_view(view)
    surface = pygame.Surface(LOGICAL_SIZE)
    scene.draw(surface)
    return scene, surface


def _close():
    pygame.quit()


def test_operation_geometry_is_not_the_central_trick_or_pile_area():
    layout = TableLayout()
    operation = pygame.Rect(OPERATION)
    assert operation.x >= 1000
    assert not any(operation.colliderect(pygame.Rect(rect)) for rect in trick_card_rects(TABLE).values())
    assert not any(operation.colliderect(pygame.Rect(rect)) for rect in trick_pile_rects(TABLE).values())
    assert not operation.colliderect(pygame.Rect(layout.hand))
    assert not operation.colliderect(pygame.Rect(layout.skills))


def test_waiting_and_pending_states_do_not_draw_general_central_panel(monkeypatch):
    import bridge_game.gui.scenes.table_scene as module

    view = preview_view("normal")
    view.update(current_player_id="P1", action_window="play:r2:t6:P1")
    scene, surface = _scene(view)
    panels = []
    backdrops = []
    monkeypatch.setattr(module, "draw_panel", lambda *args, **kwargs: panels.append(args[2]))
    scene._draw_floating_control_backdrop = lambda *args, **kwargs: backdrops.append(args[1])
    scene.draw(surface)
    scene.mark_action_pending("PLAY_CARD", view["action_window"])
    scene.draw(surface)
    assert panels == []
    assert backdrops == []
    assert scene._prompt(scene.view_model, False) == "等待其他玩家…"
    _close()


def test_top_information_and_operation_prompt_are_direct_and_concise(monkeypatch):
    import bridge_game.gui.scenes.table_scene as module

    view = preview_view("normal")
    scene, surface = _scene(view)
    texts = []
    original = module.draw_text

    def record(*args, **kwargs):
        texts.append(str(args[2]))
        return original(*args, **kwargs)

    monkeypatch.setattr(module, "draw_text", record)
    scene.draw(surface)
    assert any("第 2 輪" in value and "第 6 墩" in value for value in texts)
    assert any("合約" in value and "莊家" in value and "本墩王牌" in value for value in texts)
    assert "選牌出牌" in texts
    assert "請選擇手牌並再次點擊確認" not in texts
    _close()


def test_bidding_controls_are_compact_and_clickable_without_center_overlay():
    view = preview_view("bidding")
    view.update(
        player_id="P3", seat_id="south", current_player_id="P3",
        action_window="bidding:r2:P3:1", legal_actions=["BID", "PASS"],
    )
    scene, surface = _scene(view)
    assert scene._control_buttons
    assert all(p.rect.left >= OPERATION[0] for p in scene._control_buttons.values())
    forbidden = tuple(trick_card_rects(TABLE).values()) + tuple(trick_pile_rects(TABLE).values())
    assert all(not p.rect.colliderect(pygame.Rect(rect)) for p in scene._control_buttons.values() for rect in forbidden)
    level = scene._control_buttons["bid_level:3"]
    assert scene.handle_mouse(level.rect.center, pressed=True) is None
    _close()


def test_parameter_controls_stay_in_lower_right_and_do_not_cover_trick(monkeypatch):
    import bridge_game.gui.scenes.table_scene as module

    view = preview_view("normal")
    view.update(
        current_phase="before_play", action_window="before-play:r2:t6:P3",
        current_player_id="P3", skill_actions=["USE_SKILL"],
        skill_window={"phase": "BEFORE_PLAY", "player_id": "P3", "allowed_skill_ids": ["preview-18"]},
    )
    scene, surface = _scene(view)
    scene.modal = {"kind": "parameters", "skill": view["skill_hand"][0], "action_window": view["action_window"]}
    scene.modal["skill"] = {**view["skill_hand"][0], "skill_number": 18, "name": "預言家"}
    panels = []
    monkeypatch.setattr(module, "draw_panel", lambda *args, **kwargs: panels.append(args[2]))
    scene.draw(surface)
    assert panels == []
    assert scene._control_buttons
    assert all(button.rect.left >= OPERATION[0] for button in scene._control_buttons.values())
    forbidden = tuple(trick_card_rects(TABLE).values()) + tuple(trick_pile_rects(TABLE).values())
    assert all(not button.rect.colliderect(pygame.Rect(rect)) for button in scene._control_buttons.values() for rect in forbidden)
    _close()


def test_thirteen_hand_cards_keep_distinct_click_targets_after_resize():
    view = preview_view("normal")
    cards = [{"suit": suit, "rank": rank} for suit, rank in (
        ("Clubs", 2), ("Clubs", 3), ("Clubs", 4), ("Diamonds", 5),
        ("Diamonds", 6), ("Diamonds", 7), ("Hearts", 8), ("Hearts", 9),
        ("Hearts", 10), ("Spades", 11), ("Spades", 12), ("Spades", 13),
        ("Spades", 14),
    )]
    view.update(own_hand=cards, legal_cards=cards, legal_actions=["PLAY_CARD"])
    scene, surface = _scene(view)
    assert len(scene._hand_rects) == 13
    assert len({rect.centerx for rect in scene._hand_rects}) == 13
    for rect in scene._hand_rects:
        assert scene.handle_mouse(rect.center, pressed=True)["type"] == "SELECT_CARD"
        scene.clear_selection()
    _close()


def test_letterbox_viewport_keeps_logical_table_geometry_at_common_sizes():
    for size in ((1280, 720), (1600, 900), (1920, 1080), (900, 600)):
        viewport = Viewport(size)
        point = (OPERATION[0] + 10, OPERATION[1] + 10)
        window_point = viewport.to_window(point)
        logical_point = viewport.to_logical(window_point)
        assert abs(logical_point[0] - point[0]) < 1.1
        assert abs(logical_point[1] - point[1]) < 1.1
