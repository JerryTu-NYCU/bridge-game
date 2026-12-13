from bridge_game.game.actions import ActionType
from bridge_game.network.client import NetworkClient
from bridge_game.network.protocol import MessageType


def play_view():
    return {
        "player_id": "P1",
        "current_player_id": "P1",
        "current_phase": "player_turn",
        "action_window": "play_card:r1:trick1:playerP1",
        "own_hand": [{"suit": "Clubs", "rank": 2}],
    }


def bid_view():
    return {
        "player_id": "P1",
        "current_player_id": "P1",
        "current_phase": "bidding",
        "action_window": "bidding:r1:a1:turn0",
    }


def test_invalid_card_number_reopens_prompt_without_submitting(monkeypatch):
    client = NetworkClient(name="P1")
    actions = []
    retries = []
    client.send_action = actions.append
    client._maybe_prompt = retries.append
    monkeypatch.setattr("builtins.input", lambda _prompt: "0")

    client._prompt_for_view(play_view())

    assert actions == []
    assert retries == [play_view()]
    assert client._prompt_window is None


def test_invalid_bid_reopens_prompt_and_each_retry_uses_new_request_id(monkeypatch):
    client = NetworkClient(name="P1")
    actions = []
    retries = []
    client.send_action = actions.append
    client._maybe_prompt = retries.append
    values = iter(["bad input", "1 clubs", "pass"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(values))

    client._prompt_for_view(bid_view())
    client._prompt_for_view(bid_view())
    client._prompt_for_view(bid_view())

    assert len(retries) == 1
    assert [action.action_type for action in actions] == [
        ActionType.BID,
        ActionType.PASS,
    ]
    assert actions[0].request_id != actions[1].request_id


def test_rejected_server_action_clears_prompt_window_for_retry():
    client = NetworkClient(name="P1")
    client.latest_view = play_view()
    client._prompt_window = "old-window"
    retries = []
    client._maybe_prompt = retries.append

    client._handle_cli_message(
        {
            "message_type": MessageType.ACTION_RESULT,
            "payload": {
                "accepted": False,
                "error_code": "INVALID_CARD",
                "error_message": "must follow suit",
            },
        }
    )

    assert client._prompt_window is None
    assert retries == [play_view()]


def test_view_refresh_is_deferred_while_player_is_typing(capsys):
    client = NetworkClient(name="P1")
    client._input_active = True

    client._print_view(play_view())

    assert capsys.readouterr().out == ""


def test_prompt_window_prevents_duplicate_action_threads(monkeypatch):
    client = NetworkClient(name="P1")
    client.player_id = "P1"
    client._prompt_window = play_view()["action_window"]
    started = []
    monkeypatch.setattr(client, "_prompt_for_view", lambda view: started.append(view))

    client._maybe_prompt(play_view())

    assert started == []
