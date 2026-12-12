import json
import random

import pytest

from bridge_game.game.actions import ActionErrorCode, ActionRequest, ActionType
from bridge_game.game.engine import GameEngine, GamePhase
from bridge_game.players.player import Player
from bridge_game.players.team import Team


def make_engine(seed=21):
    players = [
        Player("N", "North", "North"),
        Player("E", "East", "East"),
        Player("S", "South", "South"),
        Player("W", "West", "West"),
    ]
    teams = [
        Team("North / South", players[0], players[2], team_id="T0"),
        Team("East / West", players[1], players[3], team_id="T1"),
    ]
    return GameEngine(players, teams, random_source=random.Random(seed))


def request(request_id, action_type, parameters=None, window=None, actor_id=None):
    return ActionRequest(
        request_id=request_id,
        action_type=action_type,
        parameters=parameters or {},
        expected_action_window=window,
        actor_id=actor_id,
    )


def start_contract_with_api(engine):
    if engine.phase != GamePhase.BIDDING:
        engine.begin_round()
    prefix = f"r{engine.game_state.current_round_number}"
    result = engine.handle_action(
        "N",
        request(
            f"{prefix}-bid",
            ActionType.BID,
            {"level": 1, "strain": "clubs"},
            engine.action_window,
        ),
    )
    assert result.accepted
    for suffix, player_id in (("pass-1", "E"), ("pass-2", "S"), ("pass-3", "W")):
        result = engine.handle_action(
            player_id,
            request(f"{prefix}-{suffix}", ActionType.PASS, window=engine.action_window),
        )
        assert result.accepted
    return engine.current_round


def test_action_api_accepts_bid_pass_and_play_card():
    engine = make_engine()
    start_contract_with_api(engine)
    player = engine.current_player
    card = player.hand.cards[0]
    result = engine.handle_action(
        player.player_id,
        request(
            "play-1",
            ActionType.PLAY_CARD,
            {"card": {"suit": card.suit.value, "rank": card.rank.value}},
            engine.action_window,
        ),
    )
    assert result.accepted
    assert any(event.event_type == "CARD_PLAYED" for event in result.public_events)
    assert card not in player.hand.cards


def test_action_api_rejects_forgery_wrong_turn_and_invalid_type_without_mutation():
    engine = make_engine()
    engine.begin_round()
    before = (engine.state_revision, engine.action_window, [len(p.hand) for p in engine.players])

    forged = engine.handle_action(
        "N",
        request("forged", ActionType.PASS, actor_id="E", window=engine.action_window),
    )
    assert not forged.accepted
    assert forged.error_code == ActionErrorCode.ACTOR_MISMATCH

    wrong_turn = engine.handle_action(
        "E",
        request("wrong-turn", ActionType.PASS, window=engine.action_window),
    )
    assert not wrong_turn.accepted
    assert wrong_turn.error_code == ActionErrorCode.NOT_YOUR_TURN

    forbidden = engine.handle_action(
        "N",
        request("forbidden", "SWAP_TEAMS", {"a": "N", "b": "E"}),
    )
    assert not forbidden.accepted
    assert forbidden.error_code == ActionErrorCode.INVALID_ACTION_TYPE
    assert (engine.state_revision, engine.action_window, [len(p.hand) for p in engine.players]) == before


def test_action_api_rejects_invalid_json_bid_and_card_without_mutation():
    engine = make_engine()
    engine.begin_round()
    before_revision = engine.state_revision
    invalid_json = engine.handle_action_json("N", "not-json")
    assert invalid_json.error_code == ActionErrorCode.INVALID_REQUEST
    assert engine.state_revision == before_revision

    invalid_bid = engine.handle_action(
        "N",
        request("bad-bid", ActionType.BID, {"level": 0, "strain": "clubs"}, engine.action_window),
    )
    assert invalid_bid.error_code == ActionErrorCode.INVALID_BID
    assert engine.bidding.history == []
    assert engine.state_revision == before_revision

    start_contract_with_api(engine)
    player = engine.current_player
    other_card = next(
        card for other in engine.players if other is not player for card in other.hand.cards
    )
    hand_before = list(player.hand.cards)
    invalid_card = engine.handle_action(
        player.player_id,
        request(
            "bad-card",
            ActionType.PLAY_CARD,
            {"card": {"suit": other_card.suit.value, "rank": other_card.rank.value}},
            engine.action_window,
        ),
    )
    assert invalid_card.error_code == ActionErrorCode.INVALID_CARD
    assert player.hand.cards == hand_before


def test_action_window_and_request_id_are_idempotent():
    engine = make_engine()
    engine.begin_round()
    old_window = engine.action_window
    accepted = engine.handle_action("N", request("same", ActionType.PASS, window=old_window))
    revision_after = engine.state_revision
    duplicate = engine.handle_action("N", request("same", ActionType.PASS, window=old_window))
    assert duplicate is accepted
    assert engine.state_revision == revision_after

    conflict = engine.handle_action(
        "N",
        request("same", ActionType.BID, {"level": 1, "strain": "clubs"}, engine.action_window),
    )
    assert conflict.error_code == ActionErrorCode.REQUEST_ID_CONFLICT

    stale = engine.handle_action(
        "E",
        request("stale", ActionType.PASS, window=old_window),
    )
    assert stale.error_code == ActionErrorCode.STALE_ACTION_WINDOW


