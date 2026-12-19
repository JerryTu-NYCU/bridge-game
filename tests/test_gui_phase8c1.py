"""Phase 8C.1 real-TCP mouse-path acceptance checks."""

import os
import threading
import time
from types import SimpleNamespace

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


_ACCEPTANCE_FRAME_INTERVAL = 1.0 / 60.0


def _draw_and_refresh(scene, surface, view, rendered_key, next_frame_at=0.0, now=None):
    """Render changed state immediately and unchanged state at 60 FPS."""
    key = (view.get("state_revision"), view.get("action_window"))
    now = time.monotonic() if now is None else now
    state_changed = key != rendered_key
    if state_changed:
        scene.set_view(view)
    if state_changed or now >= next_frame_at:
        scene.draw(surface)
        next_frame_at = now + _ACCEPTANCE_FRAME_INTERVAL
    return key, next_frame_at


def _mark_pending(scene, action):
    """Bind the presentation latch to the exact ActionRequest."""
    scene.mark_action_pending(
        action.action_type,
        action.expected_action_window,
        action.request_id,
    )


def _pace_acceptance_frame(next_frame_at):
    """Use a bounded monotonic frame budget instead of busy waiting."""
    now = time.monotonic()
    if now < next_frame_at:
        time.sleep(next_frame_at - now)
        now = time.monotonic()
    return max(next_frame_at + _ACCEPTANCE_FRAME_INTERVAL, now)


def test_acceptance_frame_budget_skips_unchanged_redraws():
    class FakeScene:
        def __init__(self):
            self.set_count = 0
            self.draw_count = 0

        def set_view(self, _view):
            self.set_count += 1

        def draw(self, _surface):
            self.draw_count += 1

    scene = FakeScene()
    view = {"state_revision": 1, "action_window": "window-1"}
    key, next_frame = _draw_and_refresh(scene, object(), view, None, now=10.0)
    assert (scene.set_count, scene.draw_count) == (1, 1)
    _draw_and_refresh(scene, object(), view, key, next_frame, now=10.001)
    assert (scene.set_count, scene.draw_count) == (1, 1)
    _draw_and_refresh(scene, object(), view, key, next_frame, now=10.02)
    assert (scene.set_count, scene.draw_count) == (1, 2)


