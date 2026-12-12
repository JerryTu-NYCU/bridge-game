from dataclasses import dataclass
from enum import Enum

from bridge_game.cards.card import Card, Rank, Suit
from bridge_game.cards.deck import Deck
from bridge_game.game.bid import Bid
from bridge_game.game.bidding import Bidding
from bridge_game.game.contract_assignment import assign_contract_to_teams
from bridge_game.game.game_state import GameState
from bridge_game.game.round import Round


class GamePhase(Enum):
    ROUND_START = "round_start"
    DEAL = "deal"
    BIDDING = "bidding"
    TRICK_START = "trick_start"
    PLAYER_TURN = "player_turn"
    TRICK_END = "trick_end"
    ROUND_SETTLEMENT = "round_settlement"
    ROUND_END = "round_end"
    GAME_END = "game_end"


@dataclass(frozen=True)
class GameAction:
    """A small programmatic input boundary for the engine.

    Network serialization is intentionally deferred to Phase 2.  The object
    nevertheless gives Terminal and future clients one common action shape.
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

    def __init__(self, players, teams, random_source=None):
        self.players = list(players)
        self.teams = list(teams)
        self.random_source = random_source
        self.game_state = GameState(self.players, self.teams)

        self.phase = GamePhase.ROUND_START
        self.bidding = None
        self.current_round = None
        self.contract_assignment = None
        self.last_round_result = None
        self._deal_validated = False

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

        self.deal_cards()
        self.bidding = Bidding([player.player_id for player in self.players])
        self.current_round = None
        self.contract_assignment = None
        self.last_round_result = None
        self.phase = GamePhase.BIDDING
        return self.bidding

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

    def submit_bid(self, player_id, bid: Bid):
        self._require_phase(GamePhase.BIDDING)
        self.bidding.make_bid(player_id, bid)
        return self._open_contract_if_finished()

    def pass_turn(self, player_id):
        self._require_phase(GamePhase.BIDDING)
        self.bidding.pass_turn(player_id)
        return self._open_contract_if_finished()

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

        winner = self.current_round.play_card(player, card)
        if self._deal_validated:
            self._validate_active_cards()

        if winner is None:
            self.phase = GamePhase.PLAYER_TURN
            return None

        self.phase = GamePhase.TRICK_END
        self.game_state.score_current_round_progress()
        if self.current_round.is_complete:
            self.phase = GamePhase.ROUND_SETTLEMENT
        else:
            self.phase = GamePhase.PLAYER_TURN
        return winner

    def finish_round(self):
        if self.phase != GamePhase.ROUND_SETTLEMENT:
            if self.current_round is None or not self.current_round.is_complete:
                self._require_phase(GamePhase.ROUND_SETTLEMENT)
            self.phase = GamePhase.ROUND_SETTLEMENT
        self._require_phase(GamePhase.ROUND_SETTLEMENT)
        result = self.game_state.complete_current_round()
        self.last_round_result = result
        self.current_round = None
        self.contract_assignment = None
        self.phase = GamePhase.GAME_END if self.is_finished else GamePhase.ROUND_END
        return result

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
        return round_

    def _open_contract_if_finished(self):
        if not self.bidding.finished:
            return None
        if not self.bidding.result.has_contract:
            self.begin_round()
            return None

        round_ = Round(
            self.players,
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
        self.phase = GamePhase.PLAYER_TURN
        return round_

    def _player_by_id(self, player_id):
        matches = [player for player in self.players if player.player_id == player_id]
        if len(matches) != 1:
            raise ValueError("Player ID must match exactly one game player")
        return matches[0]

    def _require_phase(self, phase):
        if self.phase != phase:
            raise ValueError(f"Game is not in {phase.value} phase")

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
