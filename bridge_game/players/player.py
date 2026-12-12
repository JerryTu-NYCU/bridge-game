from bridge_game.cards.hand import Hand


class Player:
    def __init__(self, player_id, name, position):
        self.player_id = player_id
        self.name = name
        # The authoritative seat mapping lives in GameState.  This private
        # value remains as a read-only compatibility projection for Terminal
        # and older callers that read Player.position.
        self._seat_id = position
        self.hand = Hand()
        self._score = 0

    @property
    def position(self):
        return self._seat_id

    @property
    def seat_id(self):
        return self._seat_id

    def _set_seat(self, seat_id):
        self._seat_id = seat_id

    @property
    def score(self):
        return self._score

    @score.setter
    def score(self, value):
        if not isinstance(value, int):
            raise TypeError("Score must be an integer")
        if value < 0:
            raise ValueError("Score cannot be negative")
        self._score = value

    def add_score(self, points):
        if not isinstance(points, int):
            raise TypeError("Score points must be an integer")
        if points < 0:
            raise ValueError("Score points cannot be negative")
        self._score += points

    def receive_card(self, card):
        self.hand.add(card)

    def play_card(self, card):
        self.hand.remove(card)
        return card
