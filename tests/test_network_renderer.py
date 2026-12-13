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

    assert "Dave" in lines["NORTH"]
    assert "Alice" in lines["SOUTH"]
    assert "Alice" not in lines["NORTH"]


def test_renderer_shows_current_team_mapping_after_team_swap():
    rendered = NetworkTableRenderer().render(make_view(swapped_teams=True))
    lines = lines_by_seat(rendered)

    assert "隊伍:East-West" in lines["NORTH"]
    assert "隊:T0" in rendered


def test_renderer_reveals_only_own_hand_and_marks_legal_cards():
    view = make_view()
    view["players"][1]["secret_hand"] = [{"suit": "Hearts", "rank": 14}]
    view["players"][2]["secret_hand"] = [{"suit": "Spades", "rank": 13}]
    rendered = NetworkTableRenderer().render(view)

    assert "[2♣]" in rendered and "*" in rendered
    assert "[A♠]" in rendered and "-" in rendered
    assert "♥" not in rendered.split("你的手牌", 1)[1]
    assert "secret_hand" not in rendered
    assert "手牌:12" in rendered
    assert "手牌:11" in rendered


def test_renderer_shows_trick_cards_turn_contract_and_reserved_skill_space():
    rendered = NetworkTableRenderer().render(make_view())

    assert "◀" in rendered
    assert "合約：2 紅心" in rendered
    assert "王牌：♥" in rendered
    assert "左 [  ]    右 3♣" in rendered
    assert "下 2♣" in rendered
    assert "reserved" not in rendered


def test_renderer_uses_relative_positions_and_shows_completed_trick_result():
    view = make_view()
    view["current_trick"] = {"plays": []}
    view["last_completed_trick"] = {
        "plays": [
            {"player_id": "P1", "card": {"suit": "Clubs", "rank": 2}},
            {"player_id": "P2", "card": {"suit": "Clubs", "rank": 3}},
            {"player_id": "P3", "card": {"suit": "Clubs", "rank": 4}},
            {"player_id": "P4", "card": {"suit": "Clubs", "rank": 5}},
        ],
        "winner_id": "P2",
    }
    rendered = NetworkTableRenderer().render(view)

    assert "你在下方" in rendered
    assert "上一墩結果  勝者：Bob" in rendered
    assert "上 4♣" in rendered
    assert "左 5♣    右 3♣" in rendered
    assert "下 2♣" in rendered


def test_renderer_formats_private_skill_candidates_without_raw_dicts():
    view = make_view()
    view.update({
        "personal_round_multiplier": "1.25",
        "skills_enabled": True,
        "skill_candidates": [
            {
                "skill_number": 15,
                "name": "Flash",
                "strength": 1,
                "implemented": False,
                "trigger_condition": "next trick start",
            },
            {
                "skill_number": 3,
                "name": "Small Peek",
                "strength": 2,
                "implemented": False,
                "trigger_condition": "before target play",
            },
            {
                "skill_number": 7,
                "name": "Chair",
                "strength": 1,
                "implemented": False,
                "trigger_condition": "immediately",
            },
        ],
        "skill_window": {"phase": "SKILL_SELECTION", "submitted_by_me": False},
        "skill_reward": {"skill_number": 13, "name": "Public Reward"},
    })
    rendered = NetworkTableRenderer().render(view)

    assert "本輪三選一：" in rendered
    assert "1. #15 Flash 強度 1" in rendered
    assert "合約獎勵：#13 Public Reward" in rendered
    assert "'skill_number'" not in rendered


def test_renderer_shows_bidding_history_and_keeps_table_regions_aligned():
    view = make_view()
    view.update({
        "current_phase": "bidding",
        "current_player_id": "P1",
        "bidding_history": [
            {"player_id": "P1", "bid": {"level": 1, "strain": "clubs"}},
            {"player_id": "P2", "bid": None},
        ],
    })
    rendered = NetworkTableRenderer().render(view)

    assert "遊戲：叫牌" in rendered
    assert "叫牌：Alice:1 clubs  Bob:Pass" in rendered
    assert "操作：輸入叫牌" in rendered
    assert rendered.count("目前牌桌") == 1
    assert rendered.count("3♣") == 1


def test_renderer_shows_held_skill_cards_and_public_effects_without_private_leak():
    view = make_view()
    view.update({
        "personal_round_multiplier": "1.25",
        "skills_enabled": True,
        "skill_hand": [
            {"skill_number": 15, "name": "Flash", "strength": 1},
            {"skill_number": 17, "name": "光碟 DISC", "strength": 3},
        ],
        "public_skill_effects": [{
            "effect_id": "public-1",
            "skill_number": 13,
            "name": "我想不到其他功能牌了",
            "effect_summary": "本輪個人所得分數乘以 1.25",
        }],
        "skill_candidates": [],
    })
    rendered = NetworkTableRenderer().render(view)

    assert "#15 Flash  強度 1" in rendered
    assert "#17 光碟 DISC  強度 3" in rendered
    assert "公開效果：" in rendered
    assert "#13 我想不到其他功能牌了｜本輪個人所得分數乘以 1.25" in rendered
    assert "public-1" not in rendered
    assert "你的本輪倍率：1.25" in rendered


def test_renderer_formats_private_history_from_authorized_view_only():
    view = make_view()
    view["private_trick_history"] = [
        {
            "trick_number": 1,
            "plays": [
                {"player_id": "P1", "card": {"suit": "Clubs", "rank": 14}},
                {"player_id": "P2", "card": {"suit": "Clubs", "rank": 13}},
            ],
            "winner_id": "P1",
        }
    ]
    rendered = NetworkTableRenderer.render_private_history(view)

    assert "本輪私人牌海" in rendered
    assert "Alice:A♣" in rendered
    assert "Bob:K♣" in rendered
    assert "P3" not in rendered
