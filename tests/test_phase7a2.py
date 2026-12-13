import random

import pytest

from bridge_game.cards.card import Card, Rank, Suit
from bridge_game.game.actions import ActionRequest, ActionType
from bridge_game.game.bid import Bid, Strain
from bridge_game.game.bidding_result import BiddingResult
from bridge_game.game.engine import GameEngine, GamePhase
from bridge_game.game.round import Round
from bridge_game.players.player import Player
from bridge_game.players.team import Team
from bridge_game.skills.instance import SkillLocation


def make_engine(seed=702):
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
    return GameEngine(
        players,
        teams,
        random_source=random.Random(seed),
        skills_enabled=True,
    )


def hold(engine, number, player_id):
    instance = next(
        item for item in engine.skill_engine.pool.all_instances
        if item.skill_number == number and item.location == SkillLocation.POOL
    )
    engine.skill_engine.pool._move(
        instance.instance_id,
        SkillLocation.HELD,
        owner_player_id=player_id,
    )
    return instance.instance_id


def prepared_round(engine, hands):
    for player, cards in zip(engine.players, hands):
        player.hand.cards[:] = list(cards)
    round_ = Round(engine.players, leader_index=0)
    round_.set_bidding_result(BiddingResult(Bid(1, Strain.HEARTS), "P1"))
    engine.skill_engine.round_number = 1
    engine.start_prepared_round(round_)
    return round_


def action(engine, player_id, request_id, action_type, parameters=None):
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
    return action(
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


def play(engine, player_id, request_id, card, action_type=ActionType.PLAY_CARD):
    return action(
        engine,
        player_id,
        request_id,
        action_type,
        {"card": {"suit": card.suit.value, "rank": card.rank.value}},
    )


def skip(engine, player_id, request_id):
    return action(
        engine,
        player_id,
        request_id,
        ActionType.SKIP_SKILL,
        {"window_id": engine.action_window},
    )


def test_skill_04_redeals_only_unplayed_cards_and_clears_public_hand_state():
    engine = make_engine()
    skill_id = hold(engine, 4, "P1")
    cards = [
        [Card(Suit.HEARTS, Rank.ACE), Card(Suit.CLUBS, Rank.KING), Card(Suit.CLUBS, Rank.QUEEN)],
        [Card(Suit.DIAMONDS, Rank.ACE), Card(Suit.DIAMONDS, Rank.KING)],
        [Card(Suit.HEARTS, Rank.ACE), Card(Suit.HEARTS, Rank.KING)],
        [Card(Suit.SPADES, Rank.ACE), Card(Suit.SPADES, Rank.KING)],
    ]
    prepared_round(engine, cards)
    assert skip(engine, "P1", "skip-04-first")
    assert play(engine, "P1", "lead-04-first", cards[0][0]).accepted
    assert play(engine, "P2", "play-04-second", cards[1][0]).accepted
    assert play(engine, "P3", "play-04-third", cards[2][0]).accepted
    assert play(engine, "P4", "play-04-fourth", cards[3][0]).accepted

    # P1 is the winner and may deploy 04 before the next trick.
    p1_before = list(engine.players[0].hand.cards)
    unplayed_before = {
        card for player in engine.players for card in player.hand.cards
    }
    counts = {player.player_id: len(player.hand.cards) for player in engine.players}
    old_history = list(engine.current_round.completed_tricks)
    engine.skill_engine.public_hand_exposures[Card(Suit.CLUBS, Rank.KING)] = {
        "effect_id": "test-06",
        "player_id": "P1",
        "round_number": 1,
        "trick_number": 2,
        "card": Card(Suit.CLUBS, Rank.KING),
    }
    assert use(engine, "P1", skill_id).accepted
    assert {player.player_id: len(player.hand.cards) for player in engine.players} == counts
    assert len(engine.current_round.completed_tricks) == len(old_history)
    assert engine.skill_engine.public_hand_exposures == {}
    assert engine.skill_engine.pool.get(skill_id).location == SkillLocation.POOL
    assert {
        card for player in engine.players for card in player.hand.cards
    } == unplayed_before
    assert len(engine.players[0].hand.cards) == len(p1_before)


def test_skill_06_reveals_at_most_three_cards_to_every_player_until_trick_end():
    engine = make_engine()
    skill_id = hold(engine, 6, "P1")
    hands = [
        [Card(Suit.CLUBS, Rank.TWO)],
        [Card(Suit.HEARTS, Rank.ACE), Card(Suit.HEARTS, Rank.KING), Card(Suit.HEARTS, Rank.QUEEN), Card(Suit.HEARTS, Rank.JACK)],
        [Card(Suit.DIAMONDS, Rank.TWO)],
        [Card(Suit.SPADES, Rank.TWO)],
    ]
    prepared_round(engine, hands)
    assert use(engine, "P1", skill_id, {"target_player_id": "P2"}).accepted
    exposures = engine.build_player_view("P1").to_dict()["public_hand_exposures"]
    assert len(exposures) == 3
    assert all(item["player_id"] == "P2" for item in exposures)
    assert engine.build_player_view("P2").to_dict()["public_hand_exposures"] == exposures
    assert all(
        tuple(sorted({"suit": card.suit.value, "rank": card.rank.value}.items()))
        not in {tuple(sorted(item["card"].items())) for item in exposures}
        for card in hands[0]
    )

    assert play(engine, "P1", "lead-06", hands[0][0]).accepted
    exposed_card = next(iter(engine.skill_engine.public_hand_exposures))
    assert play(engine, "P2", "play-06", exposed_card).accepted
    assert exposed_card not in engine.skill_engine.public_hand_exposures
    assert len(engine.skill_engine.public_hand_exposures) == 2
    assert play(engine, "P3", "play-06-p3", hands[2][0]).accepted
    assert play(engine, "P4", "play-06-p4", hands[3][0]).accepted
    assert engine.skill_engine.public_hand_exposures == {}


def test_skill_06_exposure_follows_original_holder_only_and_04_clears_it():
    engine = make_engine()
    expose_id = hold(engine, 6, "P1")
    redeal_id = hold(engine, 4, "P2")
    hands = [
        [Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.THREE)],
        [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
        [Card(Suit.HEARTS, Rank.TWO), Card(Suit.HEARTS, Rank.THREE)],
        [Card(Suit.SPADES, Rank.TWO), Card(Suit.SPADES, Rank.THREE)],
    ]
    prepared_round(engine, hands)
    assert use(engine, "P1", expose_id, {"target_player_id": "P2"}).accepted
    exposed = tuple(engine.skill_engine.public_hand_exposures)
    assert exposed
    # 04 is only available in P2's own later window; skip P1's turn first.
    assert play(engine, "P1", "lead-06-04", hands[0][0]).accepted
    assert use(engine, "P2", redeal_id).accepted
    assert engine.skill_engine.public_hand_exposures == {}


def test_skill_09_server_order_is_stable_for_duplicate_views_and_matches_actions():
    engine = make_engine()
    skill_id = hold(engine, 9, "P1")
    cards = [
        [Card(Suit.CLUBS, Rank.TWO)],
        [Card(Suit.HEARTS, Rank.ACE), Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.SPADES, Rank.KING)],
        [Card(Suit.DIAMONDS, Rank.THREE)],
        [Card(Suit.SPADES, Rank.THREE)],
    ]
    prepared_round(engine, cards)
    assert use(engine, "P1", skill_id, {"target_player_id": "P2"}).accepted
    first = engine.build_player_view("P2").to_dict()
    second = engine.build_player_view("P2").to_dict()
    assert first["own_hand"] == second["own_hand"]
    assert first["hand_display_shuffled"] is True
    assert {tuple(item.items()) for item in first["own_hand"]} == {
        tuple(item.items()) for item in [
            {"suit": card.suit.value, "rank": card.rank.value}
            for card in cards[1]
        ]
    }

    assert play(engine, "P1", "lead-09", cards[0][0]).accepted
    assert engine.build_player_view("P2").to_dict()["legal_cards"]
    # A wrong card remains server-rejected even though the display is shuffled.
    illegal = Card(Suit.SPADES, Rank.ACE)
    rejected = play(engine, "P2", "wrong-09", illegal)
    assert not rejected.accepted
    assert rejected.error_code == "INVALID_CARD"


