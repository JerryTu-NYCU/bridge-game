import random

from bridge_game.cards.card import Card, Rank, Suit
from bridge_game.game.actions import ActionRequest, ActionType
from bridge_game.game.bid import Bid, Strain
from bridge_game.game.bidding_result import BiddingResult
from bridge_game.game.engine import GameEngine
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
    return GameEngine(players, teams, random_source=random.Random(710), skills_enabled=True)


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


def play(engine, player_id, request_id, card):
    if engine.phase.value == "before_play" and engine.current_player.player_id == player_id:
        window = engine.action_window
        if window is not None:
            skipped = action(
                engine,
                player_id,
                f"skip-before-{request_id}",
                ActionType.SKIP_SKILL,
                {"window_id": window},
            )
            assert skipped.accepted
    return action(
        engine,
        player_id,
        request_id,
        ActionType.PLAY_CARD,
        {"card": {"suit": card.suit.value, "rank": card.rank.value}},
    )


def test_skill_14_changes_only_the_next_trick_actual_trump():
    engine = make_engine()
    skill_id = hold(engine, 14, "P1")
    cards = [
        [Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.THREE)],
        [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
        [Card(Suit.HEARTS, Rank.TWO), Card(Suit.HEARTS, Rank.THREE)],
        [Card(Suit.SPADES, Rank.TWO), Card(Suit.SPADES, Rank.THREE)],
    ]
    prepared(engine, cards)
    assert use(engine, "P1", skill_id, {"trump": "hearts"}).accepted
    for player, card in zip(("P1", "P2", "P3", "P4"), [row[0] for row in cards]):
        assert play(engine, player, f"first-{player}", card).accepted
    assert engine.current_round.trump == Suit.CLUBS
    assert engine.current_round.current_trick.trump == Suit.HEARTS
    assert engine.current_round.current_trick.leader.player_id == "P1"
    for player, card in zip(("P1", "P2", "P3", "P4"), [row[1] for row in cards]):
        assert play(engine, player, f"second-{player}", card).accepted
    assert engine.current_round.current_trick.trump == Suit.CLUBS
    assert engine.skill_engine.pool.get(skill_id).location == SkillLocation.POOL


def test_skill_14_accepts_no_trump_and_does_not_change_contract():
    engine = make_engine()
    skill_id = hold(engine, 14, "P1")
    cards = [[Card(suit, Rank.TWO), Card(suit, Rank.THREE)] for suit in Suit]
    prepared(engine, cards, strain=Strain.NO_TRUMP)
    assert use(engine, "P1", skill_id, {"trump": "no_trump"}).accepted
    for player, card in zip(("P1", "P2", "P3", "P4"), [row[0] for row in cards]):
        assert play(engine, player, f"nt-{player}", card).accepted
    assert engine.current_round.trump is None
    assert engine.current_round.current_trick.trump is None


def test_skill_19_uses_fixed_player_id_for_two_consecutive_wins():
    engine = make_engine()
    skill_id = hold(engine, 19, "P1")
    cards = [
        [Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.THREE)],
        [Card(Suit.CLUBS, Rank.ACE), Card(Suit.CLUBS, Rank.KING)],
        [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
        [Card(Suit.HEARTS, Rank.TWO), Card(Suit.HEARTS, Rank.THREE)],
    ]
    prepared(engine, cards)
    assert use(engine, "P1", skill_id).accepted
    first = [row[0] for row in cards]
    for player, card in zip(("P1", "P2", "P3", "P4"), first):
        assert play(engine, player, f"first-{player}", card).accepted
    second = [row[1] for row in cards]
    # P2 wins this trick again; the next trick must start at P1.
    for player, card in zip(("P2", "P3", "P4", "P1"), second[1:] + second[:1]):
        assert play(engine, player, f"second-{player}", card).accepted
    assert engine.current_round.current_trick.leader.player_id == "P1"
    assert engine.skill_engine.pool.get(skill_id).location == SkillLocation.POOL


