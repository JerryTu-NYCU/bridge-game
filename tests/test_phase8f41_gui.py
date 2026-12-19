"""Phase 8F.4.1 GUI interaction and authorized bidding regressions."""

import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.gui.app import create_scene
from bridge_game.gui.layout import LOGICAL_SIZE
from bridge_game.gui.preview import preview_view
from bridge_game.gui.scenes.shell import NetworkTableScene
from bridge_game.gui.theme import FontBook, Theme
from bridge_game.game.bid import Bid, Strain
from bridge_game.game.engine import GameEngine
from bridge_game.players.player import Player
from bridge_game.players.team import Team


def _event_loop(scene):
    while pygame.event.get():
        pass


def _post_and_dispatch(scene, event):
    pygame.event.clear()
    assert pygame.event.post(event)
    dispatched = []
    for queued in pygame.event.get():
        if queued.type in {pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN}:
            dispatched.append(scene.handle_event(queued))
    return dispatched


def test_skill_log_has_four_close_paths_and_never_clears_selection():
    pygame.init()
    try:
        fonts = FontBook(pygame)
        theme = Theme(font_book=fonts)
        table = create_scene(pygame, "normal")[0]
        table.set_view(preview_view("normal"))
        table.selected_card = 0
        surface = pygame.Surface(LOGICAL_SIZE)

        table.skill_log_open = True
        table.draw(surface)
        close = table._modal_buttons["close_skill_log"]
        assert close.label == "×"
        assert table.handle_mouse(close.rect.center, pressed=True)["panel"] == "close_skill_log"
        assert not table.skill_log_open
        assert table.selected_card == 0

        # Toggle the same entry twice through the rendered hit rectangle.
        for _ in range(20):
            table.draw(surface)
            entry = table._info_buttons["skill_log"]
            table.handle_mouse(entry.rect.center, pressed=True)
            assert table.skill_log_open
            table.draw(surface)
            table.handle_mouse(entry.rect.center, pressed=True)
            assert not table.skill_log_open

        table.skill_log_open = True
        table.draw(surface)
        assert table.handle_mouse((10, 10), pressed=True)["panel"] == "close_overlay"
        assert not table.skill_log_open
        assert table.selected_card == 0

        table.skill_log_open = True
        assert table.handle_key(pygame.K_ESCAPE)["panel"] == "close_overlay"
        assert not table.skill_log_open
    finally:
        pygame.quit()


def test_network_event_queue_escape_closes_table_log_before_game_menu():
    pygame.init()
    try:
        fonts = FontBook(pygame)
        theme = Theme(font_book=fonts)
        context = {
            "table_factory": lambda: create_scene(pygame, "normal")[0],
            "session": SimpleNamespace(network=None),
        }
        manager = SimpleNamespace()
        scene = NetworkTableScene(pygame, theme, fonts, context, manager)
        scene.table.set_view(preview_view("normal"))
        scene.table.skill_log_open = True
        event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)
        assert _post_and_dispatch(scene, event) == [True]
        assert not scene.table.skill_log_open
        assert not scene.menu_open
    finally:
        pygame.quit()


def test_network_event_queue_mouse_close_and_outside_click_are_consumed():
    pygame.init()
    try:
        fonts = FontBook(pygame)
        theme = Theme(font_book=fonts)
        context = {
            "table_factory": lambda: create_scene(pygame, "normal")[0],
            "session": SimpleNamespace(network=None),
        }
        scene = NetworkTableScene(pygame, theme, fonts, context, SimpleNamespace())
        scene.table.set_view(preview_view("normal"))
        scene.table.selected_card = 0
        surface = pygame.Surface(LOGICAL_SIZE)

        scene.table.skill_log_open = True
        scene.table.draw(surface)
        close = scene.table._modal_buttons["close_skill_log"]
        assert _post_and_dispatch(
            scene,
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=close.rect.center),
        ) == [True]
        assert not scene.table.skill_log_open

        scene.table.skill_log_open = True
        scene.table.draw(surface)
        assert _post_and_dispatch(
            scene,
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(10, 10)),
        ) == [True]
        assert not scene.table.skill_log_open
        assert scene.table.selected_card == 0
    finally:
        pygame.quit()


def test_bidding_information_comes_from_view_and_resets_after_redeal(monkeypatch):
    pygame.init()
    try:
        import bridge_game.gui.scenes.table_scene as module

        view = preview_view("bidding")
        view.update(
            current_player_id="P3",
            bidding_history=[
                {"player_id": "P3", "bid": {"level": 1, "strain": "clubs"}},
                {"player_id": "P2", "bid": None},
                {"player_id": "P1", "bid": {"level": 2, "strain": "spades"}},
            ],
            legal_actions=["BID", "PASS"],
            legal_bids=[{"level": 3, "strain": "clubs"}, {"level": 3, "strain": "no_trump"}],
        )
        scene, _, _ = create_scene(pygame, "normal")
        scene.set_view(view)
        texts = []
        original = module.draw_text
        monkeypatch.setattr(module, "draw_text", lambda *args, **kwargs: texts.append(str(args[2])) or original(*args, **kwargs))
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        assert any("當前叫牌：2 ♠" in text and "叫牌者：Alice" in text and "目前行動：Carol" in text for text in texts)
        assert "最近叫牌：1 ♣" in texts
        assert "最近叫牌：Pass" in texts
        assert "最近叫牌：2 ♠" in texts
        assert scene._info_buttons["bidding_history"].enabled
        assert scene._control_buttons["bid_level:1"].enabled is False
        assert scene._control_buttons["bid_level:3"].enabled is True

        scene.handle_mouse(scene._info_buttons["bidding_history"].rect.center, pressed=True)
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        assert scene._modal_buttons["close_bidding_history"].enabled

        # A server-authorized all-pass redeal arrives as a new empty history;
        # no local highest-bid cache is allowed to survive it.
        view.update(bidding_history=[], current_player_id="P4", legal_bids=[])
        scene.set_view(view)
        scene.bidding_history_open = False
        texts.clear()
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        assert any("當前叫牌：尚無" in text for text in texts)
        assert not any("2 ♠" in text and "當前叫牌" in text for text in texts)
    finally:
        pygame.quit()


def test_real_player_view_authorizes_only_higher_bids_to_current_player():
    players = [
        Player("P1", "Alice", "T0"), Player("P2", "Bob", "T1"),
        Player("P3", "Carol", "T0"), Player("P4", "Dave", "T1"),
    ]
    engine = GameEngine(
        players,
        [Team("Blue", players[0], players[2], team_id="T0"), Team("Gold", players[1], players[3], team_id="T1")],
    )
    engine.begin_round()
    first = engine.build_player_view("P1").to_dict()
    assert len(first["legal_bids"]) == 35
    assert engine.build_player_view("P2").to_dict()["legal_bids"] == []
    engine.submit_bid("P1", Bid(2, Strain.SPADES))
    next_view = engine.build_player_view("P2").to_dict()
    assert next_view["bidding_history"][-1] == {
        "player_id": "P1", "bid": {"level": 2, "strain": "spades"}
    }
    assert all(
        item["level"] > 2 or (item["level"] == 2 and item["strain"] == "no_trump")
        for item in next_view["legal_bids"]
    )
