"""Phase 8C.1 real-TCP mouse-path acceptance checks."""

import os
import threading
import time

import pygame
import pytest

from bridge_game.gui.actions import GuiActionController
from bridge_game.gui.app import _submit_gui_intent, create_scene
from bridge_game.gui.network import GuiNetworkSession
from bridge_game.network.protocol import MessageType
from bridge_game.network.server import GameServer
from bridge_game.testing.simulation import run_external_bots
from bridge_game.testing.scenarios import SCENARIOS


os.environ.setdefault("SDL_VIDEODRIVER", "dummy")


_REPRESENTATIVE_SCENARIOS = {
    1: "scenario_01",
    2: "scenario_02",
    3: "scenario_03",
    4: "scenario_04",
    5: "scenario_05",
    6: "scenario_06",
    7: "scenario_07",
    8: "scenario_08",
    9: "scenario_09",
    10: "scenario_10",
    11: "scenario_11",
    12: "scenario_12",
    13: "scenario_13",
    14: "scenario_14",
    15: "scenario_15",
    16: "scenario_16",
    17: "scenario_17",
    18: "scenario_18",
    19: "scenario_19",
    20: "scenario_20",
    21: "scenario_21",
    22: "scenario_22",
    23: "scenario_23",
    24: "scenario_24",
    25: "scenario_25",
}


def _draw_and_refresh(scene, surface, view, rendered_key):
    key = (view.get("state_revision"), view.get("action_window"))
    if key != rendered_key:
        scene.set_view(view)
    scene.draw(surface)
    return key


def _target_point(scene, view, number):
    window = view.get("skill_window") or {}
    if number in {2, 3}:
        target_key = "allowed_targets"
    elif number in {6, 9}:
        target_key = f"allowed_targets_{number:02d}"
    else:
        target_key = f"allowed_targets_{number}"
    targets = window.get(target_key, ())
    if not targets:
        raise AssertionError(f"scenario did not expose a GUI target for skill {number:02d}")
    target_id = targets[0]["player_id"]
    for relative, player in scene.view_model.relative_players.items():
        if player and player.get("player_id") == target_id:
            return scene._player_rects[relative].center
    raise AssertionError(f"target {target_id} was not rendered in a player panel")


def _click_skill(scene, surface, number):
    for position, index in enumerate(scene._skill_indexes):
        cards = scene.view_model.skill_cards
        if index < len(cards) and int(cards[index].get("skill_number", -1)) == number:
            intent = scene.handle_mouse(scene._skill_rects[position].center, pressed=True)
            scene.draw(surface)
            return intent
    raise AssertionError(f"skill {number:02d} was not rendered as an authorized card")


def _click_first_parameter(scene, surface, prefix):
    candidates = [
        button for name, button in scene._control_buttons.items()
        if name.startswith(prefix)
    ]
    if not candidates:
        raise AssertionError(f"no GUI parameter button matching {prefix}")
    intent = scene.handle_mouse(candidates[0].rect.center, pressed=True)
    scene.draw(surface)
    return intent


