import os
import threading
import time

import pygame
import pytest

from bridge_game.gui.app import _submit_gui_intent, build_argument_parser, create_scene
from bridge_game.gui.actions import GuiActionController, resume_deferred_gui_intent
from bridge_game.gui.layout import HAND, adaptive_hand_rects
from bridge_game.gui.preview import preview_view
from bridge_game.gui.skill_schema import SKILL_SCHEMAS
from bridge_game.gui.view_model import GuiViewModel
from bridge_game.network.server import GameServer
from bridge_game.testing.simulation import run_external_bots


def _init():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()


def test_adaptive_hand_layout_fits_zero_through_thirteen_cards():
    for count in range(14):
        rects = adaptive_hand_rects(HAND, count)
        assert len(rects) == count
        if rects:
            assert rects[0][0] >= HAND[0]
            assert rects[-1][0] + rects[-1][2] <= HAND[0] + HAND[2]
            assert all(item[1] >= HAND[1] and item[1] + item[3] <= HAND[1] + HAND[3] for item in rects)


def test_thirteen_cards_overlap_only_horizontally_and_preserve_order():
    rects = adaptive_hand_rects(HAND, 13)
    assert [item[0] for item in rects] == sorted(item[0] for item in rects)
    assert all(rects[index + 1][0] >= rects[index][0] for index in range(12))
    assert rects[-1][0] + rects[-1][2] <= HAND[0] + HAND[2]


def test_mouse_hit_testing_prefers_the_visible_rightmost_overlapping_card():
    _init()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        scene.draw(pygame.Surface((1280, 720)))
        rect = scene._hand_rects[1]
        point = (rect.right - 2, rect.centery)
        assert scene.update_hover(point) == 1
    finally:
        pygame.quit()


def test_mouse_card_selection_is_local_until_confirmation():
    _init()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        scene.draw(pygame.Surface((1280, 720)))
        point = scene._hand_rects[0].center
        assert scene.handle_mouse(point, pressed=True)["type"] == "SELECT_CARD"
        scene.draw(pygame.Surface((1280, 720)))
        assert scene._control_buttons["confirm_card"].contains((834, 470)) is False
    finally:
        pygame.quit()


def test_all_twenty_five_skills_have_one_shared_control_schema():
    assert set(SKILL_SCHEMAS) == set(range(1, 26))
    assert SKILL_SCHEMAS[5].mode == "quantity"
    assert SKILL_SCHEMAS[22].mode == "target_card"
    assert SKILL_SCHEMAS[18].parameter_keys == ("level", "strain")


def test_bidding_buttons_create_local_selection_without_text_commands():
    _init()
    try:
        scene, _, _ = create_scene(pygame, "bidding")
        view = preview_view("bidding")
        view["current_player_id"] = view["player_id"]
        view["legal_actions"] = ["BID", "PASS"]
        scene.set_view(view)
        surface = pygame.Surface((1280, 720))
        scene.draw(surface)
        level = scene._control_buttons["bid_level:3"]
        assert scene.handle_mouse(level.rect.center, pressed=True) is None
        scene.draw(surface)
        strain = scene._control_buttons["bid_strain:hearts"]
        assert scene.handle_mouse(strain.rect.center, pressed=True) is None
        scene.draw(surface)
        intent = scene.handle_mouse(scene._control_buttons["confirm_bid"].rect.center, pressed=True)
        assert intent["type"] == "CONFIRM_BID"
        assert intent["level"] == 3
        assert intent["strain"] == "hearts"
    finally:
        pygame.quit()


def test_flash_view_keeps_opaque_tokens_in_mouse_selection():
    vm = GuiViewModel.from_player_view(preview_view("flash"))
    assert vm.flash_active
    assert all(card.get("hidden") for card in vm.own_cards)
    assert all("suit" not in card and "rank" not in card for card in vm.own_cards)


def test_trusted_scenario_cli_exposes_existing_scenario_catalog():
    parser = build_argument_parser()
    args = parser.parse_args(["--demo", "--skills", "--scenario", "scenario_15"])
    assert args.scenario == "scenario_15"


