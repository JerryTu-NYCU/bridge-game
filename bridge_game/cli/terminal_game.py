from bridge_game.game.engine import GameEngine
from bridge_game.game.actions import ActionRequest, ActionType
from bridge_game.game.scoring import BaseScoringPolicy
from bridge_game.players.player import Player
from bridge_game.players.team import Team

from bridge_game.cli.terminal_display import TerminalDisplay
from bridge_game.cli.terminal_input import TerminalInput


class TerminalGame:
    def __init__(
        self,
        terminal_input=None,
        display=None,
        clear_fn=None,
        skills_enabled=False,
    ):
        self.input = terminal_input or TerminalInput()
        self.display = display or TerminalDisplay()
        self.clear = clear_fn or self._clear_screen
        self.players = [
            Player("N", "North", "North"),
            Player("E", "East", "East"),
            Player("S", "South", "South"),
            Player("W", "West", "West"),
        ]
        self.teams = [
            Team("North / South", self.players[0], self.players[2]),
            Team("East / West", self.players[1], self.players[3]),
        ]
        self.skills_enabled = bool(skills_enabled)
        self.engine = GameEngine(
            self.players,
            self.teams,
            skills_enabled=self.skills_enabled,
        )
        self.game_state = self.engine.game_state
        self.scoring_policy = BaseScoringPolicy()
        self._request_number = 0

    def run(self):
        while not self.engine.is_game_end:
            round_ = self._prepare_round()
            if self.engine.current_round is None:
                self.engine.start_prepared_round(round_)
            assignment = self.engine.contract_assignment
            self._play_round(round_, assignment)
            result = self.engine.finish_round()
            self.display.round_result(result, self.players)
            if not self.game_state.is_finished:
                self.input.input("Press Enter to start the next round...")
                self.clear()

            if self.engine.phase.value == "post_round":
                self.engine.complete_post_round()

        final_result = self.game_state.final_result
        self.display.final_result(final_result, self.players, self.teams)
        return final_result

    def _prepare_round(self):
        self.engine.begin_round()
        if self.skills_enabled:
            self._run_skill_selection()
        self._run_bidding()
        return self.engine.current_round

    def _run_skill_selection(self):
        """Sequential adapter for the server-authoritative secret window."""
        while self.engine.phase.value == "skill_selection":
            for player in self.players:
                view = self.engine.build_player_view(player.player_id).to_dict()
                if "SELECT_SKILL" not in view.get("skill_actions", ()):
                    continue
                candidates = view.get("skill_candidates", ())
                while True:
                    self.clear()
                    self.display.output(
                        f"{player.name}: choose one private skill card"
                    )
                    for index, candidate in enumerate(candidates, start=1):
                        self.display.output(
                            f"{index}. {candidate.get('name')} "
                            f"[{candidate.get('instance_id')}]"
                        )
                    try:
                        selected = int(self.input.input("Skill card number: ").strip())
                        if not 1 <= selected <= len(candidates):
                            raise ValueError("skill card number is out of range")
                        result = self.engine.handle_action(
                            player.player_id,
                            ActionRequest(
                                request_id=self._next_request_id(),
                                action_type=ActionType.SELECT_SKILL,
                                parameters={
                                    "window_id": view["action_window"],
                                    "instance_id": candidates[selected - 1]["instance_id"],
                                },
                                expected_action_window=view["action_window"],
                                expected_state_revision=view.get("state_revision"),
                            ),
                        )
                        if not result.accepted:
                            raise ValueError(result.error_message)
                        break
                    except (ValueError, TypeError) as error:
                        self.display.output(f"Invalid skill choice: {error}")

    def _deal_cards(self):
        self.engine.deal_cards()

    def _run_bidding(self):
        players_by_id = {player.player_id: player for player in self.players}
        while True:
            bidding = self.engine.bidding
            while not bidding.finished:
                player = players_by_id[bidding.current_player]
                self.clear()
                self.input.wait_until_ready(player)
                self.display.bidding_state(bidding, players_by_id)
                self.input.take_bidding_turn(
                    bidding,
                    player,
                    bid_fn=self._submit_bid,
                    pass_fn=self._submit_pass,
                )
                self.clear()
            if bidding.result.has_contract:
                return bidding.result
            self.display.output("All players passed. Bidding restarts.")

    def _play_round(self, round_, assignment):
        previous_scores = {
            player.player_id: 0 for player in self.players
        }
        while not round_.is_complete:
            player = round_.current_player
            self.clear()
            self.input.wait_until_ready(player)
            scoring = self.scoring_policy.calculate_progress(round_, assignment)
            self.display.turn_state(
                player,
                self.game_state.current_round_number,
                round_,
                assignment,
                scoring,
            )
            if self.skills_enabled:
                self.display.skill_state(
                    self.engine.build_player_view(player.player_id).to_dict()
                )
            winner = self.input.choose_and_play_card(
                round_,
                player,
                play_fn=lambda card: self._submit_card(player.player_id, card),
            )
            self.clear()
            if winner is None:
                continue

            scoring = self.game_state.score_current_round_progress()
            winner_points = (
                scoring.player_round_scores[winner.player_id]
                - previous_scores[winner.player_id]
            )
            winner_total = (
                winner.score
                + scoring.player_round_scores[winner.player_id]
            )
            self.display.trick_result(
                round_.completed_tricks[-1],
                winner,
                winner_points,
                winner_total,
                assignment,
                scoring,
                round_,
            )
            previous_scores = dict(scoring.player_round_scores)
            self.input.input("Press Enter to continue...")
            self.clear()

    @staticmethod
    def _clear_screen():
        print("\033[2J\033[H", end="", flush=True)

    def _next_request_id(self):
        self._request_number += 1
        return f"terminal-{self._request_number}"

    def _submit_bid(self, player_id, bid):
        result = self.engine.handle_action(
            player_id,
            ActionRequest(
                request_id=self._next_request_id(),
                action_type=ActionType.BID,
                parameters={"level": bid.level, "strain": bid.strain.name.lower()},
                expected_action_window=self.engine.action_window,
            ),
        )
        if not result.accepted:
            raise ValueError(result.error_message)
        return result

    def _submit_pass(self, player_id):
        result = self.engine.handle_action(
            player_id,
            ActionRequest(
                request_id=self._next_request_id(),
                action_type=ActionType.PASS,
                expected_action_window=self.engine.action_window,
            ),
        )
        if not result.accepted:
            raise ValueError(result.error_message)
        return result

    def _submit_card(self, player_id, card):
        result = self.engine.handle_action(
            player_id,
            ActionRequest(
                request_id=self._next_request_id(),
                action_type=ActionType.PLAY_CARD,
                parameters={
                    "card": {"suit": card.suit.value, "rank": card.rank.value}
                },
                expected_action_window=self.engine.action_window,
            ),
        )
        if not result.accepted:
            raise ValueError(result.error_message)
        if self.engine.current_round.completed_tricks:
            last_trick = self.engine.current_round.completed_tricks[-1]
            if last_trick.is_complete:
                return last_trick.winner()
        return None
