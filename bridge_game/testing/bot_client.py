"""A development bot that plays through the real TCP Client protocol."""

from dataclasses import dataclass, field
import time

from bridge_game.network.client import NetworkClient
from bridge_game.network.protocol import MessageType
from bridge_game.testing.bot_policy import BotPolicy


@dataclass
class BotRunResult:
    name: str
    player_id: object | None = None
    completed: bool = False
    aborted: bool = False
    final_result: dict | None = None
    round_results: list = field(default_factory=list)
    trick_count: int = 0
    error: str | None = None


class BotClient:
    """Run one policy-controlled player over a normal NetworkClient."""

    def __init__(
        self,
        host="127.0.0.1",
        port=8765,
        name="Bot",
        policy=None,
        seed=None,
        action_delay=0.0,
        receive_timeout=0.25,
        client=None,
    ):
        self.client = client or NetworkClient(host=host, port=port, name=name)
        self.policy = policy or BotPolicy(seed=seed)
        self.action_delay = max(0.0, float(action_delay))
        self.receive_timeout = max(0.01, float(receive_timeout))
        self.result = BotRunResult(name=name)
        self.latest_view = None
        self._last_submitted_window = None
        self._pending_request_id = None
        self._pending_action = None
        self._not_before = 0.0
        self._stop = False

    @property
    def name(self):
        return self.result.name

    def run(self, timeout=60.0):
        deadline = time.monotonic() + timeout
        try:
            self.client.connect()
            while not self._stop and time.monotonic() < deadline:
                try:
                    message = self.client.receive_message(self.receive_timeout)
                except TimeoutError:
                    self._maybe_submit_action()
                    continue
                self._handle_message(message)
                self._maybe_submit_action()
                if self.result.completed or self.result.aborted:
                    break
            if not self.result.completed and not self.result.aborted and self.result.error is None:
                self.result.error = f"Bot timed out after {timeout:.1f}s"
        except (ConnectionError, OSError, ValueError, TypeError) as error:
            self.result.error = str(error)
        finally:
            self.client.close()
        return self.result

    def stop(self):
        self._stop = True
        self.client.close()

    def _handle_message(self, message):
        message_type = message.get("message_type")
        payload = message.get("payload", {})
        if message_type == MessageType.JOIN_ACCEPTED:
            self.result.player_id = payload.get("player_id")
        elif message_type == MessageType.PLAYER_VIEW:
            self.latest_view = payload
            if payload.get("final_result") is not None:
                self.result.final_result = payload["final_result"]
                self.result.completed = True
        elif message_type == MessageType.ACTION_RESULT:
            if payload.get("request_id") == self._pending_request_id:
                self._pending_request_id = None
                if not payload.get("accepted"):
                    # Keep the window marked as attempted.  The bot waits for
                    # a newer authoritative view instead of retrying forever.
                    self._last_submitted_window = self.latest_view.get("action_window") if self.latest_view else None
        elif message_type == MessageType.EVENT:
            event_type = payload.get("event_type")
            event_payload = payload.get("payload", {})
            if event_type == "TRICK_COMPLETED":
                self.result.trick_count += 1
            elif event_type == "ROUND_COMPLETED":
                round_result = event_payload.get("result")
                if round_result is not None:
                    self.result.round_results.append(round_result)
            elif event_type == "GAME_COMPLETED":
                final_result = event_payload.get("final_result")
                if final_result is not None:
                    self.result.final_result = final_result
        elif message_type == MessageType.GAME_ABORTED:
            self.result.aborted = True
            self.result.error = payload.get("message", "Game aborted")
        elif message_type == MessageType.ERROR:
            if payload.get("error_code") == "DISCONNECTED":
                self.result.error = payload.get("message", "Server disconnected")
                self._stop = True

    def _maybe_submit_action(self):
        view = self.latest_view
        if self._stop:
            return
        now = time.monotonic()
        if self._pending_action is not None:
            if now >= self._not_before:
                self._send_pending_action()
            return
        if view is None or self._pending_request_id is not None:
            return
        if now < self._not_before:
            return
        window = view.get("action_window")
        if not window or window == self._last_submitted_window:
            return
        action = self.policy.choose_action(view)
        if action is None:
            return
        self._last_submitted_window = window
        self._pending_request_id = action.request_id
        self._pending_action = action
        self._not_before = now + self.action_delay
        self._maybe_submit_action()

    def _send_pending_action(self):
        if self._pending_action is None:
            return
        action = self._pending_action
        self._pending_action = None
        self.client.send_action(action)