def test_skill_21_restricts_server_legal_cards_of_next_trick_leader():
    engine = make_engine()
    skill_id = hold(engine, 21, "P1")
    hearts = Card(Suit.HEARTS, Rank.THREE)
    spades = Card(Suit.SPADES, Rank.FOUR)
    cards = [
        [Card(Suit.CLUBS, Rank.TWO), hearts, spades],
        [Card(Suit.DIAMONDS, Rank.TWO)],
        [Card(Suit.HEARTS, Rank.TWO)],
        [Card(Suit.SPADES, Rank.TWO)],
    ]
    prepared(engine, cards)
    assert use(engine, "P1", skill_id, {"suit": "hearts"}).accepted
    for player, card in zip(("P1", "P2", "P3", "P4"), [row[0] for row in cards]):
        assert play(engine, player, f"lead-{player}", card).accepted
    assert engine.legal_cards_for("P1") == (hearts,)
    rejected = play(engine, "P1", "wrong-lead", spades)
    assert not rejected.accepted
    assert "specified lead suit" in rejected.error_message
    assert play(engine, "P1", "right-lead", hearts).accepted


def test_skill_21_rejects_nt_without_consuming_the_card():
    engine = make_engine()
    skill_id = hold(engine, 21, "P1")
    prepared(engine, [[Card(suit, Rank.TWO)] for suit in Suit])
    result = use(engine, "P1", skill_id, {"suit": "no_trump"})
    assert not result.accepted
    assert engine.skill_engine.pool.get(skill_id).location == SkillLocation.HELD


def test_skill_14_uses_actual_trump_for_skill_02_on_the_next_trick():
    engine = make_engine()
    trump_id = hold(engine, 14, "P1")
    force_id = hold(engine, 2, "P2")
    cards = [
        [Card(Suit.CLUBS, Rank.TWO), Card(Suit.DIAMONDS, Rank.TWO)],
        [Card(Suit.CLUBS, Rank.THREE), Card(Suit.SPADES, Rank.TWO)],
        [Card(Suit.HEARTS, Rank.ACE), Card(Suit.HEARTS, Rank.KING)],
        [Card(Suit.SPADES, Rank.THREE), Card(Suit.DIAMONDS, Rank.THREE)],
    ]
    prepared(engine, cards)
    assert use(engine, "P1", trump_id, {"trump": "hearts"}).accepted
    for player, card in zip(("P1", "P2", "P3", "P4"), [row[0] for row in cards]):
        assert play(engine, player, f"trump-first-{player}", card).accepted
    assert engine.current_round.current_trick.trump == Suit.HEARTS
    # P2 won the first club trick and leads a spade; P2 deploys 02 and
    # targets P3, who has no spades but has two hearts.  The temporary heart
    # trump must be used.
    assert use(engine, "P2", force_id, {"target_player_id": "P3"}).accepted
    assert play(engine, "P2", "trump-next-lead", cards[1][1]).accepted
    assert engine.legal_cards_for("P3") == (cards[2][1],)


def test_new_trap_parameters_are_private_until_effect_resolves():
    engine = make_engine()
    skill_id = hold(engine, 14, "P1")
    prepared(engine, [[Card(suit, Rank.TWO)] for suit in Suit])
    assert use(engine, "P1", skill_id, {"trump": "spades"}).accepted
    own = engine.build_player_view("P1", include_events=True).to_dict()
    other = engine.build_player_view("P2", include_events=True).to_dict()
    assert own["private_active_effects"][0]["parameters"]["trump"] == "spades"
    assert other["private_active_effects"] == []
    assert all(
        event.get("payload", {}).get("actual_trump") != "Spades"
        for event in other["public_events"]
    )


