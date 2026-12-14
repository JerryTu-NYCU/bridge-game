"""Real localhost TCP coverage for the Phase 8E room/session boundary."""

import time

from bridge_game.gui.network import GuiNetworkSession
from bridge_game.gui.session import GuiGameSession
from bridge_game.network.protocol import MessageType


def _wait(predicate, timeout=4.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


def test_gui_host_lobby_leave_replace_full_room_and_external_ownership():
    host = GuiGameSession()
    clients = []
    try:
        host.host_room("Host", port=0, skills_enabled=True)
        assert host.server.is_running
        assert host.server.host == "0.0.0.0"
        clients = [GuiNetworkSession(host="127.0.0.1", port=host.server.port, name=name).connect() for name in ("A", "B")]
        assert _wait(lambda: (host.network.poll() or True) and host.lobby.get("joined_count") == 3)

        # A player can leave the waiting lobby; the server frees that slot.
        clients[1].close()
        assert _wait(lambda: (host.network.poll() or True) and host.lobby.get("joined_count") == 2)
        replacement = GuiNetworkSession(host="127.0.0.1", port=host.server.port, name="C").connect()
        clients.append(replacement)
        assert _wait(lambda: (host.network.poll() or True) and host.lobby.get("joined_count") == 3)
        final = GuiNetworkSession(host="127.0.0.1", port=host.server.port, name="D").connect()
        clients.append(final)
        assert _wait(lambda: (host.network.poll() or True) and host.lobby.get("joined_count") == 4)

        fifth = GuiNetworkSession(host="127.0.0.1", port=host.server.port, name="E").connect()
        try:
            assert _wait(lambda: any(message.get("message_type") == MessageType.JOIN_REJECTED for message in fifth.poll()), 3)
        finally:
            fifth.close()
        assert host.server.is_running
    finally:
        for client in clients:
            client.close()
        host.close()


def test_practice_session_starts_one_gui_client_and_three_existing_bots():
    session = GuiGameSession()
    try:
        session.start_practice("Practice", skills_enabled=False, seed=910, bot_delay=0.01)
        assert _wait(lambda: (session.network.poll() or True) and session.lobby.get("joined_count") == 4, 8)
        assert session.info.owns_server and session.info.owns_bots
    finally:
        session.close()
    assert session.server is None and session.client is None and session.bot_thread is None
