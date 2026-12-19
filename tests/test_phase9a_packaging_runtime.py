"""Small runtime-boundary regressions used by the Phase 9A packaging pass."""

import logging
import os
from types import SimpleNamespace

from bridge_game.gui.assets import default_asset_root
from bridge_game.gui.logging_support import configure_gui_logging, default_log_path
from bridge_game.gui.settings import default_settings_path
from bridge_game.gui.theme import FontBook, resolve_font_path


def test_frozen_asset_root_uses_pyinstaller_bundle(monkeypatch, tmp_path):
    bundle = tmp_path / "bundle"
    (bundle / "assets").mkdir(parents=True)
    monkeypatch.setattr("bridge_game.gui.assets.sys.frozen", True, raising=False)
    monkeypatch.setattr("bridge_game.gui.assets.sys._MEIPASS", str(bundle), raising=False)
    assert default_asset_root() == bundle / "assets"


def test_frozen_asset_root_supports_macos_contents_resources(monkeypatch, tmp_path):
    bundle = tmp_path / "BridgeGame.app" / "Contents"
    (bundle / "Resources" / "assets").mkdir(parents=True)
    monkeypatch.setattr("bridge_game.gui.assets.sys.frozen", True, raising=False)
    monkeypatch.setattr("bridge_game.gui.assets.sys._MEIPASS", str(bundle / "Frameworks"), raising=False)
    assert default_asset_root() == bundle / "Resources" / "assets"


def test_windows_settings_and_log_paths_are_user_writable(monkeypatch, tmp_path):
    monkeypatch.setattr("bridge_game.gui.settings.os", SimpleNamespace(name="nt", environ=os.environ))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))
    monkeypatch.delenv("BRIDGE_GAME_SETTINGS_PATH", raising=False)
    assert default_settings_path() == tmp_path / "LocalAppData" / "bridge_game" / "settings.json"

    monkeypatch.setattr("bridge_game.gui.logging_support.os", SimpleNamespace(name="nt", environ=os.environ))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))
    assert default_log_path() == tmp_path / "LocalAppData" / "BridgeGame" / "logs" / "bridge_game.log"


def test_macos_settings_and_log_paths_use_library_directories(monkeypatch, tmp_path):
    monkeypatch.setattr("bridge_game.gui.settings.sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr("bridge_game.gui.settings.Path.home", staticmethod(lambda: tmp_path))
    monkeypatch.delenv("BRIDGE_GAME_SETTINGS_PATH", raising=False)
    assert default_settings_path() == tmp_path / "Library" / "Application Support" / "BridgeGame" / "settings.json"

    monkeypatch.setattr("bridge_game.gui.logging_support.sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr("bridge_game.gui.logging_support.Path.home", staticmethod(lambda: tmp_path))
    assert default_log_path() == tmp_path / "Library" / "Logs" / "BridgeGame" / "bridge_game.log"


def test_gui_logging_writes_outside_repository(tmp_path):
    target = tmp_path / "logs" / "bridge_game.log"
    path = configure_gui_logging(target)
    logging.getLogger("bridge_game.packaging_test").info("packaging diagnostic")
    assert path == target
    assert "packaging diagnostic" in target.read_text(encoding="utf-8")


def test_bundled_traditional_chinese_font_is_registered_and_pygame_compatible():
    import pygame

    pygame.init()
    try:
        from bridge_game.gui.assets import AssetManager

        assets = AssetManager(pygame)
        font_path = assets.font_path()
        assert font_path is not None and font_path.is_file()
        assert resolve_font_path(assets) == str(font_path)

        font = FontBook(pygame, assets=assets).get(24)
        sample = "來橋一下 ♣ ♦ ♥ ♠ ★"
        metrics = font.metrics(sample)
        assert len(metrics) == len(sample)
        assert all(metric is not None for metric in metrics)
        assert font.render(sample, True, (255, 255, 255)).get_width() > 0
    finally:
        pygame.quit()