def test_action_api_rejects_stale_state_revision_without_mutation():
    engine = make_engine()
    engine.begin_round()
    before_revision = engine.state_revision
    stale = engine.handle_action(
        "N",
        ActionRequest(
            request_id="stale-revision",
            action_type=ActionType.PASS,
            expected_action_window=engine.action_window,
            expected_state_revision=before_revision - 1,
        ),
    )
    assert not stale.accepted
    assert stale.error_code == ActionErrorCode.STALE_STATE_REVISION
    assert engine.state_revision == before_revision


def test_player_views_are_whitelisted_and_private():
    engine = make_engine()
    engine.begin_round()
    north = engine.build_player_view("N", include_events=True)
    east = engine.build_player_view("E", include_events=True)
    north_data = north.to_dict()
    east_data = east.to_dict()

    assert north.player_id != east.player_id
    assert north.own_hand != east.own_hand
    assert len(north.own_hand) == 13
    assert north.other_hand_counts == {"E": 13, "S": 13, "W": 13}
    assert all("hand" not in player for player in north.players)
    assert north.legal_cards == ()
    assert "current_round" not in north_data
    assert "random_source" not in north_data
    assert all("card" not in player for player in north.players)
    json_view = json.loads(north.to_json())
    assert json_view["own_hand"] == list(north.own_hand)


def test_player_view_legal_cards_are_only_for_current_player_and_state_is_unchanged():
    engine = make_engine()
    start_contract_with_api(engine)
    player = engine.current_player
    revision = engine.state_revision
    hands = {item.player_id: list(item.hand.cards) for item in engine.players}
    view = engine.build_player_view(player.player_id)
    other_view = engine.build_player_view(next(item.player_id for item in engine.players if item is not player))
    assert view.legal_actions == ("PLAY_CARD",)
    assert view.legal_cards
    assert other_view.legal_cards == ()
    assert engine.state_revision == revision
    assert {item.player_id: item.hand.cards for item in engine.players} == hands


def test_views_follow_seat_team_and_contract_changes_without_leaking_private_events():
    engine = make_engine()
    engine.begin_round()
    engine.swap_seats("N", "E")
    engine.swap_teams("N", "E")
    view = engine.build_player_view("N")
    assert view.seat_id == "East"
    assert view.team_id == "T1"

    private = engine._record_event("PRIVATE_TEST", {"secret": "x"}, "E")
    north = engine.build_player_view("N", include_events=True)
    east = engine.build_player_view("E", include_events=True)
    assert private.to_dict() not in north.private_events
    assert private.to_dict() in east.private_events


def test_post_round_window_delays_game_completed_until_finalization():
    engine = make_engine(31)
    for _ in range(4):
        start_contract_with_api(engine)
        while not engine.current_round.is_complete:
            player = engine.current_player
            lead = engine.current_round.current_trick.lead_suit
            card = next(
                card for card in player.hand.cards
                if lead is None or not any(item.suit == lead for item in player.hand.cards)
                or card.suit == lead
            )
            result = engine.handle_action(
                player.player_id,
                request(
                    f"card-{engine.game_state.current_round_number}-{len(engine.current_round.completed_tricks)}-{len(engine.current_round.current_trick.plays)}",
                    ActionType.PLAY_CARD,
                    {"card": {"suit": card.suit.value, "rank": card.rank.value}},
                    engine.action_window,
                ),
            )
            assert result.accepted
        engine.finish_round()

    assert engine.phase == GamePhase.POST_ROUND
    assert not any(event.event_type == "GAME_COMPLETED" for event in engine._public_events)
    engine.swap_teams("N", "E")
    engine.complete_post_round()
    assert engine.phase == GamePhase.GAME_END
    assert any(event.event_type == "GAME_COMPLETED" for event in engine._public_events)
    with pytest.raises(ValueError):
        engine.swap_seats("N", "E")
    with pytest.raises(ValueError):
        engine.complete_post_round()


def test_round_result_has_fixed_historical_scalars():
    engine = make_engine()
    start_contract_with_api(engine)
    while not engine.current_round.is_complete:
        player = engine.current_player
        lead = engine.current_round.current_trick.lead_suit
        card = next(
            card for card in player.hand.cards
            if lead is None or not any(item.suit == lead for item in player.hand.cards)
            or card.suit == lead
        )
        engine.play_card(player.player_id, card)
    result = engine.finish_round()
    snapshot = dict(result.contract_snapshot)
    engine.players[0].score = 999
    engine.swap_teams("N", "E")
    assert dict(result.contract_snapshot) == snapshot
    assert result.cumulative_scores_before_round["N"] == 0
