"""Pygame application shell for Phase 8A previews."""

import argparse
import os
from pathlib import Path
import platform
import random
import sys
import threading
import logging

from bridge_game.gui.actions import (
    GuiActionController,
    GuiInputError,
    resume_deferred_gui_intent,
    submit_gui_intent,
)
from bridge_game.gui.assets import AssetManager
from bridge_game.gui.asset_preview import render_asset_sheet
from bridge_game.gui.layout import Viewport
from bridge_game.gui.logging_support import configure_gui_logging, report_startup_error
from bridge_game.gui.media import AudioManager, VideoPlayer
from bridge_game.gui.network import GuiNetworkSession
from bridge_game.gui.preview import PREVIEW_NAMES, preview_view
from bridge_game.gui.scenes.table_scene import TableScene
from bridge_game.gui.scenes.shell import (
    MainMenuScene,
    SceneManager,
)
from bridge_game.gui.session import GuiGameSession
from bridge_game.gui.settings import SettingsStore
from bridge_game.gui.theme import (
    FontBook,
    LOGICAL_SIZE,
    Theme,
    create_display_window,
    initialize_pygame,
    log_first_frame,
)
from bridge_game.network.server import GameServer
from bridge_game.network.protocol import MessageType
from bridge_game.testing.simulation import run_external_bots
from bridge_game.testing.scenarios import SCENARIOS, configure_scenario


ANIMATION_PREVIEWS = (
    "deal",
    "play_card",
    "trick_win",
    "reshuffle",
    "exchange",
    "shuffle",
    "duel",
    "flash",
    "swap",
    "disc",
    "replay",
    "round_result",
)


def preview_key_map(pygame_module):
    """Build the function-key map from Pygame's constants, not magic codes."""
    keys = (
        pygame_module.K_F1,
        pygame_module.K_F2,
        pygame_module.K_F3,
        pygame_module.K_F4,
        pygame_module.K_F5,
        pygame_module.K_F6,
        pygame_module.K_F7,
        pygame_module.K_F8,
        pygame_module.K_F9,
        pygame_module.K_F10,
    )
    return dict(zip(keys, PREVIEW_NAMES))


def build_argument_parser():
    parser = argparse.ArgumentParser(description="Bridge Game Pygame preview and network GUI client")
    parser.add_argument("--preview", choices=PREVIEW_NAMES, default="normal")
    parser.add_argument("--screenshot", help="Save one rendered frame as PNG and exit")
    parser.add_argument("--width", type=int, default=LOGICAL_SIZE[0])
    parser.add_argument("--height", type=int, default=LOGICAL_SIZE[1])
    parser.add_argument("--headless", action="store_true", help="Use SDL dummy video for screenshot/testing")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--connect", action="store_true", help="Connect this GUI to an existing TCP server")
    parser.add_argument("--demo", action="store_true", help="Start a local server and three Bot Clients")
    parser.add_argument("--host", default="127.0.0.1", help="TCP server host for --connect")
    parser.add_argument("--port", type=int, default=8765, help="TCP server port; --demo accepts 0")
    parser.add_argument("--name", default="Human", help="GUI player name")
    parser.add_argument("--skills", action="store_true", help="Enable skills for the local --demo server")
    parser.add_argument("--seed", type=int, default=42, help="Seed for the local --demo server and Bots")
    parser.add_argument("--bot-delay", type=float, default=0.15, help="Delay between demo Bot actions")
    parser.add_argument("--scenario", choices=tuple(SCENARIOS), help="Trusted local skill scenario for --demo")
    parser.add_argument("--debug-controls", action="store_true", help="Show the optional legacy text command field")
    parser.add_argument("--animation-speed", choices=("normal", "fast", "off"), default="normal")
    parser.add_argument("--animation-preview", choices=ANIMATION_PREVIEWS, help="Play one visual-only animation preview")
    parser.add_argument("--menu", action="store_true", help="Open the Phase 8E application menu")
    parser.add_argument(
        "--asset-preview",
        choices=("playing", "skills", "backs", "fallback", "all"),
        help="Render a replaceable-art asset sheet",
    )
    return parser


def create_scene(pygame_module, preview_name, window_size=LOGICAL_SIZE):
    assets = AssetManager(pygame_module)
    fonts = FontBook(pygame_module, assets=assets)
    theme = Theme(font_book=fonts, assets=assets)
    scene = TableScene(pygame_module, theme, fonts)
    scene.set_view(preview_view(preview_name))
    viewport = Viewport(window_size)
    return scene, theme, viewport


