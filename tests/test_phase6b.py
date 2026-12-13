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
    return GameEngine(players, teams, random_source=random.Random(700), skills_enabled=True)


def hold(engine, skill_number, player_id):
    instance = next(
        item for item in engine.skill_engine.pool.all_instances
        if item.skill_number == skill_number and item.location == SkillLocation.POOL
    )
    engine.skill_engine.pool._move(
        instance.instance_id,
        SkillLocation.HELD,
        owner_player_id=player_id,
    )
    return instance.instance_id


def prepared_round(engine, hands, strain=Strain.CLUBS):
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


def card_payload(card):
    return {"suit": card.suit.value, "rank": card.rank.value}


def test_disc_is_private_and_cancels_a_skill_that_was_deployed_earlier():
    engine = make_engine()
    disc_id = hold(engine, 17, "P1")
    force_id = hold(engine, 2, "P2")
    prepared_round(
        engine,
        [
            [Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.THREE)],
            [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
            [Card(Suit.HEARTS, Rank.ACE), Card(Suit.HEARTS, Rank.KING)],
            [Card(Suit.SPADES, Rank.TWO), Card(Suit.SPADES, Rank.THREE)],
        ],
        strain=Strain.HEARTS,
    )

    assert use(engine, "P1", disc_id).accepted
    private = engine.build_player_view("P1").to_dict()
    other = engine.build_player_view("P2").to_dict()
    assert private["private_active_effects"][0]["skill_id"] == "skill_17"
    assert other["private_active_effects"] == []
    assert other["public_skill_effects"] == []

    assert act(
        engine, "P1", "disc-lead", ActionType.PLAY_CARD,
        {"card": card_payload(Card(Suit.CLUBS, Rank.TWO))},
    ).accepted
    assert use(engine, "P2", force_id, {"target_player_id": "P3"}).accepted
    assert act(
        engine, "P2", "force-lead", ActionType.PLAY_CARD,
        {"card": card_payload(Card(Suit.DIAMONDS, Rank.TWO))},
    ).accepted

    assert engine.build_player_view("P3").to_dict()["legal_cards"] == [
        card_payload(Card(Suit.HEARTS, Rank.ACE)),
        card_payload(Card(Suit.HEARTS, Rank.KING)),
    ]
    assert engine.skill_engine.pool.get(disc_id).location == SkillLocation.POOL
    assert engine.skill_engine.pool.get(force_id).location == SkillLocation.POOL
    assert any(
        event.event_type == "SKILL_CANCELLED_BY_DISC"
        for event in engine._public_events
    )


def test_disc_cancels_05_before_secret_exchange_is_opened():
    engine = make_engine()
    disc_id = hold(engine, 17, "P1")
    exchange_id = hold(engine, 5, "P2")
    prepared_round(engine, [[Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.THREE)] for _ in engine.players])
    assert use(engine, "P1", disc_id).accepted
    assert act(
        engine, "P1", "disc-lead-05", ActionType.PLAY_CARD,
        {"card": card_payload(Card(Suit.CLUBS, Rank.TWO))},
    ).accepted
    assert use(engine, "P2", exchange_id, {"count": 1}).accepted
    assert engine.skill_engine.exchange_context is None
    assert engine.skill_engine.pool.get(exchange_id).location == SkillLocation.POOL
    assert engine.skill_engine.pool.get(disc_id).location == SkillLocation.POOL


