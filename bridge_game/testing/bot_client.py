"""A development bot that plays through the real TCP Client protocol."""

from dataclasses import dataclass, field
import logging
import time

from bridge_game.network.client import NetworkClient
from bridge_game.network.protocol import MessageType
from bridge_game.testing.bot_policy import BotPolicy


logger = logging.getLogger(__name__)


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
    skill_activations: list = field(default_factory=list)
    skill_resolutions: list = field(default_factory=list)
    skill_failures: list = field(default_factory=list)
    skill_cancellations: list = field(default_factory=list)
    skill_rejections: list = field(default_factory=list)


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
        self._submitted_actions = {}
        self._awaiting_refresh = False
        self._not_before = 0.0
        self._stop = False

    @property
    def name(self):
        return self.result.name

    def run(self, timeout=None):
        """Run until the game ends, or until an optional test deadline.

        ``timeout`` is deliberately opt-in.  A bot attached to a human's
        game must not interpret a long, otherwise-valid input wait as a
        network failure.  Stress tests can still provide a finite deadline.
        """
        deadline = None if timeout is None else time.monotonic() + timeout
        try:
            self.client.connect()
            while not self._stop and (deadline is None or time.monotonic() < deadline):
                try:
                    message = self.client.receive_message(self.receive_timeout)
                except TimeoutError:
                    self._maybe_submit_action()
                    continue
                self._handle_message(message)
                self._maybe_submit_action()
                if self.result.completed or self.result.aborted:
                    break
            if (
                deadline is not None
                and not self.result.completed
                and not self.result.aborted
                and self.result.error is None
            ):
                self.result.error = f"Bot timed out after {timeout:.1f}s"
                logger.warning("Bot %s timed out after %.1fs", self.name, timeout)
        except (ConnectionError, OSError, ValueError, TypeError) as error:
            self.result.error = str(error)
            logger.warning("Bot %s stopped: %s: %s", self.name, type(error).__name__, error)
        except Exception as error:  # pragma: no cover - defensive thread boundary
            self.result.error = f"{type(error).__name__}: {error}"
            logger.exception("Bot %s crashed", self.name)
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
            self._awaiting_refresh = False
            if payload.get("final_result") is not None:
                self.result.final_result = payload["final_result"]
                self.result.completed = True
        elif message_type == MessageType.ACTION_RESULT:
            if payload.get("request_id") == self._pending_request_id:
                submitted = self._submitted_actions.pop(self._pending_request_id, None)
                self._pending_request_id = None
                if not payload.get("accepted"):
                    rejection = dict(payload)
                    rejection["action_type"] = submitted.action_type if submitted is not None else None
                    if submitted is not None and submitted.action_type == "USE_SKILL" and self.latest_view is not None:
                        instance_id = submitted.parameters.get("instance_id")
                        item = next(
                            (
                                card for card in self.latest_view.get("skill_hand", ())
                                if card.get("instance_id") == instance_id
                            ),
                            None,
                        )
                        if item is not None:
                            rejection["skill_number"] = item.get("skill_number")
                    self.result.skill_rejections.append(rejection)
                    # The server may reject a stale request without advancing
                    # the action window.  Clear the marker so the next
                    # authoritative view can be acted on again.
                    self._last_submitted_window = None
                    self._awaiting_refresh = True
        elif message_type == MessageType.EVENT:
            event_type = payload.get("event_type")
            event_payload = payload.get("payload", {})
            if event_type == "SKILL_ACTIVATED":
                self.result.skill_activations.append(dict(event_payload))
            elif event_type == "SKILL_TRAP_DEPLOYED":
                self.result.skill_activations.append(dict(event_payload))
            elif event_type == "SKILL_EFFECT_RESOLVED":
                self.result.skill_resolutions.append(dict(event_payload))
            elif event_type == "SKILL_DISC_RESOLVED":
                self.result.skill_resolutions.append(dict(event_payload))
            elif event_type == "SKILL_EFFECT_ENDED":
                self.result.skill_failures.append(dict(event_payload))
            elif event_type == "SKILL_CANCELLED_BY_DISC":
                self.result.skill_cancellations.append(dict(event_payload))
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
        if self._stop or not self.client.running:
            return
        now = time.monotonic()
        if self._pending_action is not None:
            if now >= self._not_before:
                self._send_pending_action()
            return
        if view is None or self._pending_request_id is not None or self._awaiting_refresh:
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
        self._submitted_actions[action.request_id] = action
        self.client.send_action(action)
