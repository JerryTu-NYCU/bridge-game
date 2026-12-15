"""Phase 8G.2–8G.3 endpoint, diagnostics, and delayed GUI regressions."""

import socket
import time
import threading
import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from bridge_game.gui.network import GuiNetworkSession
from bridge_game.gui.session import GuiGameSession
from bridge_game.gui.app import create_scene
from bridge_game.gui.preview import preview_view
from bridge_game.gui.theme import LOGICAL_SIZE
from bridge_game.network import diagnostics
from bridge_game.network.diagnostics import (
    EndpointValidationError,
    NetworkConnectionError,
    connection_error_for,
    detect_network_endpoints,
    user_message_for_error,
    validate_host_port,
)
from bridge_game.network.server import GameServer
from bridge_game.network.client import NetworkClient
from bridge_game.testing.bot_policy import BotPolicy
from bridge_game.testing.simulation import run_external_bots


def test_endpoint_validation_accepts_ipv4_localhost_and_hostname_but_not_ipv6():
    assert validate_host_port(" localhost ", 8765) == ("localhost", 8765)
    assert validate_host_port("100.64.0.2", "9876") == ("100.64.0.2", 9876)
    assert validate_host_port("game-host.example", 1) == ("game-host.example", 1)
    assert validate_host_port("127.0.0.1", 0, allow_ephemeral=True) == ("127.0.0.1", 0)
    with pytest.raises(EndpointValidationError) as invalid:
        validate_host_port("not a host", 8765)
    assert invalid.value.error_code == "INVALID_ADDRESS"
    with pytest.raises(EndpointValidationError) as ipv6:
        validate_host_port("[::1]", 8765)
    assert ipv6.value.error_code == "IPV6_UNSUPPORTED"
    with pytest.raises(EndpointValidationError) as port:
        validate_host_port("localhost", 65536)
    assert port.value.error_code == "INVALID_PORT"


def test_connection_diagnostics_distinguish_common_socket_failures():
    timeout = connection_error_for(socket.timeout(), "host", 8765)
    refused = connection_error_for(ConnectionRefusedError(111, "refused"), "host", 8765)
    dns = connection_error_for(socket.gaierror(-2, "not found"), "host", 8765)
    assert timeout.error_code == "CONNECTION_TIMEOUT"
    assert refused.error_code == "CONNECTION_REFUSED"
    assert dns.error_code == "DNS_RESOLUTION_FAILED"
    assert "逾時" in user_message_for_error(timeout)
    assert "拒絕" in user_message_for_error(refused)
    assert "DNS" in user_message_for_error(dns)


def test_tailscale_label_requires_interface_evidence_not_ip_range(monkeypatch):
    monkeypatch.setattr(
        diagnostics,
        "_interface_ipv4_addresses",
        lambda: (("eth0", "100.64.0.8"), ("tailscale0", "100.64.0.9")),
    )
    monkeypatch.setattr(diagnostics, "_is_wsl", lambda: False)
    endpoints = detect_network_endpoints()
    by_address = {endpoint.address: endpoint for endpoint in endpoints}
    assert by_address["100.64.0.8"].kind == "lan"
    assert by_address["100.64.0.9"].kind == "tailscale"
    assert "Tailscale" in by_address["100.64.0.9"].label


def test_host_room_captures_advisory_endpoints_and_close_is_idempotent(monkeypatch):
    monkeypatch.setattr(
        "bridge_game.gui.session.detect_network_endpoints",
        lambda: (diagnostics.NetworkEndpoint("192.168.1.20", "lan", "區域網路候選"),),
    )
    session = GuiGameSession()
    try:
        session.host_room("Host", port=0)
        assert session.lan_addresses == ("192.168.1.20",)
        assert session.network_endpoints[0].kind == "lan"
    finally:
        session.close()
        session.close()
    assert session.server is None and session.client is None


