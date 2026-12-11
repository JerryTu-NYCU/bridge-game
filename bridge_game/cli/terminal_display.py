from bridge_game.cli.table_renderer import TerminalTableRenderer


class TerminalDisplay:
    def __init__(self, output_fn=print):
        self.output = output_fn
        self.renderer = TerminalTableRenderer()

    def bidding_state(self, bidding, players_by_id):
        self.output(self.renderer.render_bidding(bidding, players_by_id))

    def turn_state(
        self,
        player,
        round_number,
        round_,
        assignment,
        scoring,
    ):
        self.output(
            self.renderer.render_turn(
                player,
                round_number,
                round_,
                assignment,
                scoring,
            )
        )

    def trick_result(
        self,
        trick,
        winner,
        winner_points,
        winner_total,
        assignment,
        scoring,
        round_=None,
    ):
        self.output(
            self.renderer.render_trick_result(
                trick,
                winner,
                winner_points,
                winner_total,
                assignment,
                scoring,
                round_,
            )
        )

    def round_result(self, result, players):
        self.output(f"Round {result.round_number} Result")
        self.output(f"Bidder: {result.bidder.name}")
        self.output(f"Contract: {result.contract}")
        self.output(f"Trump: {self.format_trump(result.trump)}")
        self.output(f"Contract made: {result.contract_met}")
        self.output(f"Contract bonus awarded: {result.contract_bonus_awarded}")
        for player in players:
            player_id = player.player_id
            self.output(
                f"{player.name}: {result.player_trick_counts[player_id]} "
                f"tricks, {result.player_round_scores[player_id]} round "
                f"points, {player.score} total points"
            )

    def final_result(self, result, players, teams):
        self.output("Final Individual Scores")
        ranking = sorted(
            players,
            key=lambda player: result.individual_scores[player.player_id],
            reverse=True,
        )
        for rank, player in enumerate(ranking, start=1):
            self.output(
                f"{rank}. {player.name}: "
                f"{result.individual_scores[player.player_id]}"
            )
        self.output("Final Team Scores")
        for team in teams:
            self.output(f"{team.name}: {result.team_scores[team]}")
        winner = result.winning_team.name if result.winning_team else "Tie"
        self.output(f"Winning team: {winner}")
        self.output("Game Over")

    @staticmethod
    def format_bid(bid):
        if bid is None:
            return "Pass / None"
        return f"{bid.level + 6} {bid.strain.name.replace('_', ' ').title()}"

    @staticmethod
    def format_trump(trump):
        return TerminalTableRenderer._format_trump(trump)
