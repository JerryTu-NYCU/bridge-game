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


def make_engine():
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
    return GameEngine(players, teams, random_source=random.Random(701), skills_enabled=True)


def hold(engine, number, player_id):
    instance = next(
        item for item in engine.skill_engine.pool.all_instances
        if item.skill_number == number and item.location == SkillLocation.POOL
    )
    engine.skill_engine.pool._move(instance.instance_id, SkillLocation.HELD, owner_player_id=player_id)
    return instance.instance_id


def prepared_round(engine, hands, strain=Strain.HEARTS):
    for player, cards in zip(engine.players, hands):
        player.hand.cards[:] = list(cards)
    round_ = Round(engine.players, leader_index=0)
    round_.set_bidding_result(BiddingResult(Bid(1, strain), "P1"))
    engine.skill_engine.round_number = engine.game_state.current_round_number
    engine.start_prepared_round(round_)
    return round_


def act(engine, player_id, request_id, action_type, parameters=None):
    return engine.handle_action(
        player_id,
        ActionRequest(
            request_id=request_id,
            action_type=action_type,
            parameters=parameters or {},
            expected_action_window=engine.action_window,
        ),
    )


def use(engine, player_id, instance_id, parameters=None, request_id=None):
    return act(
        engine,
        player_id,
        request_id or f"use-{instance_id}",
        ActionType.USE_SKILL,
        {
            "window_id": engine.action_window,
            "instance_id": instance_id,
            "skill_parameters": parameters or {},
        },
    )


def skip(engine, player_id, request_id):
    return act(
        engine,
        player_id,
        request_id,
        ActionType.SKIP_SKILL,
        {"window_id": engine.action_window},
    )


def payload(card):
    return {"suit": card.suit.value, "rank": card.rank.value}


def test_skill_01_opens_before_bid_and_forces_only_next_player_to_pass():
    engine = make_engine()
    skill_id = hold(engine, 1, "P1")
    engine.deal_cards()
    engine._start_bidding_after_deal()

    assert engine.phase == GamePhase.BEFORE_BID
    assert use(engine, "P1", skill_id).accepted
    assert engine.phase == GamePhase.BIDDING
    assert act(
        engine, "P1", "bid-01", ActionType.BID,
        {"level": 1, "strain": "clubs"},
    ).accepted
    assert engine.bidding.history[1] == ("P2", None)
    assert engine.bidding.current_player == "P3"
    assert engine.skill_engine.pool.get(skill_id).location == SkillLocation.POOL


def test_skill_03_forces_smallest_current_suit_card_and_reuses_server_validation():
    engine = make_engine()
    skill_id = hold(engine, 3, "P1")
    prepared_round(
        engine,
        [
            [Card(Suit.CLUBS, Rank.TWO)],
            [Card(Suit.HEARTS, Rank.ACE), Card(Suit.HEARTS, Rank.KING)],
            [Card(Suit.CLUBS, Rank.THREE)],
            [Card(Suit.SPADES, Rank.FOUR)],
        ],
    )
    assert use(engine, "P1", skill_id, {"target_player_id": "P2"}).accepted
    assert act(engine, "P1", "lead-03", ActionType.PLAY_CARD, {"card": payload(Card(Suit.CLUBS, Rank.TWO))}).accepted
    view = engine.build_player_view("P2").to_dict()
    assert view["legal_cards"] == [payload(Card(Suit.HEARTS, Rank.KING))]
    rejected = act(
        engine,
        "P2",
        "wrong-03",
        ActionType.PLAY_CARD,
        {"card": payload(Card(Suit.HEARTS, Rank.ACE))},
    )
    assert not rejected.accepted
    assert act(engine, "P2", "small-03", ActionType.PLAY_CARD, {"card": payload(Card(Suit.HEARTS, Rank.KING))}).accepted


def test_skill_02_and_03_share_one_forced_card_slot_and_earlier_success_wins():
    engine = make_engine()
    force_max = hold(engine, 2, "P1")
    force_min = hold(engine, 3, "P2")
    prepared_round(
        engine,
        [
            [Card(Suit.CLUBS, Rank.TWO)],
            [Card(Suit.DIAMONDS, Rank.TWO)],
            [Card(Suit.HEARTS, Rank.ACE), Card(Suit.HEARTS, Rank.KING)],
            [Card(Suit.SPADES, Rank.FOUR)],
        ],
    )
    assert use(engine, "P1", force_max, {"target_player_id": "P3"}).accepted
    assert act(engine, "P1", "lead-conflict", ActionType.PLAY_CARD, {"card": payload(Card(Suit.CLUBS, Rank.TWO))}).accepted
    assert use(engine, "P2", force_min, {"target_player_id": "P3"}).accepted
    assert act(engine, "P2", "second-conflict", ActionType.PLAY_CARD, {"card": payload(Card(Suit.DIAMONDS, Rank.TWO))}).accepted
    assert engine.build_player_view("P3").to_dict()["legal_cards"] == [payload(Card(Suit.HEARTS, Rank.ACE))]