def test_join_cancel_stops_a_background_attempt(monkeypatch):
    started = __import__("threading").Event()
    release = __import__("threading").Event()

    class SlowClient:
        def __init__(self, *args, **kwargs):
            self.host = kwargs.get("host", "host")
            self.port = kwargs.get("port", 8765)

        def connect(self, timeout=5):
            started.set()
            release.wait(2)
            return self

        def close(self):
            release.set()

    monkeypatch.setattr("bridge_game.gui.session.GuiNetworkSession", SlowClient)
    session = GuiGameSession()
    session.begin_join("localhost", 8765, "Slow")
    assert started.wait(1)
    session.cancel_join()
    release.set()
    assert session.connecting is False
    assert session.client is None


def test_real_gui_join_reports_refused_server_without_blocking_scene_thread():
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    session = GuiGameSession()
    try:
        session.begin_join("127.0.0.1", port, "Joiner")
        deadline = time.monotonic() + 3
        result = None
        while time.monotonic() < deadline and result is None:
            result = session.poll_join()
            time.sleep(0.01)
        assert isinstance(result, NetworkConnectionError)
        assert result.error_code == "CONNECTION_REFUSED"
        assert "拒絕" in user_message_for_error(result)
    finally:
        session.close()


def test_remote_join_still_cannot_supply_practice_options():
    server = GameServer(host="127.0.0.1", port=0).start()
    connection = socket.create_connection(("127.0.0.1", server.port), timeout=2)
    try:
        from bridge_game.network.framing import JsonLineFramer, send_json_line
        from bridge_game.network.protocol import MessageType, make_message

        send_json_line(
            connection,
            make_message(MessageType.JOIN, {"name": "remote", "seed": 1, "scenario": "scenario_15"}),
        )
        connection.settimeout(2)
        message = JsonLineFramer().feed(connection.recv(4096))[0]
        assert message["message_type"] == MessageType.JOIN_REJECTED
        assert message["payload"]["error_code"] == "UNSUPPORTED_JOIN_OPTIONS"
    finally:
        connection.close()
        server.stop()


def test_delayed_action_result_cannot_confirm_a_newer_gui_request():
    pygame.init()
    scene, _, _ = create_scene(pygame, "normal")
    try:
        scene.set_view(preview_view("normal"))
        scene.mark_action_pending(
            "PLAY_CARD", scene.view_model.raw.get("action_window"), "new-request"
        )
        scene.handle_action_result({
            "request_id": "old-request",
            "accepted": False,
            "error_message": "舊操作失敗",
        })
        assert scene.pending is True
        assert scene._action_acknowledged is False
        scene.handle_action_result({"request_id": "new-request", "accepted": True})
        assert scene._action_acknowledged is True
    finally:
        pygame.quit()


class _DelayedReceiveClient:
    """Real TCP client adapter with controlled delivery delay."""

    def __init__(self, delegate, delay):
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


def test_full_real_tcp_game_completes_with_50ms_gui_delivery_delay():
    """A representative normal-latency four-round game uses real TCP sockets."""
    server = GameServer(host="127.0.0.1", port=0).start()
    gui = GuiNetworkSession(
        client=_DelayedReceiveClient(
            NetworkClient(host="127.0.0.1", port=server.port, name="Delayed"),
            0.05,
        )
    ).connect()
    bots = threading.Thread(
        target=run_external_bots,
        kwargs={"host": "127.0.0.1", "port": server.port, "seed": 8830, "timeout": 90},
        daemon=True,
    )
    bots.start()
    policy = BotPolicy(seed=8831)
    submitted = set()
    deadline = time.monotonic() + 110
    try:
        while time.monotonic() < deadline:
            gui.poll()
            view = gui.latest_view
            if view is not None and view.get("final_result") is not None:
                break
            if view and view.get("current_player_id") == view.get("player_id"):
                key = (view.get("state_revision"), view.get("action_window"))
                if key not in submitted:
                    action = policy.choose_action(view)
                    if action is not None:
                        gui.send_action(action)
                        submitted.add(key)
            time.sleep(0.005)
        assert gui.latest_view is not None
        assert gui.latest_view.get("final_result") is not None
        assert server.game_aborted is False
    finally:
        gui.close()
        server.stop()
        bots.join(timeout=3)
        assert not bots.is_alive()
