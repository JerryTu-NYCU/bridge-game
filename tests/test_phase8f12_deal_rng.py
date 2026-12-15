"""Phase 8F.1.2 regression coverage for round dealing and RNG ownership."""

import os
import random
import threading
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.gui import app as gui_app
from bridge_game.game.bid import Bid, Strain
from bridge_game.game.engine import GameEngine
from bridge_game.gui.session import GuiGameSession
from bridge_game.gui.view_model import GuiViewModel
from bridge_game.players.player import Player
from bridge_game.players.team import Team


PLAYER_IDS = ("P1", "P2", "P3", "P4")


def _engine(seed=None, random_source=None):
    players = [
        Player("P1", "North", "T0"),
        Player("P2", "East", "T1"),
        Player("P3", "South", "T0"),
        Player("P4", "West", "T1"),
    ]
    teams = [
        Team("North / South", players[0], players[2], team_id="T0"),
        Team("East / West", players[1], players[3], team_id="T1"),
    ]
    source = random_source if random_source is not None else random.Random(seed)
    return GameEngine(players, teams, random_source=source)


def _snapshot(engine):
    return tuple(
        (player.player_id, tuple(sorted((card.suit.value, card.rank.value) for card in player.hand.cards)))
        for player in engine.players
    )


def _play_round(engine):
    engine.submit_bid("P1", Bid(1, Strain.CLUBS))
    engine.pass_turn("P2")
    engine.pass_turn("P3")
    engine.pass_turn("P4")
    while not engine.current_round.is_complete:
        player = engine.current_player
        lead = engine.current_round.current_trick.lead_suit
        follows = lead is not None and any(card.suit == lead for card in player.hand.cards)
        card = next(card for card in player.hand.cards if not follows or card.suit == lead)
        engine.play_card(player.player_id, card)
    engine.finish_round()


def _four_round_deals(seed):
    engine = _engine(seed=seed)
    snapshots = []
    for round_number in range(1, 5):
        engine.begin_round()
        snapshots.append(_snapshot(engine))
        if round_number < 4:
            _play_round(engine)
    return snapshots


def test_four_round_deals_advance_one_game_rng_and_preserve_52_cards():
    snapshots = _four_round_deals(81201)

    assert len(snapshots) == 4
    assert len(set(snapshots)) == 4
    for snapshot in snapshots:
        assert [len(hand) for _player_id, hand in snapshot] == [13] * 4
        assert len({card for _player_id, hand in snapshot for card in hand}) == 52


def test_same_seed_reproduces_the_same_four_round_deal_sequence():
    assert _four_round_deals(81202) == _four_round_deals(81202)


def test_different_seeds_change_the_deal_sequence():
    assert _four_round_deals(81203)[0] != _four_round_deals(81204)[0]


class _TrackingRandom(random.Random):
    def __init__(self, seed):
        super().__init__(seed)
        self.shuffle_states = []

    def shuffle(self, values):
        before = self.getstate()
        super().shuffle(values)
        self.shuffle_states.append((before, self.getstate()))


def test_each_round_consumes_the_shared_rng_once_for_dealing():
    source = _TrackingRandom(81205)
    engine = _engine(random_source=source)
    for round_number in range(1, 5):
        engine.begin_round()
        if round_number < 4:
            _play_round(engine)

    assert len(source.shuffle_states) == 4
    assert all(before != after for before, after in source.shuffle_states)
    assert len({after for _before, after in source.shuffle_states}) == 4


def test_all_pass_redeal_consumes_rng_and_deals_a_new_hand_without_new_round():
    source = _TrackingRandom(81206)
    engine = _engine(random_source=source)
    engine.begin_round()
    first = _snapshot(engine)

    for player_id in PLAYER_IDS:
        engine.pass_turn(player_id)

    assert engine.game_state.current_round_number == 1
    assert engine.current_round is None
    assert _snapshot(engine) != first
    assert len(source.shuffle_states) == 2
    assert len({card for player in engine.players for card in player.hand.cards}) == 52


def _wait_for(predicate, timeout=8.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


def test_formal_practice_session_view_matches_server_hand_and_gui_view_model():
    """The production practice session uses the server hand as GUI input."""
    session = GuiGameSession()
    try:
        session.start_practice("Practice", skills_enabled=False, seed=81207, bot_delay=0.15)

        def ready():
            session.network.poll()
            return session.server.engine is not None and session.network.latest_view is not None

        assert _wait_for(ready)
        view = session.network.latest_view
        assert view["round_number"] == 1
        assert len(view["own_hand"]) == 13

        server_player = next(
            player for player in session.server.engine.players
            if player.player_id == view["player_id"]
        )
        expected = sorted((card.suit.value, card.rank.value) for card in server_player.hand.cards)
        actual = sorted((card["suit"], card["rank"]) for card in view["own_hand"])
        assert actual == expected

        gui_model = GuiViewModel.from_player_view(view)
        assert sorted((card["suit"], card["rank"]) for card in gui_model.own_cards) == expected
    finally:
        session.close()


def test_formal_main_menu_practice_entry_delivers_the_server_deal(monkeypatch, tmp_path):
    """Exercise MainMenu -> PracticeSetup -> Lobby through run_application."""
    monkeypatch.setenv("BRIDGE_GAME_SETTINGS_PATH", str(tmp_path / "settings.json"))
    sessions = []
    observed = {}

    class SpySession(GuiGameSession):
        def __init__(self):
            super().__init__()
            sessions.append(self)

        def start_practice(self, *args, **kwargs):
            observed["practice_called"] = True
            return super().start_practice(*args, **kwargs)

    monkeypatch.setattr(gui_app, "GuiGameSession", SpySession)
    pygame.init()
    done = threading.Event()

    def post(event):
        try:
            pygame.event.post(event)
            return True
        except pygame.error:
            return False

    def drive():
        deadline = time.monotonic() + 16
        stage = 0
        while time.monotonic() < deadline and not done.is_set():
            if not sessions:
                time.sleep(0.01)
                continue
            session = sessions[0]
            if stage == 0:
                time.sleep(0.2)  # let run_application draw the first button map
                post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (285, 304), "button": 1}))
                stage = 1
                time.sleep(0.12)
            elif stage == 1:
                # PracticeSetup defaults to skills on; disable it so the
                # ordinary first deal can be inspected without selecting cards.
                post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (495, 336), "button": 1}))
                stage = 2
                time.sleep(0.12)
            elif stage == 2:
                post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (640, 504), "button": 1}))
                stage = 3
                time.sleep(0.12)
            elif session.server is not None and session.network is not None:
                session.network.poll()
                view = session.network.latest_view
                engine = session.server.engine
                if engine is not None and view is not None and view.get("round_number") == 1:
                    player = next(item for item in engine.players if item.player_id == view["player_id"])
                    observed["server"] = sorted((card.suit.value, card.rank.value) for card in player.hand.cards)
                    observed["view"] = sorted((card["suit"], card["rank"]) for card in view["own_hand"])
                    post(pygame.event.Event(pygame.QUIT))
                    return
            time.sleep(0.01)
        post(pygame.event.Event(pygame.QUIT))

    driver = threading.Thread(target=drive, daemon=True)
    driver.start()
    try:
        args = gui_app.build_argument_parser().parse_args(["--menu", "--headless", "--fps", "120"])
        assert gui_app.run_application(args) == 0
    finally:
        done.set()
        driver.join(timeout=2)
        pygame.quit()

    assert observed.get("practice_called")
    assert observed["view"] == observed["server"]
