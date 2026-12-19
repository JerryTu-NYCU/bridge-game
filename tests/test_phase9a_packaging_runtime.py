"""Small runtime-boundary regressions used by the Phase 9A packaging pass."""

import logging
import os
from types import SimpleNamespace

from bridge_game.gui.assets import default_asset_root
from bridge_game.gui import platform_paths
from bridge_game.gui.logging_support import configure_gui_logging, default_log_path
from bridge_game.gui.settings import default_settings_path
from bridge_game.gui.theme import FontBook, resolve_font_path


def test_frozen_asset_root_uses_pyinstaller_bundle(monkeypatch, tmp_path):
    bundle = tmp_path / "bundle"
    (bundle / "assets").mkdir(parents=True)
    monkeypatch.setattr("bridge_game.gui.assets.sys.frozen", True, raising=False)
    monkeypatch.setattr("bridge_game.gui.assets.sys._MEIPASS", str(bundle), raising=False)
    assert default_asset_root() == bundle / "assets"


def test_frozen_asset_root_uses_pyinstaller_internal_runtime_root(monkeypatch, tmp_path):
    bundle = tmp_path / "BridgeGame"
    (bundle / "_internal" / "assets").mkdir(parents=True)
    monkeypatch.setattr("bridge_game.gui.assets.sys.frozen", True, raising=False)
    monkeypatch.setattr("bridge_game.gui.assets.sys._MEIPASS", str(bundle / "_internal"), raising=False)
    assert default_asset_root() == bundle / "_internal" / "assets"


def test_frozen_asset_root_does_not_fallback_to_repository(monkeypatch, tmp_path):
    bundle = tmp_path / "BridgeGame" / "_internal"
    bundle.mkdir(parents=True)
    monkeypatch.setattr("bridge_game.gui.assets.sys.frozen", True, raising=False)
    monkeypatch.setattr("bridge_game.gui.assets.sys._MEIPASS", str(bundle), raising=False)
    try:
        default_asset_root()
    except RuntimeError as error:
        assert "Frozen runtime assets" in str(error)
    else:
        raise AssertionError("frozen asset lookup fell back to a source path")


def test_frozen_asset_root_supports_macos_contents_resources(monkeypatch, tmp_path):
    bundle = tmp_path / "BridgeGame.app" / "Contents"
    (bundle / "Resources" / "assets").mkdir(parents=True)
    monkeypatch.setattr("bridge_game.gui.assets.sys.frozen", True, raising=False)
    monkeypatch.setattr("bridge_game.gui.assets.sys._MEIPASS", str(bundle / "Frameworks"), raising=False)
    assert default_asset_root() == bundle / "Resources" / "assets"


def _simulate_platform(monkeypatch, tmp_path, sys_platform, os_name):
    monkeypatch.setattr(platform_paths, "sys", SimpleNamespace(platform=sys_platform))
    monkeypatch.setattr(platform_paths, "os", SimpleNamespace(name=os_name, environ=os.environ))
    monkeypatch.setattr(platform_paths.Path, "home", staticmethod(lambda: tmp_path))
    for name in (
        "BRIDGE_GAME_SETTINGS_PATH",
        "LOCALAPPDATA",
        "APPDATA",
        "XDG_CONFIG_HOME",
        "XDG_STATE_HOME",
    ):
        monkeypatch.delenv(name, raising=False)


def test_windows_paths_ignore_a_linux_host(monkeypatch, tmp_path):
    _simulate_platform(monkeypatch, tmp_path, "win32", "posix")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "wrong-xdg-config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "wrong-xdg-state"))
    assert default_settings_path() == tmp_path / "LocalAppData" / "BridgeGame" / "settings.json"
    assert default_log_path() == tmp_path / "LocalAppData" / "BridgeGame" / "logs" / "bridge_game.log"


def test_macos_paths_ignore_windows_environment(monkeypatch, tmp_path):
    _simulate_platform(monkeypatch, tmp_path, "darwin", "nt")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "wrong-localappdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "wrong-xdg-config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "wrong-xdg-state"))
    assert default_settings_path() == tmp_path / "Library" / "Application Support" / "BridgeGame" / "settings.json"
    assert default_log_path() == tmp_path / "Library" / "Logs" / "BridgeGame" / "bridge_game.log"


def test_linux_paths_ignore_windows_environment(monkeypatch, tmp_path):
    _simulate_platform(monkeypatch, tmp_path, "linux", "nt")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "wrong-localappdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg-state"))
    assert default_settings_path() == tmp_path / "xdg-config" / "bridge_game" / "settings.json"
    assert default_log_path() == tmp_path / "xdg-state" / "bridge_game" / "logs" / "bridge_game.log"


def test_explicit_settings_path_override_wins_on_every_platform(monkeypatch, tmp_path):
    _simulate_platform(monkeypatch, tmp_path, "darwin", "nt")
    explicit = tmp_path / "custom" / "settings.json"
    monkeypatch.setenv("BRIDGE_GAME_SETTINGS_PATH", str(explicit))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "wrong-localappdata"))
    assert default_settings_path() == explicit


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
