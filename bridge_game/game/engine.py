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
from bridge_game.skills.effects import EffectResolution, ScoreModifier
from bridge_game.skills.phase6b_rules import PHASE6B_RULE_DEFAULTS
from bridge_game.skills.windows import SkillWindowError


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
        self._post_bidding_remaining = []
        self._before_play_player_id = None
        self._forced_cards = {}
        self._pending_replay = None
        self._post_round_effects_processed = False
        if self.skills_enabled:
            self._register_phase6b_skills()
            self.skill_engine.set_disc_resolver(self._disc_resolver)

    @property
    def current_player(self):
        if self.phase == GamePhase.POST_BIDDING:
            for window in self.skill_engine.windows._activation_windows.values():
                if not window.closed:
                    return self._player_by_id(window.player_id)
            return None
        if self.phase == GamePhase.BIDDING and self.bidding is not None:
            return self._player_by_id(self.bidding.current_player)
        if self.phase in {
            GamePhase.TRICK_START,
            GamePhase.BEFORE_PLAY,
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
            if self._pending_replay is not None:
                return (
                    f"replay_card:r{self.game_state.current_round_number}:"
                    f"trick{len(self.current_round.completed_tricks) + 1}:"
                    f"player{self.current_round.current_player.player_id}"
                )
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

    def legal_cards_for(self, player_id):
        """Return the currently authorized ordinary cards for one player."""
        if self.current_round is None or self.current_player is None:
            return ()
        player = self._player_by_id(player_id)
        if self.current_player is not player or self.phase != GamePhase.PLAYER_TURN:
            return ()
        lead_suit = self.current_round.current_trick.lead_suit
        legal = [
            card
            for card in player.hand.cards
            if self._card_is_legal(player, card, lead_suit)
        ]
        forced = self._forced_cards.get(self._turn_key(player_id))
        pending = self._pending_replay
        if pending is not None and pending["player_id"] == player_id:
            legal = [card for card in legal if card != pending["card"]]
        if forced is not None:
            return (forced,) if forced in legal else ()
        return tuple(legal)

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
        self._pending_replay = None
        self._post_round_effects_processed = False
        self._forced_cards = {}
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

    def play_card(self, player_id, card, *, replay=False):
        self._require_phase(GamePhase.PLAYER_TURN)
        player = self._player_by_id(player_id)
        if self.current_round.current_player is not player:
            raise ValueError("It is not this player's turn")
        pending_replay = self._pending_replay
        if replay:
            if pending_replay is None or pending_replay["player_id"] != player_id:
                raise ValueError("There is no replay card window for this player")
            if card == pending_replay["card"]:
                raise ValueError("The withdrawn card cannot be played again")
        elif pending_replay is not None:
            raise ValueError("A different legal card is required after the withdrawn card")
        if card not in player.hand.cards:
            raise ValueError("Card is not in the player's hand")
        if not self._card_is_legal(
            player,
            card,
            self.current_round.current_trick.lead_suit,
        ):
            raise ValueError("Illegal card")
        forced = self._forced_cards.get(self._turn_key(player_id))
        if forced is not None and card != forced:
            raise ValueError("A skill effect requires a different card")

        if not replay:
            self._resolve_skill_event(
                "BEFORE_PLAY",
                "PLAY_ATTEMPT",
                {"player_id": player_id, "card": card},
            )
            if self._pending_replay is not None:
                self._record_event(
                    "CARD_RETRACTED",
                    {
                        "player_id": player_id,
                        "card": self._card_payload(card),
                        "skill_number": 20,
                    },
                )
                self._advance_revision()
                return None
        winner = self.current_round.play_card(player, card)
        self._resolve_skill_event(
            "PLAY_ATTEMPT",
            "CARD_COMMITTED",
            {"player_id": player_id, "card": card},
        )
        if replay:
            self._pending_replay = None
        self._record_event(
            "CARD_PLAYED",
            {"player_id": player_id, "card": card},
        )
        if self._deal_validated:
            self._validate_active_cards()

        if winner is None:
            self.phase = GamePhase.PLAYER_TURN
            self._advance_revision()
            self._begin_before_play()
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
        if self.phase == GamePhase.PLAYER_TURN:
            self._resolve_skill_event(
                "TRICK_START",
                "TRICK_START",
                {
                    "trick_number": len(self.current_round.completed_tricks) + 1,
                    "leader_id": winner.player_id,
                },
            )
            self._begin_before_play()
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
        result = self.game_state.complete_current_round(
            self.skill_engine.score_modifiers if self.skills_enabled else ()
        )
        self.last_round_result = result
        if self.skills_enabled:
            self.skill_engine.settle_reward(
                result.contract_met,
                result.contract_assignment.bidder_id,
            )
        self.current_round = None
        self.contract_assignment = None
        self._record_event(
            "ROUND_COMPLETED",
            {"round_number": result.round_number},
        )
        # Every round passes through POST_ROUND.  This is required for a trap
        # deployed on trick 13 (notably skill 16) and keeps settlement ahead
        # of any seat/team mutation.
        self.phase = GamePhase.POST_ROUND
        if self.skills_enabled:
            self._resolve_skill_event(
                "POST_ROUND",
                "POST_ROUND",
                {"round_number": result.round_number},
            )
            self.skill_engine.end_round()
            self._sync_skill_events()
        self._post_round_effects_processed = True
        if not self.is_finished:
            self.phase = GamePhase.ROUND_END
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
        if self.skills_enabled and not self._post_round_effects_processed:
            self._resolve_skill_event(
                "POST_ROUND",
                "POST_ROUND",
                {"round_number": self.game_state.current_round_number},
            )
            self.skill_engine.end_round()
            self._sync_skill_events()
            self._post_round_effects_processed = True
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

        if action_request.action_type == ActionType.SELECT_SKILL:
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
        elif action_request.action_type == ActionType.SUBMIT_SECRET_CHOICE:
            if not self.skills_enabled:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.SKILL_NOT_AVAILABLE,
                    "Skill mode is disabled",
                )
            window_id = action_request.parameters.get("window_id", self.action_window)
            try:
                if self.phase == GamePhase.SKILL_SELECTION:
                    raise SkillWindowError("Use SELECT_SKILL during skill selection")
                if self.phase != GamePhase.BEFORE_PLAY:
                    raise SkillWindowError("Secret exchange is not active")
                cards = tuple(
                    self._card_from_parameters({"card": item})
                    for item in action_request.parameters.get("cards", ())
                )
                complete = self.skill_engine.submit_exchange(
                    authenticated_player_id,
                    window_id,
                    cards,
                )
                if complete:
                    self.skill_engine.close_exchange()
                    self._resolve_skill_event(
                        "BEFORE_PLAY",
                        "SKILL_EXCHANGE_READY",
                        {"window_id": window_id},
                    )
                    self._finish_before_play()
                else:
                    self._advance_revision()
            except (TypeError, ValueError, SkillWindowError) as error:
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
                parameters = dict(action_request.parameters.get("skill_parameters", {}))
                instance = self.skill_engine.pool.get(instance_id)
                self._validate_phase6a_parameters(
                    authenticated_player_id,
                    instance.skill_id,
                    parameters,
                )
                _, effect = self.skill_engine.use_skill(
                    authenticated_player_id,
                    window_id,
                    instance_id,
                    parameters,
                )
                self._resolve_skill_event(
                    "POST_BIDDING" if self.phase == GamePhase.POST_BIDDING else "BEFORE_PLAY",
                    "SKILL_DEPLOYED",
                    {"effect_id": effect.effect_id, "player_id": authenticated_player_id},
                )
                self._advance_revision()
                self._after_skill_action()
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
                self._after_skill_action()
            except (TypeError, ValueError) as error:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_SKILL,
                    str(error),
                )
        elif action_request.action_type == ActionType.SKILL_RESPONSE:
            return self._remember_and_return(
                request_key,
                fingerprint,
                ActionErrorCode.INVALID_ACTION_TYPE,
                f"{action_request.action_type} is reserved for a later skill phase",
            )
        elif action_request.action_type == ActionType.REPLAY_CARD:
            if self.phase != GamePhase.PLAYER_TURN or self._pending_replay is None:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_PHASE,
                    "REPLAY_CARD is only accepted after a card has been withdrawn",
                )
            if self.current_player.player_id != authenticated_player_id:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.NOT_YOUR_TURN,
                    "It is not this player's replay turn",
                )
            try:
                card = self._card_from_parameters(action_request.parameters)
                self.play_card(authenticated_player_id, card, replay=True)
            except (TypeError, ValueError) as error:
                return self._remember_and_return(
                    request_key,
                    fingerprint,
                    ActionErrorCode.INVALID_CARD,
                    str(error),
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
        if self.skills_enabled:
            self.phase = GamePhase.POST_BIDDING
            self._post_bidding_remaining = [
                player.player_id
                for player in self.game_state.players_in_seat_order()
            ]
            self._advance_post_bidding()
        else:
            self.phase = GamePhase.PLAYER_TURN
        self._advance_revision()
        if not self.skills_enabled:
            self._begin_before_play()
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
        if self.skills_enabled:
            self._post_bidding_remaining = [
                player.player_id
                for player in self.game_state.players_in_seat_order()
            ]
            self._advance_post_bidding()
        else:
            self.phase = GamePhase.PLAYER_TURN
        return round_

    def _register_phase6b_skills(self):
        self.skill_engine.register_handler("skill_02", self._resolve_skill_02)
        self.skill_engine.register_handler("skill_05", self._resolve_skill_05)
        self.skill_engine.register_handler("skill_07", self._resolve_skill_07)
        self.skill_engine.register_handler("skill_13", self._resolve_skill_13)
        self.skill_engine.register_handler("skill_16", self._resolve_skill_16)
        self.skill_engine.register_handler("skill_17", self._resolve_skill_17)
        self.skill_engine.register_handler("skill_20", self._resolve_skill_20)

    _register_phase6a_skills = _register_phase6b_skills

    def _advance_post_bidding(self):
        if self.phase != GamePhase.POST_BIDDING:
            return
        while self._post_bidding_remaining:
            player_id = self._post_bidding_remaining.pop(0)
            window = self.skill_engine.open_activation_window(
                player_id,
                "POST_BIDDING",
            )
            if window is not None:
                self._advance_revision()
                return
        self.phase = GamePhase.PLAYER_TURN
        self._advance_revision()
        self._begin_before_play()

    def _begin_before_play(self):
        if not self.skills_enabled:
            return
        if self.phase != GamePhase.PLAYER_TURN or self.current_round is None:
            return
        player = self.current_round.current_player
        if player is None:
            return
        self._before_play_player_id = player.player_id
        self.phase = GamePhase.BEFORE_PLAY
        window = self.skill_engine.open_activation_window(
            player.player_id,
            "BEFORE_PLAY",
        )
        if window is not None:
            self._advance_revision()
            return
        self._finish_before_play()

    def _after_skill_action(self):
        if self.skill_engine.active_secret_window is not None:
            return
        if self.phase == GamePhase.POST_BIDDING:
            self._advance_post_bidding()
        elif self.phase == GamePhase.BEFORE_PLAY:
            self._finish_before_play()

    def _finish_before_play(self):
        if self.phase != GamePhase.BEFORE_PLAY or self.current_round is None:
            return
        player = self.current_round.current_player
        if player is None:
            return
        self._resolve_skill_event(
            "BEFORE_PLAY",
            "TARGET_PLAY_PREPARE",
            {"player_id": player.player_id},
        )
        self.phase = GamePhase.PLAYER_TURN
        self._advance_revision()

    def _turn_key(self, player_id):
        return (
            self.game_state.current_round_number,
            len(self.current_round.completed_tricks) + 1 if self.current_round else None,
            player_id,
        )

    @staticmethod
    def _card_is_legal(player, card, lead_suit):
        if lead_suit is None:
            return True
        has_lead = any(item.suit == lead_suit for item in player.hand.cards)
        return not has_lead or card.suit == lead_suit

    def _validate_phase6a_parameters(self, player_id, skill_id, parameters):
        if skill_id == "skill_13":
            if parameters:
                raise ValueError("Skill 13 does not accept parameters")
            if self.phase != GamePhase.POST_BIDDING:
                raise ValueError("Skill 13 is only available after bidding")
            return
        if skill_id == "skill_07":
            if parameters:
                raise ValueError("Skill 07 does not accept parameters")
            return
        if skill_id == "skill_05":
            if set(parameters) != {"count"}:
                raise ValueError("Skill 05 requires count 1, 2, or 3")
            count = parameters.get("count")
            if isinstance(count, bool) or count not in {1, 2, 3}:
                raise ValueError("Skill 05 count must be 1, 2, or 3")
            return
        if skill_id == "skill_02":
            if set(parameters) != {"target_player_id"}:
                raise ValueError("Skill 02 requires target_player_id")
            target_id = parameters["target_player_id"]
            target = self._player_by_id(target_id)
            if target_id == player_id:
                raise ValueError("Skill 02 cannot target yourself")
            if self.current_round is None:
                raise ValueError("Skill 02 requires an active trick")
            trick = self.current_round.current_trick
            if target is trick.leader:
                raise ValueError("Skill 02 cannot target the trick leader")
            if any(item is target for item, _ in trick.plays):
                raise ValueError("Skill 02 target has already played")
            return
        if skill_id == "skill_17":
            if parameters:
                raise ValueError("Skill 17 does not accept parameters")
            return
        if skill_id == "skill_20":
            if set(parameters) != {"target_player_id"}:
                raise ValueError("Skill 20 requires target_player_id")
            target_id = parameters["target_player_id"]
            target = self._player_by_id(target_id)
            if target_id == player_id:
                raise ValueError("Skill 20 cannot target yourself")
            if self.current_round is None:
                raise ValueError("Skill 20 requires an active trick")
            if any(item is target for item, _ in self.current_round.current_trick.plays):
                raise ValueError("Skill 20 target has already played")
            return
        if skill_id == "skill_16":
            if set(parameters) != {"target_player_id"}:
                raise ValueError("Skill 16 requires target_player_id")
            target_id = parameters["target_player_id"]
            if target_id == player_id:
                raise ValueError("Skill 16 cannot target yourself")
            target = self._player_by_id(target_id)
            if self.game_state.team_of(target_id) is self.game_state.team_of(player_id):
                raise ValueError("Skill 16 can only target an enemy player")
            return

    def _resolve_skill_13(self, effect, event, context):
        if event["event_type"] != "SKILL_DEPLOYED":
            return EffectResolution(effect.effect_id, "pending", False, "Waiting for deployment")
        modifier_id = f"{effect.effect_id}:score"
        if any(item.modifier_id == modifier_id for item in self.skill_engine.score_modifiers):
            return True
        self.skill_engine.add_score_modifier(
            ScoreModifier(
                modifier_id=modifier_id,
                owner_player_id=effect.owner_player_id,
                multiplier="1.25",
                source_instance_id=effect.instance_id,
            )
            )
        return EffectResolution(
            effect.effect_id,
            "pending",
            True,
            "Score modifier remains active until round settlement",
        )

    def _resolve_skill_17(self, effect, event, context):
        # Deployment is intentionally not a resolution event.  The effect
        # stays ACTIVE and private until the shared DISC hook consumes it or
        # round cleanup expires it.
        return EffectResolution(
            effect.effect_id,
            "pending",
            False,
            "Waiting for the next eligible skill resolution",
        )

    def _resolve_skill_07(self, effect, event, context):
        if event["event_type"] != "SKILL_DEPLOYED":
            return EffectResolution(effect.effect_id, "pending", False, "Waiting for deployment")
        self.skill_engine.grant_history_access(effect.owner_player_id)
        return EffectResolution(
            effect.effect_id,
            "pending",
            True,
            "Private trick history remains available until round end",
        )

    def _resolve_skill_02(self, effect, event, context):
        event_type = event["event_type"]
        if event_type == "SKILL_DEPLOYED":
            return EffectResolution(effect.effect_id, "pending", False, "Waiting for target turn")
        if event_type != "TARGET_PLAY_PREPARE":
            return EffectResolution(effect.effect_id, "pending", False, "Waiting for target turn")
        target_id = effect.parameters.get("target_player_id")
        if target_id != event["payload"].get("player_id"):
            return EffectResolution(effect.effect_id, "pending", False, "Waiting for target turn")
        player = self._player_by_id(target_id)
        trick = self.current_round.current_trick
        lead_suit = trick.lead_suit
        candidates = [
            card for card in player.hand.cards
            if lead_suit is not None and card.suit == lead_suit
        ]
        if not candidates and trick.trump is not None:
            candidates = [card for card in player.hand.cards if card.suit == trick.trump]
        if not candidates:
            return False
        forced = max(candidates, key=lambda card: card.rank.value)
        self._forced_cards[self._turn_key(target_id)] = forced
        return True

    def _resolve_skill_20(self, effect, event, context):
        event_type = event["event_type"]
        if event_type == "SKILL_DEPLOYED":
            return EffectResolution(
                effect.effect_id,
                "pending",
                False,
                "Waiting for target's first legal card",
            )
        target_id = effect.parameters.get("target_player_id")
        if event_type == "PLAY_ATTEMPT":
            if target_id != event["payload"].get("player_id"):
                return EffectResolution(effect.effect_id, "pending", False, "Waiting for target")
            if self._forced_cards.get(self._turn_key(target_id)) is not None:
                return False
            card = event["payload"].get("card")
            legal_alternatives = [
                candidate
                for candidate in self.legal_cards_for(target_id)
                if candidate != card
            ]
            if not legal_alternatives:
                return False
            self._pending_replay = {
                "player_id": target_id,
                "card": card,
                "effect_id": effect.effect_id,
                "skill_id": effect.skill_id,
            }
            return EffectResolution(
                effect.effect_id,
                "pending",
                True,
                "First card is withdrawn; waiting for a different legal card",
            )
        if event_type == "CARD_COMMITTED":
            if (
                self._pending_replay is not None
                and self._pending_replay["effect_id"] == effect.effect_id
            ):
                return True
            return EffectResolution(effect.effect_id, "pending", False, "Waiting for target")
        if event_type in {"TRICK_RESOLVE", "TRICK_END"} and not effect.first_resolved:
            return False
        return EffectResolution(effect.effect_id, "pending", False, "Waiting for target")

    def _resolve_skill_16(self, effect, event, context):
        if event["event_type"] == "SKILL_DEPLOYED":
            return EffectResolution(effect.effect_id, "pending", False, "Waiting for next trick start")
        if event["event_type"] not in {"TRICK_START", "POST_ROUND"}:
            return EffectResolution(effect.effect_id, "pending", False, "Waiting for next trick start")
        target_id = effect.parameters.get("target_player_id")
        if (
            PHASE6B_RULE_DEFAULTS["skill_16_recheck_enemy_at_resolution"]
            and self.game_state.team_of(target_id)
            is self.game_state.team_of(effect.owner_player_id)
        ):
            return False
        before_owner = self._identity_snapshot(effect.owner_player_id)
        before_target = self._identity_snapshot(target_id)
        self.game_state.swap_seats_and_teams(effect.owner_player_id, target_id)
        if self.current_round is not None:
            self._refresh_contract_assignment()
        after_owner = self._identity_snapshot(effect.owner_player_id)
        after_target = self._identity_snapshot(target_id)
        self._record_event(
            "SKILL_SEAT_TEAM_SWAPPED",
            {
                "skill_number": 16,
                "owner_player_id": effect.owner_player_id,
                "target_player_id": target_id,
                "before": {
                    "owner": before_owner,
                    "target": before_target,
                },
                "after": {
                    "owner": after_owner,
                    "target": after_target,
                },
            },
        )
        return True

    def _resolve_skill_05(self, effect, event, context):
        event_type = event["event_type"]
        if event_type == "SKILL_DEPLOYED":
            count = effect.parameters["count"]
            participants = self.game_state.players_in_seat_order()
            if any(len(player.hand) < count for player in participants):
                return False
            self.skill_engine.open_exchange_window(
                effect.effect_id,
                [player.player_id for player in participants],
                count,
                [player.player_id for player in participants],
                {player.player_id: tuple(player.hand.cards) for player in participants},
            )
            return EffectResolution(effect.effect_id, "pending", False, "Waiting for four secret submissions")
        if event_type != "SKILL_EXCHANGE_READY":
            return EffectResolution(effect.effect_id, "pending", False, "Waiting for exchange")
        context_data = self.skill_engine.exchange_context
        if context_data is None or context_data["effect_id"] != effect.effect_id:
            return EffectResolution(effect.effect_id, "pending", False, "Waiting for exchange")
        submissions = self.skill_engine.exchange_submissions()
        if set(submissions) != set(context_data["participant_ids"]):
            return EffectResolution(effect.effect_id, "pending", False, "Waiting for exchange")
        players = {player.player_id: player for player in self.players}
        for player_id, cards in submissions.items():
            if len(cards) != context_data["count"] or len(set(cards)) != len(cards):
                return False
            if not all(card in players[player_id].hand.cards for card in cards):
                return False
        order = context_data["seat_order"]
        for index, source_id in enumerate(order):
            target_id = order[(index + 1) % len(order)]
            for card in submissions[source_id]:
                players[source_id].hand.remove(card)
                players[target_id].hand.add(card)
        for player_id, cards in submissions.items():
            received = submissions[order[(order.index(player_id) - 1) % len(order)]]
            self.skill_engine._emit_private(
                player_id,
                "SKILL_EXCHANGE_COMPLETED",
                {
                    "sent": [
                        {"suit": card.suit.value, "rank": card.rank.value}
                        for card in cards
                    ],
                    "received": [
                        {"suit": card.suit.value, "rank": card.rank.value}
                        for card in received
                    ],
                },
            )
        if self._deal_validated:
            self._validate_active_cards()
        self.skill_engine.exchange_context = None
        return True

    def _disc_resolver(self, effect, event, context):
        """Return the earliest eligible pending DISC, if this effect qualifies.

        Eligibility is checked before the target handler runs so a DISC never
        consumes itself, an illegal action, or a naturally failing effect.
        The returned ActiveEffect is later consumed by SkillEngine, keeping
        physical-card ownership in one place.
        """
        if (
            PHASE6B_RULE_DEFAULTS["disc_cannot_cancel_disc"]
            and effect.skill_id == "skill_17"
        ) or effect.first_resolved:
            return None
        if not self._effect_ready_for_disc(effect, event):
            return None
        candidates = sorted(
            (
                candidate for candidate in self.skill_engine.effects
                if candidate.skill_id == "skill_17"
                and candidate.resolution_status == "pending"
                and candidate.owner_player_id != effect.owner_player_id
                and candidate.created_round == self.skill_engine.round_number
            ),
            key=lambda item: item.activation_sequence,
        )
        return candidates[0] if candidates else None

    def _effect_ready_for_disc(self, effect, event):
        event_type = event["event_type"]
        payload = event.get("payload", {})
        if event_type == "SKILL_DEPLOYED":
            if payload.get("effect_id") != effect.effect_id:
                return False
            if effect.skill_id in {"skill_13", "skill_07"}:
                return True
            if effect.skill_id == "skill_05":
                count = effect.parameters.get("count")
                return count in {1, 2, 3} and all(
                    len(player.hand) >= count
                    for player in self.game_state.players_in_seat_order()
                )
            return False
        if event_type == "TARGET_PLAY_PREPARE" and effect.skill_id == "skill_02":
            target_id = effect.parameters.get("target_player_id")
            if target_id != payload.get("player_id"):
                return False
            return self._forced_card_candidate(target_id) is not None
        if event_type == "PLAY_ATTEMPT" and effect.skill_id == "skill_20":
            target_id = effect.parameters.get("target_player_id")
            if target_id != payload.get("player_id"):
                return False
            if self._forced_cards.get(self._turn_key(target_id)) is not None:
                return False
            card = payload.get("card")
            return bool(
                self._legal_cards_for_player(target_id, exclude_card=card)
            )
        if event_type in {"TRICK_START", "POST_ROUND"} and effect.skill_id == "skill_16":
            target_id = effect.parameters.get("target_player_id")
            return self.game_state.team_of(target_id) is not self.game_state.team_of(effect.owner_player_id)
        return False

    def _forced_card_candidate(self, target_id):
        player = self._player_by_id(target_id)
        trick = self.current_round.current_trick
        lead_suit = trick.lead_suit
        candidates = [
            card for card in player.hand.cards
            if lead_suit is not None and card.suit == lead_suit
        ]
        if not candidates and trick.trump is not None:
            candidates = [card for card in player.hand.cards if card.suit == trick.trump]
        return max(candidates, key=lambda card: card.rank.value) if candidates else None

    def _legal_cards_for_player(self, player_id, exclude_card=None):
        player = self._player_by_id(player_id)
        trick = self.current_round.current_trick
        cards = [
            card for card in player.hand.cards
            if self._card_is_legal(player, card, trick.lead_suit)
            and card != exclude_card
        ]
        return cards

    def _identity_snapshot(self, player_id):
        return {
            "player_id": player_id,
            "seat_id": self.game_state.seat_of(player_id).value,
            "team_id": self.game_state.team_of(player_id).team_id,
        }

    @staticmethod
    def _card_payload(card):
        return {"suit": card.suit.value, "rank": card.rank.value}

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