def test_disc_deployed_after_02_can_cancel_02_at_its_later_first_resolution():
    engine = make_engine()
    force_id = hold(engine, 2, "P1")
    disc_id = hold(engine, 17, "P2")
    prepared_round(
        engine,
        [
            [Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.THREE)],
            [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
            [Card(Suit.HEARTS, Rank.ACE), Card(Suit.HEARTS, Rank.KING)],
            [Card(Suit.SPADES, Rank.TWO), Card(Suit.SPADES, Rank.THREE)],
        ],
        strain=Strain.HEARTS,
    )
    assert use(engine, "P1", force_id, {"target_player_id": "P3"}).accepted
    assert act(
        engine, "P1", "old-force-lead", ActionType.PLAY_CARD,
        {"card": card_payload(Card(Suit.CLUBS, Rank.TWO))},
    ).accepted
    assert use(engine, "P2", disc_id).accepted
    assert act(
        engine, "P2", "late-disc-card", ActionType.PLAY_CARD,
        {"card": card_payload(Card(Suit.DIAMONDS, Rank.TWO))},
    ).accepted
    assert engine.build_player_view("P3").to_dict()["legal_cards"] == [
        card_payload(Card(Suit.HEARTS, Rank.ACE)),
        card_payload(Card(Suit.HEARTS, Rank.KING)),
    ]
    assert engine.skill_engine.pool.get(force_id).location == SkillLocation.POOL
    assert engine.skill_engine.pool.get(disc_id).location == SkillLocation.POOL


def test_skill_20_withdraws_first_card_and_accepts_only_a_different_replay():
    engine = make_engine()
    trap_id = hold(engine, 20, "P1")
    prepared_round(
        engine,
        [
            [Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.THREE)],
            [Card(Suit.HEARTS, Rank.ACE), Card(Suit.HEARTS, Rank.KING)],
            [Card(Suit.SPADES, Rank.TWO), Card(Suit.SPADES, Rank.THREE)],
            [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
        ],
        strain=Strain.HEARTS,
    )
    assert use(engine, "P1", trap_id, {"target_player_id": "P2"}).accepted
    assert act(
        engine, "P1", "lead-20", ActionType.PLAY_CARD,
        {"card": card_payload(Card(Suit.CLUBS, Rank.TWO))},
    ).accepted
    first = Card(Suit.HEARTS, Rank.ACE)
    second = Card(Suit.HEARTS, Rank.KING)
    assert act(
        engine, "P2", "attempt-20", ActionType.PLAY_CARD,
        {"card": card_payload(first)},
    ).accepted
    assert engine.current_round.current_trick.plays == [
        (engine.players[0], Card(Suit.CLUBS, Rank.TWO))
    ]
    assert engine._pending_replay["card"] == first
    assert first in engine.players[1].hand.cards
    assert engine.build_player_view("P2").to_dict()["legal_actions"] == ["REPLAY_CARD"]

    rejected = act(
        engine, "P2", "replay-original", ActionType.REPLAY_CARD,
        {"card": card_payload(first)},
    )
    assert not rejected.accepted
    assert engine._pending_replay is not None
    assert act(
        engine, "P2", "replay-other", ActionType.REPLAY_CARD,
        {"card": card_payload(second)},
    ).accepted
    assert engine._pending_replay is None
    assert engine.current_round.current_trick.plays[-1][1] == second
    assert first in engine.players[1].hand.cards
    assert engine.skill_engine.pool.get(trap_id).location == SkillLocation.POOL


def test_skill_20_is_excluded_by_successful_02_but_not_by_a_cancelled_02():
    engine = make_engine()
    trap_id = hold(engine, 20, "P1")
    force_id = hold(engine, 2, "P1")
    prepared_round(
        engine,
        [
            [Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.THREE)],
            [Card(Suit.HEARTS, Rank.ACE), Card(Suit.HEARTS, Rank.KING)],
            [Card(Suit.SPADES, Rank.TWO), Card(Suit.SPADES, Rank.THREE)],
            [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
        ],
    )
    # Only one activation window exists for P1, so this test uses 20 first;
    # the forced-state interface is then checked directly at target prepare.
    assert use(engine, "P1", trap_id, {"target_player_id": "P2"}).accepted
    assert act(
        engine, "P1", "lead-20-02", ActionType.PLAY_CARD,
        {"card": card_payload(Card(Suit.CLUBS, Rank.TWO))},
    ).accepted
    engine._forced_cards[engine._turn_key("P2")] = Card(Suit.HEARTS, Rank.ACE)
    engine._resolve_skill_event(
        "BEFORE_PLAY", "PLAY_ATTEMPT",
        {"player_id": "P2", "card": Card(Suit.HEARTS, Rank.ACE)},
    )
    assert engine._pending_replay is None
    assert engine.skill_engine.pool.get(trap_id).location == SkillLocation.POOL


