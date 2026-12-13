"""View-only Terminal client for the Phase 3 localhost server."""

import argparse
from collections import deque
import logging
import queue
import socket
import sys
import threading
import time
import uuid

from bridge_game.game.actions import ActionRequest, ActionType
from bridge_game.cli.network_renderer import NetworkTableRenderer
from bridge_game.network.framing import FramingError, JsonLineFramer, send_json_line
from bridge_game.network.protocol import MessageType, action_to_message


logger = logging.getLogger(__name__)


class NetworkClient:
    def __init__(self, host="127.0.0.1", port=8765, name="Player", debug=False):
        self.host = host
        self.port = port
        self.name = name
        self.debug = bool(debug)
        self.connection = None
        self.player_id = None
        self.latest_view = None
        self.running = False
        self._incoming = deque()
        self._receive_lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._reader_thread = None
        self._message_queue = queue.Queue()
        self._prompt_window = None
        self._input_active = 0
        self._recent_events = deque(maxlen=6)
        self.renderer = NetworkTableRenderer()
        self._intentional_close = False

    def connect(self, timeout=5):
        try:
            self.connection = socket.create_connection((self.host, self.port), timeout=timeout)
        except OSError as error:
            raise ConnectionError(
                f"Unable to connect to {self.host}:{self.port}: {error}"
            ) from error
        self.connection.settimeout(None)
        self.running = True
        self._intentional_close = False
        self.send_message(
            MessageType.JOIN,
            {"name": self.name},
        )
        return self

    def close(self):
        self._intentional_close = True
        self.running = False
        connection = self.connection
        self.connection = None
        if connection is not None:
            try:
                connection.shutdown(2)
            except OSError:
                pass
            try:
                connection.close()
            except OSError:
                pass
        thread = self._reader_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1)

    def send_message(self, message_type, payload=None):
        if self.connection is None:
            raise ConnectionError("Client is not connected")
        with self._send_lock:
            send_json_line(
                self.connection,
                {
                    "protocol_version": "1.0",
                    "message_type": message_type,
                    "payload": payload or {},
                },
            )

    def send_action(self, action_request):
        if not isinstance(action_request, ActionRequest):
            raise TypeError("send_action requires an ActionRequest")
        if self.connection is None or not self.running:
            raise ConnectionError("Client is not connected")
        with self._send_lock:
            send_json_line(self.connection, action_to_message(action_request))

    def receive_message(self, timeout=None):
        if self.connection is None:
            raise ConnectionError("Client is not connected")
        with self._receive_lock:
            if self._incoming:
                return self._incoming.popleft()
            deadline = None if timeout is None else time.monotonic() + timeout
            framer = getattr(self, "_sync_framer", None)
            if framer is None:
                framer = self._sync_framer = JsonLineFramer()
            while True:
                remaining = None if deadline is None else deadline - time.monotonic()
                if remaining is not None and remaining <= 0:
                    raise TimeoutError("Timed out waiting for server message")
                self.connection.settimeout(remaining)
                try:
                    data = self.connection.recv(4096)
                except socket.timeout as error:
                    raise TimeoutError("Timed out waiting for server message") from error
                finally:
                    self.connection.settimeout(None)
                if not data:
                    self.running = False
                    raise ConnectionError("Server closed the connection")
                try:
                    messages = framer.feed(data)
                except FramingError as error:
                    raise ConnectionError(str(error)) from error
                if messages:
                    self._incoming.extend(messages[1:])
                    return messages[0]

    def wait_for_type(self, message_type, timeout=5):
        deadline = time.monotonic() + timeout
        skipped = []
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"Timed out waiting for {message_type}")
                message = self.receive_message(remaining)
                if message.get("message_type") == message_type:
                    return message
                skipped.append(message)
        finally:
            for message in reversed(skipped):
                self._incoming.appendleft(message)

    def run(self):
        if self.connection is None:
            self.connect()
        self._reader_thread = threading.Thread(
            target=self._reader_loop,
            name="bridge-game-client-reader",
            daemon=True,
        )
        self._reader_thread.start()
        try:
            while self.running:
                try:
                    message = self._message_queue.get(timeout=0.2)
                except queue.Empty:
                    continue
                self._handle_cli_message(message)
        except (KeyboardInterrupt, EOFError):
            pass
        finally:
            self.close()

    def _reader_loop(self):
        framer = JsonLineFramer()
        self.connection.settimeout(0.5)
        disconnect_reason = "server_closed"
        try:
            while self.running:
                try:
                    data = self.connection.recv(4096)
                except socket.timeout:
                    continue
                except OSError as error:
                    disconnect_reason = f"socket_exception: {error}"
                    break
                if not data:
                    disconnect_reason = "peer_closed"
                    break
                try:
                    messages = framer.feed(data)
                except FramingError as error:
                    disconnect_reason = f"invalid_frame: {error}"
                    self._message_queue.put({
                        "message_type": MessageType.ERROR,
                        "payload": {"error_code": "INVALID_FRAME", "message": str(error)},
                    })
                    break
                for message in messages:
                    self._message_queue.put(message)
        finally:
            self.running = False
            if not self._intentional_close:
                logger.warning(
                    "Client %s disconnected from %s:%s (%s)",
                    self.name,
                    self.host,
                    self.port,
                    disconnect_reason,
                )
            self._message_queue.put({
                "message_type": MessageType.ERROR,
                "payload": {
                    "error_code": "DISCONNECTED",
                    "message": "Server disconnected",
                    "disconnect_reason": disconnect_reason,
                },
            })

    def _handle_cli_message(self, message):
        message_type = message.get("message_type")
        payload = message.get("payload", {})
        if message_type == MessageType.JOIN_ACCEPTED:
            self.player_id = payload.get("player_id")
            print(
                f"Joined as {self.name} / {self.player_id} | "
                f"seat={payload.get('seat_id')} team={payload.get('team_id')}"
            )
        elif message_type == MessageType.LOBBY_UPDATE:
            print(f"Lobby: {payload.get('joined_count')}/{payload.get('capacity')}")
        elif message_type == MessageType.PLAYER_VIEW:
            self.latest_view = payload
            self._print_view(payload)
            self._maybe_prompt(payload)
        elif message_type == MessageType.ACTION_RESULT:
            if not payload.get("accepted"):
                self._prompt_window = None
                print(f"操作失敗：{self._friendly_error(payload)}")
                if self.latest_view is not None:
                    self._maybe_prompt(self.latest_view)
        elif message_type == MessageType.EVENT:
            self._recent_events.append(payload)
            event_type = payload.get("event_type")
            if event_type in {"TRICK_COMPLETED", "ROUND_COMPLETED", "GAME_COMPLETED"}:
                if self.latest_view is not None:
                    self._print_view(self.latest_view)
        elif message_type in {MessageType.JOIN_REJECTED, MessageType.ERROR, MessageType.GAME_ABORTED}:
            print(f"{message_type}: {payload.get('message', payload)}")
            if message_type in {MessageType.JOIN_REJECTED, MessageType.GAME_ABORTED}:
                self.running = False

    def _maybe_prompt(self, view):
        if not self.running:
            return
        phase = view.get("current_phase")
        is_selection = phase == "skill_selection"
        if is_selection:
            window = view.get("skill_window") or {}
            if "SELECT_SKILL" not in view.get("skill_actions", ()):
                return
            if window.get("submitted_by_me"):
                return
        elif view.get("current_player_id") != self.player_id:
            return
        if phase not in {"bidding", "player_turn", "skill_selection", "skill_activation"}:
            return
        window = view.get("action_window")
        if not window:
            return
        prompt_key = f"{window}:{self.player_id}" if is_selection else window
        if prompt_key == self._prompt_window:
            return
        self._prompt_window = prompt_key
        threading.Thread(
            target=self._prompt_for_view,
            args=(view,),
            name="bridge-game-client-input",
            daemon=True,
        ).start()

    def _prompt_for_view(self, view):
        request_id = uuid.uuid4().hex
        self._input_active += 1
        try:
            if view["current_phase"] == "skill_selection":
                candidates = view.get("skill_candidates", [])
                index = int(input("請選擇功能牌編號：").strip()) - 1
                if not 0 <= index < len(candidates):
                    raise ValueError("skill card number is out of range")
                action = ActionRequest(
                    request_id=request_id,
                    action_type=ActionType.SELECT_SKILL,
                    parameters={
                        "window_id": view["action_window"],
                        "instance_id": candidates[index]["instance_id"],
                    },
                    expected_action_window=view["action_window"],
                    expected_state_revision=view.get("state_revision"),
                )
            elif view["current_phase"] == "bidding":
                raw = input("請輸入叫牌（例如 1 clubs）或 Pass：").strip()
                if raw.lower() in {"pass", "p", ""}:
                    action = ActionRequest(
                        request_id=request_id,
                        action_type=ActionType.PASS,
                        expected_action_window=view["action_window"],
                    )
                else:
                    level_text, strain = raw.split(maxsplit=1)
                    action = ActionRequest(
                        request_id=request_id,
                        action_type=ActionType.BID,
                        parameters={"level": int(level_text), "strain": strain},
                        expected_action_window=view["action_window"],
                    )
            elif view["current_phase"] == "skill_activation":
                raw = input("請輸入功能牌編號或 Skip：").strip()
                if raw.lower() in {"skip", "s", ""}:
                    action = ActionRequest(
                        request_id=request_id,
                        action_type=ActionType.SKIP_SKILL,
                        parameters={"window_id": view["action_window"]},
                        expected_action_window=view["action_window"],
                        expected_state_revision=view.get("state_revision"),
                    )
                else:
                    allowed = set(
                        (view.get("skill_window") or {}).get("allowed_skill_ids", ())
                    )
                    if raw not in allowed:
                        raise ValueError("skill instance is not allowed")
                    action = ActionRequest(
                        request_id=request_id,
                        action_type=ActionType.USE_SKILL,
                        parameters={
                            "window_id": view["action_window"],
                            "instance_id": raw,
                            "skill_parameters": {},
                        },
                        expected_action_window=view["action_window"],
                        expected_state_revision=view.get("state_revision"),
                    )
            else:
                hand = view.get("own_hand", [])
                index = int(input("請輸入手牌編號：").strip()) - 1
                if not 0 <= index < len(hand):
                    raise ValueError("card number is out of range")
                card = hand[index]
                action = ActionRequest(
                    request_id=request_id,
                    action_type=ActionType.PLAY_CARD,
                    parameters={"card": card},
                    expected_action_window=view["action_window"],
                )
            self.send_action(action)
        except (ValueError, IndexError, EOFError, OSError) as error:
            self._prompt_window = None
            print(f"輸入錯誤：{error}，請重新輸入。")
            self._maybe_prompt(view)
        finally:
            self._input_active -= 1
            if self.latest_view is not None:
                self._print_view(self.latest_view)

    @staticmethod
    def _friendly_error(payload):
        messages = {
            "INVALID_CARD": "這張牌不合法，請確認是否需要跟花色。",
            "NOT_YOUR_TURN": "現在不是你的行動回合。",
            "INVALID_BID": "叫牌格式或合約不合法。",
            "INVALID_ACTION_WINDOW": "操作視窗已更新，請重新輸入。",
            "INVALID_SKILL": "這張功能牌目前不能使用。",
        }
        return messages.get(
            payload.get("error_code"),
            payload.get("error_message") or payload.get("error_code") or "操作被拒絕",
        )

    def _print_view(self, view):
        if self._input_active:
            return
        rendered = self.renderer.render(view, self._recent_events)
        if sys.stdout.isatty():
            # ANSI is standard terminal control, and the fallback below keeps
            # captured/non-interactive output useful for logs and tests.
            print("\033[2J\033[H", end="")
        print(rendered)


def build_argument_parser():
    parser = argparse.ArgumentParser(description="Bridge Game localhost client")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--name", required=True)
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Log connection diagnostics to stderr",
    )
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    if args.debug:
        logging.basicConfig(level=logging.DEBUG)
    client = NetworkClient(
        host=args.host,
        port=args.port,
        name=args.name,
        debug=args.debug,
    )
    try:
        client.run()
    except (ConnectionError, OSError) as error:
        print(f"Connection failed: {error}")
        client.close()
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
