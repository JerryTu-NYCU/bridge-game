"""Read-only square-table renderer for a serialized network ``PlayerView``.

This module deliberately does not import or receive domain objects.  A network
client may render only the whitelisted projection sent by the server.  The
renderer therefore never calculates legality, trick winners, scores, teams, or
state transitions; it only formats fields already present in the view.
"""

from bridge_game.cli.table_renderer import center_text, display_width


SEAT_ORDER = ("north", "west", "east", "south")
SEAT_LABELS = {
    "north": "NORTH",
    "west": "WEST",
    "east": "EAST",
    "south": "SOUTH",
}
SUIT_SYMBOLS = {
    "clubs": "♣",
    "diamonds": "♦",
    "hearts": "♥",
    "spades": "♠",
}
RANK_SYMBOLS = {
    11: "J",
    12: "Q",
    13: "K",
    14: "A",
}


class NetworkTableRenderer:
    """Render one player's public/private ``PlayerView`` as a square table."""

    TABLE_WIDTH = 78
    SIDE_WIDTH = 24
    CENTER_WIDTH = 30

    def render(self, view):
        """Return a presentation-only rendering of a serialized PlayerView."""
        players_by_seat = self._players_by_seat(view)
        teams_by_id = {
            str(team.get("team_id")): team
            for team in view.get("teams", [])
        }
        current_player_id = view.get("current_player_id")
        own_player_id = view.get("player_id")

        lines = [
            self._header(view),
            self._status_line(view, players_by_seat),
            self._score_line(view, teams_by_id),
        ]
        lines.extend(self._skill_lines(view))
        lines.append("")

        north = players_by_seat.get("north")
        south = players_by_seat.get("south")
        west = players_by_seat.get("west")
        east = players_by_seat.get("east")
        trick_cards = self._trick_cards(view)

        lines.extend(
            [
                center_text(
                    self._player_summary(
                        "north", north, view, current_player_id, own_player_id,
                        teams_by_id,
                    ),
                    self.TABLE_WIDTH,
                ),
                center_text(
                    self._player_detail("north", north, trick_cards),
                    self.TABLE_WIDTH,
                ),
                "",
            ]
        )

        side_summary = self._side_line(
            west,
            east,
            view,
            current_player_id,
            own_player_id,
            teams_by_id,
        )
        side_detail = self._side_line(
            self._player_detail("west", west, trick_cards),
            self._player_detail("east", east, trick_cards),
            view,
            current_player_id,
            own_player_id,
            teams_by_id,
            details=True,
        )
        lines.extend(side_summary)
        lines.extend(side_detail)
        lines.extend(
            [
                "",
                center_text(
                    self._player_summary(
                        "south", south, view, current_player_id, own_player_id,
                        teams_by_id,
                    ),
                    self.TABLE_WIDTH,
                ),
                center_text(
                    self._player_detail("south", south, trick_cards),
                    self.TABLE_WIDTH,
                ),
                "",
                center_text("CURRENT TRICK", self.TABLE_WIDTH),
            ]
        )
        lines.extend(self._current_trick_lines(view, trick_cards))
        lines.extend(
            [
                "",
                self._hand_header(view),
                self._hand_line(view),
                "* = legal card | [skill cards/private effects: reserved]",
                "",
                "=" * self.TABLE_WIDTH,
            ]
        )
        return "\n".join(lines)

    def _header(self, view):
        contract = self._contract_text(view.get("contract"))
        left = (
            f"ROUND {view.get('round_number', '-')} / 4 | "
            f"TRICK {view.get('trick_number', '-')} / 13"
        )
        right = f"PHASE: {str(view.get('current_phase', '-')).upper()} | {contract}"
        return "=" * self.TABLE_WIDTH + "\n" + f" {left} | {right} " + "\n" + "=" * self.TABLE_WIDTH

    def _status_line(self, view, players_by_seat):
        current_id = view.get("current_player_id")
        current = next(
            (
                player
                for player in players_by_seat.values()
                if player and player.get("player_id") == current_id
            ),
            None,
        )
        current_name = current.get("name", current_id) if current else "-"
        contract = view.get("contract") or {}
        trump = self._trump_text(contract.get("trump"))
        return (
            f"TURN: {current_name} | YOU: {view.get('player_id')} "
            f"SEAT={view.get('seat_id')} TEAM={view.get('team_id')} | "
            f"TRUMP: {trump}"
        )

    def _skill_lines(self, view):
        if not view.get("skills_enabled"):
            return []
        lines = []
        reward = view.get("skill_reward")
        if reward is not None:
            lines.append(
                f"PUBLIC REWARD: {reward.get('name')} "
                f"({reward.get('instance_id')})"
            )
        candidates = view.get("skill_candidates", [])
        if candidates:
            labels = " | ".join(
                f"{index}:{item.get('name')}"
                for index, item in enumerate(candidates, start=1)
            )
            lines.append(f"PRIVATE SKILL CANDIDATES: {labels}")
        hand = view.get("skill_hand", [])
        if hand:
            lines.append(
                "YOUR SKILL HAND: "
                + " | ".join(
                    f"{item.get('instance_id')} {item.get('name')}"
                    for item in hand
                )
            )
        selected = view.get("skill_selected_instance_id")
        if selected:
            lines.append(f"SKILL SELECTION COMPLETE: {selected}")
        window = view.get("skill_window") or {}
        if window.get("phase") == "SKILL_SELECTION":
            if window.get("submitted_by_me"):
                lines.append(
                    "SKILL SELECTION: submitted; waiting for "
                    f"other players ({window.get('submitted_count')}/"
                    f"{window.get('participant_count')})"
                )
            else:
                lines.append("SKILL SELECTION: choose one private candidate")
        elif window:
            lines.append(
                f"SKILL WINDOW: {window.get('phase')} "
                f"actions={','.join(view.get('skill_actions', ())) or 'none'}"
            )
        return lines

    def _score_line(self, view, teams_by_id):
        individual = ", ".join(
            f"{player.get('name', player.get('player_id'))}="
            f"{view.get('scores', {}).get(player.get('player_id'), player.get('score', 0))}"
            for player in view.get("players", [])
        ) or "-"
        team_scores = ", ".join(
            f"{team.get('name', team.get('team_id'))}="
            f"{view.get('team_scores', {}).get(team.get('team_id'), 0)}"
            for team in teams_by_id.values()
        ) or "-"
        return f"PLAYER SCORE: {individual} | TEAM SCORE: {team_scores}"

    @staticmethod
    def _players_by_seat(view):
        """Index by serialized Seat ID, never by Player ID or list position."""
        return {
            str(player.get("seat_id", "")).lower(): player
            for player in view.get("players", [])
            if player.get("seat_id") is not None
        }

    def _player_summary(
        self,
        seat,
        player,
        view,
        current_player_id,
        own_player_id,
        teams_by_id,
    ):
        if player is None:
            return f"[{SEAT_LABELS[seat]}] -- empty --"
        marker = " ▶ TURN" if player.get("player_id") == current_player_id else ""
        you = " YOU" if player.get("player_id") == own_player_id else ""
        team_id = player.get("team_id", "-")
        team = teams_by_id.get(str(team_id), {})
        team_name = team.get("name", team_id)
        score = view.get("scores", {}).get(
            player.get("player_id"), player.get("score", 0)
        )
        return (
            f"[{SEAT_LABELS[seat]}] {player.get('name', player.get('player_id', '-'))}"
            f"{you}{marker} | TEAM {team_name} ({team_id}) | "
            f"HAND {player.get('hand_count', '?')} | SCORE {score}"
        )

    def _player_detail(self, seat, player, trick_cards):
        if player is None:
            return f"{SEAT_LABELS[seat]}: --"
        card = trick_cards.get(player.get("player_id"), "--")
        return f"{SEAT_LABELS[seat]} played: {card}"

    def _side_line(
        self,
        left,
        right,
        view,
        current_player_id,
        own_player_id,
        teams_by_id,
        details=False,
    ):
        if details:
            left_text = str(left)
            right_text = str(right)
            center = "CURRENT TRICK"
        else:
            left_text = self._player_summary(
                "west", left, view, current_player_id, own_player_id, teams_by_id
            )
            right_text = self._player_summary(
                "east", right, view, current_player_id, own_player_id, teams_by_id
            )
            center = ""
        return [
            f"{self._pad(left_text, self.SIDE_WIDTH)}"
            f"{center_text(center, self.CENTER_WIDTH)}"
            f"{self._pad(right_text, self.SIDE_WIDTH, align='right')}",
        ]

    def _current_trick_lines(self, view, trick_cards):
        trick = view.get("current_trick") or {}
        plays = trick.get("plays", [])
        if not plays:
            return [center_text("(no cards played)", self.TABLE_WIDTH)]
        names = {
            player.get("player_id"): player.get("name", player.get("player_id"))
            for player in view.get("players", [])
        }
        return [
            center_text(
                f"{names.get(item.get('player_id'), item.get('player_id'))}: "
                f"{self.card_text(item.get('card'))}",
                self.TABLE_WIDTH,
            )
            for item in plays
        ]

    def _hand_header(self, view):
        return f"YOUR HAND ({len(view.get('own_hand', []))} cards)"

    def _hand_line(self, view):
        legal = {
            self._card_key(card) for card in view.get("legal_cards", [])
        }
        cards = []
        for index, card in enumerate(view.get("own_hand", []), start=1):
            marker = "*" if self._card_key(card) in legal else "-"
            cards.append(f"{index:>2}:{self.card_text(card):<4}{marker}")
        return "  ".join(cards) if cards else "(no cards)"

    def _trick_cards(self, view):
        trick = view.get("current_trick") or {}
        return {
            item.get("player_id"): self.card_text(item.get("card"))
            for item in trick.get("plays", [])
        }

    @classmethod
    def card_text(cls, card):
        if not card:
            return "--"
        suit = str(card.get("suit", "")).lower()
        rank = card.get("rank", "?")
        return f"{RANK_SYMBOLS.get(rank, rank)}{SUIT_SYMBOLS.get(suit, suit)}"

    @classmethod
    def _card_key(cls, card):
        if not isinstance(card, dict):
            return None
        return (card.get("suit"), card.get("rank"))

    @classmethod
    def _contract_text(cls, contract):
        if not contract:
            return "CONTRACT: --"
        strain = str(contract.get("strain", "?"))
        if strain.lower() == "no_trump":
            strain = "NT"
        else:
            strain = SUIT_SYMBOLS.get(strain.lower(), strain.upper())
        return f"CONTRACT: {contract.get('level', '?')} {strain}"

    @classmethod
    def _trump_text(cls, trump):
        if trump is None:
            return "-"
        if str(trump).lower() == "no_trump":
            return "NT"
        return SUIT_SYMBOLS.get(str(trump).lower(), str(trump))

    @staticmethod
    def _pad(value, width, align="left"):
        value = str(value)
        padding = max(width - display_width(value), 0)
        if align == "right":
            return " " * padding + value
        return value + " " * padding
