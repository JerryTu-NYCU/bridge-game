"""Connection/session state kept outside the authoritative GameEngine."""

from dataclasses import dataclass, field
import threading
import uuid

from bridge_game.network.framing import send_json_line
from bridge_game.network.framing import DEFAULT_MAX_MESSAGE_BYTES


@dataclass
class ClientSession:
    connection: object
    address: object
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    player_id: object | None = None
    player_name: str | None = None
    connected: bool = True
    processed_request_ids: set = field(default_factory=set)
    max_message_bytes: int = DEFAULT_MAX_MESSAGE_BYTES

    def __post_init__(self):
        self._send_lock = threading.Lock()

    def send(self, message):
        with self._send_lock:
            if not self.connected:
                return
            send_json_line(self.connection, message, self.max_message_bytes)

    def close(self):
        self.connected = False
        try:
            self.connection.shutdown(2)
        except OSError:
            pass
        try:
            self.connection.close()
        except OSError:
            pass
