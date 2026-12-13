import random
import socket
import threading

import pytest

from bridge_game.game.actions import ActionType
from bridge_game.testing.bot_policy import BotPolicy
from bridge_game.testing.simulation import run_bot_game


def test_bot_policy_is_deterministic_and_only_acts_on_own_turn():
    bidding_view = {
        "player_id": "P1",
        "current_player_id": "P1",
        "current_phase": "bidding",
        "action_window": "bidding:r1:a1:turn0",
        "state_revision": 1,
        "bidding_history": [],
        "legal_actions": ["BID", "PASS"],
    }
    first = BotPolicy(random_source=random.Random(9)).choose_action(bidding_view)
    second = BotPolicy(random_source=random.Random(9)).choose_action(bidding_view)
    assert first.action_type == ActionType.BID
    assert first.to_dict() == second.to_dict()

    not_my_turn = dict(bidding_view, current_player_id="P2")
    assert BotPolicy(seed=9).choose_action(not_my_turn) is None

    play_view = dict(
        bidding_view,
        current_phase="player_turn",
        action_window="play_card:r1:trick1:playerP1",
        legal_actions=["PLAY_CARD"],
        legal_cards=[
            {"suit": "Clubs", "rank": 2},
            {"suit": "Hearts", "rank": 14},
        ],
    )
    play = BotPolicy(seed=9).choose_action(play_view)
    assert play.action_type == ActionType.PLAY_CARD
    assert play.parameters["card"] in play_view["legal_cards"]


def test_bot_policy_does_not_pass_forever_when_no_bid_exists():
    view = {
        "player_id": "P2",
        "current_player_id": "P2",
        "current_phase": "bidding",
        "action_window": "bidding:r1:a1:turn1",
        "state_revision": 2,
        "bidding_history": [{"player_id": "P1", "bid": None}],
        "legal_actions": ["BID", "PASS"],
    }
    action = BotPolicy(seed=3).choose_action(view)
    assert action.action_type == ActionType.BID


def start_server_or_skip():
    from bridge_game.network.server import GameServer

    server = GameServer(host="0.0.0.0", port=0, random_source=random.Random(4))
    try:
        server.start()
    except OSError as error:
        pytest.skip(f"TCP sockets are unavailable in this environment: {error}")
    return server


def test_server_supports_lan_bind_and_ephemeral_port():
    server = start_server_or_skip()
    try:
        assert server.host == "0.0.0.0"
        assert server.port > 0
        assert "LAN/all interfaces" in server.startup_message()
    finally:
        server.stop()


def test_port_collision_is_reported_without_leaking_listener():
    server = start_server_or_skip()
    conflicting = None
    try:
        from bridge_game.network.server import GameServer

        conflicting = GameServer(host="127.0.0.1", port=server.port)
        with pytest.raises(OSError):
            conflicting.start()
        assert conflicting.is_running is False
    finally:
        if conflicting is not None:
            conflicting.stop()
        server.stop()


def test_client_connection_failure_is_reported():
    from bridge_game.network.client import NetworkClient

    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.bind(("127.0.0.1", 0))
    except OSError as error:
        pytest.skip(f"TCP sockets are unavailable in this environment: {error}")
    port = probe.getsockname()[1]
    probe.close()
    with pytest.raises(ConnectionError):
        NetworkClient(port=port, name="Unavailable").connect(timeout=0.5)


def test_four_bot_clients_complete_a_real_tcp_game():
    try:
        report = run_bot_game(seed=55, timeout=30)
    except OSError as error:
        pytest.skip(f"TCP sockets are unavailable in this environment: {error}")
    assert report.completed
    assert report.errors == []
    assert report.rounds == 4
    assert report.tricks == 52
    assert report.final_results_match


def test_three_bots_plus_a_programmatic_normal_client_complete_a_real_tcp_game():
    from bridge_game.network.client import NetworkClient
    from bridge_game.network.server import GameServer
    from bridge_game.testing.bot_client import BotClient

    try:
        server = GameServer(host="127.0.0.1", port=0, random_source=random.Random(61))
        server.start()
    except OSError as error:
        pytest.skip(f"TCP sockets are unavailable in this environment: {error}")

    clients = [
        BotClient(
            name="Human-Proxy",
            client=NetworkClient(port=server.port, name="Human-Proxy"),
            seed=610,
        ),
        *[
            BotClient(port=server.port, name=f"Bot-{index}", seed=611 + index)
            for index in range(3)
        ],
    ]
    import threading

    threads = [
        threading.Thread(target=client.run, kwargs={"timeout": 30}, daemon=True)
        for client in clients
    ]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=31)
        assert all(not thread.is_alive() for thread in threads)
        assert all(client.result.completed for client in clients)
        assert all(len(client.result.round_results) == 4 for client in clients)
        assert all(client.result.trick_count == 52 for client in clients)
    finally:
        for client in clients:
            client.stop()
        for thread in threads:
            thread.join(timeout=1)
        server.stop()


def test_slow_human_proxy_and_three_bots_keep_tcp_game_alive_in_skill_mode():
    """A human-like delay is an input wait, not a connection timeout."""
    from bridge_game.network.client import NetworkClient
    from bridge_game.network.server import GameServer
    from bridge_game.testing.bot_client import BotClient

    try:
        server = GameServer(
            host="127.0.0.1",
            port=0,
            random_source=random.Random(612),
            skills_enabled=True,
        )
        server.start()
    except OSError as error:
        pytest.skip(f"TCP sockets are unavailable in this environment: {error}")

    clients = [
        BotClient(
            name="Slow-Human-Proxy",
            client=NetworkClient(port=server.port, name="Slow-Human-Proxy"),
            seed=6120,
            action_delay=0.2,
        ),
        *[
            BotClient(
                port=server.port,
                name=f"Bot-{index}",
                seed=6121 + index,
            )
            for index in range(3)
        ],
    ]
    threads = [
        threading.Thread(
            target=client.run,
            kwargs={"timeout": None},
            daemon=True,
        )
        for client in clients
    ]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=25)
        assert all(not thread.is_alive() for thread in threads)
        assert all(client.result.completed for client in clients)
        assert all(client.result.error is None for client in clients)
        assert all(len(client.result.round_results) == 4 for client in clients)
    finally:
        for client in clients:
            client.stop()
        for thread in threads:
            thread.join(timeout=1)
        server.stop()