def test_acceptance_pending_latch_keeps_action_request_identity():
    scene = SimpleNamespace(mark_action_pending=lambda *args: setattr(scene, "pending_args", args))
    action = SimpleNamespace(
        action_type="PASS",
        expected_action_window="bidding:r1:a1:turn0",
        request_id="acceptance-request-1",
    )
    _mark_pending(scene, action)
    assert scene.pending_args == (
        "PASS",
        "bidding:r1:a1:turn0",
        "acceptance-request-1",
    )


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
            point = scene._skill_rects[position].center
            scene.handle_mouse(point, pressed=True)
            scene.draw(surface)
            intent = scene.handle_mouse(point, pressed=True)
            # The second click opens parameter/target controls locally.  Draw
            # once more before querying those controls, matching the real
            # Pygame frame boundary.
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
        f"last_window={scene._last_action_window}, last_revision={scene._last_state_revision}, "
        f"pending_window={scene._pending_action_window}, pending_type={scene._pending_action_type}, "
        f"ack={scene._action_acknowledged}"
    )
    assert local["type"] in {"CONFIRM_SKILL", "OPEN_SKILL_PARAMETERS"}
    if local["type"] == "CONFIRM_SKILL":
        return local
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
        private_query_seen = False
        deadline = time.monotonic() + 25
        started_at = time.monotonic()
        trace = {
            "last_action_result": None,
            "poll_count": 0,
            "poll_seconds": 0.0,
            "draw_count": 0,
            "draw_seconds": 0.0,
            "draw_max_seconds": 0.0,
            "waiting_for": "skill-selection PlayerView",
        }
        next_frame_at = time.monotonic()
        while time.monotonic() < deadline and not (
            used_accepted
            and (skill_number != 5 or exchange_accepted)
            and (skill_number != 11 or private_query_seen)
        ):
            poll_started = time.monotonic()
            messages = session.poll()
            poll_elapsed = time.monotonic() - poll_started
            trace["poll_count"] += 1
            trace["poll_seconds"] += poll_elapsed
            for message in messages:
                if message.get("message_type") == MessageType.EVENT:
                    event = message.get("payload") or {}
                    scene.handle_server_event(event)
                    if skill_number == 11 and event.get("event_type") == "SKILL_CARD_LOCATION_RESULT":
                        private_query_seen = True
                    continue
                if message.get("message_type") != MessageType.ACTION_RESULT:
                    continue
                payload = message.get("payload") or {}
                request_id = payload.get("request_id")
                trace["last_action_result"] = {
                    "request_id": request_id,
                    "accepted": payload.get("accepted"),
                    "state_revision": payload.get("state_revision"),
                    "action_type": payload.get("action_type"),
                    "error_code": payload.get("error_code"),
                }
                scene.handle_action_result(payload)
                if request_id == selection_request_id:
                    assert payload.get("accepted"), payload
                    selected = True
                elif request_id == used_request_id:
                    assert payload.get("accepted"), payload
                    used_accepted = True
                elif request_id == exchange_request_id:
                    assert payload.get("accepted"), payload
                    exchange_accepted = True
            view = session.latest_view
            if view is None:
                next_frame_at = _pace_acceptance_frame(next_frame_at)
                continue
            draw_started = time.monotonic()
            rendered_key, next_frame_at = _draw_and_refresh(
                scene, surface, view, rendered_key, next_frame_at
            )
            draw_elapsed = time.monotonic() - draw_started
            trace["draw_count"] += 1
            trace["draw_seconds"] += draw_elapsed
            trace["draw_max_seconds"] = max(trace["draw_max_seconds"], draw_elapsed)
            if view.get("current_phase") == "skill_selection" and not selected:
                if selection_request_id is not None:
                    next_frame_at = _pace_acceptance_frame(next_frame_at)
                    continue
                candidates = view.get("skill_candidates", ())
                position = next(
                    (index for index, card in enumerate(candidates)
                     if int(card.get("skill_number", -1)) == skill_number),
                    None,
                )
                if position is None:
                    trace["waiting_for"] = "authorized skill candidate"
                    next_frame_at = _pace_acceptance_frame(next_frame_at)
                    continue
                point = scene._skill_rects[position].center
                scene.handle_mouse(point, pressed=True)
                scene.draw(surface)
                intent = scene.handle_mouse(point, pressed=True)
                action = controller.from_intent(intent, view)
                assert action is not None, (
                    f"selection click lost intent={intent}, pending={scene.pending}, "
                    f"view_revision={view.get('state_revision')}, window={view.get('action_window')}, "
                    f"last_revision={scene._last_state_revision}, last_window={scene._last_action_window}"
                )
                selection_request_id = action.request_id
                session.send_action(action)
                _mark_pending(scene, action)
                continue
            # A server may publish the next PlayerView before the
            # acknowledgement for the selection.  Do not start a second
            # GUI operation until the selection ActionResult is known.
            if not selected:
                trace["waiting_for"] = "selection ActionResult"
                next_frame_at = _pace_acceptance_frame(next_frame_at)
                continue
            window = view.get("skill_window") or {}
            if window.get("phase") == "SKILL_EXCHANGE" and "SUBMIT_SECRET_CHOICE" in view.get("skill_actions", ()):
                if exchange_request_id is not None:
                    next_frame_at = _pace_acceptance_frame(next_frame_at)
                    continue
                count = int(window.get("choice_count", 0))
                for index in range(count):
                    scene.handle_mouse(scene._hand_rects[index].center, pressed=True)
                    scene.draw(surface)
                intent = scene.handle_mouse(scene._control_buttons["confirm_exchange"].rect.center, pressed=True)
                action = controller.from_intent(intent, view)
                exchange_request_id = action.request_id
                session.send_action(action)
                _mark_pending(scene, action)
                exchange_submitted = True
                continue
            if window.get("player_id") == view.get("player_id") and skill_number in {
                int(item.get("skill_number", -1))
                for item in view.get("skill_hand", ())
                if item.get("instance_id") in window.get("allowed_skill_ids", ())
            }:
                if used_request_id is not None:
                    next_frame_at = _pace_acceptance_frame(next_frame_at)
                    continue
                intent = _skill_use_intent(scene, surface, view, skill_number)
                action = controller.from_intent(intent, view)
                used_request_id = action.request_id
                session.send_action(action)
                _mark_pending(scene, action)
                used = True
                continue
            if used_request_id is not None and not (skill_number == 5 and used_accepted):
                trace["waiting_for"] = "used ActionResult"
                next_frame_at = _pace_acceptance_frame(next_frame_at)
                continue
            # Keep the human proxy moving through unrelated windows and turns.
            if view.get("current_phase") == "bidding" and view.get("current_player_id") == view.get("player_id"):
                action = controller.from_intent({"type": "PASS"}, view)
                if scene.pending:
                    next_frame_at = _pace_acceptance_frame(next_frame_at)
                    continue
                request_id = action.request_id
                session.send_action(action)
                _mark_pending(scene, action)
            elif window.get("player_id") == view.get("player_id") and "SKIP_SKILL" in view.get("skill_actions", ()):
                action = controller.from_intent({"type": "SKIP_SKILL"}, view)
                if scene.pending:
                    next_frame_at = _pace_acceptance_frame(next_frame_at)
                    continue
                request_id = action.request_id
                session.send_action(action)
                _mark_pending(scene, action)
            elif view.get("current_phase") == "player_turn" and view.get("current_player_id") == view.get("player_id"):
                legal = [index for index, card in enumerate(scene.view_model.own_cards) if scene.view_model.card_is_legal(card)]
                if legal:
                    scene.handle_mouse(scene._hand_rects[legal[0]].center, pressed=True)
                    scene.draw(surface)
                    intent = scene.handle_mouse(scene._hand_draw_rects[legal[0]].center, pressed=True)
                    action = controller.from_intent(intent, view)
                    if scene.pending:
                        next_frame_at = _pace_acceptance_frame(next_frame_at)
                        continue
                    request_id = action.request_id
                    session.send_action(action)
                    _mark_pending(scene, action)
            next_frame_at = _pace_acceptance_frame(next_frame_at)
        final_view = session.latest_view or {}
        trace["elapsed_seconds"] = time.monotonic() - started_at
        trace["deadline_remaining_seconds"] = deadline - time.monotonic()
        trace["view"] = {
            "current_phase": final_view.get("current_phase"),
            "current_player_id": final_view.get("current_player_id"),
            "state_revision": final_view.get("state_revision"),
            "action_window": final_view.get("action_window"),
            "request_id": used_request_id or exchange_request_id or selection_request_id,
        }
        trace["gui_pending"] = {
            "pending": scene.pending,
            "pending_request_id": scene._pending_request_id,
            "pending_action_window": scene._pending_action_window,
            "pending_action_type": scene._pending_action_type,
        }
        assert used and used_accepted, (
            f"GUI skill {skill_number:02d} was not accepted over TCP; "
            f"diagnostics={trace}"
        )
        assert exchange_submitted or skill_number != 5
        if skill_number == 11:
            assert private_query_seen
            assert scene._private_query_results
    finally:
        if session is not None:
            session.close()
        server.stop()
        bots.join(timeout=2)
        pygame.quit()
