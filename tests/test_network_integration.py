import random
import time

import pytest

from bridge_game.game.actions import ActionRequest, ActionType
from bridge_game.network.client import NetworkClient
from bridge_game.network.server import GameServer


def start_server_or_skip(seed=73):
    server = GameServer(port=0, random_source=random.Random(seed))
    try:
        server.start()
    except OSError as error:
        pytest.skip(f"TCP sockets are unavailable in this environment: {error}")
    return server


def connect_clients(server, names):
    clients = []
    try:
        for name in names:
            clients.append(NetworkClient(port=server.port, name=name).connect())
    except OSError as error:
        for client in clients:
            client.close()
        pytest.skip(f"TCP client sockets are unavailable in this environment: {error}")
    return clients


def wait_for_game_start(clients):
    views = {}
    for client in clients:
        client.wait_for_type("JOIN_ACCEPTED", timeout=5)
    for client in clients:
        client.wait_for_type("GAME_STARTED", timeout=5)
        view = client.wait_for_type("PLAYER_VIEW", timeout=5)["payload"]
        client.latest_view = view
        views[view["player_id"]] = client
    return views


def drain_views(clients):
    for client in clients:
        while True:
            try:
                message = client.receive_message(timeout=0.01)
            except TimeoutError:
                break
            if message.get("message_type") == "PLAYER_VIEW":
                client.latest_view = message["payload"]


def test_four_players_join_and_fifth_is_rejected():
    server = start_server_or_skip()
    clients = []
    fifth = None
    try:
        clients = connect_clients(server, ["A", "B", "C", "D"])
        wait_for_game_start(clients)
        fifth = NetworkClient(port=server.port, name="E").connect()
        rejected = fifth.wait_for_type("JOIN_REJECTED", timeout=5)
        assert rejected["payload"]["error_code"] == "ROOM_FULL"
        # TCP accept/JOIN handling is concurrent with the caller's sequential
        # connect loop.  The session list is therefore not a contract that
        # client object order maps to Player ID order.  Verify the authoritative
        # identity set instead; seat/ID assignment itself remains server-owned.
        assert {client.latest_view["player_id"] for client in clients} == {
            "P1", "P2", "P3", "P4"
        }
    finally:
        if fifth is not None:
            fifth.close()
        for client in clients:
            client.close()
        server.stop()


def test_lobby_disconnect_frees_a_slot_before_game_start():
    server = start_server_or_skip()
    clients = []
    replacement = None
    try:
        clients = connect_clients(server, ["A", "B", "C"])
        for client in clients:
            client.wait_for_type("JOIN_ACCEPTED", timeout=5)
        clients[0].close()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and len(server.joined_sessions) != 2:
            time.sleep(0.01)
        assert len(server.joined_sessions) == 2
        replacement = NetworkClient(port=server.port, name="D").connect()
        accepted = replacement.wait_for_type("JOIN_ACCEPTED", timeout=5)
        assert accepted["payload"]["player_id"] == "P1"
    finally:
        if replacement is not None:
            replacement.close()
        for client in clients:
            client.close()
        server.stop()


def test_four_network_clients_complete_four_rounds_without_client_side_completion():
    server = start_server_or_skip(seed=17)
    clients = connect_clients(server, ["A", "B", "C", "D"])
    try:
        by_id = wait_for_game_start(clients)
        assert sum(len(player.hand.cards) for player in server.engine.players) == 52
        assert {
            card for player in server.engine.players for card in player.hand.cards
        } == server.engine.EXPECTED_CARDS

        # The actor field is untrusted input; the session-bound Player ID is
        # the identity passed to GameEngine.handle_action().
        p1 = by_id["P1"]
        forged = ActionRequest(
            "forged-actor",
            ActionType.PASS,
            {},
            server.engine.action_window,
            actor_id="P2",
        )
        revision_before_forgery = server.engine.state_revision
        p1.send_action(forged)
        forged_result = p1.wait_for_type("ACTION_RESULT", timeout=5)
        assert forged_result["payload"]["error_code"] == "ACTOR_MISMATCH"
        assert server.engine.state_revision == revision_before_forgery
        refreshed = p1.wait_for_type("PLAYER_VIEW", timeout=5)
        assert refreshed["payload"]["state_revision"] == revision_before_forgery
        assert refreshed["payload"]["action_window"] == server.engine.action_window

        def sync_after_action(previous_revision, request_id, actor):
            deadline = time.monotonic() + 5
            result_seen = False
            while time.monotonic() < deadline:
                target = server.engine.state_revision
                for client in clients:
                    while True:
                        try:
                            message = client.receive_message(timeout=0.01)
                        except TimeoutError:
                            break
                        message_type = message.get("message_type")
                        payload = message.get("payload", {})
                        if message_type == "PLAYER_VIEW":
                            client.latest_view = payload
                        elif (
                            client is actor
                            and message_type == "ACTION_RESULT"
                            and payload.get("request_id") == request_id
                        ):
                            assert payload["accepted"]
                            result_seen = True
                if (
                    result_seen
                    and target > previous_revision
                    and all(client.latest_view["state_revision"] == target for client in clients)
                ):
                    return
                time.sleep(0.005)
            raise AssertionError(
                "server did not publish one consistent view revision: "
                f"before={previous_revision}, now={server.engine.state_revision}, "
                f"views={[client.latest_view['state_revision'] for client in clients]}"
            )

        action_count = 0
        while not server.engine.is_game_end:
            engine = server.engine
            player_id = engine.current_player.player_id
            client = by_id[player_id]
            view = client.latest_view
            previous_revision = engine.state_revision
            request_id = f"integration-{action_count}"
            if engine.phase.value == "bidding":
                if engine.bidding.highest_bid is None:
                    action = ActionRequest(
                        request_id,
                        ActionType.BID,
                        {"level": 1, "strain": "clubs"},
                        engine.action_window,
                    )
                else:
                    action = ActionRequest(
                        request_id,
                        ActionType.PASS,
                        {},
                        engine.action_window,
                    )
            else:
                action = ActionRequest(
                    request_id,
                    ActionType.PLAY_CARD,
                    {"card": view["legal_cards"][0]},
                    engine.action_window,
                )
            client.send_action(action)
            sync_after_action(previous_revision, request_id, client)
            action_count += 1
            assert action_count < 300

        assert len(server.engine.game_state.round_results) == 4
        assert all(
            sum(result.player_trick_counts.values()) == 13
            for result in server.engine.game_state.round_results
        )
        assert sum(
            sum(result.player_trick_counts.values())
            for result in server.engine.game_state.round_results
        ) == 52
        assert all(client.latest_view["final_result"] is not None for client in clients)
        assert server.game_aborted is False
    finally:
        for client in clients:
            client.close()
        server.stop()


def test_disconnect_during_game_broadcasts_abort():
    server = start_server_or_skip(seed=83)
    clients = connect_clients(server, ["A", "B", "C", "D"])
    try:
        wait_for_game_start(clients)
        clients[0].close()
        aborted = clients[1].wait_for_type("GAME_ABORTED", timeout=5)
        assert aborted["payload"]["error_code"] == "PLAYER_DISCONNECTED"
        assert server.game_aborted is True
    finally:
        for client in clients[1:]:
            client.close()
        server.stop()
