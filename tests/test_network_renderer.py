from bridge_game.cli.network_renderer import NetworkTableRenderer


def make_view(*, swapped_seats=False, swapped_teams=False):
    seats = {
        "P1": "North",
        "P2": "East",
        "P3": "South",
        "P4": "West",
    }
    if swapped_seats:
        seats["P1"], seats["P2"] = seats["P2"], seats["P1"]
    teams = {
        "P1": "T1" if swapped_teams else "T0",
        "P2": "T0" if swapped_teams else "T1",
        "P3": "T1" if swapped_teams else "T0",
        "P4": "T0" if swapped_teams else "T1",
    }
    players = [
        {
            "player_id": player_id,
            "name": name,
            "seat_id": seats[player_id],
            "team_id": teams[player_id],
            "score": index * 10,
            "hand_count": 13 - index,
        }
        for index, (player_id, name) in enumerate(
            (("P1", "Alice"), ("P2", "Bob"), ("P3", "Carol"), ("P4", "Dave"))
        )
    ]
    return {
        "round_number": 2,
        "trick_number": 4,
        "current_phase": "player_turn",
        "current_player_id": "P2",
        "player_id": "P1",
        "seat_id": seats["P1"],
        "team_id": teams["P1"],
        "players": players,
        "teams": [
            {
                "team_id": "T0",
                "name": "North-South",
                "member_ids": [
                    player_id for player_id in ("P1", "P2", "P3", "P4")
                    if teams[player_id] == "T0"
                ],
            },
            {
                "team_id": "T1",
                "name": "East-West",
                "member_ids": [
                    player_id for player_id in ("P1", "P2", "P3", "P4")
                    if teams[player_id] == "T1"
                ],
            },
        ],
        "scores": {"P1": 0, "P2": 10, "P3": 20, "P4": 30},
        "team_scores": {"T0": 20, "T1": 40},
        "contract": {"level": 2, "strain": "hearts", "trump": "Hearts"},
        "own_hand": [
            {"suit": "Clubs", "rank": 2},
            {"suit": "Spades", "rank": 14},
        ],
        "legal_cards": [{"suit": "Clubs", "rank": 2}],
        "other_hand_counts": {"P2": 12, "P3": 11, "P4": 10},
        "current_trick": {
            "plays": [
                {"player_id": "P1", "card": {"suit": "Clubs", "rank": 2}},
                {"player_id": "P2", "card": {"suit": "Clubs", "rank": 3}},
            ]
        },
    }


def lines_by_seat(rendered):
    return {
        seat: next(line for line in rendered.splitlines() if f"[{seat}]" in line)
        for seat in ("NORTH", "EAST", "SOUTH", "WEST")
    }


def test_renderer_uses_seat_id_for_square_positions_after_seat_swap():
    rendered = NetworkTableRenderer().render(make_view(swapped_seats=True))
    lines = lines_by_seat(rendered)

    assert "Bob" in lines["NORTH"]
    assert "Alice" in lines["EAST"]
    assert "Alice" not in lines["NORTH"]


def test_renderer_shows_current_team_mapping_after_team_swap():
    rendered = NetworkTableRenderer().render(make_view(swapped_teams=True))
    lines = lines_by_seat(rendered)

    assert "TEAM East-West (T1)" in lines["NORTH"]
    assert "TEAM North-South (T0)" in lines["EAST"]


def test_renderer_reveals_only_own_hand_and_marks_legal_cards():
    view = make_view()
    view["players"][1]["secret_hand"] = [{"suit": "Hearts", "rank": 14}]
    view["players"][2]["secret_hand"] = [{"suit": "Spades", "rank": 13}]
    rendered = NetworkTableRenderer().render(view)

    assert "1:2♣" in rendered and "1:2♣  *" in rendered
    assert "2:A♠" in rendered and "2:A♠  -" in rendered
    assert "♥" not in rendered.split("YOUR HAND", 1)[1]
    assert "secret_hand" not in rendered
    assert "HAND 12" in rendered
    assert "HAND 11" in rendered


def test_renderer_shows_trick_cards_turn_contract_and_reserved_skill_space():
    rendered = NetworkTableRenderer().render(make_view())

    assert "▶ TURN" in rendered
    assert "CONTRACT: 2 ♥" in rendered
    assert "TRUMP: ♥" in rendered
    assert "Alice: 2♣" in rendered
    assert "Bob: 3♣" in rendered
    assert "[skill cards/private effects: reserved]" in rendered
