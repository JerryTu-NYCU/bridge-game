import random

import pytest

from bridge_game.cards.card import Card, Rank, Suit
from bridge_game.game.actions import ActionRequest, ActionType
from bridge_game.game.bid import Bid, Strain
from bridge_game.game.bidding_result import BiddingResult
from bridge_game.game.engine import GameEngine, GamePhase
from bridge_game.game.round import Round
from bridge_game.game.round_result import create_round_result
from bridge_game.game.contract_assignment import assign_contract_to_teams
from bridge_game.players.player import Player
from bridge_game.players.team import Team
from bridge_game.skills.effects import ScoreModifier
from bridge_game.skills.instance import SkillLocation
from bridge_game.skills.pool import SkillPool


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
    return GameEngine(players, teams, random_source=random.Random(600), skills_enabled=True)


def prepared_round(engine, hands, strain=Strain.HEARTS, bidder_id="P1"):
    for player, cards in zip(engine.players, hands):
        player.hand.cards[:] = list(cards)
    round_ = Round(engine.players, leader_index=0)
    round_.set_bidding_result(BiddingResult(Bid(1, strain), bidder_id))
    engine.skill_engine.round_number = 1
    engine.start_prepared_round(round_)
    return round_


def hold(engine, instance_id, player_id):
    instance = engine.skill_engine.pool.get(instance_id)
    engine.skill_engine.pool._move(instance_id, SkillLocation.HELD, owner_player_id=player_id)
    return instance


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


def test_skill_13_uses_one_card_and_applies_player_id_score_modifier():
    engine = make_engine()
    hold(engine, "skill_13_1", "P1")
    hold(engine, "skill_13_2", "P1")
    prepared_round(engine, [[Card(Suit.CLUBS, Rank.ACE)] for _ in engine.players])

    assert engine.phase == GamePhase.POST_BIDDING
    view = engine.build_player_view("P1").to_dict()
    assert {"skill_13_1", "skill_13_2"} == set(view["skill_window"]["allowed_skill_ids"])
    result = action(
        engine,
        "P1",
        "use-13",
        ActionType.USE_SKILL,
        {
            "window_id": view["action_window"],
            "instance_id": "skill_13_1",
            "skill_parameters": {},
        },
    )

    assert result.accepted
    assert engine.phase == GamePhase.PLAYER_TURN
    assert len(engine.skill_engine.score_modifiers) == 1
    assert engine.skill_engine.score_modifiers[0].owner_player_id == "P1"
    assert engine.skill_engine.pool.get("skill_13_1").location == SkillLocation.ACTIVE
    assert engine.skill_engine.pool.get("skill_13_2").location == SkillLocation.HELD
    assert engine.build_player_view("P1").to_dict()["personal_round_multiplier"] == "1.25"
    assert engine.build_player_view("P2").to_dict()["personal_round_multiplier"] == "1"


def test_skill_13_half_up_rounding_and_no_previous_round_score_multiplication():
    assert engine_score({"P1": 120}, "P1") == 150
    assert engine_score({"P1": 150}, "P1") == 188
    assert engine_score({"P1": 0}, "P1") == 0
    assert engine_score({"P1": 120}, "P2") == 120


def test_phase5_candidate_draw_avoids_duplicate_13_in_one_player_offer():
    for seed in range(100):
        pool = SkillPool(random_source=random.Random(seed))
        pool.reserve_reward(1)
        offers = pool.draw_candidates(("P1", "P2", "P3", "P4"))
        assert all(
            sum(pool.get(instance_id).skill_number == 13 for instance_id in instance_ids) <= 1
            for instance_ids in offers.values()
        )


def test_phase5_reward_is_unowned_until_contract_settlement():
    pool = SkillPool(random_source=random.Random(601))
    reward_id = pool.reserve_reward(1)
    reward = pool.get(reward_id)
    assert reward.location == SkillLocation.REWARD
    assert reward.owner_player_id is None
    pool.return_rewards()
    assert pool.get(reward_id).location == SkillLocation.POOL


def engine_score(scores, owner):
    from bridge_game.skills.effects import apply_score_modifiers

    return apply_score_modifiers(
        scores,
        [ScoreModifier("round-13", owner, multiplier="1.25")],
    )["P1"]


