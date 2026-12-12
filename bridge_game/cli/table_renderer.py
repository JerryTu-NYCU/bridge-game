import unicodedata

from bridge_game.cli.hand_view import sorted_hand_view
from bridge_game.game.rules import can_play_card


SEATS = ("north", "west", "east", "south")
SEAT_LABELS = {
    "north": "North",
    "south": "South",
    "west": "West",
    "east": "East",
}


def display_width(value):
    """Return a terminal-oriented width for a string."""
    width = 0
    for character in str(value):
        width += 2 if unicodedata.east_asian_width(character) in {"W", "F"} else 1
    return width


def center_text(value, width):
    value = str(value)
    padding = max(width - display_width(value), 0)
    left = padding // 2
    return " " * left + value + " " * (padding - left)


class TerminalTableRenderer:
    """Render a fixed-seat, read-only view of the current table state."""

    TABLE_WIDTH = 78
    SIDE_WIDTH = 18
    CENTER_WIDTH = 38
    CARD_BACK = "[##]"
    EMPTY_CARD = "[  ]"

    def render_bidding(self, bidding, players_by_id):
        players = list(players_by_id.values())
        current_player = players_by_id[bidding.current_player]
        lines = [
            self._header(
                f"BIDDING | TURN: {current_player.name.upper()}",
                f"HIGHEST BID: {self._format_bid(bidding.highest_bid)}",
            ),
            self._info_line(
                f"Current player: {current_player.name} | Total score: {current_player.score}",
                f"History: {self._format_history(bidding, players_by_id)}",
            ),
            "",
        ]
        lines.extend(self._table(players, current_player, None, None))
        lines.extend(["", "Bid or Pass?"])
        return "\n".join(lines)

    def render_turn(
        self,
        player,
        round_number,
        round_,
        assignment,
        scoring,
    ):
        contract_tricks = sum(
            scoring.player_trick_counts[p.player_id]
            for p in (
                assignment.bidding_team.player1,
                assignment.bidding_team.player2,
            )
        )
        defending_tricks = len(round_.completed_tricks) - contract_tricks
        round_scores = getattr(scoring, "player_round_scores", {})
        team_line = (
            f"Your team tricks: {contract_tricks} / {assignment.bidding_team_target}"
            if player in assignment.bidding_team
            else (
                f"Your team tricks: {defending_tricks} | "
                f"Contract team: {contract_tricks} / {assignment.bidding_team_target}"
            )
        )
        lines = [
            self._header(
                f"ROUND {round_number}/4 | "
                f"TRICK {len(round_.completed_tricks) + 1}/13 | "
                f"TURN: {player.name.upper()}",
                f"CONTRACT: {assignment.bidding_team_target} | "
                f"TRUMP: {self._format_trump(round_.trump)}",
            ),
            self._info_line(
                f"Bidder: {assignment.bidder.name}",
                f"{team_line} | Total score: "
                f"{player.score + round_scores.get(player.player_id, 0)}",
            ),
            self._info_line(
                f"Lead suit: {round_.current_trick.lead_suit.value if round_.current_trick.lead_suit else 'None'}",
                f"Cards in trick: {len(round_.current_trick)}/4",
            ),
            "",
        ]
        lines.extend(self._table(round_.players, player, round_.current_trick, round_))
        lines.extend(["", "Select a card number:", "* = legal card"])
        return "\n".join(lines)

    def render_trick_result(
        self,
        trick,
        winner,
        winner_points,
        winner_total,
        assignment,
        scoring,
        round_=None,
    ):
        contract_tricks = sum(
            scoring.player_trick_counts[p.player_id]
            for p in (
                assignment.bidding_team.player1,
                assignment.bidding_team.player2,
            )
        )
        defending_tricks = sum(
            scoring.player_trick_counts[p.player_id]
            for p in (
                assignment.opposing_team.player1,
                assignment.opposing_team.player2,
            )
        )
        players = round_.players if round_ is not None else [
            player for player, _ in trick.plays
        ]
        lines = [
            self._header(
                "TRICK RESULT",
                f"WINNER: {winner.name.upper()}",
            ),
            self._info_line(
                f"Winner trick points: {winner_points}",
                f"Winner total score: {winner_total}",
            ),
            self._info_line(
                f"Contract team tricks: {contract_tricks}",
                f"Defending team tricks: {defending_tricks}",
            ),
            self._info_line(
                f"Contract target: {assignment.bidding_team_target}",
                f"Contract made: {scoring.contract_met} | "
                f"Bonus awarded: {scoring.contract_bonus_awarded}",
            ),
            "",
        ]
        lines.extend(self._table(players, None, trick, round_, reveal_all=True))
        lines.extend(["", f"Trick winner: {winner.name}", "Press Enter to continue..."])
        return "\n".join(lines)

    def _table(self, players, open_player, trick, round_, reveal_all=False):
        by_seat = self._players_by_seat(players)
        tricks = self._trick_counts(round_ or trick)
        north = by_seat.get("north")
        south = by_seat.get("south")
        west = by_seat.get("west")
        east = by_seat.get("east")

        lines = [
            center_text(self._player_label(north, open_player), self.TABLE_WIDTH),
            center_text(self._tricks_line(north, tricks), self.TABLE_WIDTH),
        ]

        north_cards = self._horizontal_hand(north, open_player, round_, reveal_all)
        lines.extend(center_text(line, self.TABLE_WIDTH) for line in north_cards)
        lines.append("")

        west_cards = self._vertical_hand(west, open_player, round_, reveal_all)
        east_cards = self._vertical_hand(east, open_player, round_, reveal_all)
        west_cards.insert(0, self._side_label(west, open_player))
        east_cards.insert(0, self._side_label(east, open_player))
        center = self._center_lines(trick)
        for index in range(13):
            left = west_cards[index] if index < len(west_cards) else ""
            right = east_cards[index] if index < len(east_cards) else ""
            middle = center[index] if index < len(center) else ""
            lines.append(
                f"{self._pad(left, self.SIDE_WIDTH)}"
                f"{center_text(middle, self.CENTER_WIDTH)}"
                f"{self._pad(right, self.SIDE_WIDTH, align='right')}"
            )

        lines.extend([
            "",
            center_text(self._tricks_line(west, tricks), self.TABLE_WIDTH),
            center_text(self._tricks_line(east, tricks), self.TABLE_WIDTH),
            "",
            center_text(self._player_label(south, open_player), self.TABLE_WIDTH),
        ])
        south_cards = self._horizontal_hand(south, open_player, round_, reveal_all)
        lines.extend(center_text(line, self.TABLE_WIDTH) for line in south_cards)
        lines.append(center_text(self._tricks_line(south, tricks), self.TABLE_WIDTH))
        return lines

    def _horizontal_hand(self, player, open_player, round_, reveal_all):
        cards = self._hand_cards(player, open_player, round_, reveal_all)
        if not cards:
            return ["(no cards)"]
        numbers = " ".join(f"{number:^5}" for number, _, _ in cards)
        values = " ".join(f"{value:^5}" for _, value, _ in cards)
        marks = " ".join(f"{marker:^5}" for _, _, marker in cards)
        return [numbers, values, marks]

    def _vertical_hand(self, player, open_player, round_, reveal_all):
        cards = self._hand_cards(player, open_player, round_, reveal_all)
        return [f"{number:>2} {value:<4} {marker:<2}" for number, value, marker in cards]

    @staticmethod
    def _side_label(player, open_player):
        if player is None:
            return ""
        marker = " <TURN>" if player is open_player else ""
        return f"{player.name.upper()}{marker}"

    def _hand_cards(self, player, open_player, round_, reveal_all):
        if player is None:
            return []
        if not reveal_all and player is not open_player:
            return [("", self.CARD_BACK, "") for _ in player.hand.cards]

        lead_suit = round_.current_trick.lead_suit if round_ else None
        return [
            (
                index,
                f"[{card}]",
                "OK" if round_ and can_play_card(player.hand, card, lead_suit) else "-",
            )
            for index, card in enumerate(sorted_hand_view(player.hand), start=1)
        ]

    @staticmethod
    def _players_by_seat(players):
        return {player.position.lower(): player for player in players}

    @staticmethod
    def _player_label(player, open_player):
        if player is None:
            return ""
        marker = " <TURN>" if player is open_player else ""
        return f"{player.name.upper()}{marker}"

    @staticmethod
    def _trick_counts(state):
        counts = {}
        if state is None:
            return counts
        completed_tricks = getattr(state, "completed_tricks", None)
        if completed_tricks is None:
            completed_tricks = [state] if state.is_complete else []
        for trick in completed_tricks:
            winner = trick.winner()
            counts[winner.player_id] = counts.get(winner.player_id, 0) + 1
        return counts

    def _tricks_line(self, player, counts):
        if player is None:
            return ""
        count = counts.get(player.player_id, 0)
        symbols = " ".join("▰" for _ in range(count)) or "-"
        return f"Tricks: {symbols} ({count})"

    def _center_lines(self, trick):
        positions = {"north": "", "south": "", "west": "", "east": ""}
        if trick is not None:
            for player, card in trick.plays:
                positions[player.position.lower()] = f"[{card}]"
        return [
            f"{SEAT_LABELS['north']}: {positions['north'] or self.EMPTY_CARD}",
            "",
            f"{SEAT_LABELS['west']}: {positions['west'] or self.EMPTY_CARD}"
            f"    {SEAT_LABELS['east']}: {positions['east'] or self.EMPTY_CARD}",
            "",
            f"{SEAT_LABELS['south']}: {positions['south'] or self.EMPTY_CARD}",
        ]

    def _header(self, left, right):
        content = f" {left} | {right} "
        return "=" * self.TABLE_WIDTH + "\n" + content + "\n" + "=" * self.TABLE_WIDTH

    @staticmethod
    def _info_line(left, right):
        return f"{left:<38} {right}"

    @staticmethod
    def _pad(value, width, align="left"):
        value = str(value)
        padding = max(width - display_width(value), 0)
        if align == "right":
            return " " * padding + value
        return value + " " * padding

    @staticmethod
    def _format_history(bidding, players_by_id):
        if not bidding.history:
            return "None"
        return ", ".join(
            f"{players_by_id[player_id].name}: {TerminalTableRenderer._format_bid(bid)}"
            for player_id, bid in bidding.history
        )

    @staticmethod
    def _format_bid(bid):
        if bid is None:
            return "Pass"
        return f"{bid.level + 6} {bid.strain.name.replace('_', ' ').title()}"

    @staticmethod
    def _format_trump(trump):
        return trump.value if trump is not None else "No Trump"
