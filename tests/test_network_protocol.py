import random

import pytest

from bridge_game.game.actions import ActionRequest, ActionType
from bridge_game.game.engine import GameEngine
from bridge_game.network.framing import FramingError, JsonLineFramer, encode_json_line
from bridge_game.network.protocol import MessageType, ProtocolError, make_message, parse_message
from bridge_game.players.player import Player
from bridge_game.players.team import Team


def make_engine(seed=41):
    players = [
        Player("P1", "North", "North"),
        Player("P2", "East", "East"),
        Player("P3", "South", "South"),
        Player("P4", "West", "West"),
    ]
    teams = [
        Team("North / South", players[0], players[2], team_id="T0"),
        Team("East / West", players[1], players[3], team_id="T1"),
    ]
    return GameEngine(players, teams, random_source=random.Random(seed))


def action(request_id, action_type, window):
    return ActionRequest(
        request_id=request_id,
        action_type=action_type,
        expected_action_window=window,
    )


def test_json_line_framing_handles_partial_utf8_and_multiple_messages():
    first = encode_json_line({"message": "玩家一"})
    second = encode_json_line({"message": "second", "value": 2})
    stream = first + second
    framer = JsonLineFramer()
    messages = []
    for byte in stream:
        messages.extend(framer.feed(bytes([byte])))
    assert messages == [
        {"message": "玩家一"},
        {"message": "second", "value": 2},
    ]


def test_json_line_framing_rejects_invalid_empty_and_oversized_messages():
    with pytest.raises(FramingError):
        JsonLineFramer().feed(b"\n")
    with pytest.raises(FramingError):
        JsonLineFramer().feed(b"not-json\n")
    with pytest.raises(FramingError):
        JsonLineFramer(max_message_bytes=4).feed(b"12345\n")
    with pytest.raises(FramingError):
        JsonLineFramer(max_message_bytes=4).feed(b"12345")


def test_protocol_envelope_rejects_unknown_or_wrong_version():
    message = make_message(MessageType.JOIN, {"name": "A"})
    assert parse_message(message) == (MessageType.JOIN, {"name": "A"})
    with pytest.raises(ProtocolError):
        parse_message({**message, "protocol_version": "9.9"})
    with pytest.raises(ProtocolError):
        parse_message({**message, "message_type": "NOT_SUPPORTED"})


def test_all_pass_redeal_gets_a_new_action_window():
    engine = make_engine()
    engine.begin_round()
    old_window = engine.action_window
    for index, player_id in enumerate(("P1", "P2", "P3", "P4")):
        result = engine.handle_action(
            player_id,
            action(f"pass-{index}", ActionType.PASS, engine.action_window),
        )
        assert result.accepted
    assert engine.phase.value == "bidding"
    assert engine.action_window != old_window


def test_request_id_scope_is_authenticated_player_not_global():
    engine = make_engine()
    engine.begin_round()
    first = engine.handle_action(
        "P1", action("shared", ActionType.PASS, engine.action_window)
    )
    second_window = engine.action_window
    second = engine.handle_action(
        "P2", action("shared", ActionType.PASS, second_window)
    )
    assert first.accepted and second.accepted
    duplicate = engine.handle_action(
        "P2", action("shared", ActionType.PASS, second_window)
    )
    assert duplicate is second


def test_network_player_view_does_not_include_historical_events_by_default():
    engine = make_engine()
    engine.begin_round()
    engine._record_event("PUBLIC_TEST", {"secret": "not-a-secret"})
    engine._record_event("PRIVATE_TEST", {"secret": "private"}, "P1")
    view = engine.build_player_view("P1").to_dict()
    assert view["public_events"] == []
    assert view["private_events"] == []
