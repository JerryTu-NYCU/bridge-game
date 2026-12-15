"""Read-only conversion from serialized PlayerView data to GUI data."""

from dataclasses import dataclass


SEATS = ("north", "east", "south", "west")
SUIT_SYMBOLS = {
    "Clubs": "♣",
    "Diamonds": "♦",
    "Hearts": "♥",
    "Spades": "♠",
    "clubs": "♣",
    "diamonds": "♦",
    "hearts": "♥",
    "spades": "♠",
}
RANK_LABELS = {11: "J", 12: "Q", 13: "K", 14: "A"}


def seat_name(value):
    return str(value or "").strip().lower()


def relative_seat_map(view):
    """Map top/left/right/bottom from the authorized Seat IDs only."""
    by_seat = {
        seat_name(item.get("seat_id")): item
        for item in view.get("players", ())
        if item.get("seat_id") is not None
    }
    own = seat_name(view.get("seat_id"))
    if own not in SEATS:
        own = "south"
    index = SEATS.index(own)
    offsets = {
        "bottom": index,
        "top": (index + 2) % 4,
        "left": (index + 3) % 4,
        "right": (index + 1) % 4,
    }
    return {
        relative: by_seat.get(SEATS[offset])
        for relative, offset in offsets.items()
    }


def card_label(card):
    if not card or card.get("hidden"):
        return "白牌"
    rank = card.get("rank", "?")
    return f"{RANK_LABELS.get(rank, rank)}{SUIT_SYMBOLS.get(card.get('suit'), card.get('suit', '?'))}"


@dataclass(frozen=True)
class GuiViewModel:
    raw: dict
    relative_players: dict
    own_cards: tuple
    legal_keys: frozenset
    skill_cards: tuple
    skill_candidates: tuple
    current_trick: dict | None
    last_completed_trick: dict | None

    @classmethod
    def from_player_view(cls, player_view):
        """Adapt only a dict/serialized view; never retain a domain object."""
        view = dict(player_view or {})
        own_cards = tuple(view.get("own_hand") or ())
        legal = view.get("legal_cards") or ()
        legal_keys = frozenset(
            item.get("token") if item.get("token") is not None else _card_key(item)
            for item in legal
            if isinstance(item, dict)
        )
        return cls(
            raw=view,
            relative_players=relative_seat_map(view),
            own_cards=own_cards,
            legal_keys=legal_keys,
            skill_cards=tuple(view.get("skill_hand") or ()),
            skill_candidates=tuple(view.get("skill_candidates") or ()),
            current_trick=view.get("current_trick"),
            last_completed_trick=view.get("last_completed_trick"),
        )

    def card_is_legal(self, card):
        if not isinstance(card, dict):
            return False
        token = card.get("token")
        return token in self.legal_keys if token is not None else _card_key(card) in self.legal_keys

    @property
    def flash_active(self):
        return bool(self.raw.get("flash_active"))

    @property
    def is_my_turn(self):
        return self.raw.get("current_player_id") == self.raw.get("player_id")

    @property
    def history_access(self):
        """Whether this authorized client may see completed trick faces."""
        return bool(
            self.raw.get("private_history_access")
            or self.raw.get("private_trick_history")
        )

    @property
    def private_skill_events(self):
        """Private events carried by this authorized view, if any.

        The normal TCP path delivers one-shot private events through the
        existing EVENT channel.  Keeping this read-only projection available
        also lets a renderer consume a serialized PlayerView that includes
        authorized private history without inventing a second state source.
        """
        return tuple(self.raw.get("private_skill_events") or ())


def _card_key(card):
    return (card.get("suit"), card.get("rank"))
