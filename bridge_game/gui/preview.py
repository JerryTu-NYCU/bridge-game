"""Authorized PlayerView-shaped fixtures for offline GUI previews."""

from copy import deepcopy

from bridge_game.skills.registry import build_default_registry


def _players():
    return [
        {"player_id": "P1", "name": "Alice", "seat_id": "north", "team_id": "T0", "score": 120, "hand_count": 7, "round_trick_count": 2},
        {"player_id": "P2", "name": "Bob", "seat_id": "east", "team_id": "T1", "score": 95, "hand_count": 8, "round_trick_count": 1},
        {"player_id": "P3", "name": "Carol", "seat_id": "south", "team_id": "T0", "score": 140, "hand_count": 7, "round_trick_count": 3},
        {"player_id": "P4", "name": "Dave", "seat_id": "west", "team_id": "T1", "score": 110, "hand_count": 9, "round_trick_count": 0},
    ]


def _cards():
    return [
        {"suit": "Clubs", "rank": 2}, {"suit": "Clubs", "rank": 10},
        {"suit": "Diamonds", "rank": 5}, {"suit": "Diamonds", "rank": 14},
        {"suit": "Hearts", "rank": 3}, {"suit": "Hearts", "rank": 12},
        {"suit": "Spades", "rank": 7},
    ]


def _skill(number):
    definition = build_default_registry().by_number(number)
    return {
        "instance_id": f"preview-{number}",
        "skill_id": definition.skill_id,
        "skill_number": number,
        "name": definition.name,
        "strength": definition.strength,
        "public_or_trap": definition.public_or_trap,
        "activation_phase": definition.activation_phase,
        "effect_summary": definition.effect_summary,
        "implemented": True,
    }


def base_view():
    players = _players()
    return {
        "protocol_version": "1.0", "state_revision": 42, "round_number": 2,
        "trick_number": 6, "current_phase": "player_turn", "current_player_id": "P3",
        "action_window": "play:r2:t6", "player_id": "P3", "seat_id": "south", "team_id": "T0",
        "players": players,
        "teams": [{"team_id": "T0", "name": "青隊", "member_ids": ["P1", "P3"]}, {"team_id": "T1", "name": "金隊", "member_ids": ["P2", "P4"]}],
        "scores": {"P1": 120, "P2": 95, "P3": 140, "P4": 110}, "team_scores": {"T0": 260, "T1": 205},
        "round_score_preview": {"P1": 20, "P2": 15, "P3": 25, "P4": 10}, "personal_round_multiplier": "1", "personal_round_bonus": 0,
        "team_trick_counts": {"T0": 4, "T1": 1},
        "contract": {"bidder_id": "P1", "bidding_team_id": "T0", "opposing_team_id": "T1", "level": 3, "strain": "hearts", "trump": "Hearts", "original_trump": "Hearts"},
        "bidding_history": [{"player_id": "P1", "bid": {"level": 3, "strain": "hearts"}}],
        "current_trick": {"trick_number": 6, "leader_id": "P1", "lead_suit": "Hearts", "trump": "Hearts", "actual_trump": "Hearts", "plays": [{"player_id": "P1", "card": {"suit": "Hearts", "rank": 9}}, {"player_id": "P2", "card": {"suit": "Hearts", "rank": 4}}]},
        "last_completed_trick": {"trick_number": 5, "leader_id": "P4", "lead_suit": "Spades", "trump": "Hearts", "actual_trump": "Hearts", "plays": [{"player_id": "P4", "card": {"suit": "Spades", "rank": 10}}, {"player_id": "P1", "card": {"suit": "Spades", "rank": 3}}, {"player_id": "P2", "card": {"suit": "Spades", "rank": 8}}, {"player_id": "P3", "card": {"suit": "Spades", "rank": 2}}], "winner_id": "P4"},
        "completed_tricks": [{"trick_number": i, "winner_id": "P1"} for i in range(1, 6)],
        "own_hand": _cards(), "other_hand_counts": {"P1": 7, "P2": 8, "P4": 9},
        "legal_actions": ["PLAY_CARD"], "legal_cards": [_cards()[0], _cards()[3], _cards()[5]],
        "round_result": None, "final_result": None, "public_events": [{"event_type": "SKILL_EFFECT_RESOLVED", "payload": {"skill_name": "Flash"}}], "private_events": [],
        "skills_enabled": True, "skill_hand": [_skill(13), _skill(15), _skill(20)], "skill_candidates": [], "skill_selected_instance_id": None, "skill_reward": _skill(24), "skill_actions": [], "skill_window": None,
        "public_skill_effects": [], "private_skill_events": [], "private_active_effects": [], "private_trick_history": [], "private_history_access": False, "pending_replay": None, "public_hand_exposures": [], "hand_display_shuffled": False, "flash_active": False, "winner_eligible_player_ids": ["P1", "P2", "P3", "P4"],
    }


def preview_view(name):
    """Return a deep-copied, serialized PlayerView fixture for ``name``."""
    view = base_view()
    if name == "skill_selection":
        view.update(current_phase="skill_selection", current_player_id=None, skill_candidates=[_skill(13), _skill(18), _skill(24)], skill_hand=[], own_hand=[])
    elif name == "bidding":
        view.update(current_phase="bidding", current_player_id="P1", trick_number=0, current_trick=None, skill_hand=[])
    elif name == "flash":
        view.update(flash_active=True, hand_display_shuffled=True, own_hand=[{"token": f"preview-token-{i}", "hidden": True} for i in range(7)], legal_cards=[{"token": "preview-token-0", "hidden": True}, {"token": "preview-token-3", "hidden": True}])
    elif name == "shuffled":
        view.update(hand_display_shuffled=True, own_hand=[_cards()[i] for i in (4, 1, 6, 0, 5, 2, 3)])
    elif name == "public_cards":
        view["public_hand_exposures"] = [{"player_id": "P2", "cards": [{"suit": "Hearts", "rank": 14}, {"suit": "Diamonds", "rank": 9}]}]
    elif name == "replay":
        view.update(current_phase="player_turn", pending_replay={"player_id": "P3", "card": {"suit": "Hearts", "rank": 9}}, legal_cards=[_cards()[0], _cards()[3]])
    elif name == "duel":
        view.update(winner_eligible_player_ids=["P1", "P3"], public_events=[{"event_type": "SKILL_DUEL_ESTABLISHED", "payload": {"skill_name": "誅伏賜死"}}])
    elif name == "swapped_seats":
        view["players"] = [{**player, "seat_id": {"P1": "east", "P2": "north", "P3": "west", "P4": "south"}[player["player_id"]], "team_id": "T1" if player["team_id"] == "T0" else "T0"} for player in view["players"]]
        view.update(seat_id="south", team_id="T0")
    elif name == "round_result":
        view.update(current_phase="round_settlement", round_result={"round_number": 2, "contract": view["contract"], "player_trick_counts": {"P1": 7, "P2": 2, "P3": 3, "P4": 1}, "player_round_scores": {"P1": 150, "P2": 20, "P3": 60, "P4": 10}, "contract_met": True, "contract_bonus_awarded": 20})
        view["personal_round_multiplier"] = "1.25"
    return deepcopy(view)


PREVIEW_NAMES = ("normal", "skill_selection", "bidding", "flash", "shuffled", "public_cards", "replay", "duel", "swapped_seats", "round_result")