def _draw_scaled(pygame_module, window, logical_surface, viewport):
    window.fill((8, 12, 15))
    scaled_size = (
        max(1, int(viewport.logical_size[0] * viewport.scale)),
        max(1, int(viewport.logical_size[1] * viewport.scale)),
    )
    scaled = pygame_module.transform.smoothscale(logical_surface, scaled_size)
    window.blit(scaled, (int(viewport.offset[0]), int(viewport.offset[1])))


def _window_caption(title="來橋一下", fallback="Bridge Game"):
    """Choose a safe native title while keeping the in-game Chinese logo."""
    override = os.environ.get("BRIDGE_GAME_WINDOW_TITLE")
    if override:
        return override
    release = platform.release().lower()
    if os.environ.get("WSL_DISTRO_NAME") or "microsoft" in release:
        # Some WSLg/window-manager combinations lack a CJK glyph for the
        # native title bar even though Pygame renders the in-game logo fine.
        return fallback
    return title


def render_frame(preview_name="normal", size=LOGICAL_SIZE, headless=True):
    """Render one actual Pygame frame and return the Surface for tests."""
    pygame_module = initialize_pygame(headless=headless)
    try:
        logical = pygame_module.Surface(LOGICAL_SIZE)
        scene, _, _ = create_scene(pygame_module, preview_name, size)
        scene.draw(logical)
        return logical.copy()
    finally:
        pygame_module.quit()


def save_preview(preview_name, path, size=LOGICAL_SIZE):
    pygame_module = initialize_pygame(headless=True)
    try:
        logical = pygame_module.Surface(LOGICAL_SIZE)
        scene, _, _ = create_scene(pygame_module, preview_name, size)
        scene.draw(logical)
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        pygame_module.image.save(logical, output)
        return output
    finally:
        pygame_module.quit()


def run(args):
    if args.asset_preview:
        return run_asset_preview(args)
    if getattr(args, "menu", False):
        return run_application(args)
    if args.connect or args.demo:
        return run_network(args)
    headless = args.headless or bool(args.screenshot)
    pygame_module = initialize_pygame(headless=headless)
    window_size = (max(640, args.width), max(360, args.height))
    logical = pygame_module.Surface(LOGICAL_SIZE)
    scene, _, viewport = create_scene(pygame_module, args.preview, window_size)
    scene.set_animation_speed(args.animation_speed)
    if args.animation_preview:
        scene.start_animation_preview(args.animation_preview)
    key_previews = preview_key_map(pygame_module)
    if args.screenshot:
        scene.update_animations(0.12)
        scene.draw(logical)
        output = Path(args.screenshot)
        output.parent.mkdir(parents=True, exist_ok=True)
        pygame_module.image.save(logical, output)
        log_first_frame(pygame_module, headless=headless)
        pygame_module.quit()
        print(f"Saved GUI preview: {output}")
        return 0
    window = create_display_window(pygame_module, window_size, pygame_module.RESIZABLE)
    pygame_module.display.set_caption(_window_caption("來橋一下 · 預覽", "Bridge Game · Preview"))
    clock = pygame_module.time.Clock()
    running = True
    _first_frame_logged = False
    while running:
        for event in pygame_module.event.get():
            if event.type == pygame_module.QUIT:
                running = False
            elif event.type == pygame_module.VIDEORESIZE:
                window_size = (max(640, event.w), max(360, event.h))
                window = create_display_window(pygame_module, window_size, pygame_module.RESIZABLE)
                viewport = Viewport(window_size)
            elif event.type == pygame_module.KEYDOWN:
                if event.key == pygame_module.K_ESCAPE:
                    running = False
                elif event.key in key_previews:
                    scene.set_view(preview_view(key_previews[event.key]))
            elif event.type == pygame_module.MOUSEMOTION:
                scene.update_hover(viewport.to_logical(event.pos))
            elif event.type == pygame_module.MOUSEWHEEL:
                scene.handle_scroll(viewport.to_logical(pygame_module.mouse.get_pos()), event.y)
            elif event.type == pygame_module.MOUSEBUTTONDOWN and event.button == 1:
                scene.handle_mouse(viewport.to_logical(event.pos), pressed=True)
        scene.draw(logical)
        _draw_scaled(pygame_module, window, logical, viewport)
        pygame_module.display.flip()
        if not _first_frame_logged:
            log_first_frame(pygame_module, headless=headless)
            _first_frame_logged = True
        clock.tick(max(1, args.fps))
    pygame_module.quit()
    return 0