def _skill_use_intent(scene, surface, view, number):
    local = _click_skill(scene, surface, number)
    assert local is not None, (
        f"skill click produced no intent: pending={scene.pending}, "
        f"phase={view.get('current_phase')}, window={view.get('skill_window')}, "
        f"indexes={scene._skill_indexes}, rects={scene._skill_rects}, "
        f"last_window={scene._last_action_window}, last_revision={scene._last_state_revision}"
    )
    assert local["type"] == "SELECT_SKILL_CARD"
    if number in {2, 3, 6, 9, 10, 12, 16, 20, 25}:
        target = scene.handle_mouse(_target_point(scene, view, number), pressed=True)
        assert target["type"] == "SELECT_TARGET"
        scene.draw(surface)
        assert scene.selected_target is not None, f"target click did not persist: {target}, modal={scene.modal}"
    if number == 5:
        _click_first_parameter(scene, surface, "param:count:")
    elif number in {14, 21}:
        _click_first_parameter(scene, surface, "param:trump:" if number == 14 else "param:suit:")
    elif number == 18:
        _click_first_parameter(scene, surface, "param:level:")
        _click_first_parameter(scene, surface, "param:strain:")
    elif number in {11, 22}:
        parameter_intent = _click_first_parameter(scene, surface, "param:card:")
        if number == 22:
            # Keep the target as an explicit mouse selection even when the
            # card grid is laid over a player-panel area at a small logical
            # viewport.  This is still the same authorized target click and
            # prevents a local overlay hit from losing the target context.
            if scene.selected_target is None:
                target = scene.handle_mouse(_target_point(scene, view, number), pressed=True)
                assert target["type"] == "SELECT_TARGET"
                scene.draw(surface)
    confirm_button = scene._control_buttons["confirm_skill"]
    confirm = scene.handle_mouse(confirm_button.rect.center, pressed=True)
    assert confirm is not None, (
        f"skill confirmation was not clickable: number={number}, modal={scene.modal}, "
        f"target={scene.selected_target}, parameters={scene.selected_parameters}, "
        f"enabled={confirm_button.enabled}"
    )
    assert confirm["type"] == "CONFIRM_SKILL"
    return confirm