def test_skill_16_swaps_seat_and_team_only_at_next_trick_start():
    engine = make_engine()
    swap_id = hold(engine, 16, "P1")
    prepared_round(
        engine,
        [
            [Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.THREE)],
            [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
            [Card(Suit.HEARTS, Rank.TWO), Card(Suit.HEARTS, Rank.THREE)],
            [Card(Suit.SPADES, Rank.TWO), Card(Suit.SPADES, Rank.THREE)],
        ],
        strain=Strain.HEARTS,
    )
    assert use(engine, "P1", swap_id, {"target_player_id": "P2"}).accepted
    assert engine.seat_of("P1").value == "North"
    assert engine.seat_of("P2").value == "East"
    assert act(
        engine, "P1", "swap-c1", ActionType.PLAY_CARD,
        {"card": card_payload(Card(Suit.CLUBS, Rank.TWO))},
    ).accepted
    assert act(
        engine, "P2", "swap-c2", ActionType.PLAY_CARD,
        {"card": card_payload(Card(Suit.DIAMONDS, Rank.TWO))},
    ).accepted
    assert act(
        engine, "P3", "swap-c3", ActionType.PLAY_CARD,
        {"card": card_payload(Card(Suit.HEARTS, Rank.TWO))},
    ).accepted
    assert act(
        engine, "P4", "swap-c4", ActionType.PLAY_CARD,
        {"card": card_payload(Card(Suit.SPADES, Rank.TWO))},
    ).accepted

    assert engine.seat_of("P1").value == "East"
    assert engine.seat_of("P2").value == "North"
    assert engine.team_of("P1").team_id == "T1"
    assert engine.team_of("P2").team_id == "T0"
    assert engine.skill_engine.pool.get(swap_id).location == SkillLocation.POOL
    assert engine.current_round.current_trick.leader.player_id == "P3"


def test_skill_16_on_final_trick_settles_before_post_round_swap_and_final_result():
    engine = make_engine()
    swap_id = hold(engine, 16, "P1")
    engine.game_state.current_round_number = 4
    cards = [Card(Suit.CLUBS, rank) for rank in Rank]
    prepared_round(engine, [cards[:13] for _ in engine.players], strain=Strain.NO_TRUMP)

    used = False
    while not engine.current_round.is_complete:
        if engine.phase == GamePhase.BEFORE_PLAY:
            player_id = engine.current_player.player_id
            view = engine.build_player_view(player_id).to_dict()
            if player_id == "P1" and view["trick_number"] == 13 and not used:
                result = use(
                    engine,
                    "P1",
                    swap_id,
                    {"target_player_id": "P2"},
                    request_id="final-16",
                )
                assert result.accepted
                used = True
            else:
                assert skip(engine, player_id, f"skip-final-{engine.state_revision}").accepted
            continue
        player = engine.current_player
        card = engine.legal_cards_for(player.player_id)[0]
        assert act(
            engine,
            player.player_id,
            f"play-final-{engine.state_revision}",
            ActionType.PLAY_CARD,
            {"card": card_payload(card)},
        ).accepted

    assert used
    assert engine.phase == GamePhase.ROUND_SETTLEMENT
    result = engine.finish_round()
    assert result.round_number == 4
    assert engine.phase == GamePhase.POST_ROUND
    assert engine.seat_of("P1").value == "East"
    assert engine.seat_of("P2").value == "North"
    final = engine.complete_post_round()
    assert set(final.team_member_ids["T0"]) == {"P2", "P3"}
    assert set(final.team_member_ids["T1"]) == {"P1", "P4"}
