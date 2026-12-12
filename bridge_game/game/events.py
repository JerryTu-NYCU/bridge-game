"""Small, JSON-friendly event objects used at the engine boundary."""

from dataclasses import dataclass


@dataclass(frozen=True)
class GameEvent:
    event_type: str
    payload: dict
    recipient_player_id: object | None = None

    @property
    def visibility(self):
        return "private" if self.recipient_player_id is not None else "public"

    def to_dict(self):
        from bridge_game.game.serialization import event_to_dict

        return event_to_dict(self)

    def to_json(self):
        from bridge_game.game.serialization import dumps

        return dumps(self.to_dict())
