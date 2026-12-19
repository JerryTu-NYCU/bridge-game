"""Phase 8F.4 authorized skill guidance and review-log regressions."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.gui.app import create_scene
from bridge_game.gui.preview import preview_view
from bridge_game.gui.skill_feedback import (
    SKILL_FEEDBACK_SPECS,
    SkillFeedbackState,
    build_skill_feedback,
    event_feedback_text,
    skill_card_for_event,
)
from bridge_game.gui.theme import LOGICAL_SIZE


def test_feedback_matrix_and_operation_contract_cover_all_25_skills():
    assert set(SKILL_FEEDBACK_SPECS) == set(range(1, 26))
    assert all(item["media_key"].startswith("skill_feedback.") for item in SKILL_FEEDBACK_SPECS.values())
    assert SKILL_FEEDBACK_SPECS[5]["action_kind"] == "exchange"
    assert SKILL_FEEDBACK_SPECS[15]["visibility"] == "authorized-result"


def test_room_feedback_keeps_selection_instruction_and_public_progress():
    view = preview_view("normal")
    view.update(
        current_phase="before_play",
        current_player_id="P3",
        player_id="P3",
        skill_actions=["SUBMIT_SECRET_CHOICE"],
        skill_window={
            "window_id": "skill-exchange:r1:w1",
            "phase": "SKILL_EXCHANGE",
            "participant_count": 4,
            "submitted_count": 2,
            "submitted_by_me": False,
            "choice_count": 2,
            "allowed_cards": [{"suit": "Hearts", "rank": 2}],
        },
    )
    feedback = build_skill_feedback(view)
    assert feedback.stage == "action_required"
    assert feedback.action_kind == "exchange"
    assert feedback.required_count == 2
    assert "ROOM" in feedback.message
    assert "2 張" in feedback.message
    assert feedback.detail.startswith("已選擇 0/2")

    view["skill_actions"] = []
    view["skill_window"]["submitted_by_me"] = True
    feedback = build_skill_feedback(view)
    assert feedback.waiting_for_others
    assert "2/4" in feedback.detail


def test_authorized_view_guidance_preserves_replay_and_flash_privacy():
    view = preview_view("replay")
    feedback = build_skill_feedback(view)
    assert feedback.action_kind == "replay"
    assert "重新選擇" in feedback.message

    flash = preview_view("flash")
    flash["current_player_id"] = flash["player_id"]
    feedback = build_skill_feedback(flash)
    assert feedback.action_kind == "play"
    assert all(item.get("token") for item in feedback.legal_cards)
    assert all("suit" not in item and "rank" not in item for item in feedback.legal_cards)


def test_event_feedback_adds_only_authorized_public_identity_and_card_metadata():
    view = preview_view("normal")
    event = {
        "event_type": "SKILL_ACTIVATED",
        "visibility": "public",
        "payload": {"skill_id": "skill_05", "player_id": "P3"},
    }
    text = event_feedback_text(event, view)
    assert text.startswith("Carol：")
    assert "ROOM" in text
    card = skill_card_for_event(event)
    assert card["skill_number"] == 5
    assert card["name"] == "ROOM"

    secret = {
        "event_type": "SKILL_TRAP_DEPLOYED",
        "visibility": "private",
        "payload": {"skill_id": "skill_15", "token": "do-not-render"},
    }
    assert skill_card_for_event(secret) is None
    assert event_feedback_text(secret, view) is None


def test_skill_log_is_bounded_reviewable_and_keeps_private_events_separate():
    pygame.init()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        view = preview_view("normal")
        view["public_events"] = []
        scene.set_view(view)
        scene._skill_event_log.clear()
        scene.handle_server_event({
            "event_type": "SKILL_ACTIVATED",
            "visibility": "public",
            "payload": {"skill_id": "skill_05", "player_id": "P3"},
        })
        scene.handle_server_event({
            "event_type": "SKILL_CARD_LOCATION_RESULT",
            "visibility": "private",
            "recipient_player_id": "P3",
            "payload": {"card": {"suit": "Hearts", "rank": 2}, "location": "player_hand", "player_id": "P2"},
        })
        assert [item["visibility"] for item in scene._skill_event_log] == ["public", "private"]
        assert len(scene._skill_event_log) == 2
        surface = pygame.Surface(LOGICAL_SIZE)
        scene.skill_log_open = True
        scene.draw(surface)
        assert scene._modal_buttons["close_skill_log"].enabled
    finally:
        pygame.quit()


def test_skill_announcement_animation_has_no_duplicate_state_or_secret_card():
    pygame.init()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        event = {"event_type": "SKILL_ACTIVATED", "payload": {"skill_id": "skill_05", "player_id": "P3"}}
        assert scene.handle_server_event(event)
        assert not scene.handle_server_event(event)
        assert scene.animations.active_count == 1
        assert scene.animations._active[0].skill_card["skill_number"] == 5
    finally:
        pygame.quit()
