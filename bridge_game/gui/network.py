"""Non-blocking network adapter used by the Pygame client.

The adapter owns the receive thread, but never interprets game rules.  It
only applies the existing protocol envelope to a GUI-friendly mailbox and
forwards :class:`ActionRequest` objects to the existing NetworkClient.
"""

from collections import deque
import queue
import threading

from bridge_game.network.client import NetworkClient
from bridge_game.network.diagnostics import user_message_for_code
from bridge_game.network.protocol import MessageType


class GuiNetworkSession:
    """Keep socket reads off the Pygame event loop.

    ``poll`` is deliberately the only method the scene loop needs.  A
    PLAYER_VIEW is retained as the sole render source; EVENT and
    ACTION_RESULT are status information and never become a second game
    state.
    """

    def __init__(self, client=None, *, host="127.0.0.1", port=8765, name="Player", debug=False):
        self.client = client or NetworkClient(host=host, port=port, name=name, debug=debug)
        self.latest_view = None
        self.player_id = None
        self.joined = False
        self.connected = False
        self.finished = False
        self.status = "尚未連線"
        self.last_error = None
        self.error_code = None
        self.disconnect_reason = None
        self.recent_events = deque(maxlen=8)
        self.lobby_state = {
            "joined_count": 0,
            "capacity": 4,
            "started": False,
            "players": [],
        }
        self.last_message_type = None
        self._latest_view_revision = None
        self._pending_request_ids = set()
        self._messages = queue.Queue()
        self._receiver = None
        self._stop = threading.Event()

    @property
    def host(self):
        return self.client.host

    @property
    def port(self):
        return self.client.port

    def connect(self, timeout=5):
        self.client.connect(timeout=timeout)
        self.latest_view = None
        self.player_id = None
        self.joined = False
        self.finished = False
        self.last_error = None
        self.error_code = None
        self.disconnect_reason = None
        self._latest_view_revision = None
        self._pending_request_ids.clear()
        self.connected = True
        self.finished = False
        self._stop.clear()
        self._receiver = threading.Thread(
            target=self._receive_loop,
            name="bridge-game-gui-receiver",
            daemon=True,
        )
        self._receiver.start()
        self.status = "已連線，等待伺服器"
        return self

    def close(self):
        self._stop.set()
        self.connected = False
        self.client.close()
        receiver = self._receiver
        if receiver is not None and receiver is not threading.current_thread():
            receiver.join(timeout=1)
        self._receiver = None

    def send_action(self, action_request):
        """Forward an already validated ActionRequest to the server boundary."""
        self.last_error = None
        self.status = "操作已送出，等待伺服器確認"
        request_id = getattr(action_request, "request_id", None)
        if request_id is not None:
            self._pending_request_ids.add(request_id)
        try:
            self.client.send_action(action_request)
        except (ConnectionError, OSError):
            if request_id is not None:
                self._pending_request_ids.discard(request_id)
            raise

    def poll(self, limit=32):
        """Apply at most ``limit`` queued protocol messages and return them."""
        applied = []
        for _ in range(max(1, int(limit))):
            try:
                message = self._messages.get_nowait()
            except queue.Empty:
                break
            self._apply(message)
            applied.append(message)
        return tuple(applied)

    def _receive_loop(self):
        try:
            while not self._stop.is_set() and self.client.running:
                try:
                    message = self.client.receive_message(timeout=0.25)
                except TimeoutError:
                    continue
                except (ConnectionError, OSError) as error:
                    error_code = getattr(error, "error_code", "DISCONNECTED")
                    self._messages.put({
                        "message_type": MessageType.ERROR,
                        "payload": {
                            "error_code": error_code,
                            "message": user_message_for_code(error_code, str(error)),
                        },
                    })
                    break
                self._messages.put(message)
        finally:
            self.connected = False

    def _apply(self, message):
        message_type = message.get("message_type")
        payload = message.get("payload") or {}
        self.last_message_type = message_type
        if message_type == MessageType.JOIN_ACCEPTED:
            self.joined = True
            self.player_id = payload.get("player_id")
            self.status = (
                f"已加入：{payload.get('name', self.client.name)}／"
                f"座位 {payload.get('seat_id', '-')}"
            )
        elif message_type == MessageType.LOBBY_UPDATE:
            self.lobby_state = dict(payload)
            self.status = f"等待玩家：{payload.get('joined_count', 0)}/{payload.get('capacity', 4)}"
        elif message_type == MessageType.GAME_STARTED:
            self.status = "遊戲開始"
        elif message_type == MessageType.PLAYER_VIEW:
            if self._is_stale_view(payload):
                # A proxy, scheduler, or delayed local queue may deliver an
                # older authorized view after a newer one.  It is safe to
                # ignore only the stale render source; events and server
                # validation remain untouched.
                return
            self.latest_view = payload
            revision = payload.get("state_revision")
            self._latest_view_revision = revision if isinstance(revision, int) else None
            if self.last_error:
                self.status = f"操作失敗：{self.last_error}（可重新操作）"
            else:
                self.status = "等待你的操作" if _is_own_window(payload) else "等待其他玩家"
            if payload.get("final_result") is not None:
                self.finished = True
                self.status = "遊戲結束"
        elif message_type == MessageType.ACTION_RESULT:
            request_id = payload.get("request_id")
            if request_id is not None:
                self._pending_request_ids.discard(request_id)
            result_revision = payload.get("state_revision")
            if self._is_stale_result(result_revision):
                return
            if payload.get("accepted"):
                self.last_error = None
                self.status = "操作已送出，等待伺服器更新"
            else:
                self.last_error = payload.get("error_message") or payload.get("message") or "操作被拒絕"
                self.status = f"操作失敗：{self.last_error}"
        elif message_type == MessageType.EVENT:
            self.recent_events.append(payload)
            event_type = payload.get("event_type", "事件")
            self.status = _event_status(event_type)
        elif message_type in {MessageType.ERROR, MessageType.GAME_ABORTED, MessageType.JOIN_REJECTED}:
            self.error_code = payload.get("error_code")
            fallback = payload.get("message") or str(payload)
            if message_type == MessageType.GAME_ABORTED and self.error_code == "PLAYER_DISCONNECTED":
                fallback = "其他玩家已斷線，這場遊戲已中止。"
            self.last_error = user_message_for_code(self.error_code, fallback)
            self.disconnect_reason = self.last_error
            self.status = self.last_error
            self.finished = message_type in {MessageType.GAME_ABORTED, MessageType.JOIN_REJECTED}
            if message_type == MessageType.JOIN_REJECTED:
                self.lobby_state = {
                    "joined_count": 0, "capacity": 4, "started": False, "players": [],
                    "error_code": payload.get("error_code"),
                }

    def _is_stale_view(self, payload):
        """Return whether a view cannot be newer than the rendered view.

        State revisions are the server-authoritative ordering key.  A view
        without a revision is retained for compatibility with lightweight
        preview/fake clients and is never compared lexically by action-window
        names.
        """
        revision = payload.get("state_revision")
        return (
            isinstance(revision, int)
            and self._latest_view_revision is not None
            and revision < self._latest_view_revision
        )

    def _is_stale_result(self, result_revision):
        """Avoid letting an old acknowledgement overwrite a newer view."""
        return (
            isinstance(result_revision, int)
            and self._latest_view_revision is not None
            and result_revision < self._latest_view_revision
        )


def _is_own_window(view):
    if view.get("current_phase") == "skill_selection":
        return "SELECT_SKILL" in view.get("skill_actions", ())
    skill_window = view.get("skill_window") or {}
    if skill_window.get("phase") == "SKILL_EXCHANGE":
        return "SUBMIT_SECRET_CHOICE" in view.get("skill_actions", ())
    if skill_window.get("player_id") is not None:
        return skill_window.get("player_id") == view.get("player_id")
    return view.get("current_player_id") == view.get("player_id")


def _event_status(event_type):
    labels = {
        "TRICK_COMPLETED": "一墩完成",
        "ROUND_COMPLETED": "本輪結算完成",
        "GAME_COMPLETED": "遊戲完成",
        "SKILL_ACTIVATED": "功能牌已使用",
        "SKILL_EFFECT_RESOLVED": "功能牌效果生效",
    }
    return labels.get(event_type, "收到遊戲更新")
