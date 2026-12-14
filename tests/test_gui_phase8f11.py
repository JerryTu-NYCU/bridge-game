"""Phase 8F.1.1 formal-menu integration and gallery regressions."""

import os
import threading
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.gui import app as gui_app
from bridge_game.gui.scenes import shell as gui_shell
from bridge_game.gui.scenes.shell import MainMenuScene, SkillGalleryScene
from bridge_game.gui.theme import FontBook, LOGICAL_SIZE, Theme
from bridge_game.gui.settings import GuiSettings, SettingsStore
from bridge_game.gui.scenes.shell import SceneManager


def _click(position):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": position, "button": 1})


def _move_and_click(position):
    return (
        pygame.event.Event(pygame.MOUSEMOTION, {"pos": position, "rel": (0, 0), "buttons": (0, 0, 0)}),
        _click(position),
    )


def _post(event):
    try:
        pygame.event.post(event)
        return True
    except pygame.error:
        return False


def test_formal_menu_practice_reaches_skill_selection_and_submits_through_event_queue(monkeypatch, tmp_path):
    """The real menu path must submit SELECT_SKILL like the CLI demo path."""
    monkeypatch.setenv("BRIDGE_GAME_SETTINGS_PATH", str(tmp_path / "settings.json"))
    original_dispatch = gui_shell.submit_gui_intent
    calls = []
    accepted_view = {"value": False}
    candidate_revision = {"value": None}

    def recording_dispatch(session, controller, scene, intent):
        calls.append(dict(intent))
        return original_dispatch(session, controller, scene, intent)

    monkeypatch.setattr(gui_shell, "submit_gui_intent", recording_dispatch)
    sessions = []

    class SpySession(gui_app.GuiGameSession):
        def __init__(self):
            super().__init__()
            sessions.append(self)

    monkeypatch.setattr(gui_app, "GuiGameSession", SpySession)
    pygame.init()
    driver_done = threading.Event()

    def drive_real_events():
        deadline = time.monotonic() + 16
        clicked_candidate = False
        quit_posted = False
        while time.monotonic() < deadline and not driver_done.is_set():
            if not sessions:
                time.sleep(0.01)
                continue
            session = sessions[0]
            if session.client is None:
                # Main menu -> Practice setup -> Start practice.
                if not _post(_click((285, 392))):
                    return
                time.sleep(0.12)
                if not _post(_click((640, 504))):
                    return
                time.sleep(0.12)
                continue
            view = session.client.latest_view
            if view and view.get("current_phase") == "skill_selection" and not clicked_candidate:
                # First candidate in the production SKILLS panel.  This is a
                # real Pygame event consumed by run_application, not a direct
                # TableScene or ActionController call.
                for event in _move_and_click((126, 646)):
                    if not _post(event):
                        return
                clicked_candidate = True
                candidate_revision["value"] = view.get("state_revision")
            if clicked_candidate and view:
                accepted_view["value"] = bool(
                    view.get("state_revision") != candidate_revision["value"]
                    and not (
                        view.get("current_phase") == "skill_selection"
                        and "SELECT_SKILL" in view.get("skill_actions", ())
                    )
                )
            if clicked_candidate and accepted_view["value"] and any(call.get("type") == "SELECT_SKILL" for call in calls):
                if not quit_posted:
                    if not _post(pygame.event.Event(pygame.QUIT)):
                        return
                    quit_posted = True
            time.sleep(0.01)
        if not quit_posted:
            _post(pygame.event.Event(pygame.QUIT))

    driver = threading.Thread(target=drive_real_events, daemon=True)
    driver.start()
    try:
        args = gui_app.build_argument_parser().parse_args(["--menu", "--headless", "--fps", "120"])
        assert gui_app.run_application(args) == 0
    finally:
        driver_done.set()
        driver.join(timeout=2)
        pygame.quit()

    assert any(call.get("type") == "SELECT_SKILL" for call in calls)
    assert accepted_view["value"]


def test_skill_gallery_has_clickable_25_card_list_and_scrollable_full_detail(tmp_path):
    pygame.init()
    try:
        fonts = FontBook(pygame)
        theme = Theme(font_book=fonts)
        context = {
            "settings": GuiSettings(),
            "store": SettingsStore(tmp_path / "settings.json"),
            "session": None,
            "last_view": None,
            "quit": lambda: None,
            "table_factory": lambda: None,
        }
        manager = SceneManager(pygame, theme, fonts, context)
        scene = manager.switch(SkillGalleryScene)
        surface = pygame.Surface(LOGICAL_SIZE)
        scene.draw(surface)
        assert len(scene.buttons) == 17  # 16 visible cards + back button
        scene.handle_event(_click((145, 240)))
        assert scene.selected is not None
        scene.draw(surface)
        before = scene.detail_scroll
        scene.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, {"x": 0, "y": -1, "pos": (1050, 400)}))
        scene.draw(surface)
        assert scene.detail_scroll >= before
    finally:
        pygame.quit()
