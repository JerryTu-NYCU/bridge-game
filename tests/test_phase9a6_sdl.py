"""Phase 9A.6 regressions for desktop versus headless SDL startup."""

import logging

import pygame

from bridge_game.gui import theme


def test_windows_formal_startup_selects_visible_driver(monkeypatch):
    monkeypatch.setattr(theme.sys, "platform", "win32")
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")

    assert theme.configure_sdl_environment(headless=False) == "windows"
    assert theme.os.environ["SDL_VIDEODRIVER"] == "windows"
    assert "SDL_AUDIODRIVER" not in theme.os.environ


def test_headless_startup_is_the_only_path_that_selects_dummy(monkeypatch):
    monkeypatch.setattr(theme.sys, "platform", "win32")
    monkeypatch.delenv("SDL_VIDEODRIVER", raising=False)
    monkeypatch.delenv("SDL_AUDIODRIVER", raising=False)

    assert theme.configure_sdl_environment(headless=True) == "dummy"
    assert theme.os.environ["SDL_VIDEODRIVER"] == "dummy"
    assert theme.os.environ["SDL_AUDIODRIVER"] == "dummy"


def test_macos_and_linux_do_not_inherit_dummy_formal_driver(monkeypatch):
    for sys_platform in ("darwin", "linux"):
        monkeypatch.setattr(theme.sys, "platform", sys_platform)
        monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
        monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")

        assert theme.configure_sdl_environment(headless=False) is None
        assert "SDL_VIDEODRIVER" not in theme.os.environ
        assert "SDL_AUDIODRIVER" not in theme.os.environ


def test_formal_linux_mode_does_not_guess_dummy_without_display(monkeypatch):
    monkeypatch.setattr(theme.sys, "platform", "linux")
    monkeypatch.delenv("SDL_VIDEODRIVER", raising=False)
    monkeypatch.delenv("SDL_AUDIODRIVER", raising=False)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)

    assert theme.configure_sdl_environment(headless=False) is None
    assert "SDL_VIDEODRIVER" not in theme.os.environ


def test_headless_initialization_logs_driver_and_display_result(caplog):
    with caplog.at_level(logging.INFO, logger="bridge_game.gui.theme"):
        pygame_module = theme.initialize_pygame(headless=True)
        try:
            assert pygame_module.display.get_init()
            assert pygame_module.display.get_driver() == "dummy"
        finally:
            pygame_module.quit()

    messages = "\n".join(record.getMessage() for record in caplog.records)
    assert "headless=True" in messages
    assert "SDL display initialized: result=success driver=dummy" in messages


def test_display_window_logs_size_and_first_frame(caplog):
    pygame_module = theme.initialize_pygame(headless=True)
    try:
        with caplog.at_level(logging.INFO, logger="bridge_game.gui.theme"):
            window = theme.create_display_window(pygame_module, (640, 360))
            theme.log_first_frame(pygame_module, headless=True)
        assert window.get_size() == (640, 360)
    finally:
        pygame_module.quit()

    messages = "\n".join(record.getMessage() for record in caplog.records)
    assert "SDL display window created: size=640x360" in messages
    assert "First frame drawn: status=success headless=True" in messages
