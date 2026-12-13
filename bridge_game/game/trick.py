from bridge_game.game.rules import can_play_card

#============================
# trump=None means No Trump
#============================

class Trick:
    def __init__(self, leader, trump=None):
        self.leader = leader
        self.trump = trump
        self.plays = []
        self.winner_eligibility = None

    def __len__(self):
        return len(self.plays)

    @property
    def lead_suit(self):
        if not self.plays:
            return None

        return self.plays[0][1].suit

    @property
    def is_complete(self):
        return len(self.plays) == 4

    def play_card(self, player, card):
        if self.is_complete:
            raise ValueError("Trick is already complete")

        if not self.plays and player != self.leader:
            raise ValueError("The trick leader must play first")

        if any(played_player == player for played_player, _ in self.plays):
            raise ValueError("A player cannot play more than once in a trick")

        if not can_play_card(player.hand, card, self.lead_suit):
            raise ValueError("Illegal card")

        player.play_card(card)
        self.plays.append((player, card))

    def winner(self, eligible_player_ids=None):
        if not self.is_complete:
            raise ValueError("Trick is not complete")

        if eligible_player_ids is None:
            eligible = (
                set(self.winner_eligibility)
                if self.winner_eligibility is not None
                else {player.player_id for player, _ in self.plays}
            )
        else:
            eligible = set(eligible_player_ids)
        candidates = [
            (player, card)
            for player, card in self.plays
            if player.player_id in eligible
        ]
        if not candidates:
            raise ValueError("A complete trick must have an eligible winner")

        # The normal bridge comparison is unchanged when all players remain
        # eligible.  The explicit fallback is used by skill 12/22 when the
        # eligible players have neither trump nor lead suit.
        winning_player, winning_card = candidates[0]
        if eligible != {player.player_id for player, _ in self.plays}:
            relevant = [card for _, card in candidates]
            if self.trump is not None:
                trump_cards = [
                    (player, card) for player, card in candidates
                    if card.suit == self.trump
                ]
                if trump_cards:
                    return max(trump_cards, key=lambda item: item[1].rank.value)[0]
            lead_cards = [
                (player, card) for player, card in candidates
                if card.suit == self.lead_suit
            ]
            if lead_cards:
                return max(lead_cards, key=lambda item: item[1].rank.value)[0]
            suit_order = {
                # Special duel comparison: spades > hearts > diamonds > clubs.
                type(self.plays[0][1].suit).CLUBS: 0,
                type(self.plays[0][1].suit).DIAMONDS: 1,
                type(self.plays[0][1].suit).HEARTS: 2,
                type(self.plays[0][1].suit).SPADES: 3,
            }
            return max(
                candidates,
                key=lambda item: (item[1].rank.value, suit_order[item[1].suit]),
            )[0]

        for player, card in self.plays[1:]:
            if player.player_id not in eligible:
                continue
            if self._beats(card, winning_card):
                winning_player = player
                winning_card = card

        return winning_player

    def _beats(self, challenger, current):
        # Trump exists
        if self.trump is not None:
            challenger_is_trump = challenger.suit == self.trump
            current_is_trump = current.suit == self.trump

            if challenger_is_trump and not current_is_trump:
                return True

            if current_is_trump and not challenger_is_trump:
                return False


        # Neither has trump advantage:
        # only lead suit can win
        challenger_is_lead = challenger.suit == self.lead_suit
        current_is_lead = current.suit == self.lead_suit

        if challenger_is_lead and not current_is_lead:
            return True

        if current_is_lead and not challenger_is_lead:
            return False

        # Same relevant suit → compare rank
        if challenger.suit == current.suit:
            return challenger.rank.value > current.rank.value

        return False