def test_skill_09_is_not_available_on_self_and_cleans_up_at_round_end():
    engine = make_engine()
    skill_id = hold(engine, 9, "P1")
    hands = [[Card(Suit.CLUBS, Rank.TWO)] for _ in engine.players]
    prepared_round(engine, hands)
    invalid = use(
        engine,
        "P1",
        skill_id,
        {"target_player_id": "P1"},
        request_id="invalid-09-self",
    )
    assert not invalid.accepted
    assert engine.skill_engine.pool.get(skill_id).location == SkillLocation.HELD
    assert use(
        engine,
        "P1",
        skill_id,
        {"target_player_id": "P2"},
        request_id="valid-09-target",
    ).accepted
    engine.skill_engine.end_round()
    assert engine.skill_engine.randomized_hand_players == set()
    assert engine.skill_engine.hand_display_orders == {}


@pytest.mark.parametrize("number", (4, 6, 9))
def test_disc_cancels_each_phase7a2_skill_before_its_effect_is_created(number):
    engine = make_engine(703 + number)
    disc_id = hold(engine, 17, "P1")
    skill_id = hold(engine, number, "P2")
    hands = [
        [Card(Suit.CLUBS, Rank.TWO)],
        [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
        [Card(Suit.HEARTS, Rank.TWO), Card(Suit.HEARTS, Rank.THREE)],
        [Card(Suit.SPADES, Rank.TWO), Card(Suit.SPADES, Rank.THREE)],
    ]
    prepared_round(engine, hands)
    assert use(engine, "P1", disc_id).accepted
    assert play(engine, "P1", f"disc-lead-{number}", hands[0][0]).accepted
    before = [list(player.hand.cards) for player in engine.players]
    parameters = {} if number == 4 else {"target_player_id": "P3"}
    assert use(engine, "P2", skill_id, parameters).accepted
    assert [list(player.hand.cards) for player in engine.players] == before
    assert engine.skill_engine.pool.get(skill_id).location == SkillLocation.POOL
    assert engine.skill_engine.pool.get(disc_id).location == SkillLocation.POOL
    assert engine.skill_engine.public_hand_exposures == {}
    assert engine.skill_engine.randomized_hand_players == set()
