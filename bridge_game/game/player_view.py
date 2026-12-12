"""Whitelisted per-player projections of the authoritative game state."""

from dataclasses import dataclass

from bridge_game.game.rules import can_play_card
from bridge_game.game.serialization import (
    bid_to_dict,
    card_to_dict,
    event_to_dict,
    final_result_to_dict,
    round_result_to_dict,
    strain_to_value,
    suit_to_value,
)


@dataclass(frozen=True)
class PlayerView:
    protocol_version: str
    state_revision: int
    round_number: int
    trick_number: int
    current_phase: str
    current_player_id: object | None
    action_window: str | None
    player_id: object
    seat_id: str
    team_id: object
    players: tuple
    teams: tuple
    scores: dict
    team_scores: dict
    round_score_preview: dict
    team_trick_counts: dict
    contract: dict | None
    bidding_history: tuple
    current_trick: dict | None
    completed_tricks: tuple
    own_hand: tuple
    other_hand_counts: dict
    legal_actions: tuple
    legal_cards: tuple
    round_result: dict | None
    final_result: dict | None
    public_events: tuple
    private_events: tuple

    def to_dict(self):
        return {
            "protocol_version": self.protocol_version,
            "state_revision": self.state_revision,
            "round_number": self.round_number,
            "trick_number": self.trick_number,
            "current_phase": self.current_phase,
            "current_player_id": self.current_player_id,
            "action_window": self.action_window,
            "player_id": self.player_id,
            "seat_id": self.seat_id,
            "team_id": self.team_id,
            "players": list(self.players),
            "teams": list(self.teams),
            "scores": dict(self.scores),
            "team_scores": dict(self.team_scores),
            "round_score_preview": dict(self.round_score_preview),
            "team_trick_counts": dict(self.team_trick_counts),
            "contract": self.contract,
            "bidding_history": list(self.bidding_history),
            "current_trick": self.current_trick,
            "completed_tricks": list(self.completed_tricks),
            "own_hand": list(self.own_hand),
            "other_hand_counts": dict(self.other_hand_counts),
            "legal_actions": list(self.legal_actions),
            "legal_cards": list(self.legal_cards),
            "round_result": self.round_result,
            "final_result": self.final_result,
            "public_events": list(self.public_events),
            "private_events": list(self.private_events),
        }

    def to_json(self):
        from bridge_game.game.serialization import dumps

        return dumps(self.to_dict())


def build_player_view(engine, player_id):
    """Build a read-only, JSON-compatible view without exposing domain objects."""
    player = engine._player_by_id(player_id)
    state = engine.game_state
    current_round = engine.current_round
    current_player = engine.current_player
    assignment = engine.contract_assignment

    team_by_player = {
        member.player_id: team
        for team in state.teams
        for member in team.members
    }
    players = tuple(
        {
            "player_id": item.player_id,
            "name": item.name,
            "seat_id": state.seat_of(item.player_id).value,
            "team_id": team_by_player[item.player_id].team_id,
            "score": item.score,
            "hand_count": len(item.hand),
        }
        for item in state.players
    )
    teams = tuple(
        {
            "team_id": team.team_id,
            "name": team.name,
            "member_ids": [member.player_id for member in team.members],
        }
        for team in state.teams
    )
    scores = {item.player_id: item.score for item in state.players}
    team_scores = {
        team.team_id: state.team_score(team)
        for team in state.teams
    }
    preview = dict(state.round_score_preview)
    team_tricks = {
        team.team_id: state.team_trick_count(team)
        for team in state.teams
    }

    contract = None
    bidding_history = ()
    if assignment is not None:
        contract = {
            "bidder_id": assignment.bidder_id,
            "bidding_team_id": assignment.bidding_team.team_id,
            "opposing_team_id": assignment.opposing_team.team_id,
            "level": assignment.bid_level,
            "strain": strain_to_value(assignment.strain),
            "trump": suit_to_value(assignment.original_trump),
        }
    if engine.bidding is not None:
        bidding_history = tuple(
            {
                "player_id": bidder_id,
                "bid": bid_to_dict(bid) if bid is not None else None,
            }
            for bidder_id, bid in engine.bidding.history
        )

    own_hand = tuple(card_to_dict(card) for card in player.hand.cards)
    other_hand_counts = {
        item.player_id: len(item.hand)
        for item in state.players
        if item.player_id != player_id
    }
    legal_actions = ()
    legal_cards = ()
    if current_player is player:
        if engine.phase.value == "bidding":
            legal_actions = ("BID", "PASS")
        elif engine.phase.value == "player_turn" and current_round is not None:
            legal_actions = ("PLAY_CARD",)
            lead_suit = current_round.current_trick.lead_suit
            legal_cards = tuple(
                card_to_dict(card)
                for card in player.hand.cards
                if can_play_card(player.hand, card, lead_suit)
            )

    current_trick = None
    completed_tricks = ()
    trick_number = 0
    if current_round is not None:
        trick_number = len(current_round.completed_tricks) + 1
        trick = current_round.current_trick
        current_trick = {
            "leader_id": trick.leader.player_id,
            "lead_suit": suit_to_value(trick.lead_suit),
            "plays": [
                {"player_id": item.player_id, "card": card_to_dict(card)}
                for item, card in trick.plays
            ],
        }
        completed_tricks = tuple(
            {
                "trick_number": index,
                "winner_id": trick.winner().player_id,
            }
            for index, trick in enumerate(current_round.completed_tricks, start=1)
        )

    round_result = None
    if engine.last_round_result is not None:
        round_result = round_result_to_dict(engine.last_round_result)
    final_result = None
    if engine.phase.value == "game_end":
        final_result = final_result_to_dict(state.final_result)

    public_events = tuple(event_to_dict(event) for event in engine._public_events[-16:])
    private_events = tuple(
        event_to_dict(event)
        for event in engine._private_events.get(player_id, [])
    )
    return PlayerView(
        protocol_version="1.0",
        state_revision=engine.state_revision,
        round_number=state.current_round_number,
        trick_number=trick_number,
        current_phase=engine.phase.value,
        current_player_id=current_player.player_id if current_player else None,
        action_window=engine.action_window,
        player_id=player.player_id,
        seat_id=state.seat_of(player_id).value,
        team_id=team_by_player[player_id].team_id,
        players=players,
        teams=teams,
        scores=scores,
        team_scores=team_scores,
        round_score_preview=preview,
        team_trick_counts=team_tricks,
        contract=contract,
        bidding_history=bidding_history,
        current_trick=current_trick,
        completed_tricks=completed_tricks,
        own_hand=own_hand,
        other_hand_counts=other_hand_counts,
        legal_actions=legal_actions,
        legal_cards=legal_cards,
        round_result=round_result,
        final_result=final_result,
        public_events=public_events,
        private_events=private_events,
    )
