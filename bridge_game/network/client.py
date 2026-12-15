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
from bridge_game.network.diagnostics import (
    NetworkConnectionError,
    connection_error_for,
    validate_host_port,
)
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
            self.host, self.port = validate_host_port(self.host, self.port)
        except ValueError as error:
            raise connection_error_for(error, self.host, self.port) from error
        try:
            self.connection = socket.create_connection((self.host, self.port), timeout=timeout)
        except OSError as error:
            diagnostic = connection_error_for(error, self.host, self.port)
            raise diagnostic from error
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
                connection = self.connection
                if connection is None:
                    raise ConnectionError("Client connection was closed")
                connection.settimeout(remaining)
                try:
                    data = connection.recv(4096)
                except socket.timeout as error:
                    raise TimeoutError("Timed out waiting for server message") from error
                finally:
                    # close() may run concurrently with this receive loop;
                    # restore the timeout only on the socket used for recv.
                    try:
                        connection.settimeout(None)
                    except OSError:
                        pass
                if not data:
                    self.running = False
                    raise NetworkConnectionError(
                        "SERVER_CLOSED",
                        "房主 Server 已關閉連線。",
                        self.host,
                        self.port,
                    )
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
        skill_window = view.get("skill_window") or {}
        is_exchange = skill_window.get("phase") == "SKILL_EXCHANGE"
        is_activation = skill_window.get("phase") in {"PRE_BIDDING", "BEFORE_BID", "POST_BIDDING", "BEFORE_PLAY"}
        if is_selection:
            window = view.get("skill_window") or {}
            if "SELECT_SKILL" not in view.get("skill_actions", ()):
                return
            if window.get("submitted_by_me"):
                return
        elif is_exchange:
            if "SUBMIT_SECRET_CHOICE" not in view.get("skill_actions", ()):
                return
            if skill_window.get("submitted"):
                return
        elif is_activation:
            if skill_window.get("player_id") != self.player_id:
                return
            if not set(view.get("skill_actions", ())) & {"USE_SKILL", "SKIP_SKILL"}:
                return
        elif view.get("current_player_id") != self.player_id:
            return
        if phase not in {
            "bidding",
            "player_turn",
            "skill_selection",
            "skill_activation",
            "post_bidding",
            "before_play",
            "before_bid",
            "pre_bidding",
        } and not (is_exchange or is_activation):
            return
        window = view.get("action_window")
        if not window:
            return
        prompt_key = f"{window}:{self.player_id}" if (is_selection or is_exchange) else window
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
                index = int(self._read_input("請選擇功能牌編號：", view)) - 1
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
            elif (view.get("skill_window") or {}).get("phase") == "SKILL_EXCHANGE":
                options = (view.get("skill_window") or {}).get("allowed_cards", ())
                count = (view.get("skill_window") or {}).get("choice_count", len(options))
                raw = self._read_input(
                    f"請選擇要交換的 {count} 張手牌編號（逗號分隔）：", view
                )
                indexes = [int(item.strip()) - 1 for item in raw.split(",") if item.strip()]
                if len(indexes) != count or any(not 0 <= index < len(view.get("own_hand", ())) for index in indexes):
                    raise ValueError("交換牌數量或編號不合法")
                cards = [view["own_hand"][index] for index in indexes]
                if view.get("flash_active"):
                    allowed_tokens = {item.get("token") for item in options}
                    valid = all(item.get("token") in allowed_tokens for item in cards)
                else:
                    valid = all(cards[index] in options for index in range(len(cards)))
                if not valid:
                    raise ValueError("只能選擇目前尚未出手且可交換的手牌")
                action = ActionRequest(
                    request_id=request_id,
                    action_type=ActionType.SUBMIT_SECRET_CHOICE,
                    parameters={
                        "window_id": view["action_window"],
                        "cards": cards,
                    },
                    expected_action_window=view["action_window"],
                )
            elif (view.get("skill_window") or {}).get("phase") in {"PRE_BIDDING", "BEFORE_BID", "POST_BIDDING", "BEFORE_PLAY"}:
                skill_window = view.get("skill_window") or {}
                owned = [
                    item for item in view.get("skill_hand", ())
                    if item.get("instance_id") in skill_window.get("allowed_skill_ids", ())
                ]
                raw = self._read_input("請輸入功能牌編號或 Skip：", view)
                if raw.lower() in {"skip", "s", ""}:
                    action = ActionRequest(
                        request_id=request_id,
                        action_type=ActionType.SKIP_SKILL,
                        parameters={"window_id": view["action_window"]},
                        expected_action_window=view["action_window"],
                    )
                else:
                    parts = raw.split()
                    number = int(parts[0])
                    selected = next(
                        (item for item in owned if item.get("skill_number") == number),
                        None,
                    )
                    if selected is None:
                        raise ValueError("功能牌目前不可在此窗口使用")
                    parameters = {}
                    if number in {2, 3, 6, 9, 12, 25}:
                        if len(parts) != 2:
                            raise ValueError(f"{number:02d} 需要輸入目標 Player ID")
                        parameters["target_player_id"] = parts[1]
                    elif number == 22:
                        if len(parts) != 3:
                            raise ValueError("22 需要輸入目標 Player ID 及預測牌面，例如 22 P2 AS")
                        parameters["target_player_id"] = parts[1]
                        parameters["card"] = self._parse_card_input(parts[2])
                    elif number == 5:
                        if len(parts) != 2:
                            raise ValueError("05 需要輸入交換張數 1、2 或 3")
                        parameters["count"] = int(parts[1])
                    elif number in {10, 16, 20}:
                        if len(parts) != 2:
                            raise ValueError(f"{number:02d} 需要輸入目標 Player ID")
                        parameters["target_player_id"] = parts[1]
                    elif number == 14:
                        if len(parts) != 2:
                            raise ValueError("14 需要輸入臨時王牌，例如 hearts 或 nt")
                        parameters["trump"] = self._parse_trump_input(parts[1])
                    elif number == 21:
                        if len(parts) != 2:
                            raise ValueError("21 需要輸入首引花色，例如 hearts")
                        parameters["suit"] = self._parse_suit_input(parts[1])
                    elif number == 18:
                        if len(parts) != 3:
                            raise ValueError("18 需要輸入預測合約，例如 18 3 nt")
                        parameters["level"] = int(parts[1])
                        parameters["strain"] = self._parse_strain_input(parts[2])
                    elif number in {15, 23, 24}:
                        if len(parts) != 1:
                            raise ValueError(f"{number:02d} 不需要額外參數")
                    elif number == 11:
                        if len(parts) != 2:
                            raise ValueError("11 需要輸入牌面，例如 AS 或 10H")
                        parameters["card"] = self._parse_card_input(parts[1])
                    action = ActionRequest(
                        request_id=request_id,
                        action_type=ActionType.USE_SKILL,
                        parameters={
                            "window_id": view["action_window"],
                            "instance_id": selected["instance_id"],
                            "skill_parameters": parameters,
                        },
                        expected_action_window=view["action_window"],
                    )
            elif view["current_phase"] == "bidding":
                raw = self._read_input("請輸入叫牌（例如 1 clubs）或 Pass：", view)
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
                raw = self._read_input("請輸入功能牌編號或 Skip：", view)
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
                index = int(self._read_input("請輸入手牌編號：", view)) - 1
                if not 0 <= index < len(hand):
                    raise ValueError("card number is out of range")
                card = hand[index]
                action = ActionRequest(
                    request_id=request_id,
                    action_type=(
                        ActionType.REPLAY_CARD
                        if view.get("pending_replay") is not None
                        else ActionType.PLAY_CARD
                    ),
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
    def _parse_card_input(value):
        text = value.strip().upper()
        if len(text) < 2:
            raise ValueError("牌面格式不合法")
        suit_map = {"C": "Clubs", "D": "Diamonds", "H": "Hearts", "S": "Spades"}
        suit = suit_map.get(text[-1])
        rank_text = text[:-1]
        rank_map = {"J": 11, "Q": 12, "K": 13, "A": 14}
        rank = rank_map.get(rank_text)
        if rank is None:
            try:
                rank = int(rank_text)
            except ValueError as error:
                raise ValueError("牌面點數不合法") from error
        if suit is None or not 2 <= rank <= 14:
            raise ValueError("牌面格式不合法")
        return {"suit": suit, "rank": rank}

    @staticmethod
    def _parse_suit_input(value):
        aliases = {
            "c": "clubs", "clubs": "clubs", "梅花": "clubs",
            "d": "diamonds", "diamonds": "diamonds", "方塊": "diamonds",
            "h": "hearts", "hearts": "hearts", "紅心": "hearts",
            "s": "spades", "spades": "spades", "黑桃": "spades",
        }
        normalized = str(value).strip().lower()
        try:
            return aliases[normalized]
        except KeyError as error:
            raise ValueError("花色必須是 clubs、diamonds、hearts 或 spades") from error

    @classmethod
    def _parse_trump_input(cls, value):
        normalized = str(value).strip().lower()
        if normalized in {"nt", "no_trump", "no-trump", "無王"}:
            return "no_trump"
        return cls._parse_suit_input(value)

    @classmethod
    def _parse_strain_input(cls, value):
        normalized = str(value).strip().lower()
        if normalized in {"nt", "no_trump", "no-trump", "無王"}:
            return "no_trump"
        return cls._parse_suit_input(value)

    def _read_input(self, prompt, view):
        """Read an input value, handling the local 07 history shortcut."""
        while True:
            raw = input(prompt).strip()
            if raw.lower() not in {"history", "h"}:
                return raw
            print(self.renderer.render_private_history(view))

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
