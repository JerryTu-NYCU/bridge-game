"""Explicit JSON conversion helpers for the Phase 2 protocol boundary."""

import json
from collections.abc import Mapping
from enum import Enum

from bridge_game.cards.card import Card
from bridge_game.game.bid import Bid, Strain


def suit_to_value(suit):
    return None if suit is None else suit.value


def strain_to_value(strain):
    if strain is None:
        return None
    if strain is Strain.NO_TRUMP:
        return "no_trump"
    return strain.name.lower()


def card_to_dict(card):
    if not isinstance(card, Card):
        raise TypeError("card must be a Card")
    return {"suit": suit_to_value(card.suit), "rank": card.rank.value}


def bid_to_dict(bid):
    if bid is None:
        return None
    if not isinstance(bid, Bid):
        raise TypeError("bid must be a Bid")
    return {"level": bid.level, "strain": strain_to_value(bid.strain)}


def event_to_dict(event):
    return {
        "event_type": event.event_type,
        "visibility": event.visibility,
        "recipient_player_id": event.recipient_player_id,
        "payload": json_safe(event.payload),
    }


def round_result_to_dict(result):
    snapshot = dict(result.contract_snapshot)
    snapshot["strain"] = strain_to_value(snapshot.get("strain"))
    snapshot["trump"] = suit_to_value(snapshot.get("trump"))
    return {
        "round_number": result.round_number,
        "contract": snapshot,
        "trump": suit_to_value(result.trump),
        "player_trick_counts": dict(result.player_trick_counts),
        "player_round_scores": dict(result.player_round_scores),
        "contract_met": result.contract_met,
        "contract_bonus_awarded": result.contract_bonus_awarded,
        "cumulative_scores_before_round": dict(
            result.cumulative_scores_before_round
        ),
    }


def final_result_to_dict(result):
    return {
        "individual_scores": dict(result.individual_scores),
        "team_scores": dict(result.team_score_by_id),
        "team_member_ids": {
            team_id: list(member_ids)
            for team_id, member_ids in result.team_member_ids.items()
        },
        "winning_team_id": result.winning_team_id,
    }


def json_safe(value):
    if isinstance(value, Card):
        return card_to_dict(value)
    if isinstance(value, Bid):
        return bid_to_dict(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "to_dict"):
        return json_safe(value.to_dict())
    raise TypeError(f"Value is not JSON serializable: {type(value).__name__}")


def dumps(value):
    return json.dumps(json_safe(value), ensure_ascii=False, sort_keys=True)


def loads(raw):
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError) as error:
        raise ValueError("Invalid JSON") from error
