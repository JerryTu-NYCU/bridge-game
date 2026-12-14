"""Phase 8D visual-animation and privacy-boundary tests.

These tests exercise the animation layer with controlled delta time.  They do
not advance a GameEngine and therefore cannot make a visual effect alter game
state by accident.
"""

import os

import pytest

from bridge_game.gui.animations import (
    AnimationManager,
    AnimationMode,
    Parallel,
    Sequence,
    Tween,
)
from bridge_game.gui.app import build_argument_parser, create_scene
from bridge_game.gui.preview import preview_view
from bridge_game.gui.skill_feedback import SKILL_CUES, safe_event_text


os.environ.setdefault("SDL_VIDEODRIVER", "dummy")


def test_tween_uses_delta_time_and_reaches_end_once():
    values = []
    completed = []
    animation = Tween(0, 100, 1.0, values.append, on_complete=lambda: completed.append(True))

    assert values == [0]
    animation.update(0.25)
    assert 0 < values[-1] < 100
    assert not animation.finished
    animation.update(0.75)
    assert values[-1] == 100
    assert animation.finished
    assert completed == [True]
    animation.update(1.0)
    assert completed == [True]


def test_sequence_and_parallel_complete_with_controlled_time():
    sequence_values = []
    sequence = Sequence([
        Tween(0, 1, 0.5, sequence_values.append),
        Tween(1, 2, 0.5, sequence_values.append),
    ])
    sequence.update(0.75)
    assert not sequence.finished
    assert 1 < sequence_values[-1] < 2
    sequence.update(0.25)
    assert sequence.finished
    assert sequence_values[-1] == 2

    first = Tween(0, 1, 0.25, lambda value: None)
    second = Tween(0, 1, 0.5, lambda value: None)
    parallel = Parallel([first, second])
    parallel.update(0.25)
    assert not parallel.finished
    parallel.update(0.25)
    assert parallel.finished


def test_animation_manager_modes_are_non_blocking_and_scale_nested_animations():
    manager = AnimationManager()
    values = []
    sequence = Sequence([Tween(0, 1, 1.0, values.append), Tween(1, 2, 1.0, values.append)])
    manager.set_mode(AnimationMode.FAST)
    manager.add(sequence)
    manager.update(0.89)
    assert manager.active_count == 1
    manager.update(0.01)
    assert manager.active_count == 0

    manager.set_mode(AnimationMode.OFF)
    animation = Tween(0, 1, 1.0, lambda value: None)
    manager.add(animation)
    assert manager.active_count == 0
    assert animation.cancelled


def test_skill_feedback_covers_all_25_without_echoing_secret_payload():
    assert set(SKILL_CUES) == set(range(1, 26))
    secret_event = {
        "event_type": "SKILL_EFFECT_RESOLVED",
        "payload": {
            "skill_number": 15,
            "card": {"suit": "Hearts", "rank": 14},
            "token": "secret-token",
            "selected_cards": [{"suit": "Spades", "rank": 13}],
        },
    }
    text = safe_event_text(secret_event)
    assert text == SKILL_CUES[15]
    assert "Hearts" not in text
    assert "secret-token" not in text


def test_scene_deduplicates_structured_event_deliveries_without_text_matching():
    import pygame

    pygame.init()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        event = {
            "event_type": "SKILL_EFFECT_RESOLVED",
            "payload": {"skill_number": 15},
        }
        assert scene.handle_server_event(event)
        assert not scene.handle_server_event(event)
        assert scene.animations.active_count == 1
        assert scene.handle_server_event({"event_type": "SKILL_EFFECT_RESOLVED", "payload": {"skill_number": 15, "effect_id": "different"}})
        assert scene.animations.active_count == 2
        event_with_id = {**event, "event_id": "event-1"}
        assert scene.handle_server_event(event_with_id)
        assert not scene.handle_server_event(event_with_id)
        assert scene.animations.active_count == 3
    finally:
        pygame.quit()


def test_duplicate_authorized_view_does_not_replay_card_motion():
    import pygame

    pygame.init()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        before = preview_view("normal")
        after = preview_view("normal")
        after["state_revision"] += 1
        after["current_trick"]["plays"].append(
            {"player_id": "P3", "card": {"suit": "Hearts", "rank": 2}}
        )
        scene.set_view(before)
        scene.set_view(after)
        first_count = scene.animations.active_count
        scene.set_view(after)
        assert first_count == 1
        assert scene.animations.active_count == first_count
    finally:
        pygame.quit()


@pytest.mark.parametrize("mode", ("normal", "fast", "off"))
def test_animation_cli_modes_and_preview_are_available(mode):
    parser = build_argument_parser()
    args = parser.parse_args(["--animation-speed", mode, "--animation-preview", "play_card"])
    assert args.animation_speed == mode
    assert args.animation_preview == "play_card"


def test_real_tcp_skill_gui_game_completes_with_fast_animations():
    from tests.test_gui_phase8c import _run_mouse_tcp_game

    _run_mouse_tcp_game(True, seed=890, animation_speed="fast")


def test_real_tcp_skill_gui_game_completes_with_animations_off():
    from tests.test_gui_phase8c import _run_mouse_tcp_game

    _run_mouse_tcp_game(True, seed=891, animation_speed="off")