def run_asset_preview(args):
    """Render an artist-facing sheet with the production card widgets."""
    headless = args.headless or bool(args.screenshot)
    pygame_module = initialize_pygame(headless=headless)
    try:
        assets = AssetManager(pygame_module)
        fonts = FontBook(pygame_module, assets=assets)
        theme = Theme(font_book=fonts, assets=assets)
        logical = render_asset_sheet(pygame_module, theme, args.asset_preview, LOGICAL_SIZE)
        if args.screenshot:
            output = Path(args.screenshot)
            output.parent.mkdir(parents=True, exist_ok=True)
            pygame_module.image.save(logical, output)
            log_first_frame(pygame_module, headless=headless)
            print(f"Saved GUI asset preview: {output}")
            return 0
        window_size = (max(640, args.width), max(360, args.height))
        window = create_display_window(pygame_module, window_size, pygame_module.RESIZABLE)
        viewport = Viewport(window_size)
        clock = pygame_module.time.Clock()
        running = True
        _first_frame_logged = False
        while running:
            for event in pygame_module.event.get():
                if event.type == pygame_module.QUIT:
                    running = False
                elif event.type == pygame_module.VIDEORESIZE:
                    window_size = (max(640, event.w), max(360, event.h))
                    window = create_display_window(pygame_module, window_size, pygame_module.RESIZABLE)
                    viewport = Viewport(window_size)
            _draw_scaled(pygame_module, window, logical, viewport)
            pygame_module.display.flip()
            if not _first_frame_logged:
                log_first_frame(pygame_module, headless=headless)
                _first_frame_logged = True
            clock.tick(max(1, args.fps))
        return 0
    finally:
        pygame_module.quit()


def _logical_event(pygame_module, event, viewport):
    """Copy an event for the logical canvas without losing its attributes.

    ``pygame.event.Event(type, attributes)`` receives the event type as its
    first argument.  Passing a second ``type`` entry in ``attributes`` raises
    ``ValueError: redundant type field in event dict``.  More importantly,
    hand-picking a few fields used to discard valid attributes from keyboard,
    wheel, resize, and window events.  Copy the complete event dictionary,
    remove only the reserved duplicate field, and translate ``pos`` when it is
    present.  The source event is never mutated.
    """
    attributes = dict(getattr(event, "dict", getattr(event, "__dict__", {})))
    attributes.pop("type", None)
    if "pos" in attributes:
        attributes["pos"] = viewport.to_logical(attributes["pos"])
    return pygame_module.event.Event(event.type, attributes)


def _window_size_from_event(event, fallback):
    """Return a usable window size for VIDEORESIZE/WINDOWRESIZED events."""
    size = getattr(event, "size", None)
    if size is None:
        size = (getattr(event, "w", None), getattr(event, "h", None))
    if size[0] is None or size[1] is None:
        size = (getattr(event, "x", fallback[0]), getattr(event, "y", fallback[1]))
    return max(640, int(size[0])), max(360, int(size[1]))


