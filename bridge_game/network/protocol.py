"""Network message envelopes layered over the Phase 2 protocol objects."""

from bridge_game.game.actions import ActionRequest
from bridge_game.game.serialization import dumps
from bridge_game.network.framing import encode_json_line


PROTOCOL_VERSION = "1.0"


class ProtocolError(ValueError):
    pass


class MessageType:
    JOIN = "JOIN"
    JOIN_ACCEPTED = "JOIN_ACCEPTED"
    JOIN_REJECTED = "JOIN_REJECTED"
    LOBBY_UPDATE = "LOBBY_UPDATE"
    GAME_STARTED = "GAME_STARTED"
    ACTION = "ACTION"
    ACTION_RESULT = "ACTION_RESULT"
    PLAYER_VIEW = "PLAYER_VIEW"
    EVENT = "EVENT"
    ERROR = "ERROR"
    GAME_ABORTED = "GAME_ABORTED"

    SUPPORTED = frozenset({
        JOIN,
        JOIN_ACCEPTED,
        JOIN_REJECTED,
        LOBBY_UPDATE,
        GAME_STARTED,
        ACTION,
        ACTION_RESULT,
        PLAYER_VIEW,
        EVENT,
        ERROR,
        GAME_ABORTED,
    })


def make_message(message_type, payload=None):
    if message_type not in MessageType.SUPPORTED:
        raise ProtocolError(f"Unknown message type: {message_type}")
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise ProtocolError("Message payload must be an object")
    return {
        "protocol_version": PROTOCOL_VERSION,
        "message_type": message_type,
        "payload": payload,
    }


def parse_message(message):
    if not isinstance(message, dict):
        raise ProtocolError("Message must be a JSON object")
    if message.get("protocol_version") != PROTOCOL_VERSION:
        raise ProtocolError("Unsupported protocol version")
    message_type = message.get("message_type")
    if message_type not in MessageType.SUPPORTED:
        raise ProtocolError(f"Unknown message type: {message_type}")
    payload = message.get("payload")
    if not isinstance(payload, dict):
        raise ProtocolError("Message payload must be an object")
    return message_type, payload


def encode_message(message_type, payload=None):
    return encode_json_line(make_message(message_type, payload))


def message_json(message_type, payload=None):
    return dumps(make_message(message_type, payload))


def action_to_message(action_request):
    if not isinstance(action_request, ActionRequest):
        raise ProtocolError("ACTION payload requires an ActionRequest")
    return make_message(MessageType.ACTION, {"request": action_request.to_dict()})


def action_from_payload(payload):
    request = payload.get("request")
    if not isinstance(request, dict):
        raise ProtocolError("ACTION payload requires a request object")
    try:
        return ActionRequest.from_dict(request)
    except (TypeError, ValueError) as error:
        raise ProtocolError("Invalid ActionRequest") from error
