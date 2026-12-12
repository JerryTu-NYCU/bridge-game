"""Serializable client actions and their non-exceptional results."""

from dataclasses import dataclass, field
import json
from types import MappingProxyType


class ActionType:
    BID = "BID"
    PASS = "PASS"
    PLAY_CARD = "PLAY_CARD"
    SELECT_SKILL = "SELECT_SKILL"
    USE_SKILL = "USE_SKILL"
    SKIP_SKILL = "SKIP_SKILL"
    SUBMIT_SECRET_CHOICE = "SUBMIT_SECRET_CHOICE"
    SKILL_RESPONSE = "SKILL_RESPONSE"
    REPLAY_CARD = "REPLAY_CARD"

    SUPPORTED = frozenset({
        BID,
        PASS,
        PLAY_CARD,
        SELECT_SKILL,
        USE_SKILL,
        SKIP_SKILL,
        SUBMIT_SECRET_CHOICE,
        SKILL_RESPONSE,
        REPLAY_CARD,
    })


class ActionErrorCode:
    INVALID_REQUEST = "INVALID_REQUEST"
    INVALID_ACTION_TYPE = "INVALID_ACTION_TYPE"
    UNKNOWN_PLAYER = "UNKNOWN_PLAYER"
    ACTOR_MISMATCH = "ACTOR_MISMATCH"
    INVALID_PHASE = "INVALID_PHASE"
    NOT_YOUR_TURN = "NOT_YOUR_TURN"
    INVALID_BID = "INVALID_BID"
    INVALID_CARD = "INVALID_CARD"
    STALE_ACTION_WINDOW = "STALE_ACTION_WINDOW"
    STALE_STATE_REVISION = "STALE_STATE_REVISION"
    DUPLICATE_REQUEST = "DUPLICATE_REQUEST"
    REQUEST_ID_CONFLICT = "REQUEST_ID_CONFLICT"
    GAME_ENDED = "GAME_ENDED"
    INVALID_SKILL = "INVALID_SKILL"
    INVALID_SKILL_CHOICE = "INVALID_SKILL_CHOICE"
    SKILL_WINDOW_CLOSED = "SKILL_WINDOW_CLOSED"
    SKILL_NOT_AVAILABLE = "SKILL_NOT_AVAILABLE"
    SKILL_UNIMPLEMENTED = "SKILL_UNIMPLEMENTED"


def _canonical_action_type(value):
    if not isinstance(value, str):
        raise ValueError("action_type must be a string")
    normalized = value.strip().upper()
    aliases = {
        "BID": ActionType.BID,
        "PASS": ActionType.PASS,
        "PLAY_CARD": ActionType.PLAY_CARD,
        "PLAY-CARD": ActionType.PLAY_CARD,
        "SELECT_SKILL": ActionType.SELECT_SKILL,
        "USE_SKILL": ActionType.USE_SKILL,
        "SKIP_SKILL": ActionType.SKIP_SKILL,
        "SUBMIT_SECRET_CHOICE": ActionType.SUBMIT_SECRET_CHOICE,
        "SKILL_RESPONSE": ActionType.SKILL_RESPONSE,
        "REPLAY_CARD": ActionType.REPLAY_CARD,
    }
    # Keep unknown strings representable so the handler can return a safe
    # INVALID_ACTION_TYPE result instead of raising during request decoding.
    return aliases.get(normalized, normalized)


@dataclass(frozen=True)
class ActionRequest:
    request_id: str
    action_type: str
    parameters: dict = field(default_factory=dict)
    expected_action_window: str | None = None
    actor_id: object | None = None
    expected_state_revision: int | None = None

    def __post_init__(self):
        if not isinstance(self.request_id, str) or not self.request_id.strip():
            raise ValueError("request_id must be a non-empty string")
        object.__setattr__(self, "request_id", self.request_id.strip())
        object.__setattr__(self, "action_type", _canonical_action_type(self.action_type))
        if self.parameters is None:
            parameters = {}
        elif isinstance(self.parameters, dict):
            parameters = dict(self.parameters)
        else:
            raise TypeError("parameters must be an object")
        object.__setattr__(self, "parameters", MappingProxyType(parameters))
        if self.expected_state_revision is not None and (
            not isinstance(self.expected_state_revision, int)
            or self.expected_state_revision < 0
        ):
            raise ValueError("expected_state_revision must be a non-negative integer")
        if self.expected_action_window is not None and not isinstance(
            self.expected_action_window, str
        ):
            raise ValueError("expected_action_window must be a string")

    def to_dict(self):
        return {
            "protocol_version": "1.0",
            "request_id": self.request_id,
            "action_type": self.action_type,
            "parameters": dict(self.parameters),
            "expected_action_window": self.expected_action_window,
            "actor_id": self.actor_id,
            "expected_state_revision": self.expected_state_revision,
        }

    def to_json(self):
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True)

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value, dict):
            raise TypeError("ActionRequest must be a JSON object")
        return cls(
            request_id=value.get("request_id"),
            action_type=value.get("action_type"),
            parameters=value.get("parameters", {}),
            expected_action_window=value.get("expected_action_window"),
            actor_id=value.get("actor_id"),
            expected_state_revision=value.get("expected_state_revision"),
        )

    @classmethod
    def from_json(cls, raw):
        try:
            value = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as error:
            raise ValueError("Invalid ActionRequest JSON") from error
        return cls.from_dict(value)


@dataclass(frozen=True)
class ActionResult:
    request_id: str | None
    accepted: bool
    error_code: str | None
    error_message: str | None
    state_revision: int
    public_events: tuple = ()
    private_events: tuple = ()

    @property
    def events(self):
        """Compatibility alias for events visible to the receiving client."""
        return self.public_events + self.private_events

    def to_dict(self):
        from bridge_game.game.serialization import event_to_dict

        return {
            "protocol_version": "1.0",
            "request_id": self.request_id,
            "accepted": self.accepted,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "state_revision": self.state_revision,
            "public_events": [event_to_dict(event) for event in self.public_events],
            "private_events": [event_to_dict(event) for event in self.private_events],
        }

    def to_json(self):
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True)
