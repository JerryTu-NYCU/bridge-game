"""Whitelisted per-player projections of the authoritative game state."""

from dataclasses import dataclass
from decimal import Decimal

from bridge_game.game.rules import can_play_card
from bridge_game.game.bid import Bid, Strain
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
    personal_round_multiplier: str
    personal_round_bonus: int
    team_trick_counts: dict
    contract: dict | None
    bidding_history: tuple
    current_trick: dict | None
    last_completed_trick: dict | None
    completed_tricks: tuple
    own_hand: tuple
    other_hand_counts: dict
    legal_actions: tuple
    legal_cards: tuple
    round_result: dict | None
    final_result: dict | None
    public_events: tuple
    private_events: tuple
    skills_enabled: bool = False
    skill_hand: tuple = ()
    skill_candidates: tuple = ()
    skill_selected_instance_id: str | None = None
    skill_reward: dict | None = None
    skill_actions: tuple = ()
    skill_window: dict | None = None
    public_skill_effects: tuple = ()
    private_skill_events: tuple = ()
    private_active_effects: tuple = ()
    private_trick_history: tuple = ()
    # This boolean is the minimum authorized signal needed by clients to
    # render already-completed trick piles face-up even when the history is
    # currently empty.  It contains no card data or other player's permission.
    private_history_access: bool = False
    pending_replay: dict | None = None
    public_hand_exposures: tuple = ()
    hand_display_shuffled: bool = False
    flash_active: bool = False
    winner_eligible_player_ids: tuple = ()
    # Server-authorized combinations for the current bidding window.  This is
    # deliberately a view projection, not a client-side legality rule.
    legal_bids: tuple = ()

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
            "personal_round_multiplier": self.personal_round_multiplier,
            "personal_round_bonus": self.personal_round_bonus,
            "team_trick_counts": dict(self.team_trick_counts),
            "contract": self.contract,
            "bidding_history": list(self.bidding_history),
            "current_trick": self.current_trick,
            "last_completed_trick": self.last_completed_trick,
            "completed_tricks": list(self.completed_tricks),
            "own_hand": list(self.own_hand),
            "other_hand_counts": dict(self.other_hand_counts),
            "legal_actions": list(self.legal_actions),
            "legal_cards": list(self.legal_cards),
            "round_result": self.round_result,
            "final_result": self.final_result,
            "public_events": list(self.public_events),
            "private_events": list(self.private_events),
            "skills_enabled": self.skills_enabled,
            "skill_hand": list(self.skill_hand),
            "skill_candidates": list(self.skill_candidates),
            "skill_selected_instance_id": self.skill_selected_instance_id,
            "skill_reward": self.skill_reward,
            "skill_actions": list(self.skill_actions),
            "skill_window": self.skill_window,
            "public_skill_effects": list(self.public_skill_effects),
            "private_skill_events": list(self.private_skill_events),
            "private_active_effects": list(self.private_active_effects),
            "private_trick_history": list(self.private_trick_history),
            "private_history_access": self.private_history_access,
            "pending_replay": self.pending_replay,
            "public_hand_exposures": list(self.public_hand_exposures),
            "hand_display_shuffled": self.hand_display_shuffled,
            "flash_active": self.flash_active,
            "winner_eligible_player_ids": list(self.winner_eligible_player_ids),
            "legal_bids": list(self.legal_bids),
        }

    def to_json(self):
        from bridge_game.game.serialization import dumps

        return dumps(self.to_dict())


