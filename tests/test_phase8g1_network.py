"""Phase 8G.1 network-boundary and delayed-delivery regressions."""

import random
import socket
import threading
import time

from bridge_game.gui.network import GuiNetworkSession
from bridge_game.gui.preview import preview_view
from bridge_game.network.client import NetworkClient
from bridge_game.network.framing import JsonLineFramer, send_json_line
from bridge_game.network.protocol import MessageType, make_message
from bridge_game.network.server import GameServer
from bridge_game.testing.bot_policy import BotPolicy
from bridge_game.testing.simulation import run_external_bots


class _QueuedClient:
    """Small client double for protocol arrival-order tests."""

    host = "test"
    port = 0
    name = "GUI"
    running = True

    def connect(self, timeout=5):
        self.running = True
        return self

    def close(self):
        self.running = False

    def receive_message(self, timeout=None):
        raise TimeoutError

    def send_action(self, action):
        return None


class _DelayedClient:
    """Delay messages from a real TCP NetworkClient without changing protocol."""

    def __init__(self, delegate, delay=0.08):
        self.delegate = delegate
        self.delay = delay

    def __getattr__(self, name):
        return getattr(self.delegate, name)

    def connect(self, timeout=5):
        self.delegate.connect(timeout=timeout)
        return self

    def receive_message(self, timeout=None):
        message = self.delegate.receive_message(timeout=timeout)
        time.sleep(self.delay)
        return message

    def send_action(self, action):
        return self.delegate.send_action(action)

    def close(self):
        return self.delegate.close()


def _read_one(sock, timeout=2.0):
    sock.settimeout(timeout)
    framer = JsonLineFramer()
    while True:
        data = sock.recv(4096)
        assert data
        messages = framer.feed(data)
        if messages:
            return messages[0]


def test_remote_join_cannot_submit_trusted_practice_initialization():
    server = GameServer(host="127.0.0.1", port=0, random_source=random.Random(8701)).start()
    connection = socket.create_connection(("127.0.0.1", server.port), timeout=2)
    try:
        send_json_line(
            connection,
            make_message(
                MessageType.JOIN,
                {
                    "name": "remote",
                    "scenario": "scenario_15",
                    "seed": 8701,
                    "hands": {"P1": [{"suit": "Hearts", "rank": 14}]},
                    "skill_candidates": {"P1": [15]},
                    "bot_policy": "scenario-aware",
                },
            ),
        )
        rejected = _read_one(connection)
        assert rejected["message_type"] == MessageType.JOIN_REJECTED
        assert rejected["payload"]["error_code"] == "UNSUPPORTED_JOIN_OPTIONS"
        assert server.joined_sessions == ()
        assert "scenario" not in rejected["payload"]
        assert "hands" not in rejected["payload"]
    finally:
        connection.close()
        server.stop()


def test_gui_session_ignores_older_view_and_ack_after_newer_view():
    session = GuiNetworkSession(client=_QueuedClient()).connect()
    try:
        newer = dict(preview_view("normal"), state_revision=12, action_window="new-window")
        older = dict(preview_view("bidding"), state_revision=11, action_window="old-window")
        session._apply({"message_type": MessageType.PLAYER_VIEW, "payload": newer})
        session._apply({
            "message_type": MessageType.ACTION_RESULT,
            "payload": {"accepted": True, "state_revision": 11},
        })
        session._apply({"message_type": MessageType.PLAYER_VIEW, "payload": older})
        assert session.latest_view["state_revision"] == 12
        assert session.latest_view["action_window"] == "new-window"
        assert session.status != "操作已送出，等待伺服器更新"
    finally:
        session.close()


def test_real_tcp_game_continues_with_delayed_gui_delivery():
    server = GameServer(
        host="127.0.0.1", port=0, random_source=random.Random(8702)
    ).start()
    gui_client = _DelayedClient(
        NetworkClient(host="127.0.0.1", port=server.port, name="Delayed-GUI"),
        delay=0.04,
    )
    session = GuiNetworkSession(client=gui_client).connect()
    bot_thread = threading.Thread(
        target=run_external_bots,
        kwargs={"host": "127.0.0.1", "port": server.port, "seed": 8703, "timeout": 75},
        daemon=True,
    )
    bot_thread.start()
    policy = BotPolicy(seed=8704)
    submitted_window = None
    deadline = time.monotonic() + 85
    try:
        while time.monotonic() < deadline:
            session.poll()
            view = session.latest_view
            if view is not None and view.get("final_result") is not None:
                break
            if (
                view is not None
                and view.get("player_id") == view.get("current_player_id")
            ):
                key = (
                    view.get("state_revision"),
                    view.get("action_window"),
                    view.get("current_phase"),
                )
                if key != submitted_window:
                    action = policy.choose_action(view)
                    if action is not None:
                        session.send_action(action)
                        submitted_window = key
            time.sleep(0.005)
        assert session.latest_view is not None
        assert session.latest_view.get("final_result") is not None
        assert server.game_aborted is False
    finally:
        session.close()
        server.stop()
        bot_thread.join(timeout=2)
        assert not bot_thread.is_alive()