def test_score_modifier_is_applied_only_to_round_result():
    engine = make_engine()
    hands = [[Card(Suit.CLUBS, Rank.ACE) for _ in range(13)] for _ in engine.players]
    for player, cards in zip(engine.players, hands):
        player.hand.cards[:] = cards
    round_ = Round(engine.players, leader_index=0)
    round_.set_bidding_result(BiddingResult(Bid(1, Strain.CLUBS), "P1"))
    for _ in range(13):
        for player in engine.players:
            round_.play_card(player, player.hand.cards[0])
    assignment = assign_contract_to_teams(round_.bidding_result, engine.players, engine.teams)
    base = create_round_result(round_, 1, assignment, cumulative_scores={"P1": 300}, score_modifiers=())
    modified = create_round_result(
        round_,
        1,
        assignment,
        cumulative_scores={"P1": 300},
        score_modifiers=[ScoreModifier("13", "P1", multiplier="1.25")],
    )
    assert base.cumulative_scores_before_round["P1"] == 300
    from decimal import Decimal, ROUND_HALF_UP

    expected = int(
        (Decimal(base.player_round_scores["P1"]) * Decimal("1.25")).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    assert modified.player_round_scores["P1"] == expected


def test_skill_07_grants_private_completed_trick_history_only_to_owner():
    engine = make_engine()
    hold(engine, "skill_07_1", "P1")
    cards = [
        [Card(Suit.CLUBS, Rank.ACE), Card(Suit.CLUBS, Rank.KING)],
        [Card(Suit.CLUBS, Rank.QUEEN), Card(Suit.CLUBS, Rank.JACK)],
        [Card(Suit.CLUBS, Rank.TEN), Card(Suit.CLUBS, Rank.NINE)],
        [Card(Suit.CLUBS, Rank.EIGHT), Card(Suit.CLUBS, Rank.SEVEN)],
    ]
    prepared_round(engine, cards)
    first_window = engine.action_window
    assert action(
        engine,
        "P1",
        "skip-first-07",
        ActionType.SKIP_SKILL,
        {"window_id": first_window},
    ).accepted
    for index, player in enumerate(("P1", "P2", "P3", "P4"), 1):
        assert action(
            engine,
            player,
            f"play-first-{index}",
            ActionType.PLAY_CARD,
            {"card": {"suit": "Clubs", "rank": (16 - 2 * index)}},
        ).accepted
    assert len(engine.current_round.completed_tricks) == 1
    view = engine.build_player_view("P1").to_dict()
    assert view["skill_window"]["phase"] == "BEFORE_PLAY"
    assert action(
        engine,
        "P1",
        "use-07",
        ActionType.USE_SKILL,
        {
            "window_id": view["action_window"],
            "instance_id": "skill_07_1",
            "skill_parameters": {},
        },
    ).accepted
    owner_view = engine.build_player_view("P1").to_dict()
    other_view = engine.build_player_view("P2").to_dict()
    assert len(owner_view["private_trick_history"]) == 1
    assert len(owner_view["private_trick_history"][0]["plays"]) == 4
    assert other_view["private_trick_history"] == []
    assert engine.skill_engine.pool.get("skill_07_1").location == SkillLocation.ACTIVE
    engine.skill_engine.end_round()
    assert engine.build_player_view("P1").to_dict()["private_trick_history"] == []
    assert engine.skill_engine.pool.get("skill_07_1").location == SkillLocation.POOL


def test_skill_05_waits_for_all_players_then_rotates_cards_atomically():
    engine = make_engine()
    hold(engine, "skill_05_1", "P1")
    cards = [
        [Card(Suit.CLUBS, Rank.ACE), Card(Suit.CLUBS, Rank.TWO)],
        [Card(Suit.DIAMONDS, Rank.ACE), Card(Suit.DIAMONDS, Rank.TWO)],
        [Card(Suit.HEARTS, Rank.ACE), Card(Suit.HEARTS, Rank.TWO)],
        [Card(Suit.SPADES, Rank.ACE), Card(Suit.SPADES, Rank.TWO)],
    ]
    prepared_round(engine, cards)
    view = engine.build_player_view("P1").to_dict()
    assert action(
        engine,
        "P1",
        "use-05",
        ActionType.USE_SKILL,
        {
            "window_id": view["action_window"],
            "instance_id": "skill_05_1",
            "skill_parameters": {"count": 1},
        },
    ).accepted
    exchange_window = engine.action_window
    selected = {
        player.player_id: player.hand.cards[0]
        for player in engine.players
    }
    for index, player in enumerate(engine.players[:3]):
        result = action(
            engine,
            player.player_id,
            f"exchange-{index}",
            ActionType.SUBMIT_SECRET_CHOICE,
            {
                "window_id": exchange_window,
                "cards": [{"suit": selected[player.player_id].suit.value, "rank": selected[player.player_id].rank.value}],
            },
        )
        assert result.accepted
        assert engine.skill_engine.exchange_context is not None
        assert engine.players[0].hand.cards[0] == selected["P1"]
    result = action(
        engine,
        "P4",
        "exchange-3",
        ActionType.SUBMIT_SECRET_CHOICE,
        {
            "window_id": exchange_window,
            "cards": [{"suit": selected["P4"].suit.value, "rank": selected["P4"].rank.value}],
        },
    )
    assert result.accepted
    assert engine.skill_engine.exchange_context is None
    assert selected["P4"] in engine.players[0].hand.cards
    assert selected["P1"] in engine.players[1].hand.cards
    assert selected["P2"] in engine.players[2].hand.cards
    assert selected["P3"] in engine.players[3].hand.cards
    assert engine.phase == GamePhase.PLAYER_TURN
    assert engine.current_player.player_id == "P1"
    assert engine.skill_engine.pool.assert_conservation()


def test_skill_05_rejects_invalid_count_without_consuming_card():
    engine = make_engine()
    hold(engine, "skill_05_1", "P1")
    prepared_round(engine, [[Card(Suit.CLUBS, Rank.ACE)] for _ in engine.players])
    view = engine.build_player_view("P1").to_dict()
    result = action(
        engine,
        "P1",
        "bad-count",
        ActionType.USE_SKILL,
        {
            "window_id": view["action_window"],
            "instance_id": "skill_05_1",
            "skill_parameters": {"count": 4},
        },
    )
    assert not result.accepted
    assert engine.skill_engine.pool.get("skill_05_1").location == SkillLocation.HELD
    assert engine.phase == GamePhase.BEFORE_PLAY


@pytest.mark.parametrize("count", (2, 3))
def test_skill_05_supports_two_and_three_card_atomic_exchange(count):
    engine = make_engine()
    hold(engine, "skill_05_1", "P1")
    hands = [
        [Card(Suit.CLUBS, Rank.ACE), Card(Suit.CLUBS, Rank.KING), Card(Suit.CLUBS, Rank.QUEEN)],
        [Card(Suit.DIAMONDS, Rank.ACE), Card(Suit.DIAMONDS, Rank.KING), Card(Suit.DIAMONDS, Rank.QUEEN)],
        [Card(Suit.HEARTS, Rank.ACE), Card(Suit.HEARTS, Rank.KING), Card(Suit.HEARTS, Rank.QUEEN)],
        [Card(Suit.SPADES, Rank.ACE), Card(Suit.SPADES, Rank.KING), Card(Suit.SPADES, Rank.QUEEN)],
    ]
    prepared_round(engine, hands)
    view = engine.build_player_view("P1").to_dict()
    assert action(
        engine,
        "P1",
        f"use-05-{count}",
        ActionType.USE_SKILL,
        {
            "window_id": view["action_window"],
            "instance_id": "skill_05_1",
            "skill_parameters": {"count": count},
        },
    ).accepted
    window_id = engine.action_window
    submitted = {player.player_id: tuple(player.hand.cards[:count]) for player in engine.players}
    for index, player in enumerate(engine.players):
        assert action(
            engine,
            player.player_id,
            f"submit-05-{count}-{index}",
            ActionType.SUBMIT_SECRET_CHOICE,
            {
                "window_id": window_id,
                "cards": [
                    {"suit": card.suit.value, "rank": card.rank.value}
                    for card in submitted[player.player_id]
                ],
            },
        ).accepted
    assert engine.phase == GamePhase.PLAYER_TURN
    assert all(len(player.hand) == 3 for player in engine.players)


def test_skill_02_recomputes_latest_hand_and_server_rejects_other_cards():
    engine = make_engine()
    hold(engine, "skill_02_1", "P1")
    prepared_round(
        engine,
        [
            [Card(Suit.CLUBS, Rank.TWO)],
            [Card(Suit.HEARTS, Rank.ACE), Card(Suit.HEARTS, Rank.EIGHT)],
            [Card(Suit.CLUBS, Rank.THREE)],
            [Card(Suit.CLUBS, Rank.FOUR)],
        ],
    )
    view = engine.build_player_view("P1").to_dict()
    assert action(
        engine,
        "P1",
        "use-02",
        ActionType.USE_SKILL,
        {
            "window_id": view["action_window"],
            "instance_id": "skill_02_1",
            "skill_parameters": {"target_player_id": "P2"},
        },
    ).accepted
    assert action(
        engine,
        "P1",
        "lead",
        ActionType.PLAY_CARD,
        {"card": {"suit": "Clubs", "rank": 2}},
    ).accepted
    target_view = engine.build_player_view("P2").to_dict()
    assert target_view["legal_cards"] == [{"suit": "Hearts", "rank": 14}]
    rejected = action(
        engine,
        "P2",
        "wrong-forced-card",
        ActionType.PLAY_CARD,
        {"card": {"suit": "Hearts", "rank": 8}},
    )
    assert not rejected.accepted
    assert rejected.error_code == "INVALID_CARD"
    assert action(
        engine,
        "P2",
        "forced-card",
        ActionType.PLAY_CARD,
        {"card": {"suit": "Hearts", "rank": 14}},
    ).accepted


def test_skill_02_no_trump_without_lead_suit_naturally_expires():
    engine = make_engine()
    hold(engine, "skill_02_1", "P1")
    prepared_round(
        engine,
        [
            [Card(Suit.CLUBS, Rank.TWO)],
            [Card(Suit.HEARTS, Rank.ACE)],
            [Card(Suit.DIAMONDS, Rank.THREE)],
            [Card(Suit.SPADES, Rank.FOUR)],
        ],
        strain=Strain.NO_TRUMP,
    )
    view = engine.build_player_view("P1").to_dict()
    assert action(
        engine,
        "P1",
        "use-02-nt",
        ActionType.USE_SKILL,
        {
            "window_id": view["action_window"],
            "instance_id": "skill_02_1",
            "skill_parameters": {"target_player_id": "P2"},
        },
    ).accepted
    action(engine, "P1", "lead-nt", ActionType.PLAY_CARD, {"card": {"suit": "Clubs", "rank": 2}})
    assert engine.build_player_view("P2").to_dict()["legal_cards"] == [
        {"suit": "Hearts", "rank": 14}
    ]
    assert not engine.skill_engine.pool.active_ids()


def test_phase6a_player_view_does_not_expose_other_skill_hand_or_exchange_choices():
    engine = make_engine()
    hold(engine, "skill_05_1", "P1")
    prepared_round(
        engine,
        [
            [Card(Suit.CLUBS, Rank.ACE)],
            [Card(Suit.DIAMONDS, Rank.ACE)],
            [Card(Suit.HEARTS, Rank.ACE)],
            [Card(Suit.SPADES, Rank.ACE)],
        ],
    )
    view = engine.build_player_view("P1").to_dict()
    action(
        engine,
        "P1",
        "use-05-private",
        ActionType.USE_SKILL,
        {
            "window_id": view["action_window"],
            "instance_id": "skill_05_1",
            "skill_parameters": {"count": 1},
        },
    )
    p2 = engine.build_player_view("P2").to_dict()
    p1 = engine.build_player_view("P1").to_dict()
    assert p1["skill_window"]["allowed_cards"] != p2["skill_window"]["allowed_cards"]
    assert "submissions" not in p1["skill_window"]
    assert "submissions" not in p2["skill_window"]
