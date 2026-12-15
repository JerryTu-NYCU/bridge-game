"""Phase 8F.1.10 GUI interaction and private-query regressions."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.gui.actions import (
    GuiActionController,
    resume_deferred_gui_intent,
    submit_gui_intent,
)
from bridge_game.gui.app import create_scene
from bridge_game.gui.preview import preview_view
from bridge_game.gui.theme import LOGICAL_SIZE


class _Session:
    def __init__(self, view):
        self.latest_view = view
        self.sent = []
        self.status = ""
        self.last_error = None

    def send_action(self, action):
        self.sent.append(action)


def _scene(view):
    pygame.init()
    scene, _, _ = create_scene(pygame, "normal")
    scene.set_view(view)
    scene.draw(pygame.Surface(LOGICAL_SIZE))
    return scene


def _before_play_view():
    view = dict(preview_view("normal"))
    view.update(
        current_phase="before_play",
        action_window="before-play:r2:t6:P3",
        state_revision=20,
        skill_actions=["USE_SKILL", "SKIP_SKILL"],
        skill_window={
            "phase": "BEFORE_PLAY",
            "player_id": view["player_id"],
            "allowed_skill_ids": [],
        },
    )
    return view


def test_old_phase8a_blank_strip_cannot_select_or_submit():
    view = preview_view("normal")
    scene = _scene(view)
    try:
        assert scene.update_hover((52, 510)) is None
        assert scene.handle_mouse((52, 510), pressed=True) is None
        assert scene.preview_intents == []
    finally:
        pygame.quit()


def test_before_play_two_clicks_send_skip_then_play_after_authoritative_view():
    view = _before_play_view()
    scene = _scene(view)
    session = _Session(view)
    controller = GuiActionController(request_prefix="phase8f110-play")
    try:
        point = scene._hand_rects[0].center
        assert scene.handle_mouse(point, pressed=True)["type"] == "SELECT_CARD"
        assert submit_gui_intent(session, controller, scene, scene.preview_intents[-1]) is None
        confirm = scene.handle_mouse(point, pressed=True)
        assert confirm == {"type": "CONFIRM_CARD", "index": 0}
        skip = submit_gui_intent(session, controller, scene, confirm)
        assert skip.action_type == "SKIP_SKILL"
        assert [item.action_type for item in session.sent] == ["SKIP_SKILL"]

        scene.handle_action_result({"accepted": True})
        next_view = dict(view)
        next_view.update(
            current_phase="player_turn",
            action_window="play:r2:t6:P3",
            state_revision=21,
            skill_actions=[],
            skill_window=None,
            legal_actions=["PLAY_CARD"],
            legal_cards=[view["own_hand"][0]],
        )
        session.latest_view = next_view
        scene.set_view(next_view)
        play = resume_deferred_gui_intent(session, controller, scene)
        assert play is not None
        assert play.action_type == "PLAY_CARD"
        assert [item.action_type for item in session.sent] == ["SKIP_SKILL", "PLAY_CARD"]
    finally:
        pygame.quit()


def test_before_bid_pass_uses_the_same_ordered_skip_coordinator():
    view = dict(preview_view("bidding"))
    view.update(
        player_id="P1",
        current_player_id="P1",
        current_phase="before_bid",
        action_window="before-bid:r2:P1",
        state_revision=30,
        legal_actions=["BID", "PASS"],
        skill_actions=["USE_SKILL", "SKIP_SKILL"],
        skill_window={"phase": "BEFORE_BID", "player_id": "P1", "allowed_skill_ids": []},
    )
    scene = _scene(view)
    session = _Session(view)
    controller = GuiActionController(request_prefix="phase8f110-bid")
    try:
        skip = submit_gui_intent(session, controller, scene, {"type": "PASS"})
        assert skip.action_type == "SKIP_SKILL"
        scene.handle_action_result({"accepted": True})
        next_view = dict(view)
        next_view.update(
            current_phase="bidding",
            action_window="bidding:r2:P1:1",
            state_revision=31,
            skill_actions=[],
            skill_window=None,
        )
        session.latest_view = next_view
        scene.set_view(next_view)
        action = resume_deferred_gui_intent(session, controller, scene)
        assert action is not None and action.action_type == "PASS"
        assert [item.action_type for item in session.sent] == ["SKIP_SKILL", "PASS"]
    finally:
        pygame.quit()


def test_before_bid_confirmed_bid_uses_skip_then_bid_without_third_click():
    view = dict(preview_view("bidding"))
    view.update(
        player_id="P1",
        current_player_id="P1",
        current_phase="before_bid",
        action_window="before-bid:r2:P1",
        state_revision=35,
        legal_actions=["BID", "PASS"],
        skill_actions=["USE_SKILL", "SKIP_SKILL"],
        skill_window={"phase": "BEFORE_BID", "player_id": "P1", "allowed_skill_ids": []},
    )
    scene = _scene(view)
    session = _Session(view)
    controller = GuiActionController(request_prefix="phase8f110-bid-confirm")
    try:
        scene.selected_parameters.update(level=3, strain="hearts")
        skip = submit_gui_intent(
            session, controller, scene,
            {"type": "CONFIRM_BID", "level": 3, "strain": "hearts"},
        )
        assert skip is not None and skip.action_type == "SKIP_SKILL"
        scene.handle_action_result({"accepted": True})
        next_view = dict(view)
        next_view.update(
            current_phase="bidding",
            action_window="bidding:r2:P1:1",
            state_revision=36,
            skill_actions=[],
            skill_window=None,
        )
        session.latest_view = next_view
        scene.set_view(next_view)
        action = resume_deferred_gui_intent(session, controller, scene)
        assert action is not None and action.action_type == "BID"
        assert [item.action_type for item in session.sent] == ["SKIP_SKILL", "BID"]
    finally:
        pygame.quit()


def test_formal_play_window_does_not_send_a_redundant_skill_skip():
    view = dict(preview_view("normal"))
    view.update(
        current_phase="player_turn",
        action_window="play:r2:t6:P1",
        state_revision=40,
        current_player_id=view["player_id"],
        skill_actions=[],
        skill_window=None,
        legal_actions=["PLAY_CARD"],
        legal_cards=[view["own_hand"][0]],
    )
    scene = _scene(view)
    session = _Session(view)
    controller = GuiActionController(request_prefix="phase8f110-formal")
    try:
        point = scene._hand_rects[0].center
        scene.handle_mouse(point, pressed=True)
        intent = scene.handle_mouse(point, pressed=True)
        action = submit_gui_intent(session, controller, scene, intent)
        assert action is not None and action.action_type == "PLAY_CARD"
        assert [item.action_type for item in session.sent] == ["PLAY_CARD"]
    finally:
        pygame.quit()


def test_selected_card_is_cancelled_if_new_authoritative_legal_view_invalidates_it():
    view = _before_play_view()
    scene = _scene(view)
    session = _Session(view)
    controller = GuiActionController(request_prefix="phase8f110-invalidated")
    try:
        point = scene._hand_rects[0].center
        scene.handle_mouse(point, pressed=True)
        intent = scene.handle_mouse(point, pressed=True)
        submit_gui_intent(session, controller, scene, intent)
        scene.handle_action_result({"accepted": True})
        next_view = dict(view)
        next_view.update(
            current_phase="player_turn",
            action_window="play:r2:t6:P3",
            state_revision=21,
            skill_actions=[],
            skill_window=None,
            legal_actions=["PLAY_CARD"],
            legal_cards=[view["own_hand"][1]],
        )
        session.latest_view = next_view
        scene.set_view(next_view)
        assert resume_deferred_gui_intent(session, controller, scene) is None
        assert session.sent == [session.sent[0]]
        assert "不再合法" in scene.action_status
        assert scene.deferred_intent is None
    finally:
        pygame.quit()


def test_deferred_card_revalidation_follows_card_identity_not_old_position():
    view = _before_play_view()
    scene = _scene(view)
    session = _Session(view)
    controller = GuiActionController(request_prefix="phase8f110-reordered")
    try:
        point = scene._hand_rects[0].center
        scene.handle_mouse(point, pressed=True)
        intent = scene.handle_mouse(point, pressed=True)
        submit_gui_intent(session, controller, scene, intent)
        scene.handle_action_result({"accepted": True})
        first, second = view["own_hand"][:2]
        next_view = dict(view)
        next_view.update(
            current_phase="player_turn",
            action_window="play:r2:t6:P3",
            state_revision=21,
            skill_actions=[],
            skill_window=None,
            own_hand=[second, first, *view["own_hand"][2:]],
            legal_actions=["PLAY_CARD"],
            legal_cards=[first],
        )
        session.latest_view = next_view
        scene.set_view(next_view)
        action = resume_deferred_gui_intent(session, controller, scene)
        assert action is not None and action.parameters["card"] == first
    finally:
        pygame.quit()


def test_post_bidding_is_not_treated_as_normal_play_auto_skip():
    view = dict(preview_view("bidding"))
    view.update(
        current_phase="post_bidding",
        action_window="post-bid:r2:P1",
        state_revision=50,
        skill_actions=["SKIP_SKILL"],
        skill_window={"phase": "POST_BIDDING", "player_id": view["player_id"], "allowed_skill_ids": []},
    )
    scene = _scene(view)
    session = _Session(view)
    controller = GuiActionController(request_prefix="phase8f110-post")
    try:
        action = submit_gui_intent(session, controller, scene, {"type": "PASS"})
        assert action is not None and action.action_type == "PASS"
        assert [item.action_type for item in session.sent] == ["PASS"]
    finally:
        pygame.quit()


def test_before_play_does_not_draw_the_old_central_skill_skip_panel(monkeypatch):
    import bridge_game.gui.scenes.table_scene as module

    view = _before_play_view()
    scene = _scene(view)
    surface = pygame.Surface(LOGICAL_SIZE)
    panels = []
    backdrops = []
    original = module.draw_panel
    original_backdrop = scene._draw_floating_control_backdrop
    monkeypatch.setattr(module, "draw_panel", lambda *args, **kwargs: panels.append(args[2]))
    scene._draw_floating_control_backdrop = lambda *args, **kwargs: backdrops.append(args[1])
    try:
        scene.draw(surface)
        assert panels == []
        assert backdrops == []
    finally:
        monkeypatch.setattr(module, "draw_panel", original)
        scene._draw_floating_control_backdrop = original_backdrop
        pygame.quit()


def test_private_hermit_query_is_retained_and_rendered_separately_from_animation():
    view = preview_view("normal")
    scene = _scene(view)
    try:
        event = {
            "event_type": "SKILL_CARD_LOCATION_RESULT",
            "payload": {
                "card": {"suit": "Hearts", "rank": 14},
                "location": "player_hand",
                "player_id": "P2",
            },
        }
        assert scene.handle_server_event(event)
        assert len(scene._private_query_results) == 1
        assert len(scene.view_model.private_skill_events) == 0
        assert "Bob" in scene._private_query_text(
            event["event_type"], event["payload"], view
        )
        authorized_view = {
            **view,
            "state_revision": view["state_revision"] + 1,
            "private_skill_events": [event],
        }
        scene.set_view(authorized_view)
        assert len(scene.view_model.private_skill_events) == 1
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        assert scene._private_query_results
        assert "查看隱者之紫" in scene._info_buttons["private_query"].label
        assert not scene.handle_server_event(event)
    finally:
        pygame.quit()


def test_private_query_results_clear_when_authoritative_round_changes():
    view = preview_view("normal")
    scene = _scene(view)
    try:
        scene.handle_server_event({
            "event_type": "SKILL_CARD_QUERY_FAILED",
            "payload": {"reason": "查詢的牌已在目前墩桌面"},
        })
        assert scene._private_query_results
        scene.set_view({**view, "round_number": view["round_number"] + 1})
        assert scene._private_query_results == []
    finally:
        pygame.quit()
