from bridge_game.game.trick import Trick
from bridge_game.game.bidding_result import BiddingResult
from bridge_game.game.contract import bidding_result_to_trump


class Round:
    TRICKS_PER_ROUND = 13

    def __init__(self, players, leader_index=0, trump=None):
        if len(players) != 4:
            raise ValueError("Round requires exactly 4 players")

        if len({id(player) for player in players}) != 4:
            raise ValueError("Round requires 4 unique players")

        player_ids = [player.player_id for player in players]
        if any(
            player_id in player_ids[:index]
            for index, player_id in enumerate(player_ids)
        ):
            raise ValueError("Round requires 4 unique player IDs")

        if not 0 <= leader_index < len(players):
            raise ValueError("leader_index must identify one of the players")

        self.bidding_result = None

        self.bidder_id = None
        self.bidder_target = None
        self.opponent_target = None

        self.players = players
        self.trump = trump

        self.current_leader_index = leader_index
        self.current_player_index = leader_index

        self.completed_tricks = []

        self.current_trick = Trick(
            self.players[self.current_leader_index],
            trump=self.trump,
        )

    @property
    def current_player(self):
        if self.is_complete:
            return None

        return self.players[self.current_player_index]

    @property
    def is_complete(self):
        return len(self.completed_tricks) == self.TRICKS_PER_ROUND

    def set_bidding_result(self, result: BiddingResult):
        if self.bidding_result is not None:
            raise ValueError("Bidding result has already been set")

        if self.current_trick.plays or self.completed_tricks:
            raise ValueError("Cannot set bidding result after play has started")

        if not result.has_contract:
            raise ValueError(
                "Cannot start round without a bidding contract"
            )

        if not any(
            player.player_id == result.bidder_id
            for player in self.players
        ):
            raise ValueError("Bidder must be one of the round players")

        self.bidding_result = result

        self.bidder_id = result.bidder_id
        self.bidder_target = result.bidder_target
        self.opponent_target = result.opponent_target

        self.trump = bidding_result_to_trump(result)

        # 重新建立第一墩，讓它使用 bidding 決定的 trump
        self.current_trick = Trick(
            self.players[self.current_leader_index],
            trump=self.trump,
        )

    def commit_card(self, player, card):
        if self.is_complete:
            raise ValueError("Round is already complete")

        if player != self.current_player:
            raise ValueError("It is not this player's turn")

        self.current_trick.play_card(player, card)

        if not self.current_trick.is_complete:
            self.current_player_index = (
                self.current_player_index + 1
            ) % len(self.players)

    def resolve_current_trick(self, eligible_player_ids=None):
        if self.is_complete:
            raise ValueError("Round is already complete")
        if not self.current_trick.is_complete:
            raise ValueError("The current trick is not complete")

        all_player_ids = {player.player_id for player, _ in self.current_trick.plays}
        eligible = set(eligible_player_ids) if eligible_player_ids is not None else all_player_ids
        self.current_trick.winner_eligibility = (
            frozenset(eligible) if eligible != all_player_ids else None
        )
        winner = self.current_trick.winner()
        self.completed_tricks.append(self.current_trick)

        winner_index = self.players.index(winner)
        self.current_leader_index = winner_index
        self.current_player_index = winner_index

        if not self.is_complete:
            self.current_trick = Trick(
                winner,
                trump=self.trump,
            )

        return winner

    def play_card(self, player, card):
        self.commit_card(player, card)

        if self.current_trick.is_complete:
            return self.resolve_current_trick()

        return None

    def apply_next_trick_seat_order(self, players, leader):
        """Apply a new clockwise seat order before the next trick starts.

        The completed trick history is intentionally untouched.  The leader
        is rotated to index zero so the next trick's order is fixed even if
        the game's seat mapping changes again later.
        """
        if self.is_complete:
            raise ValueError("Cannot change trick order after the round is complete")
        if self.current_trick.plays:
            raise ValueError("Seat order can only change between tricks")
        if len(players) != 4 or len({id(player) for player in players}) != 4:
            raise ValueError("Round requires four unique players")
        if set(id(player) for player in players) != set(id(player) for player in self.players):
            raise ValueError("Seat order must contain the round players")
        if leader not in players:
            raise ValueError("Leader must be one of the round players")

        ordered_players = list(players)
        leader_index = ordered_players.index(leader)
        self.players = (
            ordered_players[leader_index:]
            + ordered_players[:leader_index]
        )
        self.current_leader_index = 0
        self.current_player_index = 0
        self.current_trick = Trick(leader, trump=self.trump)