def build_player_view(engine, player_id, include_events=False):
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
            "original_trump": suit_to_value(assignment.original_trump),
        }
    if engine.bidding is not None:
        bidding_history = tuple(
            {
                "player_id": bidder_id,
                "bid": bid_to_dict(bid) if bid is not None else None,
            }
            for bidder_id, bid in engine.bidding.history
        )

    display_cards = (
        engine.skill_engine.display_cards_for(player_id, player.hand.cards)
        if engine.skills_enabled
        else tuple(sorted(
            player.hand.cards,
            key=lambda card: (list(type(card.suit)).index(card.suit), card.rank.value),
        ))
    )
    flash_active = bool(
        engine.skills_enabled and engine.skill_engine.flash_active(player_id)
    )
    if flash_active:
        own_hand = engine.skill_engine.flash_options(
            player_id,
            display_cards,
            engine.legal_cards_for(player_id) if current_player is player else (),
        )
    else:
        own_hand = tuple(card_to_dict(card) for card in display_cards)
    other_hand_counts = {
        item.player_id: len(item.hand)
        for item in state.players
        if item.player_id != player_id
    }
    legal_actions = ()
    legal_cards = ()
    legal_bids = ()
    if current_player is player:
        if engine.phase.value in {"bidding", "before_bid"}:
            # BEFORE_BID is an authorized pre-action window.  The server still
            # rejects BID/PASS until SKIP_SKILL or USE_SKILL completes it, but
            # exposing the normal bid choices lets a GUI collect one intent
            # and submit the two requests in order without guessing rules.
            legal_actions = ("BID", "PASS")
            if engine.bidding is not None:
                highest = engine.bidding.highest_bid
                legal_bids = tuple(
                    {
                        "level": level,
                        "strain": strain_to_value(strain),
                    }
                    for level in range(1, 8)
                    for strain in Strain
                    if highest is None or highest < Bid(level, strain)
                )
        elif engine.phase.value == "player_turn" and current_round is not None:
            legal_actions = (
                ("REPLAY_CARD",)
                if engine._pending_replay is not None
                and engine._pending_replay.get("player_id") == player_id
                else ("PLAY_CARD",)
            )
            lead_suit = current_round.current_trick.lead_suit
            legal = engine.legal_cards_for(player_id)
            legal_cards = (
                tuple(
                    {"token": item["token"], "hidden": True}
                    for item in engine.skill_engine.flash_options(
                        player_id, player.hand.cards, legal
                    )
                    if item["legal"]
                )
                if flash_active
                else tuple(card_to_dict(card) for card in legal)
            )

    current_trick = None
    last_completed_trick = None
    completed_tricks = ()
    private_trick_history = ()
    trick_number = 0
    if current_round is not None:
        trick_number = len(current_round.completed_tricks) + 1
        trick = current_round.current_trick
        current_trick = {
            "trick_number": trick_number,
            "leader_id": trick.leader.player_id,
            "lead_suit": suit_to_value(trick.lead_suit),
            "trump": suit_to_value(trick.trump),
            "actual_trump": suit_to_value(trick.trump),
            "plays": [
                {"player_id": item.player_id, "card": card_to_dict(card)}
                for item, card in trick.plays
            ],
        }
        if current_round.completed_tricks:
            trick = current_round.completed_tricks[-1]
            last_completed_trick = {
                "trick_number": len(current_round.completed_tricks),
                "leader_id": trick.leader.player_id,
                "lead_suit": suit_to_value(trick.lead_suit),
                "trump": suit_to_value(trick.trump),
                "actual_trump": suit_to_value(trick.trump),
                "plays": [
                    {"player_id": item.player_id, "card": card_to_dict(card)}
                    for item, card in trick.plays
                ],
                "winner_id": trick.winner().player_id,
            }
        completed_tricks = tuple(
            {
                "trick_number": index,
                "winner_id": trick.winner().player_id,
            }
            for index, trick in enumerate(current_round.completed_tricks, start=1)
        )
        if engine.skill_engine.has_history_access(player_id):
            private_trick_history = tuple(
                {
                    "trick_number": index,
                    "leader_id": trick.leader.player_id,
                    "lead_suit": suit_to_value(trick.lead_suit),
                    "plays": [
                        {
                            "player_id": item.player_id,
                            "card": card_to_dict(card),
                        }
                        for item, card in trick.plays
                    ],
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

    public_events = ()
    private_events = ()
    if include_events:
        public_events = tuple(
            event_to_dict(event) for event in engine._public_events[-16:]
        )
        private_events = tuple(
            event_to_dict(event)
            for event in engine._private_events.get(player_id, [])
        )
    skill_view = engine.skill_engine.view_for(player_id)
    multiplier = Decimal("1")
    for modifier in getattr(engine.skill_engine, "score_modifiers", ()):
        if modifier.owner_player_id == player_id and not modifier.applied:
            multiplier *= Decimal(str(modifier.multiplier))
    personal_round_multiplier = format(multiplier.normalize(), "f")
    personal_round_bonus = sum(
        modifier.additive_points
        for modifier in getattr(engine.skill_engine, "score_modifiers", ())
        if modifier.owner_player_id == player_id and not modifier.applied
    )
    skill_window = skill_view["skill_window"]
    if skill_window is not None and skill_window.get("phase") in {"BEFORE_BID", "BEFORE_PLAY"}:
        skill_window = dict(skill_window)
        allowed_skills = {
            item.get("skill_number"): item
            for item in skill_view.get("skill_hand", ())
            if item.get("instance_id") in skill_window.get("allowed_skill_ids", ())
        }
        if current_round is not None and skill_window.get("phase") == "BEFORE_PLAY":
            played = {item.player_id for item, _ in current_round.current_trick.plays}
            if 2 in allowed_skills or 3 in allowed_skills:
                skill_window["allowed_targets"] = [
                    {"player_id": item.player_id, "name": item.name}
                    for item in state.players
                    if item.player_id != player_id
                    and item is not current_round.current_trick.leader
                    and item.player_id not in played
                ]
            if 20 in allowed_skills:
                skill_window["allowed_targets_20"] = [
                    {"player_id": item.player_id, "name": item.name}
                    for item in state.players
                    if item.player_id != player_id and item.player_id not in played
                ]
            if 12 in allowed_skills:
                skill_window["allowed_targets_12"] = [
                    {"player_id": item.player_id, "name": item.name}
                    for item in state.players
                    if item.player_id != player_id and item.player_id not in played
                ]
            if 22 in allowed_skills:
                skill_window["allowed_targets_22"] = [
                    {"player_id": item.player_id, "name": item.name}
                    for item in state.players
                    if item.player_id != player_id
                ]
            if 25 in allowed_skills:
                skill_window["allowed_targets_25"] = [
                    {"player_id": item.player_id, "name": item.name}
                    for item in state.players
                    if item.player_id != player_id
                ]
            if 6 in allowed_skills or 9 in allowed_skills:
                targets_06_09 = [
                    {"player_id": item.player_id, "name": item.name}
                    for item in state.players
                    if item.player_id != player_id
                ]
                skill_window["allowed_targets_06"] = targets_06_09
                skill_window["allowed_targets_09"] = targets_06_09
        if 16 in allowed_skills:
            own_team = state.team_of(player_id)
            skill_window["allowed_targets_16"] = [
                {"player_id": item.player_id, "name": item.name}
                for item in state.players
                if item.player_id != player_id and state.team_of(item.player_id) is not own_team
            ]
        if 5 in allowed_skills:
            maximum = min(len(item.hand) for item in state.players)
            skill_window["allowed_counts"] = list(range(1, min(3, maximum) + 1))
        if 14 in allowed_skills:
            skill_window["allowed_trumps"] = ["clubs", "diamonds", "hearts", "spades", "no_trump"]
        if 21 in allowed_skills:
            skill_window["allowed_suits"] = ["clubs", "diamonds", "hearts", "spades"]
        if skill_window.get("phase") == "BEFORE_PLAY" and 10 in allowed_skills:
            skill_window["allowed_targets_10"] = [
                {"player_id": item.player_id, "name": item.name}
                for item in state.players
                if item.player_id != player_id
            ]
    if include_events:
        private_skill_events = tuple(skill_view.get("private_skill_events", ()))
    else:
        private_skill_events = ()
    legal_actions = list(legal_actions)
    legal_actions.extend(skill_view.get("skill_actions", ()))
    winner_eligible = tuple(
        sorted(getattr(engine, "_trick_eligible_player_ids", ()))
    ) if current_round is not None else ()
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
        personal_round_multiplier=personal_round_multiplier,
        personal_round_bonus=personal_round_bonus,
        team_trick_counts=team_tricks,
        contract=contract,
        bidding_history=bidding_history,
        current_trick=current_trick,
        last_completed_trick=last_completed_trick,
        completed_tricks=completed_tricks,
        own_hand=own_hand,
        other_hand_counts=other_hand_counts,
        legal_actions=tuple(legal_actions),
        legal_cards=legal_cards,
        round_result=round_result,
        final_result=final_result,
        public_events=public_events,
        private_events=private_events,
        skills_enabled=skill_view["skills_enabled"],
        skill_hand=tuple(skill_view["skill_hand"]),
        skill_candidates=tuple(skill_view["skill_candidates"]),
        skill_selected_instance_id=skill_view["skill_selected_instance_id"],
        skill_reward=skill_view["skill_reward"],
        skill_actions=tuple(skill_view["skill_actions"]),
        skill_window=skill_window,
        public_skill_effects=tuple(skill_view["public_skill_effects"]),
        private_skill_events=private_skill_events,
        private_active_effects=tuple(skill_view["private_active_effects"]),
        private_trick_history=private_trick_history,
        private_history_access=bool(
            engine.skills_enabled and engine.skill_engine.has_history_access(player_id)
        ),
        pending_replay=(
            (
                {"player_id": engine._pending_replay["player_id"], "hidden": True}
                if engine.skills_enabled and engine.skill_engine.flash_active()
                else {
                    "player_id": engine._pending_replay["player_id"],
                    "card": card_to_dict(engine._pending_replay["card"]),
                }
            )
            if engine._pending_replay is not None
            else None
        ),
        public_hand_exposures=tuple(skill_view.get("public_hand_exposures", ())),
        hand_display_shuffled=bool(skill_view.get("hand_display_shuffled", False)),
        flash_active=flash_active,
        winner_eligible_player_ids=winner_eligible,
        legal_bids=tuple(legal_bids),
    )
