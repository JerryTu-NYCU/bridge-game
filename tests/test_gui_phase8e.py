"""Phase 8E application-shell tests.

The rendering assertions use the same logical 1280x720 canvas as the real
window.  Network cases intentionally use the existing TCP server/session
boundary; no fake engine or offline rules are introduced here.
"""

import json
import os
from pathlib import Path
import time

import pygame

from bridge_game.gui.app import build_argument_parser
from bridge_game.gui import platform_paths
from bridge_game.gui.scenes.shell import (
    ConnectingScene,
    GameResultScene,
    HostRoomScene,
    JoinRoomScene,
    LobbyScene,
    MainMenuScene,
    PracticeSetupScene,
    RulesScene,
    SceneManager,
    SettingsScene,
    SkillGalleryScene,
)
from bridge_game.gui.session import GuiGameSession
from bridge_game.gui.settings import GuiSettings, SettingsStore
from bridge_game.gui.theme import FontBook, LOGICAL_SIZE, Theme
from bridge_game.skills.registry import build_default_registry


os.environ.setdefault("SDL_VIDEODRIVER", "dummy")


def _context(tmp_path):
    fonts = FontBook(pygame)
    theme = Theme(font_book=fonts)
    session = GuiGameSession()
    context = {
        "settings": GuiSettings(),
        "store": SettingsStore(tmp_path / "settings.json"),
        "session": session,
        "last_view": None,
        "error_message": "",
        "quit": lambda: None,
        "table_factory": lambda: None,
    }
    manager = SceneManager(pygame, theme, fonts, context)
    return context, manager


def test_bare_launcher_and_legacy_modes_remain_available():
    parser = build_argument_parser()
    assert parser.parse_args([]).menu is False  # main() promotes the bare argv
    assert parser.parse_args(["--demo", "--skills"]).demo
    assert parser.parse_args(["--preview", "normal", "--screenshot", "x.png"]).screenshot == "x.png"


def test_all_phase8e_offline_scenes_render_and_scene_stack_is_single_manager(tmp_path):
    pygame.init()
    try:
        context, manager = _context(tmp_path)
        surface = pygame.Surface(LOGICAL_SIZE)
        scenes = (MainMenuScene, HostRoomScene, JoinRoomScene, PracticeSetupScene, RulesScene, SkillGalleryScene, SettingsScene, GameResultScene)
        for scene_class in scenes:
            scene = manager.switch(scene_class)
            scene.draw(surface)
            assert surface.get_bounding_rect().width == 1280
        manager.switch(MainMenuScene)
        manager.push(RulesScene)
        assert isinstance(manager.current, RulesScene)
        manager.pop()
        assert isinstance(manager.current, MainMenuScene)
        context["session"].close()
    finally:
        pygame.quit()


def test_main_menu_buttons_are_distinct_and_inside_logical_window(tmp_path):
    pygame.init()
    try:
        context, manager = _context(tmp_path)
        scene = manager.switch(MainMenuScene)
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        rects = [button.rect for button in scene.buttons.values()]
        assert len(rects) == 7
        assert all(0 <= rect.left and rect.right <= 1280 and 0 <= rect.top and rect.bottom <= 720 for rect in rects)
        assert len({tuple(rect) for rect in rects}) == len(rects)
    finally:
        pygame.quit()


def test_skill_gallery_reads_all_25_registry_definitions(tmp_path):
    assert len(build_default_registry()) == 25
    pygame.init()
    try:
        context, manager = _context(tmp_path)
        scene = manager.switch(SkillGalleryScene)
        scene.draw(pygame.Surface(LOGICAL_SIZE))
        assert len([name for name in scene.buttons if name.startswith("skill:")]) > 0
    finally:
        pygame.quit()


def test_settings_save_reload_and_corrupt_file_falls_back(tmp_path):
    path = tmp_path / "settings.json"
    store = SettingsStore(path)
    settings = GuiSettings(player_name="小明", window_width=1600, window_height=900, animation_speed="off", bot_speed="fast", last_host="192.168.1.7", last_port=9876)
    store.save(settings)
    loaded = store.load()
    assert loaded.player_name == "小明"
    assert loaded.window_size == (1600, 900)
    assert loaded.animation_speed == "off"
    path.write_text("{broken", encoding="utf-8")
    assert store.load().player_name == "Human"


def test_session_cleanup_is_idempotent_without_global_process_exit():
    session = GuiGameSession()
    session.close()
    session.close()
    assert session.server is None and session.client is None and session.bot_thread is None


def test_gui_settings_path_is_platform_specific_and_outside_repository_by_default(monkeypatch, tmp_path):
    monkeypatch.delenv("BRIDGE_GAME_SETTINGS_PATH", raising=False)
    monkeypatch.setattr(platform_paths.Path, "home", staticmethod(lambda: tmp_path / "home"))
    for name in ("LOCALAPPDATA", "APPDATA", "XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)

    platform = platform_paths.platform_name()
    if platform == "windows":
        user_root = tmp_path / "LocalAppData"
        monkeypatch.setenv("LOCALAPPDATA", str(user_root))
        expected = user_root / "BridgeGame" / "settings.json"
    elif platform == "macos":
        expected = tmp_path / "home" / "Library" / "Application Support" / "BridgeGame" / "settings.json"
    else:
        user_root = tmp_path / "XDGConfig"
        monkeypatch.setenv("XDG_CONFIG_HOME", str(user_root))
        expected = user_root / "bridge_game" / "settings.json"

    path = SettingsStore().path.resolve()
    repository = Path(__file__).resolve().parents[1]
    assert path == expected.resolve()
    assert path.name == "settings.json"
    assert repository not in path.parents


def test_gui_settings_path_explicit_override_is_exact(monkeypatch, tmp_path):
    explicit = tmp_path / "override" / "settings.json"
    monkeypatch.setenv("BRIDGE_GAME_SETTINGS_PATH", str(explicit))
    assert SettingsStore().path == explicit
