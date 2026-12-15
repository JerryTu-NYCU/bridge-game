"""Phase 8F.1.9 tabletop and skill-feedback regressions."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.gui.app import create_scene
from bridge_game.gui.layout import HAND, SKILLS, TABLE, player_panel_rects, trick_card_rects
from bridge_game.gui.preview import preview_view
from bridge_game.gui.skill_feedback import SKILL_FEEDBACK_SPECS, SKILL_CUES, safe_event_text
from bridge_game.gui.theme import LOGICAL_SIZE


def _surface():
    pygame.init()
    return pygame.Surface(LOGICAL_SIZE)


def test_tabletop_is_one_full_canvas_and_normal_play_has_no_fixed_blocks(monkeypatch):
    import bridge_game.gui.scenes.table_scene as module

    surface = _surface()
    calls = []
    original = module.draw_panel
    monkeypatch.setattr(module, "draw_panel", lambda *args, **kwargs: calls.append(args[2]))
    try:
        scene, _, _ = create_scene(pygame, "normal")
        scene.draw(surface)
        assert TABLE[0] <= 24 and TABLE[1] <= 20
        assert TABLE[0] + TABLE[2] >= LOGICAL_SIZE[0] - 24
        assert TABLE[1] + TABLE[3] >= LOGICAL_SIZE[1] - 20
        # Normal tabletop rendering has no permanent public/action/hand/skill
        # panel. Temporary dialogs are still allowed in their own tests.
        assert calls == []
    finally:
        monkeypatch.setattr(module, "draw_panel", original)
        pygame.quit()


def test_player_anchors_and_cards_leave_hand_and_skill_hit_regions_clear():
    panels = player_panel_rects(TABLE)
    trick = trick_card_rects(TABLE)
    hand = pygame.Rect(HAND)
    skills = pygame.Rect(SKILLS)
    for panel in panels.values():
        panel_rect = pygame.Rect(panel)
        assert not any(panel_rect.colliderect(pygame.Rect(card)) for card in trick.values())
        assert not panel_rect.colliderect(hand)
        assert not panel_rect.colliderect(skills)


def test_thirteen_cards_use_direct_tabletop_hit_targets():
    surface = _surface()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        view = preview_view("normal")
        view["own_hand"] = (view["own_hand"] * 2)[:13]
        scene.set_view(view)
        scene.draw(surface)
        assert len(scene._hand_rects) == 13
        assert scene._hand_rects[0].left >= HAND[0]
        assert scene._hand_rects[-1].right <= HAND[0] + HAND[2]
        assert scene.handle_mouse(scene._hand_rects[0].center, pressed=True)["type"] == "SELECT_CARD"
    finally:
        pygame.quit()


def test_all_skills_have_a_reviewable_visual_feedback_spec_and_safe_cue():
    assert set(SKILL_FEEDBACK_SPECS) == set(range(1, 26))
    assert set(SKILL_CUES) == set(range(1, 26))
    assert all(item["notification_seconds"] >= 3.0 for item in SKILL_FEEDBACK_SPECS.values())
    assert all("persistent" in item and "visibility" in item for item in SKILL_FEEDBACK_SPECS.values())
    assert safe_event_text({
        "event_type": "SKILL_ACTIVATED",
        "payload": {"skill_id": "skill_01", "card": {"suit": "Hearts", "rank": 14}},
    }) == "世界：Pass 標記"
    assert safe_event_text({
        "event_type": "SKILL_TRAP_DEPLOYED",
        "payload": {"skill_id": "skill_15", "card": {"suit": "Hearts", "rank": 14}},
    }) is None


def test_skill_notification_is_long_lived_and_persistent_state_survives_view_refresh():
    surface = _surface()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        event = {
            "event_type": "SKILL_EFFECT_RESOLVED",
            "payload": {"skill_number": 13, "skill_name": "我想不到其他功能牌了"},
        }
        assert scene.handle_server_event(event)
        assert scene.animations._active[0].duration == 3.8
        view = preview_view("normal")
        view["personal_round_multiplier"] = "1.25"
        view["public_skill_effects"] = [{"effect_id": "e13", "skill_number": 13, "name": "我想不到其他功能牌了"}]
        scene.set_view(view)
        assert any("倍率" in label or "我想不到" in label for label, _ in scene._persistent_statuses.values())
        scene.set_view({**view, "state_revision": view["state_revision"] + 1})
        assert any("倍率" in label or "我想不到" in label for label, _ in scene._persistent_statuses.values())
        scene.draw(surface)
    finally:
        pygame.quit()


def test_menu_entry_is_a_small_tabletop_control_not_an_operation_rail():
    surface = _surface()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        scene.draw(surface)
        intent = scene.handle_mouse(scene._info_buttons["game_menu"].rect.center, pressed=True)
        assert intent == {"type": "LOCAL_PANEL", "panel": "game_menu"}
    finally:
        pygame.quit()
