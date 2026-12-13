import random

from bridge_game.cards.card import Card, Rank, Suit
from bridge_game.game.actions import ActionRequest, ActionType
from bridge_game.game.bid import Bid, Strain
from bridge_game.game.bidding_result import BiddingResult
from bridge_game.game.engine import GameEngine, GamePhase
from bridge_game.game.round import Round
from bridge_game.players.player import Player
from bridge_game.players.team import Team
from bridge_game.skills.instance import SkillLocation


def make_engine(seed=720):
    players = [
        Player("P1", "Alice", "North"),
        Player("P2", "Bob", "East"),
        Player("P3", "Carol", "South"),
        Player("P4", "Dave", "West"),
    ]
    teams = [
        Team("Alpha", players[0], players[2], team_id="T0"),
        Team("Beta", players[1], players[3], team_id="T1"),
    ]
    return GameEngine(players, teams, random_source=random.Random(seed), skills_enabled=True)


def hold(engine, number, player_id):
    instance = next(
        item for item in engine.skill_engine.pool.all_instances
        if item.skill_number == number and item.location == SkillLocation.POOL
    )
    engine.skill_engine.pool._move(instance.instance_id, SkillLocation.HELD, owner_player_id=player_id)
    return instance.instance_id


def prepared(engine, hands, strain=Strain.CLUBS):
    for player, cards in zip(engine.players, hands):
        player.hand.cards[:] = cards
    round_ = Round(engine.players, leader_index=0)
    round_.set_bidding_result(BiddingResult(Bid(1, strain), "P1"))
    engine.skill_engine.round_number = 1
    engine.start_prepared_round(round_)
    return round_


def request(engine, player_id, request_id, action_type, parameters=None):
    return engine.handle_action(
        player_id,
        ActionRequest(
            request_id=request_id,
            action_type=action_type,
            parameters=parameters or {},
            expected_action_window=engine.action_window,
        ),
    )


def use(engine, player_id, instance_id, parameters=None):
    return request(
        engine,
        player_id,
        f"use-{instance_id}",
        ActionType.USE_SKILL,
        {
            "window_id": engine.action_window,
            "instance_id": instance_id,
            "skill_parameters": parameters or {},
        },
    )


def skip(engine, player_id, request_id):
    return request(
        engine,
        player_id,
        request_id,
        ActionType.SKIP_SKILL,
        {"window_id": engine.action_window},
    )


def play(engine, player_id, request_id, card):
    if engine.phase == GamePhase.BEFORE_PLAY and engine.current_player.player_id == player_id:
        assert skip(engine, player_id, f"skip-{request_id}").accepted
    return request(
        engine,
        player_id,
        request_id,
        ActionType.PLAY_CARD,
        {"card": {"suit": card.suit.value, "rank": card.rank.value}},
    )


def complete_trick(engine, cards, prefix):
    for player, card in zip(("P1", "P2", "P3", "P4"), cards):
        assert play(engine, player, f"{prefix}-{player}", card).accepted


def test_23_and_24_use_final_trick_parity_and_add_independent_modifiers():
    engine = make_engine()
    even_id = hold(engine, 23, "P1")
    odd_id = hold(engine, 24, "P1")
    hands = [
        [Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.ACE), Card(Suit.CLUBS, Rank.FIVE)],
        [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE), Card(Suit.DIAMONDS, Rank.SEVEN)],
        [Card(Suit.HEARTS, Rank.TWO), Card(Suit.HEARTS, Rank.JACK), Card(Suit.HEARTS, Rank.KING)],
        [Card(Suit.SPADES, Rank.TWO), Card(Suit.SPADES, Rank.KING), Card(Suit.SPADES, Rank.NINE)],
    ]
    prepared(engine, hands)
    assert use(engine, "P1", even_id).accepted
    complete_trick(engine, [row[0] for row in hands], "even-first")
    assert engine.skill_engine.score_modifiers == []
    assert use(engine, "P1", odd_id).accepted
    complete_trick(engine, [row[1] for row in hands], "odd-second")
    complete_trick(engine, [row[2] for row in hands], "odd-third")
    modifiers = engine.skill_engine.score_modifiers
    assert [item.multiplier for item in modifiers] == ["1.5"]
    # The first odd card sequence contains A, 3, J, K, so 24 succeeds.
    assert modifiers[0].owner_player_id == "P1"
    assert engine.skill_engine.pool.get(odd_id).location == SkillLocation.ACTIVE


