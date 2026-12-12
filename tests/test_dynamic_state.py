import pytest

from bridge_game.cards.card import Card, Rank, Suit
from bridge_game.game.bid import Bid, Strain
from bridge_game.game.bidding_result import BiddingResult
from bridge_game.game.engine import GameEngine
from bridge_game.game.game_state import GameState
from bridge_game.game.round import Round
from bridge_game.players.player import Player
from bridge_game.players.team import Team


def make_players_and_teams():
    players = [
        Player("A", "Alice", "North"),
        Player("B", "Bob", "East"),
        Player("C", "Carol", "South"),
        Player("D", "Dan", "West"),
    ]
    teams = [
        Team("Team 0", players[0], players[2], team_id="T0"),
        Team("Team 1", players[1], players[3], team_id="T1"),
    ]
    return players, teams


def make_state():
    players, teams = make_players_and_teams()
    return GameState(players, teams), players, teams


def attach_contract(state, players):
    round_ = Round(state.players_in_seat_order())
    round_.set_bidding_result(
        BiddingResult(Bid(1, Strain.CLUBS), players[0].player_id)
    )
    state.start_round(round_)
    return round_


def complete_round(players, winners=None, contract=7):
    winners = winners or [players[0]] * 7 + [players[1]] * 6
    round_ = Round(players)
    round_.set_bidding_result(
        BiddingResult(Bid(contract - 6, Strain.CLUBS), players[0].player_id)
    )
    for desired_winner in winners:
        for _ in range(4):
            player = round_.current_player
            rank = Rank.ACE if player is desired_winner else Rank.TWO
            card = Card(Suit.CLUBS, rank)
            player.receive_card(card)
            round_.play_card(player, card)
    return round_


def test_player_id_is_fixed_while_seat_and_team_change():
    state, players, _ = make_state()
    original_ids = {player.name: player.player_id for player in players}

    state.swap_seats_and_teams("A", "B")

    assert {player.name: player.player_id for player in players} == original_ids
    assert state.seat_of("A").value == "East"
    assert state.seat_of("B").value == "North"
    assert state.team_of("A").team_id == "T1"
    assert state.team_of("B").team_id == "T0"
    assert players[0].position == "East"
    assert players[1].position == "North"


def test_invalid_swap_is_atomic():
    state, players, teams = make_state()
    before_seats = dict(state.player_seats)
    before_teams = [(team.team_id, team.members) for team in teams]

    with pytest.raises(ValueError):
        state.swap_seats("A", "missing")
    with pytest.raises(ValueError):
        state.swap_teams("A", "C")

    assert dict(state.player_seats) == before_seats
    assert [(team.team_id, team.members) for team in teams] == before_teams


def test_seat_swap_changes_next_trick_order_but_not_completed_trick_history():
    state, players, _ = make_state()
    round_ = attach_contract(state, players)
    state.swap_seats("A", "B")

    assert [player.player_id for player in round_.players] == ["A", "C", "D", "B"]
    for player in round_.players:
        card = Card(Suit.CLUBS, Rank.ACE if player is players[0] else Rank.TWO)
        player.receive_card(card)
        round_.play_card(player, card)

    assert len(round_.completed_tricks) == 1
    assert [player.player_id for player, _ in round_.completed_tricks[0].plays] == [
        "A", "C", "D", "B"
    ]
    winner = round_.completed_tricks[0].winner()
    state.swap_seats("A", "B")
    assert round_.current_trick.leader is winner
    assert round_.current_player is winner


def test_team_swap_rebinds_active_contract_without_changing_contract_terms():
    state, players, teams = make_state()
    round_ = attach_contract(state, players)
    before = state.current_contract_assignment

    state.swap_teams("A", "B")
    after = state.current_contract_assignment

    assert after.bidder_id == "A"
    assert after.bid_level == before.bid_level
    assert after.strain == before.strain
    assert after.bidding_team_target == before.bidding_team_target
    assert after.bidding_team is state.team_of("A")
    assert after.bidding_team is not teams[0]
    assert round_.bidder_id == "A"


def test_personal_tricks_and_scores_are_not_rewritten_by_team_swap():
    state, players, teams = make_state()
    round_ = complete_round(players)
    state.start_round(round_)
    preview = state.score_current_round_progress()
    assert all(player.score == 0 for player in players)
    assert dict(state.round_score_preview) == dict(preview.player_round_scores)

    result = state.complete_current_round()
    saved_assignment = result.contract_assignment
    saved_team = saved_assignment.bidding_team
    saved_counts = dict(result.player_trick_counts)
    scores_before_swap = {player.player_id: player.score for player in players}

    state.swap_teams("A", "B")

    assert dict(result.player_trick_counts) == saved_counts
    assert result.contract_assignment is saved_assignment
    assert saved_assignment.bidding_team is saved_team
    assert saved_assignment.bidding_team is not teams[0]
    assert tuple(player.player_id for player in saved_assignment.bidding_team.members) == ("A", "C")
    assert {player.player_id: player.score for player in players} == scores_before_swap
    assert state.team_score("T0") == players[1].score + players[2].score
    assert state.team_score("T1") == players[0].score + players[3].score


def test_repeated_preview_does_not_add_score_and_round_settles_once():
    state, players, _ = make_state()
    state.start_round(complete_round(players))

    first = state.score_current_round_progress()
    second = state.score_current_round_progress()
    assert first.player_round_scores == second.player_round_scores
    assert all(player.score == 0 for player in players)

    state.complete_current_round()
    settled = [player.score for player in players]
    with pytest.raises(ValueError):
        state.complete_current_round()
    assert [player.score for player in players] == settled


def test_fourth_round_final_result_uses_team_members_after_post_round_swap():
    state, players, _ = make_state()
    for _ in range(4):
        state.start_round(complete_round(players))
        state.complete_current_round()

    players[0].score = 100
    players[1].score = 200
    players[2].score = 300
    players[3].score = 400
    before = state.final_result
    state.swap_teams("A", "B")
    after = state.final_result

    assert before.winning_team is not None
    assert after.team_scores[state.team_by_id("T0")] == 500
    assert after.team_scores[state.team_by_id("T1")] == 500
    assert after.winning_team is None


def test_engine_swap_api_refreshes_contract_assignment():
    players, teams = make_players_and_teams()
    engine = GameEngine(players, teams)
    engine.start_prepared_round(attach_contract(GameState(players, teams), players))

    engine.swap_seats_and_teams("A", "B")

    assert engine.seat_of("A").value == "East"
    assert engine.team_of("A").team_id == "T1"
    assert engine.contract_assignment.bidding_team is engine.team_of("A")
