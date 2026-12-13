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
from bridge_game.testing.bot_policy import BotPolicy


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
    return GameEngine(players, teams, random_source=random.Random(730), skills_enabled=True)


def hold(engine, number, player_id):
    instance = next(
        item for item in engine.skill_engine.pool.all_instances
        if item.skill_number == number and item.location == SkillLocation.POOL
    )
    engine.skill_engine.pool._move(instance.instance_id, SkillLocation.HELD, owner_player_id=player_id)
    return instance.instance_id


def prepared(engine, hands, strain=Strain.CLUBS):
    for player, cards in zip(engine.players, hands):
        player.hand.cards[:] = list(cards)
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
        f"use-{instance_id}-{engine.state_revision}",
        ActionType.USE_SKILL,
        {
            "window_id": engine.action_window,
            "instance_id": instance_id,
            "skill_parameters": parameters or {},
        },
    )


def skip_if_needed(engine, player_id, request_id):
    if engine.phase == GamePhase.BEFORE_PLAY:
        assert request(
            engine,
            player_id,
            request_id,
            ActionType.SKIP_SKILL,
            {"window_id": engine.action_window},
        ).accepted


def play(engine, player_id, request_id, card):
    skip_if_needed(engine, player_id, f"skip-{request_id}")
    return request(
        engine,
        player_id,
        request_id,
        ActionType.PLAY_CARD,
        {"card": {"suit": card.suit.value, "rank": card.rank.value}},
    )


def test_skill_12_uses_special_duel_comparison_and_keeps_all_four_cards():
    skill_id = None
    engine = make_engine()
    skill_id = hold(engine, 12, "P1")
    cards = [
        [Card(Suit.SPADES, Rank.ACE)],
        [Card(Suit.CLUBS, Rank.KING)],
        [Card(Suit.DIAMONDS, Rank.QUEEN)],
        [Card(Suit.HEARTS, Rank.ACE)],
    ]
    prepared(engine, cards, strain=Strain.CLUBS)

    assert use(engine, "P1", skill_id, {"target_player_id": "P3"}).accepted
    assert engine._trick_eligible_player_ids == {"P1", "P3"}
    duel_effect = next(
        effect for effect in engine.skill_engine.effects if effect.instance_id == skill_id
    )
    assert duel_effect.first_resolved is True
    assert engine.skill_engine.pool.get(skill_id).location == SkillLocation.ACTIVE
    assert play(engine, "P1", "duel-p1", cards[0][0]).accepted
    assert play(engine, "P2", "duel-p2", cards[1][0]).accepted
    assert play(engine, "P3", "duel-p3", cards[2][0]).accepted
    assert play(engine, "P4", "duel-p4", cards[3][0]).accepted

    trick = engine.current_round.completed_tricks[0]
    assert len(trick.plays) == 4
    assert trick.winner().player_id == "P1"
    assert engine.skill_engine.pool.get(skill_id).location == SkillLocation.POOL
    assert any(event.event_type == "SKILL_DUEL_ESTABLISHED" for event in engine._public_events)


def test_skill_12_rejects_played_or_self_target_without_consuming_card():
    engine = make_engine()
    skill_id = hold(engine, 12, "P1")
    cards = [[Card(suit, Rank.TWO)] for suit in Suit]
    prepared(engine, cards)
    assert not use(engine, "P1", skill_id, {"target_player_id": "P1"}).accepted
    assert engine.skill_engine.pool.get(skill_id).location == SkillLocation.HELD
    assert request(
        engine,
        "P1",
        "use-12-valid",
        ActionType.USE_SKILL,
        {
            "window_id": engine.action_window,
            "instance_id": skill_id,
            "skill_parameters": {"target_player_id": "P2"},
        },
    ).accepted
    assert play(engine, "P1", "played-target-lead", cards[0][0]).accepted
    # A new activation window cannot be opened for the same already resolved
    # card; the server keeps the successful public effect authoritative.
    assert engine._trick_eligible_player_ids == {"P1", "P2"}


def test_skill_22_matches_final_card_after_skill_20_replay():
    engine = make_engine()
    prediction_id = hold(engine, 22, "P1")
    replay_id = hold(engine, 20, "P1")
    cards = [
        [Card(Suit.CLUBS, Rank.ACE), Card(Suit.SPADES, Rank.TWO)],
        [Card(Suit.CLUBS, Rank.TWO), Card(Suit.SPADES, Rank.ACE), Card(Suit.SPADES, Rank.KING)],
        [Card(Suit.CLUBS, Rank.THREE), Card(Suit.SPADES, Rank.THREE)],
        [Card(Suit.CLUBS, Rank.FOUR), Card(Suit.SPADES, Rank.FOUR)],
    ]
    prepared(engine, cards)
    assert use(
        engine,
        "P1",
        prediction_id,
        {"target_player_id": "P2", "card": {"suit": "Spades", "rank": 13}},
    ).accepted
    for player_id, card in zip(("P1", "P2", "P3", "P4"), [row[0] for row in cards]):
        assert play(engine, player_id, f"first-{player_id}", card).accepted

    assert use(engine, "P1", replay_id, {"target_player_id": "P2"}).accepted
    assert play(engine, "P1", "second-lead", cards[0][1]).accepted
    assert play(engine, "P2", "withdraw-ace", cards[1][1]).accepted
    assert engine._pending_replay is not None
    assert request(
        engine,
        "P2",
        "replay-king",
        ActionType.REPLAY_CARD,
        {"card": {"suit": cards[1][2].suit.value, "rank": cards[1][2].rank.value}},
    ).accepted
    assert engine._pending_replay is None
    assert any(event.event_type == "SKILL_PREDICTION_HIT" for event in engine._public_events)
    assert "P2" not in engine._trick_eligible_player_ids
    assert engine.skill_engine.pool.get(prediction_id).location == SkillLocation.POOL