def _run_mouse_tcp_game(skills_enabled=False, seed=None, animation_speed="normal"):
    seed = (880 if skills_enabled else 881) if seed is None else int(seed)
    server = GameServer(host="127.0.0.1", port=0, skills_enabled=skills_enabled).start()
    session = None
    bot_thread = threading.Thread(
        target=run_external_bots,
        kwargs={"host": "127.0.0.1", "port": server.port, "seed": seed, "timeout": 120},
        daemon=True,
    )
    _init()
    try:
        session = __import__("bridge_game.gui.network", fromlist=["GuiNetworkSession"]).GuiNetworkSession(
            host="127.0.0.1", port=server.port, name="Mouse-GUI"
        ).connect()
        bot_thread.start()
        scene, _, _ = create_scene(pygame, "normal")
        scene.set_animation_speed(animation_speed)
        controller = GuiActionController(request_prefix="mouse-test")
        surface = pygame.Surface((1280, 720))
        submitted = None
        pending_request_id = None
        rendered_view_key = None
        next_draw_at = time.monotonic()
        next_frame_at = time.monotonic()
        last_update_at = time.monotonic()
        frame_interval = 1.0 / 60.0
        deadline = time.monotonic() + 130
        while time.monotonic() < deadline:
            loop_started = time.monotonic()
            messages = session.poll()
            for message in messages:
                if message.get("message_type") == "EVENT":
                    scene.handle_server_event(message.get("payload") or {})
                elif message.get("message_type") == "ACTION_RESULT":
                    payload = message.get("payload") or {}
                    scene.handle_action_result(payload)
                    if payload.get("request_id") == pending_request_id:
                        if not payload.get("accepted"):
                            # A rejected request is retryable only against the
                            # next still-authoritative view.  Do not let the
                            # test's local submitted key hide the rejection.
                            submitted = None
                        pending_request_id = None
            if session.last_error and scene.pending:
                scene.pending = False
                scene.selected_card = None
            view = session.latest_view
            if view is None:
                next_frame_at = max(next_frame_at + frame_interval, time.monotonic())
                remaining = next_frame_at - time.monotonic()
                if remaining > 0:
                    time.sleep(remaining)
                continue
            view_key = (view.get("state_revision"), view.get("action_window"))
            view_changed = view_key != rendered_view_key
            if view_changed:
                scene.set_view(view)
                rendered_view_key = view_key
            now = time.monotonic()
            delta_seconds = min(0.25, max(0.0, now - last_update_at))
            last_update_at = now
            scene.update_animations(delta_seconds)
            if view_changed or (
                scene.animations.active_count and now >= next_draw_at
            ):
                scene.draw(surface)
                next_draw_at = time.monotonic() + frame_interval
            # The production loop resumes a confirmed normal card/bid intent
            # only after the accepted SKIP_SKILL and the next authoritative
            # PlayerView.  Keep this real-TCP mouse driver on that same path.
            resumed_action = resume_deferred_gui_intent(session, controller, scene)
            if resumed_action is not None:
                pending_request_id = resumed_action.request_id
                submitted = None
            if view.get("final_result") is not None:
                break
            own = view.get("player_id") == view.get("current_player_id")
            skill_window = view.get("skill_window") or {}
            own = own or (view.get("current_phase") == "skill_selection" and "SELECT_SKILL" in view.get("skill_actions", ()))
            own = own or (skill_window.get("player_id") == view.get("player_id"))
            own = own or (skill_window.get("phase") == "SKILL_EXCHANGE" and "SUBMIT_SECRET_CHOICE" in view.get("skill_actions", ()))
            key = (view.get("action_window"), view.get("state_revision"), view.get("current_phase"), skill_window.get("phase"))
            if own and key != submitted:
                intent = None
                if view.get("current_phase") == "skill_selection" and scene._skill_rects:
                    scene.handle_mouse(scene._skill_rects[0].center, pressed=True)
                    scene.draw(surface)
                    intent = scene.handle_mouse(scene._skill_rects[0].center, pressed=True)
                elif view.get("current_phase") == "bidding" and "pass" in scene._control_buttons:
                    intent = scene.handle_mouse(scene._control_buttons["pass"].rect.center, pressed=True)
                elif skill_window.get("phase") == "SKILL_EXCHANGE":
                    legal_count = int(skill_window.get("choice_count", 0))
                    for index in range(min(legal_count, len(scene._hand_rects))):
                        scene.handle_mouse(scene._hand_rects[index].center, pressed=True)
                        scene.draw(surface)
                    if "confirm_exchange" in scene._control_buttons:
                        intent = scene.handle_mouse(scene._control_buttons["confirm_exchange"].rect.center, pressed=True)
                elif skill_window.get("phase") in {"PRE_BIDDING", "BEFORE_BID", "POST_BIDDING", "BEFORE_PLAY"}:
                    if "skip_skill" in scene._control_buttons:
                        intent = scene.handle_mouse(scene._control_buttons["skip_skill"].rect.center, pressed=True)
                    elif skill_window.get("phase") == "BEFORE_BID" and "pass" in scene._control_buttons:
                        # BEFORE_BID presents the normal bid controls, not
                        # the removed central skill-skip panel.  A normal
                        # Pass still goes through the shared ordered
                        # SKIP_SKILL -> latest View -> PASS coordinator.
                        intent = scene.handle_mouse(scene._control_buttons["pass"].rect.center, pressed=True)
                    elif skill_window.get("phase") == "BEFORE_PLAY" and scene._hand_rects:
                        # Normal BEFORE_PLAY no longer exposes a central
                        # skip panel.  Exercise the user-facing two-click
                        # ordinary-card flow; submit_gui_intent sends the
                        # authorized SKIP_SKILL first and the coordinator
                        # resumes PLAY_CARD from the next View.
                        legal = [
                            index for index, card in enumerate(scene.view_model.own_cards)
                            if scene._card_can_be_selected(card)
                        ]
                        if legal:
                            index = legal[0]
                            point = scene._hand_rects[index].center
                            scene.handle_mouse(point, pressed=True)
                            scene.draw(surface)
                            intent = scene.handle_mouse(point, pressed=True)
                elif view.get("current_phase") == "player_turn":
                    legal = [index for index, card in enumerate(scene.view_model.own_cards) if scene.view_model.card_is_legal(card)]
                    if legal:
                        scene.handle_mouse(scene._hand_rects[legal[0]].center, pressed=True)
                        scene.draw(surface)
                        intent = scene.handle_mouse(scene._hand_draw_rects[legal[0]].center, pressed=True)
                if intent is not None:
                    sent_action = _submit_gui_intent(session, controller, scene, intent)
                    if sent_action is not None:
                        pending_request_id = sent_action.request_id
                        submitted = key
            # Keep network polling and animation updates at a bounded 60 FPS
            # cadence, while dirty-frame rendering above avoids rasterizing an
            # unchanged tabletop between authoritative View changes.
            next_frame_at = max(next_frame_at + frame_interval, loop_started + frame_interval)
            remaining = next_frame_at - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
        assert session.latest_view is not None
        assert session.latest_view.get("final_result") is not None
    finally:
        if session is not None:
            session.close()
        server.stop()
        bot_thread.join(timeout=3)
        pygame.quit()


def test_real_tcp_no_skill_game_uses_mouse_controls_end_to_end():
    _run_mouse_tcp_game(False)


@pytest.mark.parametrize("seed", (881, 882, 883))
def test_real_tcp_no_skill_mouse_games_are_repeatable(seed):
    _run_mouse_tcp_game(False, seed)


@pytest.mark.parametrize("seed", tuple(range(880, 890)))
def test_real_tcp_skill_mouse_games_are_repeatable(seed):
    _run_mouse_tcp_game(True, seed)