def test_disc_cancels_14_19_and_21_only_at_their_real_resolution():
    for number, parameters in ((14, {"trump": "hearts"}), (19, {}), (21, {"suit": "hearts"})):
        engine = make_engine()
        target_id = hold(engine, number, "P2")
        disc_id = hold(engine, 17, "P1")
        hands = [[Card(suit, Rank.TWO), Card(suit, Rank.THREE)] for suit in Suit]
        prepared(engine, hands)
        assert use(engine, "P1", disc_id).accepted
        assert play(engine, "P1", f"disc-first-{number}", hands[0][0]).accepted
        assert use(engine, "P2", target_id, parameters).accepted
        # Deployment itself is private and must not consume either card.
        assert engine.skill_engine.pool.get(target_id).location == SkillLocation.ACTIVE
        if number == 14:
            assert play(engine, "P2", f"disc-14-p2", hands[1][0]).accepted
            assert play(engine, "P3", f"disc-14-p3", hands[2][0]).accepted
            assert play(engine, "P4", f"disc-14-p4", hands[3][0]).accepted
            assert engine.skill_engine.pool.get(target_id).location == SkillLocation.POOL
            assert engine.skill_engine.pool.get(disc_id).location == SkillLocation.POOL


def test_disc_cancels_19_when_the_second_consecutive_win_opens_next_lead():
    engine = make_engine()
    disc_id = hold(engine, 17, "P1")
    trap_id = hold(engine, 19, "P3")
    cards = [
        [Card(Suit.CLUBS, Rank.TWO), Card(Suit.CLUBS, Rank.THREE)],
        [Card(Suit.CLUBS, Rank.ACE), Card(Suit.CLUBS, Rank.KING)],
        [Card(Suit.DIAMONDS, Rank.TWO), Card(Suit.DIAMONDS, Rank.THREE)],
        [Card(Suit.HEARTS, Rank.TWO), Card(Suit.HEARTS, Rank.THREE)],
    ]
    prepared(engine, cards)
    assert use(engine, "P1", disc_id).accepted
    assert play(engine, "P1", "disc-19-first-p1", cards[0][0]).accepted
    assert play(engine, "P2", "disc-19-first-P2", cards[1][0]).accepted
    assert use(engine, "P3", trap_id).accepted
    assert play(engine, "P3", "disc-19-first-P3", cards[2][0]).accepted
    assert play(engine, "P4", "disc-19-first-P4", cards[3][0]).accepted
    for player, card in (("P2", cards[1][1]), ("P3", cards[2][1]), ("P4", cards[3][1]), ("P1", cards[0][1])):
        assert play(engine, player, f"disc-19-second-{player}", card).accepted
    assert engine.skill_engine.pool.get(trap_id).location == SkillLocation.POOL
    assert engine.skill_engine.pool.get(disc_id).location == SkillLocation.POOL
    assert engine.current_round.current_trick.leader.player_id == "P2"


def test_disc_cancels_21_before_a_lead_suit_restriction_is_created():
    engine = make_engine()
    disc_id = hold(engine, 17, "P1")
    trap_id = hold(engine, 21, "P2")
    heart = Card(Suit.HEARTS, Rank.FOUR)
    spade = Card(Suit.SPADES, Rank.FOUR)
    cards = [
        [Card(Suit.CLUBS, Rank.TWO)],
        [Card(Suit.CLUBS, Rank.ACE), heart, spade],
        [Card(Suit.DIAMONDS, Rank.TWO)],
        [Card(Suit.SPADES, Rank.TWO)],
    ]
    prepared(engine, cards)
    assert use(engine, "P1", disc_id).accepted
    assert play(engine, "P1", "disc-21-p1", cards[0][0]).accepted
    assert use(engine, "P2", trap_id, {"suit": "hearts"}).accepted
    assert play(engine, "P2", "disc-21-p2", cards[1][0]).accepted
    assert play(engine, "P3", "disc-21-p3", cards[2][0]).accepted
    assert play(engine, "P4", "disc-21-p4", cards[3][0]).accepted
    assert engine.skill_engine.pool.get(trap_id).location == SkillLocation.POOL
    assert engine.skill_engine.pool.get(disc_id).location == SkillLocation.POOL
    assert set(engine.legal_cards_for("P2")) == {heart, spade}
