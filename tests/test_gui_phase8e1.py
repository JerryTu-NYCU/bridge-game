"""Phase 8E.1 regression tests for the real GUI event pipeline."""

import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.gui.app import (
    _logical_event,
    build_argument_parser,
    run_application,
)
from bridge_game.gui.layout import Viewport
from bridge_game.gui.scenes.shell import TextField


def test_logical_event_removes_redundant_type_and_translates_mouse_position():
    viewport = Viewport((1600, 900))
    source = SimpleNamespace(
        type=pygame.MOUSEMOTION,
        dict={"type": pygame.MOUSEMOTION, "pos": (800, 450), "rel": (3, -2), "buttons": (1, 0, 0)},
    )

    converted = _logical_event(pygame, source, viewport)

    assert converted.type == pygame.MOUSEMOTION
    assert converted.pos == (640.0, 360.0)
    assert converted.rel == (3, -2)
    assert converted.buttons == (1, 0, 0)
    assert source.dict == {"type": pygame.MOUSEMOTION, "pos": (800, 450), "rel": (3, -2), "buttons": (1, 0, 0)}
    assert "type" not in converted.dict


def test_logical_event_preserves_events_without_position():
    pygame.init()
    try:
        source = pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_a, "unicode": "a", "mod": pygame.KMOD_SHIFT})
        converted = _logical_event(pygame, source, Viewport((1280, 720)))
        assert converted is not source
        assert converted.type == pygame.KEYDOWN
        assert converted.dict == source.dict

        user_event = pygame.event.Event(pygame.USEREVENT, {"payload": "kept"})
        copied_user_event = _logical_event(pygame, user_event, Viewport((1280, 720)))
        assert copied_user_event.type == pygame.USEREVENT
        assert copied_user_event.payload == "kept"
    finally:
        pygame.quit()


def test_common_pygame_events_are_copied_without_losing_attributes():
    pygame.init()
    try:
        events = [
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (100, 120), "button": 1}),
            pygame.event.Event(pygame.MOUSEBUTTONUP, {"pos": (100, 120), "button": 1}),
            pygame.event.Event(pygame.MOUSEWHEEL, {"x": 1, "y": -2, "flipped": True, "which": 0}),
            pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN, "unicode": "\r", "mod": 0}),
            pygame.event.Event(pygame.KEYUP, {"key": pygame.K_RETURN, "mod": 0}),
            pygame.event.Event(pygame.TEXTINPUT, {"text": "繁體"}),
            pygame.event.Event(pygame.VIDEORESIZE, {"size": (1600, 900), "w": 1600, "h": 900}),
            pygame.event.Event(pygame.WINDOWFOCUSGAINED, {"window": 1}),
            pygame.event.Event(pygame.WINDOWFOCUSLOST, {"window": 1}),
            pygame.event.Event(pygame.WINDOWENTER, {"window": 1}),
            pygame.event.Event(pygame.WINDOWLEAVE, {"window": 1}),
            pygame.event.Event(pygame.QUIT),
            pygame.event.Event(pygame.USEREVENT, {"name": "custom"}),
        ]
        if hasattr(pygame, "WINDOWRESIZED"):
            events.append(pygame.event.Event(pygame.WINDOWRESIZED, {"x": 1600, "y": 900, "window": 1}))

        viewport = Viewport((1600, 900))
        copied = [_logical_event(pygame, event, viewport) for event in events]
        assert [event.type for event in copied] == [event.type for event in events]
        for original, converted in zip(events, copied):
            expected = dict(original.dict)
            if "pos" in expected:
                expected["pos"] = viewport.to_logical(expected["pos"])
            assert converted.dict == expected
    finally:
        pygame.quit()


def test_textinput_reaches_focused_text_field():
    pygame.init()
    try:
        field = TextField(pygame, (10, 10, 300, 40))
        field.event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (20, 20), "button": 1}))
        assert field.focused
        field.event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_a, "unicode": "a", "mod": 0}))
        assert field.value == ""
        assert field.event(pygame.event.Event(pygame.TEXTINPUT, {"text": "測試ABC"})) is True
        assert field.value == "測試ABC"
    finally:
        pygame.quit()


def test_run_application_consumes_real_pygame_event_queue(monkeypatch, tmp_path):
    """Exercise the formal menu loop, rather than calling SceneManager alone."""
    monkeypatch.setenv("BRIDGE_GAME_SETTINGS_PATH", str(tmp_path / "settings.json"))
    pygame.init()
    try:
        events = [
            pygame.event.Event(pygame.MOUSEMOTION, {"pos": (800, 450), "rel": (1, 1), "buttons": (0, 0, 0)}),
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (800, 450), "button": 1}),
            pygame.event.Event(pygame.MOUSEWHEEL, {"x": 0, "y": -1, "flipped": False, "which": 0}),
            pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_a, "unicode": "a", "mod": 0}),
            pygame.event.Event(pygame.KEYUP, {"key": pygame.K_a, "mod": 0}),
            pygame.event.Event(pygame.TEXTINPUT, {"text": "輸入"}),
            pygame.event.Event(pygame.VIDEORESIZE, {"size": (1600, 900), "w": 1600, "h": 900}),
            pygame.event.Event(pygame.WINDOWFOCUSGAINED, {"window": 1}),
            pygame.event.Event(pygame.WINDOWFOCUSLOST, {"window": 1}),
        ]
        if hasattr(pygame, "WINDOWRESIZED"):
            events.append(pygame.event.Event(pygame.WINDOWRESIZED, {"x": 1280, "y": 720, "window": 1}))
        for event in events:
            pygame.event.post(event)
        pygame.event.post(pygame.event.Event(pygame.QUIT))

        args = build_argument_parser().parse_args(["--menu", "--headless", "--fps", "120"])
        assert run_application(args) == 0
    finally:
        pygame.quit()
