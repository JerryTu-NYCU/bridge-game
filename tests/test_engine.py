import random

from bridge_game.cards.card import Card
from bridge_game.game.bid import Bid, Strain
from bridge_game.game.engine import GameEngine, GamePhase
from bridge_game.players.player import Player
from bridge_game.players.team import Team


def make_engine(random_source=None):
    players = [
        Player("N", "North", "North"),
        Player("E", "East", "East"),
        Player("S", "South", "South"),
        Player("W", "West", "West"),
    ]
    teams = [
        Team("North / South", players[0], players[2]),
        Team("East / West", players[1], players[3]),
    ]
    return GameEngine(players, teams, random_source=random_source)


def start_contract(engine):
    engine.begin_round()
    engine.submit_bid("N", Bid(1, Strain.CLUBS))
    engine.pass_turn("E")
    engine.pass_turn("S")
    round_ = engine.pass_turn("W")
    assert round_ is engine.current_round
    return round_


def play_round(engine):
    while not engine.current_round.is_complete:
        player = engine.current_player
        card = next(
            card
            for card in player.hand.cards
            if engine.current_round.current_trick.lead_suit is None
            or not any(
                hand_card.suit == engine.current_round.current_trick.lead_suit
                for hand_card in player.hand.cards
            )
            or card.suit == engine.current_round.current_trick.lead_suit
        )
        engine.play_card(player.player_id, card)
    return engine.finish_round()


def test_engine_completes_four_rounds_without_terminal_io():
    engine = make_engine(random.Random(7))

    for round_number in range(4):
        start_contract(engine)
        result = play_round(engine)
        assert result.round_number == round_number + 1
        if round_number < 3:
            assert engine.phase == GamePhase.ROUND_END

    assert engine.phase == GamePhase.POST_ROUND
    engine.complete_post_round()
    assert engine.phase == GamePhase.GAME_END
    assert engine.is_finished
    assert len(engine.game_state.round_results) == 4
    assert sum(
        result.bidding_team_trick_count + result.opposing_team_trick_count
        for result in engine.game_state.round_results
    ) == 52


def test_all_pass_redeals_without_consuming_round_or_accumulating_hands():
    engine = make_engine(random.Random(11))
    engine.begin_round()

    for _ in range(3):
        for player_id in ("N", "E", "S", "W"):
            engine.pass_turn(player_id)
        assert engine.phase == GamePhase.BIDDING
        assert engine.game_state.current_round_number == 1
        assert engine.game_state.current_round is None
        assert [len(player.hand) for player in engine.players] == [13] * 4
        assert len({card for player in engine.players for card in player.hand.cards}) == 52
        assert all(player.score == 0 for player in engine.players)


def test_engine_rejects_invalid_action_without_mutating_state():
    engine = make_engine(random.Random(13))
    start_contract(engine)
    player = engine.current_player
    original_hand = list(player.hand.cards)
    illegal_card = next(
        card for card in engine.players[(engine.players.index(player) + 1) % 4].hand.cards
    )

    try:
        engine.play_card("E", illegal_card)
    except ValueError:
        pass
    else:
        raise AssertionError("out-of-turn play should fail")

    assert engine.current_player is player
    assert player.hand.cards == original_hand


def test_same_seed_reproduces_the_initial_deal():
    first = make_engine(random.Random(99))
    second = make_engine(random.Random(99))
    first.begin_round()
    second.begin_round()

    first_hands = [[str(card) for card in player.hand.cards] for player in first.players]
    second_hands = [[str(card) for card in player.hand.cards] for player in second.players]
    assert first_hands == second_hands