@pytest.mark.parametrize("skill_number", tuple(range(1, 26)))
def test_each_skill_uses_real_gui_mouse_path_and_tcp_action(skill_number):
    scenario_name = _REPRESENTATIVE_SCENARIOS[skill_number]
    assert scenario_name in SCENARIOS
    pygame.init()
    server = GameServer(
        host="127.0.0.1",
        port=0,
        skills_enabled=True,
        scenario_setup=lambda engine: __import__(
            "bridge_game.testing.scenarios", fromlist=["configure_scenario"]
        ).configure_scenario(engine, scenario_name),
    ).start()
    session = None
    bots = threading.Thread(
        target=run_external_bots,
        kwargs={"host": "127.0.0.1", "port": server.port, "seed": 12000 + skill_number, "timeout": 30},
        daemon=True,
    )
    try:
        session = GuiNetworkSession(host="127.0.0.1", port=server.port, name="GUI-Audit").connect()
        bots.start()
        scene, _, _ = create_scene(pygame, "normal")
        controller = GuiActionController(request_prefix=f"skill-audit-{skill_number}")
        surface = pygame.Surface((1280, 720))
        rendered_key = None
        selected = False
        used = False
        exchange_submitted = False
        selection_request_id = None
        used_request_id = None
        exchange_request_id = None
        used_accepted = False
        exchange_accepted = False
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline and not (
            used_accepted and (skill_number != 5 or exchange_accepted)
        ):
            messages = session.poll()
            view = session.latest_view
            if view is None:
                time.sleep(0.005)
                continue
            rendered_key = _draw_and_refresh(scene, surface, view, rendered_key)
            for message in messages:
                if message.get("message_type") != MessageType.ACTION_RESULT:
                    continue
                payload = message.get("payload") or {}
                request_id = payload.get("request_id")
                if request_id == selection_request_id:
                    assert payload.get("accepted"), payload
                    selected = True
                    # The ActionResult may arrive before the subsequent
                    # authoritative PlayerView.  The production loop
                    # remains pending until that view; the test proxy can
                    # model the same safe transition once it has observed
                    # the accepted selection and must not click twice.
                    scene.pending = False
                elif request_id == used_request_id:
                    assert payload.get("accepted"), payload
                    used_accepted = True
                elif request_id == exchange_request_id:
                    assert payload.get("accepted"), payload
                    exchange_accepted = True
            if view.get("current_phase") == "skill_selection" and not selected:
                candidates = view.get("skill_candidates", ())
                position = next(
                    (index for index, card in enumerate(candidates)
                     if int(card.get("skill_number", -1)) == skill_number),
                    None,
                )
                assert position is not None
                intent = scene.handle_mouse(scene._skill_rects[position].center, pressed=True)
                action = controller.from_intent(intent, view)
                selection_request_id = action.request_id
                session.send_action(action)
                scene.pending = True
                time.sleep(0.005)
                continue
            # A server may publish the next PlayerView before the
            # acknowledgement for the selection.  Do not start a second
            # GUI operation until the selection ActionResult is known.
            if not selected:
                time.sleep(0.005)
                continue
            window = view.get("skill_window") or {}
            if window.get("phase") == "SKILL_EXCHANGE" and "SUBMIT_SECRET_CHOICE" in view.get("skill_actions", ()):
                count = int(window.get("choice_count", 0))
                for index in range(count):
                    scene.handle_mouse(scene._hand_rects[index].center, pressed=True)
                    scene.draw(surface)
                intent = scene.handle_mouse(scene._control_buttons["confirm_exchange"].rect.center, pressed=True)
                action = controller.from_intent(intent, view)
                if exchange_request_id is not None:
                    time.sleep(0.005)
                    continue
                exchange_request_id = action.request_id
                session.send_action(action)
                scene.pending = True
                exchange_submitted = True
                time.sleep(0.005)
                continue
            if window.get("player_id") == view.get("player_id") and skill_number in {
                int(item.get("skill_number", -1))
                for item in view.get("skill_hand", ())
                if item.get("instance_id") in window.get("allowed_skill_ids", ())
            }:
                # The acceptance proxy has already observed the selection
                # acknowledgement.  It may be holding the old local latch if
                # the acknowledgement and view were delivered in one poll;
                # the real application clears it when the authoritative view
                # key changes.
                scene.pending = False
                intent = _skill_use_intent(scene, surface, view, skill_number)
                action = controller.from_intent(intent, view)
                if used_request_id is not None:
                    time.sleep(0.005)
                    continue
                used_request_id = action.request_id
                session.send_action(action)
                scene.pending = True
                used = True
                continue
                if used_request_id is not None and not (skill_number == 5 and used_accepted):
                    time.sleep(0.008)
                    continue
            # Keep the human proxy moving through unrelated windows and turns.
            if view.get("current_phase") == "bidding" and view.get("current_player_id") == view.get("player_id"):
                action = controller.from_intent({"type": "PASS"}, view)
                if scene.pending:
                    time.sleep(0.005)
                    continue
                request_id = action.request_id
                session.send_action(action)
                scene.pending = True
            elif window.get("player_id") == view.get("player_id") and "SKIP_SKILL" in view.get("skill_actions", ()):
                action = controller.from_intent({"type": "SKIP_SKILL"}, view)
                if scene.pending:
                    time.sleep(0.005)
                    continue
                request_id = action.request_id
                session.send_action(action)
                scene.pending = True
            elif view.get("current_phase") == "player_turn" and view.get("current_player_id") == view.get("player_id"):
                legal = [index for index, card in enumerate(scene.view_model.own_cards) if scene.view_model.card_is_legal(card)]
                if legal:
                    scene.handle_mouse(scene._hand_rects[legal[0]].center, pressed=True)
                    scene.draw(surface)
                    intent = scene.handle_mouse(scene._control_buttons["confirm_card"].rect.center, pressed=True)
                    action = controller.from_intent(intent, view)
                    if scene.pending:
                        time.sleep(0.005)
                        continue
                    request_id = action.request_id
                    session.send_action(action)
                    scene.pending = True
            time.sleep(0.008)
        assert used and used_accepted, f"GUI skill {skill_number:02d} was not accepted over TCP"
        assert exchange_submitted or skill_number != 5
    finally:
        if session is not None:
            session.close()
        server.stop()
        bots.join(timeout=2)
        pygame.quit()