def test_skill_08_permissions_are_fixed_by_player_id_after_skill_16_swap():
    engine = make_engine()
    add_id = hold(engine, 8, "P1")
    swap_id = hold(engine, 16, "P2")
    prepared_round(engine, [[Card(Suit.CLUBS, Rank.TWO)] for _ in engine.players])
    assert use(engine, "P1", add_id).accepted
    assert act(engine, "P1", "lead-08-16", ActionType.PLAY_CARD, {"card": payload(Card(Suit.CLUBS, Rank.TWO))}).accepted
    assert use(engine, "P2", swap_id, {"target_player_id": "P1"}).accepted
    assert act(engine, "P2", "play-08-16", ActionType.PLAY_CARD, {"card": payload(Card(Suit.CLUBS, Rank.TWO))}).accepted
    assert act(engine, "P3", "play-08-16-p3", ActionType.PLAY_CARD, {"card": payload(Card(Suit.CLUBS, Rank.TWO))}).accepted
    assert act(engine, "P4", "play-08-16-p4", ActionType.PLAY_CARD, {"card": payload(Card(Suit.CLUBS, Rank.TWO))}).accepted
    assert set(engine.skill_engine.history_permissions) == {"P2", "P4"}
    assert engine.skill_engine.score_modifiers[0].owner_player_id == "P1"


def test_skill_10_naturally_fails_without_held_cards_and_does_not_reveal_a_choice():
    engine = make_engine()
    steal_id = hold(engine, 10, "P1")
    prepared_round(engine, [[Card(Suit.CLUBS, Rank.TWO)] for _ in engine.players])
    assert use(engine, "P1", steal_id, {"target_player_id": "P2"}).accepted
    assert engine.skill_engine.pool.get(steal_id).location == SkillLocation.POOL
    assert not any(event.event_type == "SKILL_STOLEN_CARD_RECEIVED" for event in engine.skill_engine.private_events["P1"])


def test_skill_11_query_of_current_trick_is_private_natural_failure():
    engine = make_engine()
    query_id = hold(engine, 11, "P2")
    prepared_round(
        engine,
        [
            [Card(Suit.CLUBS, Rank.TWO)],
            [Card(Suit.HEARTS, Rank.ACE)],
            [Card(Suit.CLUBS, Rank.THREE)],
            [Card(Suit.SPADES, Rank.FOUR)],
        ],
    )
    assert act(engine, "P1", "table-lead", ActionType.PLAY_CARD, {"card": payload(Card(Suit.CLUBS, Rank.TWO))}).accepted
    assert use(engine, "P2", query_id, {"card": payload(Card(Suit.CLUBS, Rank.TWO))}).accepted
    assert engine.skill_engine.pool.get(query_id).location == SkillLocation.POOL
    assert any(event.event_type == "SKILL_CARD_QUERY_FAILED" for event in engine.skill_engine.private_events["P2"])


def test_skill_08_adds_before_multiplier_and_grants_fixed_enemy_history_access():
    engine = make_engine()
    add_id = hold(engine, 8, "P1")
    multiplier_id = hold(engine, 13, "P1")
    prepared_round(
        engine,
        [[Card(Suit.CLUBS, Rank.TWO)] for _ in engine.players],
    )
    assert use(engine, "P1", multiplier_id).accepted
    while engine.phase == GamePhase.POST_BIDDING:
        player_id = engine.current_player.player_id
        if player_id != "P1":
            assert skip(engine, player_id, f"skip-{engine.state_revision}").accepted
        else:
            break
    assert engine.phase == GamePhase.BEFORE_PLAY
    assert use(engine, "P1", add_id).accepted
    modifiers = engine.skill_engine.score_modifiers
    assert engine.skill_engine.apply_score_modifiers({"P1": 120})["P1"] == 175
    assert set(engine.skill_engine.history_permissions) == {"P2", "P4"}
    assert all(item.location == SkillLocation.POOL for item in engine.skill_engine.pool.all_instances if item.skill_number == 8)


def test_skill_10_transfers_one_held_physical_card_without_public_card_leak():
    engine = make_engine()
    steal_id = hold(engine, 10, "P1")
    stolen_id = hold(engine, 25, "P2")
    prepared_round(engine, [[Card(Suit.CLUBS, Rank.TWO)] for _ in engine.players])
    assert use(engine, "P1", steal_id, {"target_player_id": "P2"}).accepted
    assert engine.skill_engine.pool.get(stolen_id).owner_player_id == "P1"
    assert stolen_id in engine.skill_engine.pool.held_ids("P1")
    assert stolen_id not in engine.skill_engine.pool.held_ids("P2")
    assert engine.skill_engine.pool.get(steal_id).location == SkillLocation.POOL
    assert not any(
        "skill_25" in str(event.payload)
        for event in engine._public_events
    )
    private = [event for event in engine.skill_engine.private_events["P1"] if event.event_type == "SKILL_STOLEN_CARD_RECEIVED"]
    assert private and private[-1].payload["instance_id"] == stolen_id
    assert not any(event.event_type == "SKILL_STOLEN_CARD_RECEIVED" for event in engine.skill_engine.private_events["P3"])


def test_skill_11_returns_only_one_private_card_location_snapshot():
    engine = make_engine()
    query_id = hold(engine, 11, "P1")
    queried = Card(Suit.HEARTS, Rank.ACE)
    prepared_round(
        engine,
        [
            [Card(Suit.CLUBS, Rank.TWO)],
            [queried],
            [Card(Suit.CLUBS, Rank.THREE)],
            [Card(Suit.SPADES, Rank.FOUR)],
        ],
    )
    assert use(engine, "P1", query_id, {"card": payload(queried)}).accepted
    result = [event for event in engine.skill_engine.private_events["P1"] if event.event_type == "SKILL_CARD_LOCATION_RESULT"]
    assert result[-1].payload == {
        "card": payload(queried),
        "location": "player_hand",
        "player_id": "P2",
    }
    assert not any(event.event_type == "SKILL_CARD_LOCATION_RESULT" for event in engine.skill_engine.private_events["P2"])
