from dataclasses import dataclass
from enum import Enum

from bridge_game.cards.card import Card, Rank, Suit
from bridge_game.cards.deck import Deck
from bridge_game.game.bid import Bid
from bridge_game.game.bidding import Bidding
from bridge_game.game.contract_assignment import assign_contract_to_teams
from bridge_game.game.game_state import GameState
from bridge_game.game.round import Round
from bridge_game.game.actions import (
    ActionErrorCode,
    ActionRequest,
    ActionResult,
    ActionType,
)


class GamePhase(Enum):
    ROUND_START = "round_start"
    SKILL_OFFER = "skill_offer"
    SKILL_SELECTION = "skill_selection"
    DEAL = "deal"
    PRE_BIDDING = "pre_bidding"
    BIDDING = "bidding"
    BEFORE_BID = "before_bid"
    BID_COMMITTED = "bid_committed"
    BIDDING_END = "bidding_end"
    POST_BIDDING = "post_bidding"
    TRICK_START = "trick_start"
    BEFORE_PLAY = "before_play"
    PLAY_ATTEMPT = "play_attempt"
    CARD_COMMITTED = "card_committed"
    PLAYER_TURN = "player_turn"
    TRICK_RESOLVE = "trick_resolve"
    TRICK_END = "trick_end"
    ROUND_SETTLEMENT = "round_settlement"
    ROUND_END = "round_end"
    POST_ROUND = "post_round"
    ROUND_CLEANUP = "round_cleanup"
    GAME_END = "game_end"


@dataclass(frozen=True)
class GameAction:
    """A small programmatic input boundary for the engine.

    This is the backwards-compatible in-process action shape.  Network-safe
    requests are represented by :class:`ActionRequest` below.
    """

    actor_id: object
    action_type: str
    value: object = None