def test_flash_player_view_uses_stable_opaque_tokens_and_reveals_only_after_play():
    engine = make_engine()
    flash_id = hold(engine, 15, "P1")
    hands = [
        [Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.THREE)],
        [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
        [Card(Suit.HEARTS, Rank.TWO), Card(Suit.HEARTS, Rank.THREE)],
        [Card(Suit.SPADES, Rank.TWO), Card(Suit.SPADES, Rank.THREE)],
    ]
    prepared(engine, hands)
    assert use(engine, "P1", flash_id).accepted
    complete_trick(engine, [row[0] for row in hands], "flash-first")
    view = engine.build_player_view("P1", include_events=True).to_dict()
    assert view["flash_active"] is True
    assert all(item.get("hidden") and "suit" not in item and "rank" not in item for item in view["own_hand"])
    assert all("suit" not in item and "rank" not in item for item in view["legal_cards"])
    repeated = engine.build_player_view("P1").to_dict()
    assert [item["token"] for item in view["own_hand"]] == [item["token"] for item in repeated["own_hand"]]
    token = view["legal_cards"][0]["token"]
    direct = request(
        engine,
        "P1",
        "flash-direct-card",
        ActionType.PLAY_CARD,
        {"card": {"suit": hands[0][1].suit.value, "rank": hands[0][1].rank.value}},
    )
    assert not direct.accepted
    assert "opaque" in direct.error_message
    assert request(
        engine,
        "P1",
        "flash-token-card",
        ActionType.PLAY_CARD,
        {"card": {"token": token, "hidden": True}},
    ).accepted


def test_18_opens_real_pre_bidding_window_and_matches_final_contract():
    engine = make_engine(seed=13)
    engine.begin_round()
    offers = {player.player_id: engine.skill_engine.candidates_for(player.player_id) for player in engine.players}
    assert any(item.skill_number == 18 for item in offers["P1"])
    for player in engine.players:
        chosen = next(item for item in offers[player.player_id] if item.skill_number == 18) if player.player_id == "P1" else offers[player.player_id][0]
        result = request(
            engine,
            player.player_id,
            f"select-{player.player_id}",
            ActionType.SELECT_SKILL,
            {"window_id": engine.action_window, "instance_id": chosen.instance_id},
        )
        assert result.accepted
    assert engine.phase == GamePhase.PRE_BIDDING
    prediction = next(item for item in engine.skill_engine.inventory("P1").instances() if item.skill_number == 18)
    assert use(engine, "P1", prediction.instance_id, {"level": 1, "strain": "clubs"}).accepted
    assert engine.phase == GamePhase.BIDDING
    assert request(engine, "P1", "bid-18", ActionType.BID, {"level": 1, "strain": "clubs"}).accepted
    index = 0
    while engine.phase in {GamePhase.BIDDING, GamePhase.BEFORE_BID}:
        index += 1
        player_id = engine.current_player.player_id
        if engine.phase == GamePhase.BEFORE_BID:
            assert skip(engine, player_id, f"skip-bid-18-{index}").accepted
        else:
            assert request(engine, player_id, f"pass-18-{index}", ActionType.PASS).accepted
    assert any(item.multiplier == "1.25" for item in engine.skill_engine.score_modifiers)


def test_18_invalid_prediction_does_not_consume_card():
    engine = make_engine(seed=13)
    engine.begin_round()
    offers = {player.player_id: engine.skill_engine.candidates_for(player.player_id) for player in engine.players}
    for player in engine.players:
        chosen = next(item for item in offers[player.player_id] if item.skill_number == 18) if player.player_id == "P1" else offers[player.player_id][0]
        assert request(
            engine,
            player.player_id,
            f"select-invalid-{player.player_id}",
            ActionType.SELECT_SKILL,
            {"window_id": engine.action_window, "instance_id": chosen.instance_id},
        ).accepted
    prediction = next(item for item in engine.skill_engine.inventory("P1").instances() if item.skill_number == 18)
    result = use(engine, "P1", prediction.instance_id, {"level": 8, "strain": "clubs"})
    assert not result.accepted
    assert engine.skill_engine.pool.get(prediction.instance_id).location == SkillLocation.HELD