def run_application(args):
    """Run the single-window Phase 8E application shell."""
    headless = args.headless or bool(args.screenshot)
    pygame_module = initialize_pygame(headless=headless)
    settings_store = SettingsStore()
    settings = settings_store.load()
    window_size = (max(640, settings.window_width), max(360, settings.window_height))
    logical = pygame_module.Surface(LOGICAL_SIZE)
    assets = AssetManager(pygame_module)
    fonts = FontBook(pygame_module, assets=assets)
    theme = Theme(font_book=fonts, assets=assets)
    audio = AudioManager(pygame_module, assets)
    audio.set_volumes(
        music=settings.music_volume,
        sfx=settings.sfx_volume,
        muted=settings.muted,
    )
    session = GuiGameSession()
    manager = None
    window = None
    def make_table():
        table = TableScene(pygame_module, theme, fonts)
        table.set_animation_speed(settings.animation_speed)
        table.set_audio(audio)
        return table

    context = {
        "settings": settings,
        "store": settings_store,
        "session": session,
        "last_view": None,
        "quit": lambda: setattr(manager, "closed", True),
        "table_factory": make_table,
        "audio": audio,
        "menu_video_factory": lambda: VideoPlayer(
            pygame_module,
            assets.path_for("background.menu.video"),
        ),
    }
    try:
        # Create the actual desktop window before MainMenuScene.on_enter().
        # That scene starts music, so a failed display must not leave an
        # apparently running background process with audio only.
        if not args.screenshot:
            window = create_display_window(pygame_module, window_size, pygame_module.RESIZABLE)

        manager = SceneManager(pygame_module, theme, fonts, context)
        manager.switch(MainMenuScene)
        if args.screenshot:
            manager.draw(logical)
            output = Path(args.screenshot)
            output.parent.mkdir(parents=True, exist_ok=True)
            pygame_module.image.save(logical, output)
            log_first_frame(pygame_module, headless=headless)
            print(f"Saved GUI menu: {output}")
            return 0

        pygame_module.display.set_caption(_window_caption())
        clock = pygame_module.time.Clock()
        viewport = Viewport(window_size)
        if hasattr(pygame_module.key, "start_text_input"):
            pygame_module.key.start_text_input()
        _first_frame_logged = False
        resize_types = {pygame_module.VIDEORESIZE}
        if hasattr(pygame_module, "WINDOWRESIZED"):
            resize_types.add(pygame_module.WINDOWRESIZED)
        while not manager.closed:
            for raw_event in pygame_module.event.get():
                if raw_event.type == pygame_module.QUIT:
                    manager.closed = True
                elif raw_event.type in resize_types:
                    window_size = _window_size_from_event(raw_event, window_size)
                    window = create_display_window(pygame_module, window_size, pygame_module.RESIZABLE)
                    viewport = Viewport(window_size)
                else:
                    manager.handle_event(_logical_event(pygame_module, raw_event, viewport))
            manager.update(1.0 / max(1, args.fps))
            manager.draw(logical)
            _draw_scaled(pygame_module, window, logical, viewport)
            pygame_module.display.flip()
            if not _first_frame_logged:
                log_first_frame(pygame_module, headless=headless)
                _first_frame_logged = True
            clock.tick(max(1, args.fps))
        return 0
    finally:
        if hasattr(pygame_module.key, "stop_text_input"):
            pygame_module.key.stop_text_input()
        if manager is not None:
            manager.cleanup()
        audio.shutdown()
        pygame_module.quit()


