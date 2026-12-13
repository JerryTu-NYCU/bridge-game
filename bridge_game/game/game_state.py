from types import MappingProxyType

from bridge_game.game.round import Round
from bridge_game.game.contract_assignment import assign_contract_to_teams
from bridge_game.game.final_result import create_final_result
from bridge_game.game.round_result import create_round_result
from bridge_game.players.seat import SEAT_ORDER, seat_from_value


class GameState:
    PLAYER_COUNT = 4
    TEAM_COUNT = 2
    ROUND_COUNT = 4

    def __init__(self, players, teams, current_round_number=1):
        self._validate_players(players)
        self._validate_teams(players, teams)
        self._validate_round_number(current_round_number)

        self.players = list(players)
        # Keep the caller's list when possible so Terminal and Engine observe
        # the same live team collection.  Individual Team objects are replaced
        # during a team swap, preserving old objects as history snapshots.
        self.teams = teams if isinstance(teams, list) else list(teams)
        self._seat_by_player_id = self._build_initial_seat_map(self.players)
        self._sync_player_seat_projections()
        self.current_round_number = current_round_number
        self.current_round = None
        self.round_results = []
        self._round_score_preview = None
        self.is_finished = False
        self._post_round_pending = False
        self._game_end = False

    def start_round(self, round_: Round):
        if self.is_finished:
            raise ValueError("Cannot start a round after the game is finished")

        if self.current_round is not None:
            raise ValueError("A round is already in progress")

        if not isinstance(round_, Round):
            raise TypeError("current round must be a Round")

        if {id(player) for player in round_.players} != {
            id(player) for player in self.players
        }:
            raise ValueError("Round players must match the game players")

        self.current_round = round_
        self._round_score_preview = {
            player.player_id: 0 for player in self.players
        }

    def score_current_round_progress(self):
        if self.current_round is None:
            raise ValueError("There is no current round to score")
        if self.current_round.bidding_result is None:
            raise ValueError("Cannot score a round without a bidding contract")

        from bridge_game.game.scoring import BaseScoringPolicy

        assignment = assign_contract_to_teams(
            self.current_round.bidding_result,
            self.players,
            self.teams,
        )
        scoring = BaseScoringPolicy().calculate_progress(
            self.current_round,
            assignment,
        )
        self._round_score_preview = dict(scoring.player_round_scores)
        return scoring

    def complete_current_round(self, score_modifiers=()):
        if self.current_round is None:
            raise ValueError("There is no current round to complete")

        if not self.current_round.is_complete:
            raise ValueError("Cannot complete a round while it is still in progress")

        if self.current_round.bidding_result is None:
            raise ValueError("Cannot score a round without a bidding contract")

        assignment = self.current_contract_assignment
        cumulative_scores = {
            player.player_id: player.score for player in self.players
        }
        result = create_round_result(
            self.current_round,
            self.current_round_number,
            assignment,
            cumulative_scores=cumulative_scores,
            score_modifiers=score_modifiers,
        )
        players_by_id = {player.player_id: player for player in self.players}
        for player_id, points in result.player_round_scores.items():
            if points:
                players_by_id[player_id].add_score(points)
        self.round_results.append(result)

        self.current_round = None
        self._round_score_preview = None

        if self.current_round_number == self.ROUND_COUNT:
            self.is_finished = True
            self._post_round_pending = True
        else:
            self.current_round_number += 1

        return result

    @property
    def is_post_round_pending(self):
        return self._post_round_pending

    @property
    def is_game_end(self):
        return self._game_end

    def mark_game_end(self):
        if not self.is_finished or not self._post_round_pending:
            raise ValueError("Post-round processing is not pending")
        self._post_round_pending = False
        self._game_end = True

    @property
    def final_result(self):
        if not self.is_finished:
            raise ValueError("Final result is only available after four rounds")
        return create_final_result(self.players, self.teams)

    @property
    def current_contract_assignment(self):
        if self.current_round is None or self.current_round.bidding_result is None:
            raise ValueError("There is no active contract")
        return assign_contract_to_teams(
            self.current_round.bidding_result,
            self.players,
            self.teams,
        )

    @property
    def round_score_preview(self):
        if self._round_score_preview is None:
            return MappingProxyType({})
        return MappingProxyType(dict(self._round_score_preview))

    @property
    def player_seats(self):
        return MappingProxyType(dict(self._seat_by_player_id))

    def seat_of(self, player_id):
        self._player_by_id(player_id)
        return self._seat_by_player_id[player_id]

    def players_in_seat_order(self):
        players_by_seat = {
            seat: self._player_by_id(player_id)
            for player_id, seat in self._seat_by_player_id.items()
        }
        return [players_by_seat[seat] for seat in SEAT_ORDER]

    def team_of(self, player_id):
        player = self._player_by_id(player_id)
        matches = [team for team in self.teams if player in team]
        if len(matches) != 1:
            raise ValueError("Each player must belong to exactly one team")
        return matches[0]

    def team_by_id(self, team_id):
        matches = [team for team in self.teams if team.team_id == team_id]
        if len(matches) != 1:
            raise ValueError("Team ID must match exactly one game team")
        return matches[0]

    def team_score(self, team_or_id):
        team = (
            self.team_by_id(team_or_id)
            if not hasattr(team_or_id, "members")
            else team_or_id
        )
        return sum(player.score for player in team.members)

    def current_round_player_trick_counts(self):
        if self.current_round is None:
            return MappingProxyType({player.player_id: 0 for player in self.players})
        counts = {player.player_id: 0 for player in self.players}
        for trick in self.current_round.completed_tricks:
            counts[trick.winner().player_id] += 1
        return MappingProxyType(counts)

    @property
    def historical_player_trick_counts(self):
        counts = {player.player_id: 0 for player in self.players}
        for result in self.round_results:
            for player_id, trick_count in result.player_trick_counts.items():
                counts[player_id] += trick_count
        return MappingProxyType(counts)

    def team_trick_count(self, team_or_id):
        team = (
            self.team_by_id(team_or_id)
            if not hasattr(team_or_id, "members")
            else team_or_id
        )
        counts = self.current_round_player_trick_counts()
        return sum(counts[player.player_id] for player in team.members)

    def swap_seats(self, player_a_id, player_b_id):
        self._ensure_not_formally_finished()
        self._validate_swap_ids(player_a_id, player_b_id)
        self._ensure_seat_change_boundary()
        seat_a = self._seat_by_player_id[player_a_id]
        seat_b = self._seat_by_player_id[player_b_id]
        if seat_a == seat_b:
            raise ValueError("Players must occupy different seats")

        leader = self.current_round.current_trick.leader if self.current_round else None
        old_mapping = dict(self._seat_by_player_id)
        try:
            self._seat_by_player_id[player_a_id] = seat_b
            self._seat_by_player_id[player_b_id] = seat_a
            self._sync_player_seat_projections()
            if leader is not None:
                self.current_round.apply_next_trick_seat_order(
                    self.players_in_seat_order(),
                    leader,
                )
            self.validate_dynamic_state()
        except Exception:
            self._seat_by_player_id = old_mapping
            self._sync_player_seat_projections()
            raise

    def swap_teams(self, player_a_id, player_b_id):
        self._ensure_not_formally_finished()
        self._validate_swap_ids(player_a_id, player_b_id)
        self._ensure_seat_change_boundary()
        team_a = self.team_of(player_a_id)
        team_b = self.team_of(player_b_id)
        if team_a is team_b:
            raise ValueError("Players must belong to different teams")

        members_a = [player for player in team_a.members if player.player_id != player_a_id]
        members_b = [player for player in team_b.members if player.player_id != player_b_id]
        new_team_a = team_a.with_members(members_a[0], self._player_by_id(player_b_id))
        new_team_b = team_b.with_members(members_b[0], self._player_by_id(player_a_id))
        self._replace_teams(new_team_a, new_team_b)
        self._refresh_round_score_preview()
        self.validate_dynamic_state()

    def swap_seats_and_teams(self, player_a_id, player_b_id):
        self._ensure_not_formally_finished()
        self._validate_swap_ids(player_a_id, player_b_id)
        self._ensure_seat_change_boundary()
        team_a = self.team_of(player_a_id)
        team_b = self.team_of(player_b_id)
        if team_a is team_b:
            raise ValueError("Players must belong to different teams")

        seat_a = self._seat_by_player_id[player_a_id]
        seat_b = self._seat_by_player_id[player_b_id]
        leader = self.current_round.current_trick.leader if self.current_round else None

        members_a = [player for player in team_a.members if player.player_id != player_a_id]
        members_b = [player for player in team_b.members if player.player_id != player_b_id]
        new_team_a = team_a.with_members(members_a[0], self._player_by_id(player_b_id))
        new_team_b = team_b.with_members(members_b[0], self._player_by_id(player_a_id))

        old_mapping = dict(self._seat_by_player_id)
        old_teams = list(self.teams)
        try:
            self._seat_by_player_id[player_a_id] = seat_b
            self._seat_by_player_id[player_b_id] = seat_a
            self._sync_player_seat_projections()
            self._replace_teams(new_team_a, new_team_b)
            if leader is not None:
                self.current_round.apply_next_trick_seat_order(
                    self.players_in_seat_order(),
                    leader,
                )
            self._refresh_round_score_preview()
            self.validate_dynamic_state()
        except Exception:
            self._seat_by_player_id = old_mapping
            self._sync_player_seat_projections()
            self.teams[:] = old_teams
            raise

    def validate_dynamic_state(self):
        if set(self._seat_by_player_id) != {player.player_id for player in self.players}:
            raise ValueError("Seat mapping must contain every game player exactly once")
        if len(set(self._seat_by_player_id.values())) != self.PLAYER_COUNT:
            raise ValueError("Each seat must contain exactly one player")
        team_players = [player for team in self.teams for player in team.members]
        if len({id(player) for player in team_players}) != self.PLAYER_COUNT:
            raise ValueError("Each player must belong to exactly one team")
        if len({team.team_id for team in self.teams}) != self.TEAM_COUNT:
            raise ValueError("Each team must have a unique Team ID")

    def _replace_teams(self, new_team_a, new_team_b):
        replacements = {new_team_a.team_id: new_team_a, new_team_b.team_id: new_team_b}
        self.teams[:] = [replacements[team.team_id] for team in self.teams]

    def _refresh_round_score_preview(self):
        if self.current_round is not None and self.current_round.bidding_result is not None:
            self.score_current_round_progress()

    def _validate_swap_ids(self, player_a_id, player_b_id):
        self._player_by_id(player_a_id)
        self._player_by_id(player_b_id)
        if player_a_id == player_b_id:
            raise ValueError("Players must be different")

    def _ensure_seat_change_boundary(self):
        if self.current_round is not None and self.current_round.current_trick.plays:
            raise ValueError("Seat changes are only allowed between tricks")

    def _ensure_not_formally_finished(self):
        if self._game_end:
            raise ValueError("Game has formally ended")

    def _player_by_id(self, player_id):
        matches = [player for player in self.players if player.player_id == player_id]
        if len(matches) != 1:
            raise ValueError("Player ID must match exactly one game player")
        return matches[0]

    def _build_initial_seat_map(self, players):
        mapped = {}
        unused = list(SEAT_ORDER)
        for player in players:
            seat = seat_from_value(player.seat_id)
            if seat not in unused:
                seat = unused[0]
            mapped[player.player_id] = seat
            unused.remove(seat)
        return mapped

    def _sync_player_seat_projections(self):
        for player in self.players:
            player._set_seat(self._seat_by_player_id[player.player_id].value)

    @classmethod
    def _validate_players(cls, players):
        if len(players) != cls.PLAYER_COUNT:
            raise ValueError("GameState requires exactly 4 players")

        if len({id(player) for player in players}) != cls.PLAYER_COUNT:
            raise ValueError("GameState requires 4 unique players")

        player_ids = [player.player_id for player in players]
        if any(
            player_id in player_ids[:index]
            for index, player_id in enumerate(player_ids)
        ):
            raise ValueError("GameState requires 4 unique player IDs")

    @classmethod
    def _validate_teams(cls, players, teams):
        if len(teams) != cls.TEAM_COUNT:
            raise ValueError("GameState requires exactly 2 teams")

        if len({id(team) for team in teams}) != cls.TEAM_COUNT:
            raise ValueError("GameState requires 2 unique teams")

        if len({team.team_id for team in teams}) != cls.TEAM_COUNT:
            raise ValueError("GameState requires 2 unique Team IDs")

        team_players = [
            player
            for team in teams
            for player in (team.player1, team.player2)
        ]

        if len({id(player) for player in team_players}) != cls.PLAYER_COUNT:
            raise ValueError("Each game player must belong to exactly one team")

        if {id(player) for player in team_players} != {
            id(player) for player in players
        }:
            raise ValueError("Teams must contain all and only the game players")

    @classmethod
    def _validate_round_number(cls, round_number):
        if not isinstance(round_number, int):
            raise TypeError("Round number must be an integer")

        if not 1 <= round_number <= cls.ROUND_COUNT:
            raise ValueError("Round number must be between 1 and 4")
