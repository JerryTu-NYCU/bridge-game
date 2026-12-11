from bridge_game.cards.card import Card, Rank, Suit
from bridge_game.cli.table_renderer import TerminalTableRenderer
from bridge_game.game.round import Round
from bridge_game.players.player import Player


def make_players():
    return [
        Player("N", "North", "North"),
        Player("E", "East", "East"),
        Player("S", "South", "South"),
        Player("W", "West", "West"),
    ]


def test_turn_renderer_keeps_fixed_seats_and_hides_other_hands():
    players = make_players()
    round_ = Round(players)
    for player in players:
        player.receive_card(Card(Suit.CLUBS, Rank.ACE))
    renderer = TerminalTableRenderer()

    rendered = renderer.render_turn(
        players[2],
        1,
        round_,
        type(
            "Assignment",
            (),
            {
                "bidding_team": type("Team", (), {"player1": players[0], "player2": players[2], "__contains__": lambda self, p: p in (players[0], players[2])})(),
                "opposing_team": type("Team", (), {"player1": players[1], "player2": players[3]})(),
                "bidding_team_target": 7,
                "bidder": players[0],
            },
        )(),
        type("Scoring", (), {"player_trick_counts": {p.player_id: 0 for p in players}})(),
    )

    assert "NORTH" in rendered
    assert "WEST" in rendered
    assert "EAST" in rendered
    assert "SOUTH <TURN>" in rendered
    assert rendered.count("[##]") == 3
    assert "[A♣]" in rendered
    assert rendered.count("OK") >= 1


def test_renderer_uses_completed_tricks_for_personal_counts_and_center_positions():
    players = make_players()
    round_ = Round(players)
    cards = [
        Card(Suit.CLUBS, Rank.ACE),
        Card(Suit.CLUBS, Rank.TWO),
        Card(Suit.CLUBS, Rank.THREE),
        Card(Suit.CLUBS, Rank.FOUR),
    ]
    for player, card in zip(players, cards):
        player.receive_card(card)
        round_.play_card(player, card)

    renderer = TerminalTableRenderer()
    rendered = "\n".join(renderer._table(players, None, round_.completed_tricks[0], round_, True))

    assert "Tricks: ▰ (1)" in rendered
    assert "North: [A♣]" in rendered
    assert "East: [2♣]" in rendered
    assert "South: [3♣]" in rendered
    assert "West: [4♣]" in rendered