def run_network(args):
    """Run the real TCP GUI client without blocking the Pygame event loop."""
    if args.screenshot:
        raise SystemExit("--screenshot only applies to offline previews")
    if args.demo and args.connect:
        raise SystemExit("--demo 與 --connect 只能擇一使用")
    headless = bool(args.headless)
    pygame_module = initialize_pygame(headless=headless)
    if args.debug_controls and hasattr(pygame_module.key, "start_text_input"):
        pygame_module.key.start_text_input()
    window_size = (max(640, args.width), max(360, args.height))
    logical = pygame_module.Surface(LOGICAL_SIZE)
    scene, theme, viewport = create_scene(pygame_module, "normal", window_size)
    window = create_display_window(pygame_module, window_size, pygame_module.RESIZABLE)
    assets = theme.assets
    audio = AudioManager(pygame_module, assets)
    audio.play_music("audio.music.table")
    scene.set_audio(audio)
    scene.set_animation_speed(args.animation_speed)
    if args.animation_preview:
        scene.start_animation_preview(args.animation_preview)
    scene.debug_input = bool(args.debug_controls)
    server = None
    bot_thread = None
    session = None
    try:
        if args.demo:
            if args.scenario and not args.skills:
                raise SystemExit("--scenario 需要同時啟用 --skills")
            server = GameServer(
                host="127.0.0.1",
                port=args.port,
                random_source=random.Random(args.seed),
                skills_enabled=args.skills,
                scenario_setup=(lambda engine: configure_scenario(engine, args.scenario)) if args.scenario else None,
            ).start()
            session = GuiNetworkSession(
                host="127.0.0.1",
                port=server.port,
                name=args.name,
            ).connect()
            bot_thread = threading.Thread(
                target=run_external_bots,
                kwargs={
                    "host": "127.0.0.1",
                    "port": server.port,
                    "bot_count": 3,
                    "seed": args.seed,
                    "action_delay": max(0.0, args.bot_delay),
                    "timeout": None,
                },
                name="bridge-game-gui-demo-bots",
                daemon=True,
            )
            bot_thread.start()
        else:
            session = GuiNetworkSession(
                host=args.host,
                port=args.port,
                name=args.name,
            ).connect()
        controller = GuiActionController()
        key_previews = preview_key_map(pygame_module)
        pygame_module.display.set_caption(_window_caption())
        clock = pygame_module.time.Clock()
        running = True
        _first_frame_logged = False
        rendered_view_key = None
        last_tick = pygame_module.time.get_ticks()
        while running:
            now = pygame_module.time.get_ticks()
            delta_seconds = max(0.0, min(0.1, (now - last_tick) / 1000.0))
            last_tick = now
            messages = session.poll()
            for message in messages:
                if message.get("message_type") == MessageType.EVENT:
                    scene.handle_server_event(message.get("payload") or {})
                elif message.get("message_type") == MessageType.ACTION_RESULT:
                    scene.handle_action_result(message.get("payload") or {})
            if session.last_error and scene.pending:
                # A rejection may be followed by a PlayerView with the same
                # revision/window.  Clear only the local pending latch so the
                # user can correct and retry; the server remains authoritative.
                scene.pending = False
                if hasattr(scene, "clear_selection"):
                    scene.clear_selection()
                else:
                    scene.selected_card = None
            if session.latest_view is not None:
                view_key = (session.latest_view.get("state_revision"), session.latest_view.get("action_window"))
                if view_key != rendered_view_key:
                    scene.set_view(session.latest_view)
                    rendered_view_key = view_key
            scene.set_action_status(session.status)
            resume_deferred_gui_intent(session, controller, scene)
            for event in pygame_module.event.get():
                if event.type == pygame_module.QUIT:
                    running = False
                elif event.type == pygame_module.VIDEORESIZE:
                    window_size = (max(640, event.w), max(360, event.h))
                    window = create_display_window(pygame_module, window_size, pygame_module.RESIZABLE)
                    viewport = Viewport(window_size)
                elif event.type == pygame_module.KEYDOWN:
                    if event.key == pygame_module.K_ESCAPE:
                        # A local table log must close before the legacy
                        # network loop treats Esc as an application exit.
                        intent = scene.handle_key(event.key)
                        if intent is not None:
                            _submit_gui_intent(session, controller, scene, intent)
                        else:
                            running = False
                    elif event.key in key_previews and session.latest_view is None:
                        scene.set_view(preview_view(key_previews[event.key]))
                    elif args.debug_controls:
                        intent = scene.handle_key(event.key)
                        if intent is not None:
                            _submit_gui_intent(session, controller, scene, intent)
                elif event.type == pygame_module.TEXTINPUT and args.debug_controls:
                    scene.handle_text_input(event.text)
                elif event.type == pygame_module.MOUSEMOTION:
                    scene.update_hover(viewport.to_logical(event.pos))
                elif event.type == pygame_module.MOUSEWHEEL:
                    scene.handle_scroll(viewport.to_logical(pygame_module.mouse.get_pos()), event.y)
                elif event.type == pygame_module.MOUSEBUTTONDOWN and event.button == 1:
                    intent = scene.handle_mouse(viewport.to_logical(event.pos), pressed=True)
                    if intent is not None:
                        _submit_gui_intent(session, controller, scene, intent)
            scene.update_animations(delta_seconds)
            scene.draw(logical)
            _draw_scaled(pygame_module, window, logical, viewport)
            pygame_module.display.flip()
            if not _first_frame_logged:
                log_first_frame(pygame_module, headless=headless)
                _first_frame_logged = True
            clock.tick(max(1, args.fps))
        return 0
    finally:
        if session is not None:
            session.close()
        if server is not None:
            server.stop()
        if bot_thread is not None and bot_thread is not threading.current_thread():
            bot_thread.join(timeout=1)
        if args.debug_controls and hasattr(pygame_module.key, "stop_text_input"):
            pygame_module.key.stop_text_input()
        audio.shutdown()
        pygame_module.quit()


def _submit_gui_intent(session, controller, scene, intent):
    """Compatibility wrapper retained for existing integration tests."""
    return submit_gui_intent(session, controller, scene, intent)


def main(argv=None):
    log_path = configure_gui_logging()
    try:
        parser = build_argument_parser()
        args = parser.parse_args(argv)
        # Bare ``python -m bridge_game.gui`` is the supported player entry point.
        # Legacy preview and network switches retain their existing behavior.
        raw = sys.argv[1:] if argv is None else list(argv)
        if not raw and not args.connect and not args.demo and not args.screenshot:
            args.menu = True
        return run(args)
    except Exception as error:
        logging.getLogger(__name__).exception("GUI startup failed")
        report_startup_error(error, log_path)
        return 1