def test_all_multiplier_sources_apply_once_after_additive_bonus():
    engine = make_engine()
    from bridge_game.skills.effects import ScoreModifier

    engine.skill_engine.add_score_modifier(ScoreModifier("m13", "P1", multiplier="1.25"))
    engine.skill_engine.add_score_modifier(ScoreModifier("m18", "P1", multiplier="1.25"))
    engine.skill_engine.add_score_modifier(ScoreModifier("m23", "P1", multiplier="1.5"))
    engine.skill_engine.add_score_modifier(ScoreModifier("m24", "P1", multiplier="1.5"))
    engine.skill_engine.add_score_modifier(ScoreModifier("b08", "P1", additive_points=20))
    assert engine.skill_engine.apply_score_modifiers({"P1": 100}) == {"P1": 422}
    assert engine.skill_engine.apply_score_modifiers({"P1": 120}) == {"P1": 492}


def test_flash_and_02_expose_only_the_server_authorized_forced_token():
    engine = make_engine()
    flash_id = hold(engine, 15, "P1")
    force_id = hold(engine, 2, "P1")
    hands = [
        [Card(Suit.CLUBS, Rank.ACE), Card(Suit.CLUBS, Rank.TWO)],
        [Card(Suit.CLUBS, Rank.KING), Card(Suit.CLUBS, Rank.FOUR)],
        [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
        [Card(Suit.HEARTS, Rank.TWO), Card(Suit.HEARTS, Rank.THREE)],
    ]
    prepared(engine, hands)
    assert use(engine, "P1", flash_id).accepted
    complete_trick(engine, [row[0] for row in hands], "flash-force-first")
    assert use(engine, "P1", force_id, {"target_player_id": "P2"}).accepted
    lead_view = engine.build_player_view("P1").to_dict()
    assert request(
        engine,
        "P1",
        "flash-force-lead",
        ActionType.PLAY_CARD,
        {"card": lead_view["legal_cards"][0]},
    ).accepted
    view = engine.build_player_view("P2").to_dict()
    assert len(view["legal_cards"]) == 1
    assert "suit" not in view["legal_cards"][0]
    rejected = request(
        engine,
        "P2",
        "flash-force-face",
        ActionType.PLAY_CARD,
        {"card": {"suit": "Clubs", "rank": Rank.FOUR.value}},
    )
    assert not rejected.accepted
    assert request(
        engine,
        "P2",
        "flash-force-token",
        ActionType.PLAY_CARD,
        {"card": view["legal_cards"][0]},
    ).accepted


def test_flash_05_exchange_rebuilds_tokens_and_keeps_private_result_count_only():
    engine = make_engine()
    flash_id = hold(engine, 15, "P1")
    exchange_id = hold(engine, 5, "P1")
    hands = [
        [Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.THREE)],
        [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
        [Card(Suit.HEARTS, Rank.TWO), Card(Suit.HEARTS, Rank.THREE)],
        [Card(Suit.SPADES, Rank.TWO), Card(Suit.SPADES, Rank.THREE)],
    ]
    prepared(engine, hands)
    assert use(engine, "P1", flash_id).accepted
    complete_trick(engine, [row[0] for row in hands], "flash-exchange-first")
    old_token = engine.build_player_view("P1").to_dict()["own_hand"][0]["token"]
    assert use(engine, "P1", exchange_id, {"count": 1}).accepted
    for player_id in ("P1", "P2", "P3", "P4"):
        view = engine.build_player_view(player_id).to_dict()
        choice = view["skill_window"]["allowed_cards"][0]
        result = request(
            engine,
            player_id,
            f"exchange-{player_id}",
            ActionType.SUBMIT_SECRET_CHOICE,
            {"window_id": engine.action_window, "cards": [choice]},
        )
        assert result.accepted
    view = engine.build_player_view("P1", include_events=True).to_dict()
    assert old_token not in {item["token"] for item in view["own_hand"]}
    exchange_events = [
        event for event in view["private_skill_events"]
        if event.get("event_type") == "SKILL_EXCHANGE_COMPLETED"
    ]
    assert exchange_events
    assert "sent" not in exchange_events[-1]["payload"]
    assert exchange_events[-1]["payload"]["sent_count"] == 1