class GameEngine:
    """UI-independent controller for the existing four-player game rules."""

    EXPECTED_CARDS = frozenset(
        Card(suit, rank)
        for suit in Suit
        for rank in Rank
    )

    def __init__(
        self,
        players,
        teams,
        random_source=None,
        skills_enabled=False,
        skill_registry=None,
    ):
        self.players = list(players)
        self.random_source = random_source
        self.game_state = GameState(self.players, teams)
        self.teams = self.game_state.teams

        self.phase = GamePhase.ROUND_START
        self.bidding = None
        self.current_round = None
        self.contract_assignment = None
        self.last_round_result = None
        self._deal_validated = False
        self._state_revision = 0
        self._bidding_attempt = 0
        self._processed_action_requests = {}
        self._public_events = []
        self._private_events = {}
        from bridge_game.skills.engine import SkillEngine

        self.skills_enabled = bool(skills_enabled)
        self.skill_engine = SkillEngine(
            [player.player_id for player in self.players],
            random_source=random_source,
            enabled=self.skills_enabled,
            registry=skill_registry,
        )
        self._skill_public_seen = set()
        self._skill_private_seen = set()

    @property
    def current_player(self):
        if self.phase == GamePhase.BIDDING and self.bidding is not None:
            return self._player_by_id(self.bidding.current_player)
        if self.phase in {
            GamePhase.TRICK_START,
            GamePhase.PLAYER_TURN,
            GamePhase.TRICK_END,
            GamePhase.ROUND_SETTLEMENT,
        } and self.current_round is not None:
            return self.current_round.current_player
        return None

    @property
    def is_finished(self):
        return self.game_state.is_finished

    @property
    def state_revision(self):
        return self._state_revision

    @property
    def is_game_end(self):
        return self.phase == GamePhase.GAME_END

    @property
    def action_window(self):
        skill_window = self.skill_engine.action_window
        if skill_window is not None:
            return skill_window
        if self.phase in {GamePhase.SKILL_OFFER, GamePhase.SKILL_SELECTION}:
            return None
        if self.phase == GamePhase.BIDDING and self.bidding is not None:
            return (
                f"bidding:r{self.game_state.current_round_number}:"
                f"a{self._bidding_attempt}:turn{self.bidding.current_index}"
            )
        if self.phase == GamePhase.PLAYER_TURN and self.current_round is not None:
            return (
                f"play_card:r{self.game_state.current_round_number}:"
                f"trick{len(self.current_round.completed_tricks) + 1}:"
                f"player{self.current_round.current_player.player_id}"
            )
        if self.phase == GamePhase.ROUND_SETTLEMENT:
            return f"round_settlement:r{self.game_state.current_round_number}"
        if self.phase == GamePhase.POST_ROUND:
            return f"post_round:r{self.game_state.current_round_number}"
        return None

    def begin_round(self):
        """Deal a fresh round and open its bidding phase."""
        if self.game_state.is_finished:
            raise ValueError("Cannot start a round after the game is finished")
        can_restart_bidding = (
            self.phase == GamePhase.BIDDING
            and self.bidding is not None
            and self.bidding.finished
            and not self.bidding.result.has_contract
        )
        if self.phase not in {GamePhase.ROUND_START, GamePhase.ROUND_END} and not can_restart_bidding:
            raise ValueError("A round is already in progress")

        self.current_round = None
        self.contract_assignment = None
        self.last_round_result = None
        if self.skills_enabled:
            self.phase = GamePhase.SKILL_OFFER
            self.skill_engine.start_round(self.game_state.current_round_number)
            self._sync_skill_events()
            self.phase = GamePhase.SKILL_SELECTION
            self._record_event(
                "SKILL_OFFER_STARTED",
                {"round_number": self.game_state.current_round_number},
            )
            self._advance_revision()
            return None
        self.deal_cards()
        return self._start_bidding_after_deal()

    def deal_cards(self):
        """Clear existing hands and deal one complete standard deck."""
        can_restart_bidding = (
            self.phase == GamePhase.BIDDING
            and self.bidding is not None
            and self.bidding.finished
            and not self.bidding.result.has_contract
        )
        if self.phase not in {
            GamePhase.ROUND_START,
            GamePhase.ROUND_END,
            GamePhase.DEAL,
            GamePhase.SKILL_SELECTION,
        } and not can_restart_bidding:
            raise ValueError("Cards cannot be dealt during an active game phase")

        self.phase = GamePhase.DEAL
        for player in self.players:
            player.hand.cards.clear()

        deck = Deck(random_source=self.random_source)
        for _ in range(Round.TRICKS_PER_ROUND):
            for player in self.players:
                player.receive_card(deck.draw())

        self._validate_dealt_cards()
        self._deal_validated = True
        self.phase = GamePhase.ROUND_START
        self._advance_revision()

    def _start_bidding_after_deal(self):
        self._bidding_attempt += 1
        self.bidding = Bidding(
            [player.player_id for player in self.game_state.players_in_seat_order()]
        )
        self.phase = GamePhase.PRE_BIDDING
        self._record_event(
            "PRE_BIDDING",
            {"round_number": self.game_state.current_round_number},
        )
        self.phase = GamePhase.BIDDING
        self._advance_revision()
        return self.bidding

    def _complete_skill_selection(self):
        self.deal_cards()
        self._record_event(
            "SKILL_SELECTION_FINISHED",
            {"round_number": self.game_state.current_round_number},
        )
        return self._start_bidding_after_deal()

    def submit_bid(self, player_id, bid: Bid):
        self._require_phase(GamePhase.BIDDING)
        self.bidding.make_bid(player_id, bid)
        self._resolve_skill_event("BEFORE_BID", "BID_COMMITTED", {"player_id": player_id})
        self._record_event(
            "BID_ACCEPTED",
            {"player_id": player_id, "bid": bid},
        )
        result = self._open_contract_if_finished()
        self._advance_revision()
        return result

    def pass_turn(self, player_id):
        self._require_phase(GamePhase.BIDDING)
        self.bidding.pass_turn(player_id)
        self._resolve_skill_event("BEFORE_BID", "BID_COMMITTED", {"player_id": player_id, "pass": True})
        self._record_event("PLAYER_PASSED", {"player_id": player_id})
        result = self._open_contract_if_finished()
        self._advance_revision()
        return result

    def submit_action(self, action: GameAction):
        if action.action_type == "bid":
            return self.submit_bid(action.actor_id, action.value)
        if action.action_type == "pass":
            return self.pass_turn(action.actor_id)
        if action.action_type == "play_card":
            return self.play_card(action.actor_id, action.value)
        raise ValueError(f"Unknown action type: {action.action_type}")

    def play_card(self, player_id, card):
        self._require_phase(GamePhase.PLAYER_TURN)
        player = self._player_by_id(player_id)
        if self.current_round.current_player is not player:
            raise ValueError("It is not this player's turn")

        self._resolve_skill_event(
            "BEFORE_PLAY",
            "PLAY_ATTEMPT",
            {"player_id": player_id, "card": card},
        )
        winner = self.current_round.play_card(player, card)
        self._resolve_skill_event(
            "PLAY_ATTEMPT",
            "CARD_COMMITTED",
            {"player_id": player_id, "card": card},
        )
        self._record_event(
            "CARD_PLAYED",
            {"player_id": player_id, "card": card},
        )
        if self._deal_validated:
            self._validate_active_cards()

        if winner is None:
            self.phase = GamePhase.PLAYER_TURN
            self._advance_revision()
            return None

        self.phase = GamePhase.TRICK_END
        self.game_state.score_current_round_progress()
        self._record_event(
            "TRICK_COMPLETED",
            {"winner_id": winner.player_id},
        )
        self._resolve_skill_event(
            "TRICK_END",
            "TRICK_RESOLVE",
            {"winner_id": winner.player_id},
        )
        if self.current_round.is_complete:
            self.phase = GamePhase.ROUND_SETTLEMENT
        else:
            self.phase = GamePhase.PLAYER_TURN
        self._advance_revision()
        return winner

    def finish_round(self):
        if self.phase != GamePhase.ROUND_SETTLEMENT:
            if self.current_round is None or not self.current_round.is_complete:
                self._require_phase(GamePhase.ROUND_SETTLEMENT)
            self.phase = GamePhase.ROUND_SETTLEMENT
        self._require_phase(GamePhase.ROUND_SETTLEMENT)
        self._resolve_skill_event(
            "ROUND_SETTLEMENT",
            "ROUND_SETTLEMENT",
            {"round_number": self.game_state.current_round_number},
        )
        result = self.game_state.complete_current_round()
        self.last_round_result = result
        if self.skills_enabled:
            self.skill_engine.settle_reward(
                result.contract_met,
                result.contract_assignment.bidder_id,
            )
            self.skill_engine.end_round()
            self._sync_skill_events()
        self.current_round = None
        self.contract_assignment = None
        self._record_event(
            "ROUND_COMPLETED",
            {"round_number": result.round_number},
        )
        self.phase = GamePhase.POST_ROUND if self.is_finished else GamePhase.ROUND_END
        self._advance_revision()
        return result

    def complete_post_round(self):
        """Complete the empty, controlled post-round window.

        The explicit boundary lets the optional SkillEngine complete trusted
        post-round work before the final result is announced. Team/seat swaps
        are allowed while this method has not yet been called.
        """
        if self.phase != GamePhase.POST_ROUND:
            raise ValueError("Game is not in post-round phase")
        if self.skills_enabled:
            self._resolve_skill_event(
                "POST_ROUND",
                "POST_ROUND",
                {"round_number": self.game_state.current_round_number},
            )
            self.skill_engine.end_round()
            self._sync_skill_events()
        self.phase = GamePhase.ROUND_CLEANUP
        self.game_state.mark_game_end()
        self.phase = GamePhase.GAME_END
        final_result = self.game_state.final_result
        from bridge_game.game.serialization import final_result_to_dict

        self._record_event(
            "GAME_COMPLETED",
            {"final_result": final_result_to_dict(final_result)},
        )
        self._advance_revision()
        return final_result

    def build_player_view(self, player_id, include_events=False):
        from bridge_game.game.player_view import build_player_view

        return build_player_view(self, player_id, include_events=include_events)

    def handle_action(self, authenticated_player_id, action_request):
        """Validate and apply a client-shaped request.

        ``authenticated_player_id`` is the trusted identity supplied by a
        future session layer.  The request's optional actor_id is never used
        as an authority source.
        """
        if isinstance(action_request, dict):
            try:
                action_request = ActionRequest.from_dict(action_request)
            except (TypeError, ValueError):
                action_request = None
        elif isinstance(action_request, str):
            try:
                action_request = ActionRequest.from_json(action_request)
            except (TypeError, ValueError):
                action_request = None
        if not isinstance(action_request, ActionRequest):
            return self._action_failure(
                None,
                ActionErrorCode.INVALID_REQUEST,
                "Action request must be an ActionRequest",
            )

        request_id = action_request.request_id
        try:
            self._player_by_id(authenticated_player_id)
        except ValueError:
            return self._action_failure(
                request_id,
                ActionErrorCode.UNKNOWN_PLAYER,
                "Authenticated player does not belong to this game",
            )

        fingerprint = self._request_fingerprint(authenticated_player_id, action_request)
        request_key = (authenticated_player_id, request_id)
        previous = self._processed_action_requests.get(request_key)
        if previous is not None:
            previous_fingerprint, previous_result = previous
            if previous_fingerprint != fingerprint:
                return self._action_failure(
                    request_id,
                    ActionErrorCode.REQUEST_ID_CONFLICT,
                    "request_id was already used for different action data",
                )
            return previous_result
        if (
            action_request.actor_id is not None
            and action_request.actor_id != authenticated_player_id
        ):
            result = self._action_failure(
                request_id,
                ActionErrorCode.ACTOR_MISMATCH,
                "Request actor_id does not match authenticated player",
            )
            self._remember_action(request_key, fingerprint, result)
            return result
        is_shared_skill_submission = action_request.action_type in {
            ActionType.SELECT_SKILL,
            ActionType.SUBMIT_SECRET_CHOICE,
        }
        if (
            action_request.expected_state_revision is not None
            and action_request.expected_state_revision != self.state_revision
            and not is_shared_skill_submission
        ):
            result = self._action_failure(
                request_id,
                ActionErrorCode.STALE_STATE_REVISION,
                "State revision is no longer current",
            )
            self._remember_action(request_key, fingerprint, result)
            return result
        if (
            action_request.expected_action_window is not None
            and action_request.expected_action_window != self.action_window
        ):
            result = self._action_failure(
                request_id,
                ActionErrorCode.STALE_ACTION_WINDOW,
                "Action window is no longer current",
            )
            self._remember_action(request_key, fingerprint, result)
            return result
        if action_request.action_type not in ActionType.SUPPORTED:
            result = self._action_failure(
                request_id,
                ActionErrorCode.INVALID_ACTION_TYPE,
                "Action type is not enabled in this phase",
            )
            self._remember_action(request_key, fingerprint, result)
            return result
        if self.phase == GamePhase.GAME_END:
            result = self._action_failure(
                request_id,
                ActionErrorCode.GAME_ENDED,
                "Game has formally ended",
            )
            self._remember_action(request_key, fingerprint, result)
            return result

        event_start = len(self._public_events)

        if action_request.action_type in {
            ActionType.SELECT_SKILL,
            ActionType.SUBMIT_SECRET_CHOICE,
        }:
            if not self.skills_enabled or self.phase != GamePhase.SKILL_SELECTION:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.SKILL_NOT_AVAILABLE,
                    "Skill selection is not active",
                )
            instance_id = action_request.parameters.get(
                "instance_id",
                action_request.parameters.get("skill_instance_id"),
            )
            window_id = action_request.parameters.get(
                "window_id",
                self.skill_engine.selection_window_id,
            )
            try:
                complete = self.skill_engine.submit_selection(
                    authenticated_player_id,
                    window_id,
                    instance_id,
                )
                if complete:
                    self._complete_skill_selection()
                else:
                    # Shared submissions intentionally advance the server
                    # revision without invalidating other participants' old
                    # revisions; their window_id remains authoritative.
                    self._advance_revision()
            except (TypeError, ValueError) as error:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_SKILL_CHOICE,
                    str(error),
                )
        elif action_request.action_type == ActionType.USE_SKILL:
            if not self.skills_enabled:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.SKILL_NOT_AVAILABLE,
                    "Skill mode is disabled",
                )
            try:
                window_id = action_request.parameters.get("window_id", self.action_window)
                instance_id = action_request.parameters.get(
                    "instance_id",
                    action_request.parameters.get("skill_instance_id"),
                )
                parameters = action_request.parameters.get("skill_parameters", {})
                self.skill_engine.use_skill(
                    authenticated_player_id,
                    window_id,
                    instance_id,
                    parameters,
                )
                self._advance_revision()
            except ValueError as error:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.SKILL_UNIMPLEMENTED
                    if "not implemented" in str(error).lower()
                    else ActionErrorCode.INVALID_SKILL,
                    str(error),
                )
        elif action_request.action_type == ActionType.SKIP_SKILL:
            if not self.skills_enabled:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.SKILL_NOT_AVAILABLE,
                    "Skill mode is disabled",
                )
            try:
                self.skill_engine.skip_skill(
                    authenticated_player_id,
                    action_request.parameters.get("window_id", self.action_window),
                )
                self._advance_revision()
            except (TypeError, ValueError) as error:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_SKILL,
                    str(error),
                )
        elif action_request.action_type in {
            ActionType.SKILL_RESPONSE,
            ActionType.REPLAY_CARD,
        }:
            return self._remember_and_return(
                request_key,
                fingerprint,
                ActionErrorCode.INVALID_ACTION_TYPE,
                f"{action_request.action_type} is reserved for a later skill phase",
            )
        elif action_request.action_type == ActionType.BID:
            if self.phase != GamePhase.BIDDING:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_PHASE,
                    "BID is only accepted during bidding",
                )
            if self.current_player.player_id != authenticated_player_id:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.NOT_YOUR_TURN,
                    "It is not this player's bidding turn",
                )
            try:
                bid = self._bid_from_parameters(action_request.parameters)
            except (TypeError, ValueError) as error:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_BID,
                    str(error),
                )
            try:
                self.submit_bid(authenticated_player_id, bid)
            except ValueError as error:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_BID,
                    str(error),
                )
        elif action_request.action_type == ActionType.PASS:
            if self.phase != GamePhase.BIDDING:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_PHASE,
                    "PASS is only accepted during bidding",
                )
            if action_request.parameters:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_REQUEST,
                    "PASS does not accept parameters",
                )
            if self.current_player.player_id != authenticated_player_id:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.NOT_YOUR_TURN,
                    "It is not this player's bidding turn",
                )
            try:
                self.pass_turn(authenticated_player_id)
            except ValueError as error:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_PHASE,
                    str(error),
                )
        else:  # PLAY_CARD
            if self.phase != GamePhase.PLAYER_TURN:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_PHASE,
                    "PLAY_CARD is only accepted during a player turn",
                )
            if self.current_player.player_id != authenticated_player_id:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.NOT_YOUR_TURN,
                    "It is not this player's card-play turn",
                )
            try:
                card = self._card_from_parameters(action_request.parameters)
            except (TypeError, ValueError) as error:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_CARD,
                    str(error),
                )
            try:
                self.play_card(authenticated_player_id, card)
            except ValueError as error:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_CARD,
                    str(error),
                )

        self._sync_skill_events()
        result = ActionResult(
            request_id=request_id,
            accepted=True,
            error_code=None,
            error_message=None,
            state_revision=self.state_revision,
            public_events=tuple(self._public_events[event_start:]),
            private_events=tuple(self._private_events.get(authenticated_player_id, ())),
        )
        self._remember_action(request_key, fingerprint, result)
        return result

    def handle_action_json(self, authenticated_player_id, raw_json):
        try:
            request = ActionRequest.from_json(raw_json)
        except (TypeError, ValueError):
            return self._action_failure(
                None,
                ActionErrorCode.INVALID_REQUEST,
                "Invalid ActionRequest JSON",
            )
        return self.handle_action(authenticated_player_id, request)

    def seat_of(self, player_id):
        return self.game_state.seat_of(player_id)

    def team_of(self, player_id):
        return self.game_state.team_of(player_id)

    def team_score(self, team_or_id):
        return self.game_state.team_score(team_or_id)

    def team_trick_count(self, team_or_id):
        return self.game_state.team_trick_count(team_or_id)

    def swap_seats(self, player_a_id, player_b_id):
        self._require_dynamic_operation_phase()
        self.game_state.swap_seats(player_a_id, player_b_id)
        self._refresh_contract_assignment()
        self._advance_revision()

    def swap_teams(self, player_a_id, player_b_id):
        self._require_dynamic_operation_phase()
        self.game_state.swap_teams(player_a_id, player_b_id)
        self._refresh_contract_assignment()
        self._advance_revision()

    def swap_seats_and_teams(self, player_a_id, player_b_id):
        self._require_dynamic_operation_phase()
        self.game_state.swap_seats_and_teams(player_a_id, player_b_id)
        self._refresh_contract_assignment()
        self._advance_revision()

    def start_prepared_round(self, round_):
        """Attach an already prepared Round for tests or controlled callers."""
        if self.game_state.is_finished:
            raise ValueError("Cannot start a round after the game is finished")
        if self.phase not in {GamePhase.ROUND_START, GamePhase.ROUND_END}:
            raise ValueError("A round is already in progress")
        if round_.bidding_result is None:
            raise ValueError("Prepared round must have a bidding result")

        self.game_state.start_round(round_)
        self.current_round = round_
        self.contract_assignment = assign_contract_to_teams(
            round_.bidding_result,
            self.players,
            self.teams,
        )
        self.bidding = None
        self._deal_validated = False
        self.phase = GamePhase.PLAYER_TURN
        self._advance_revision()
        return round_

    def _open_contract_if_finished(self):
        if not self.bidding.finished:
            return None
        if not self.bidding.result.has_contract:
            self._record_event("ALL_PLAYERS_PASSED", {})
            # A full-pass redeal is a new bidding attempt inside the same
            # round.  Skill candidates, rewards and held skills are not
            # recreated here.
            self.deal_cards()
            self._start_bidding_after_deal()
            self._record_event("CARDS_REDEALT", {})
            return None

        round_ = Round(
            self.game_state.players_in_seat_order(),
            leader_index=self.game_state.current_round_number - 1,
        )
        round_.set_bidding_result(self.bidding.result)
        self.game_state.start_round(round_)
        self.current_round = round_
        self.contract_assignment = assign_contract_to_teams(
            round_.bidding_result,
            self.players,
            self.teams,
        )
        self.phase = GamePhase.POST_BIDDING
        self._record_event(
            "BIDDING_END",
            {
                "round_number": self.game_state.current_round_number,
                "bidder_id": round_.bidding_result.bidder_id,
            },
        )
        self.phase = GamePhase.PLAYER_TURN
        return round_

    def _refresh_contract_assignment(self):
        if self.current_round is not None and self.current_round.bidding_result is not None:
            self.contract_assignment = self.game_state.current_contract_assignment

    def _player_by_id(self, player_id):
        matches = [player for player in self.players if player.player_id == player_id]
        if len(matches) != 1:
            raise ValueError("Player ID must match exactly one game player")
        return matches[0]

    def _require_phase(self, phase):
        if self.phase != phase:
            raise ValueError(f"Game is not in {phase.value} phase")

    def _require_dynamic_operation_phase(self):
        if self.phase == GamePhase.GAME_END:
            raise ValueError("Game has formally ended")

    def _advance_revision(self):
        self._state_revision += 1

    def _record_event(self, event_type, payload, recipient_player_id=None):
        from bridge_game.game.events import GameEvent

        event = GameEvent(
            event_type=event_type,
            payload=payload,
            recipient_player_id=recipient_player_id,
        )
        if recipient_player_id is None:
            self._public_events.append(event)
        else:
            events = self._private_events.setdefault(recipient_player_id, [])
            events.append(event)
            self._private_events[recipient_player_id] = events[-16:]
        return event

    def _sync_skill_events(self):
        """Forward SkillEngine events through the existing event channels."""
        for event in self.skill_engine.public_events:
            marker = id(event)
            if marker in self._skill_public_seen:
                continue
            self._skill_public_seen.add(marker)
            self._public_events.append(event)
        for player_id, events in self.skill_engine.private_events.items():
            target = self._private_events.setdefault(player_id, [])
            for event in events:
                marker = id(event)
                if marker in self._skill_private_seen:
                    continue
                self._skill_private_seen.add(marker)
                target.append(event)
            self._private_events[player_id] = target[-16:]

    def _resolve_skill_event(self, phase, event_type, payload=None):
        if not self.skills_enabled:
            return ()
        results = self.skill_engine.resolve_event(phase, event_type, payload)
        self._sync_skill_events()
        return results

    def _action_failure(self, request_id, error_code, error_message):
        return ActionResult(
            request_id=request_id,
            accepted=False,
            error_code=error_code,
            error_message=error_message,
            state_revision=self.state_revision,
        )

    def _remember_action(self, request_key, fingerprint, result):
        self._processed_action_requests[request_key] = (fingerprint, result)
        return result

    def _remember_and_return(self, request_key, fingerprint, error_code, message):
        return self._remember_action(
            request_key,
            fingerprint,
            self._action_failure(request_key[1], error_code, message),
        )

    def _request_fingerprint(self, authenticated_player_id, request):
        import json

        return json.dumps(
            {
                "authenticated_player_id": authenticated_player_id,
                "request": request.to_dict(),
            },
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        )

    @staticmethod
    def _bid_from_parameters(parameters):
        from collections.abc import Mapping
        from bridge_game.game.bid import Strain

        data = parameters.get("bid", parameters)
        if not isinstance(data, Mapping):
            raise TypeError("BID parameters must be an object")
        if set(data) - {"level", "strain"}:
            raise ValueError("BID contains unknown parameters")
        strain_value = data.get("strain")
        if not isinstance(strain_value, str):
            raise ValueError("BID strain is required")
        normalized = strain_value.strip().lower().replace(" ", "_")
        strain = next(
            (
                candidate
                for candidate in Strain
                if candidate.name.lower() == normalized
                or candidate.value == data.get("strain")
            ),
            None,
        )
        if strain is None:
            raise ValueError("Unknown BID strain")
        return Bid(data.get("level"), strain)

    @staticmethod
    def _card_from_parameters(parameters):
        from collections.abc import Mapping
        from bridge_game.cards.card import Card, Rank, Suit

        data = parameters.get("card", parameters)
        if not isinstance(data, Mapping):
            raise TypeError("PLAY_CARD parameters must be an object")
        if set(data) - {"suit", "rank"}:
            raise ValueError("PLAY_CARD contains unknown parameters")
        suit_value = data.get("suit")
        rank_value = data.get("rank")
        suit = next(
            (
                candidate for candidate in Suit
                if candidate.value == suit_value
                or candidate.name.lower() == str(suit_value).lower()
            ),
            None,
        )
        rank = next((candidate for candidate in Rank if candidate.value == rank_value), None)
        if suit is None or rank is None:
            raise ValueError("Card must contain a valid suit and rank")
        return Card(suit, rank)

    def _validate_dealt_cards(self):
        cards = [card for player in self.players for card in player.hand.cards]
        if len(cards) != 52 or len(set(cards)) != 52 or set(cards) != self.EXPECTED_CARDS:
            raise ValueError("Dealt cards must be one complete unique 52-card deck")

    def _validate_active_cards(self):
        hands = [card for player in self.players for card in player.hand.cards]
        played = [
            card
            for trick in self.current_round.completed_tricks
            for _, card in trick.plays
        ]
        current = []
        if self.current_round.current_trick not in self.current_round.completed_tricks:
            current = [card for _, card in self.current_round.current_trick.plays]
        cards = hands + played + current
        if len(cards) != 52 or len(set(cards)) != 52 or set(cards) != self.EXPECTED_CARDS:
            raise ValueError("Active game cards must remain one complete unique deck")