def test_bot_22_prediction_does_not_submit_flash_token_as_card():
    policy = BotPolicy(seed=220)
    action = policy.choose_action(
        {
            "player_id": "P1",
            "current_player_id": "P1",
            "current_phase": "player_turn",
            "action_window": "skill-use:r1:BEFORE_PLAY:w1",
            "skill_actions": ["USE_SKILL"],
            "skill_window": {
                "phase": "BEFORE_PLAY",
                "player_id": "P1",
                "allowed_skill_ids": ["skill-22"],
                "allowed_targets_22": [{"player_id": "P2"}],
            },
            "skill_hand": [{"instance_id": "skill-22", "skill_number": 22}],
            "own_hand": [{"token": "opaque-position-token", "legal": True}],
        }
    )
    assert action.parameters["skill_parameters"]["target_player_id"] == "P2"
    assert action.parameters["skill_parameters"]["card"] == {"suit": "Clubs", "rank": 14}


def test_skill_25_swaps_only_seats_at_next_trick_and_preserves_teams():
    engine = make_engine()
    swap_id = hold(engine, 25, "P1")
    cards = [
        [Card(Suit.CLUBS, Rank.ACE), Card(Suit.CLUBS, Rank.TWO)],
        [Card(Suit.CLUBS, Rank.TWO), Card(Suit.DIAMONDS, Rank.TWO)],
        [Card(Suit.CLUBS, Rank.THREE), Card(Suit.HEARTS, Rank.TWO)],
        [Card(Suit.CLUBS, Rank.FOUR), Card(Suit.SPADES, Rank.TWO)],
    ]
    prepared(engine, cards)
    before_teams = {player.player_id: engine.team_of(player.player_id).team_id for player in engine.players}
    before_hands = {player.player_id: tuple(player.hand.cards) for player in engine.players}
    assert use(engine, "P1", swap_id, {"target_player_id": "P2"}).accepted
    assert engine.seat_of("P1").value == "North"
    assert engine.seat_of("P2").value == "East"
    for player_id, card in zip(("P1", "P2", "P3", "P4"), [row[0] for row in cards]):
        assert play(engine, player_id, f"swap-{player_id}", card).accepted

    assert engine.seat_of("P1").value == "East"
    assert engine.seat_of("P2").value == "North"
    assert {player.player_id: engine.team_of(player.player_id).team_id for player in engine.players} == before_teams
    # The first card in every saved hand was committed to trick 1; the
    # remaining ownership, not the played cards, must be unchanged.
    assert {player.player_id: tuple(player.hand.cards) for player in engine.players} == {
        player_id: tuple(cards_[1:]) for player_id, cards_ in before_hands.items()
    }
    assert engine.skill_engine.pool.get(swap_id).location == SkillLocation.POOL


def test_skill_25_disc_cancellation_does_not_change_seats():
    engine = make_engine()
    disc_id = hold(engine, 17, "P2")
    swap_id = hold(engine, 25, "P1")
    cards = [[Card(suit, Rank.TWO), Card(suit, Rank.THREE)] for suit in Suit]
    prepared(engine, cards)
    assert use(engine, "P1", swap_id, {"target_player_id": "P2"}).accepted
    assert play(engine, "P1", "disc-P1", cards[0][0]).accepted
    assert use(engine, "P2", disc_id).accepted
    for player_id, card in zip(("P2", "P3", "P4"), [row[0] for row in cards[1:]]):
        assert play(engine, player_id, f"disc-{player_id}", card).accepted
    assert engine.seat_of("P1").value == "North"
    assert engine.seat_of("P2").value == "East"


def test_phase7c_registry_has_all_25_handlers_and_27_physical_cards():
    engine = make_engine()
    assert len(engine.skill_engine.pool.registry) == 25
    assert all(item.implemented for item in engine.skill_engine.pool.registry)
    assert engine.skill_engine.pool.total_count == 27
    assert sum(
        item.skill_number == 13 for item in engine.skill_engine.pool.all_instances
    ) == 3
