"""Phase 8F.1.3/8F.1.4 naming and two-click GUI regressions."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.gui.actions import GuiActionController
from bridge_game.gui.app import create_scene
from bridge_game.gui.preview import preview_view
from bridge_game.gui.selection import CardSelectionController
from bridge_game.skills.registry import build_default_registry


def test_confirmed_skill_names_are_registry_source_and_ids_are_unchanged():
    registry = build_default_registry()
    expected = {
        1: "世界",
        4: "天堂製造",
        5: "ROOM",
        6: "六眼",
        9: "月讀",
        16: "尚書大人可真機靈",
        22: "黃金體驗鎮魂曲",
    }
    for number, name in expected.items():
        definition = registry.by_number(number)
        assert definition.name == name
        assert definition.skill_id == f"skill_{number:02d}"


def test_selection_controller_has_independent_scopes_and_stale_window_guard():
    controller = CardSelectionController()
    view = {"player_id": "P1", "action_window": "w1", "state_revision": 4}
    assert controller.click(scope="skill_candidate", key="a", index=0, view=view) == "selected"
    assert controller.click(scope="skill_use", key="a", index=0, view=view) == "switched"
    assert controller.click(scope="skill_use", key="a", index=0, view=view) == "confirmed"
    controller.refresh({**view, "action_window": "w2"}, {"skill_use": ("a",)})
    assert controller.binding is None


def test_ordinary_card_requires_two_clicks_and_replay_keeps_action_type():
    pygame.init()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        view = preview_view("normal")
        view["current_player_id"] = view["player_id"]
        scene.set_view(view)
        surface = pygame.Surface((1280, 720))
        scene.draw(surface)
        point = scene._hand_rects[0].center
        first = scene.handle_mouse(point, pressed=True)
        assert first["type"] == "SELECT_CARD"
        assert scene.pending is False
        scene.draw(surface)
        second = scene.handle_mouse(scene._hand_draw_rects[0].center, pressed=True)
        assert second == {"type": "CONFIRM_CARD", "index": 0}
        action = GuiActionController().from_intent(second, view)
        assert action.action_type == "PLAY_CARD"

        view["pending_replay"] = {"player_id": view["player_id"], "card": view["own_hand"][0]}
        scene.set_view(view)
        scene.draw(surface)
        scene.handle_mouse(scene._hand_rects[0].center, pressed=True)
        scene.draw(surface)
        replay_intent = scene.handle_mouse(scene._hand_draw_rects[0].center, pressed=True)
        replay_action = GuiActionController().from_intent(replay_intent, view)
        assert replay_action.action_type == "REPLAY_CARD"
    finally:
        pygame.quit()


def test_candidate_and_no_parameter_skill_each_require_two_clicks():
    pygame.init()
    try:
        scene, _, _ = create_scene(pygame, "skill_selection")
        view = preview_view("skill_selection")
        view["skill_actions"] = ["SELECT_SKILL"]
        scene.set_view(view)
        surface = pygame.Surface((1280, 720))
        scene.draw(surface)
        point = scene._skill_rects[0].center
        first = scene.handle_mouse(point, pressed=True)
        assert first["type"] == "SELECT_SKILL_CARD"
        assert scene.pending is False
        second = scene.handle_mouse(point, pressed=True)
        assert second["type"] == "CONFIRM_SKILL_SELECTION"
        action = GuiActionController().from_intent(second, view)
        assert action.action_type == "SELECT_SKILL"

        view = preview_view("normal")
        view["skill_window"] = {
            "phase": "BEFORE_PLAY",
            "player_id": view["player_id"],
            "allowed_skill_ids": [view["skill_hand"][0]["instance_id"]],
        }
        view["skill_actions"] = ["USE_SKILL", "SKIP_SKILL"]
        scene.set_view(view)
        scene.draw(surface)
        skill_position = scene._skill_indexes.index(0)
        skill_point = scene._skill_rects[skill_position].center
        assert scene.handle_mouse(skill_point, pressed=True)["type"] == "SELECT_SKILL_CARD"
        second = scene.handle_mouse(skill_point, pressed=True)
        assert second["type"] == "CONFIRM_SKILL"
        action = GuiActionController().from_intent(second, view)
        assert action.action_type == "USE_SKILL"
    finally:
        pygame.quit()


def test_clicking_blank_clears_selection_without_action():
    pygame.init()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        scene.draw(pygame.Surface((1280, 720)))
        scene.handle_mouse(scene._hand_rects[0].center, pressed=True)
        assert scene.selected_card == 0
        assert scene.handle_mouse((10, 10), pressed=True) is None
        assert scene.selected_card is None
    finally:
        pygame.quit()
