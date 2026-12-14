import queue
import threading
import time

from bridge_game.game.actions import ActionType
from bridge_game.gui.actions import GuiActionController, GuiInputError
from bridge_game.gui.network import GuiNetworkSession
from bridge_game.gui.preview import preview_view
from bridge_game.network.protocol import MessageType
from bridge_game.network.server import GameServer
from bridge_game.testing.bot_policy import BotPolicy
from bridge_game.testing.simulation import run_external_bots


class FakeClient:
    def __init__(self, messages=()):
        self.host = "fake"
        self.port = 0
        self.name = "GUI"
        self.running = False
        self.messages = queue.Queue()
        self.sent = []
        for message in messages:
            self.messages.put(message)

    def connect(self, timeout=5):
        self.running = True
        return self

    def receive_message(self, timeout=None):
        try:
            return self.messages.get(timeout=timeout)
        except queue.Empty as error:
            raise TimeoutError from error

    def send_action(self, action):
        self.sent.append(action)

    def close(self):
        self.running = False


def test_gui_session_receives_without_blocking_and_retains_only_latest_view():
    first = preview_view("normal")
    second = preview_view("bidding")
    fake = FakeClient([
        {"message_type": MessageType.JOIN_ACCEPTED, "payload": {"player_id": "P3", "seat_id": "south"}},
        {"message_type": MessageType.PLAYER_VIEW, "payload": first},
        {"message_type": MessageType.PLAYER_VIEW, "payload": second},
        {"message_type": MessageType.EVENT, "payload": {"event_type": "BID_MADE", "payload": {}}},
    ])
    session = GuiNetworkSession(client=fake).connect()
    try:
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and session.latest_view is None:
            session.poll()
            time.sleep(0.01)
        session.poll()
        assert session.joined
        assert session.player_id == "P3"
        assert session.latest_view["current_phase"] == "bidding"
        assert session.recent_events[-1]["event_type"] == "BID_MADE"
    finally:
        session.close()


def test_gui_controller_uses_flash_token_without_decoding_card_face():
    view = preview_view("flash")
    view["own_hand"][0]["legal"] = True
    action = GuiActionController().from_intent({"type": "SELECT_CARD", "index": 0}, view)
    assert action.action_type == ActionType.PLAY_CARD
    assert action.parameters["card"] == {"token": "preview-token-0", "hidden": True}
    assert "suit" not in action.parameters["card"]
    assert "rank" not in action.parameters["card"]
    assert "legal" not in action.parameters["card"]


def test_gui_controller_maps_selection_bidding_and_skill_commands():
    controller = GuiActionController()
    selection = preview_view("skill_selection")
    selected = controller.command("2", selection)
    assert selected.action_type == ActionType.SELECT_SKILL
    assert selected.parameters["instance_id"] == selection["skill_candidates"][1]["instance_id"]
    clicked = controller.from_intent({"type": "SELECT_SKILL", "index": 0, "instance_id": selection["skill_candidates"][0]["instance_id"]}, selection)
    assert clicked.action_type == ActionType.SELECT_SKILL

    bidding = preview_view("bidding")
    bid = controller.command("3 hearts", bidding)
    assert bid.action_type == ActionType.BID
    assert bid.parameters == {"level": 3, "strain": "hearts"}

    active = preview_view("normal")
    active["skill_window"] = {
        "phase": "BEFORE_PLAY",
        "player_id": "P3",
        "allowed_skill_ids": ["preview-13"],
    }
    active["skill_actions"] = ["USE_SKILL", "SKIP_SKILL"]
    skill = controller.command("13", active)
    assert skill.action_type == ActionType.USE_SKILL
    assert skill.parameters["instance_id"] == "preview-13"
    assert controller.command("skip", active).action_type == ActionType.SKIP_SKILL


def test_gui_controller_secret_exchange_maps_positions_to_authorized_cards():
    view = preview_view("normal")
    view["skill_window"] = {"phase": "SKILL_EXCHANGE", "choice_count": 2}
    view["skill_actions"] = ["SUBMIT_SECRET_CHOICE"]
    action = GuiActionController().command("1,3", view)
    assert action.action_type == ActionType.SUBMIT_SECRET_CHOICE
    assert action.parameters["cards"] == [view["own_hand"][0], view["own_hand"][2]]
    assert action.expected_state_revision is None
    try:
        GuiActionController().command("1,1", view)
    except GuiInputError:
        pass
    else:
        raise AssertionError("duplicate secret-card positions must be rejected locally")


def test_gui_controller_strips_flash_display_markers_from_secret_exchange():
    view = preview_view("flash")
    view["skill_window"] = {"phase": "SKILL_EXCHANGE", "choice_count": 2}
    view["skill_actions"] = ["SUBMIT_SECRET_CHOICE"]
    for card in view["own_hand"]:
        card["legal"] = False
    action = GuiActionController().from_intent(
        {"type": "CONFIRM_EXCHANGE", "indexes": [0, 1]}, view
    )
    assert action.parameters["cards"] == [
        {"token": "preview-token-0", "hidden": True},
        {"token": "preview-token-1", "hidden": True},
    ]


def test_gui_session_forwards_existing_action_request_without_reencoding():
    fake = FakeClient()
    session = GuiNetworkSession(client=fake).connect()
    try:
        view = preview_view("normal")
        action = GuiActionController().from_intent({"type": "SELECT_CARD", "index": 0}, view)
        session.send_action(action)
        assert fake.sent == [action]
    finally:
        session.close()


def test_gui_session_keeps_action_rejection_visible_after_refresh_view():
    fake = FakeClient([
        {"message_type": MessageType.ACTION_RESULT, "payload": {"accepted": False, "error_message": "不是你的回合"}},
        {"message_type": MessageType.PLAYER_VIEW, "payload": preview_view("normal")},
    ])
    session = GuiNetworkSession(client=fake).connect()
    try:
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and not session.last_error:
            session.poll()
            time.sleep(0.01)
        session.poll()
        assert "不是你的回合" in session.status
        assert "重新操作" in session.status
    finally:
        session.close()


def test_real_tcp_gui_session_can_play_as_one_human_proxy_with_three_bots():
    server = GameServer(host="127.0.0.1", port=0).start()
    session = GuiNetworkSession(host="127.0.0.1", port=server.port, name="GUI-Human").connect()
    bot_thread = threading.Thread(
        target=run_external_bots,
        kwargs={"host": "127.0.0.1", "port": server.port, "seed": 811, "timeout": 20},
        daemon=True,
    )
    bot_thread.start()
    policy = BotPolicy(seed=812)
    submitted_window = None
    deadline = time.monotonic() + 25
    try:
        while time.monotonic() < deadline:
            session.poll()
            view = session.latest_view
            if view is not None and view.get("final_result") is not None:
                break
            if view is not None:
                key = (view.get("action_window"), view.get("state_revision"), view.get("current_player_id"), view.get("current_phase"))
                if key != submitted_window and view.get("player_id") == view.get("current_player_id"):
                    action = policy.choose_action(view)
                    if action is not None:
                        session.send_action(action)
                        submitted_window = key
            time.sleep(0.005)
        assert session.latest_view is not None
        assert session.latest_view.get("final_result") is not None
    finally:
        session.close()
        server.stop()
        bot_thread.join(timeout=2)
