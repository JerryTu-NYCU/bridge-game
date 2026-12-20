"""Phase 8F.2/8F.3 formal asset and media presentation regressions."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.gui.app import create_scene
from bridge_game.gui.assets import AssetManager
from bridge_game.gui.media import AudioManager, VideoPlayer
from bridge_game.gui.preview import preview_view
from bridge_game.gui.widgets.card import draw_card
from bridge_game.gui.widgets.skill_card import skill_card_layout, skill_card_style
from bridge_game.gui.theme import FontBook, Theme


def test_production_manifest_resolves_provided_assets_without_cwd_dependency():
    pygame.init()
    try:
        manager = AssetManager(pygame)
        assert manager.path_for("background.menu").name == "menu.png"
        assert manager.path_for("background.menu.video").name == "menu_loop.mp4"
        assert manager.path_for("audio.music.menu").name == "menu_ambient.ogg"
        assert manager.path_for("ui.button.hover").name == "menu_hover.png"
        assert manager.path_for("skill:15").parts[-2:] == ("skill_pixel", "skill_15.png")
        assert manager.exists("playing:A:Hearts", card={"rank": 14, "suit": "Hearts"})
        assert manager.exists("skill:25")
        assert all(
            manager.exists(
                f"playing:{rank}:{suit}",
                card={"rank": rank, "suit": suit},
            )
            for rank in tuple(range(2, 11)) + (11, 12, 13, 14)
            for suit in ("Clubs", "Diamonds", "Hearts", "Spades")
        )
        assert all(manager.exists(f"ui.button.{state}") for state in ("normal", "hover", "pressed", "disabled"))
    finally:
        pygame.quit()


def test_official_card_faces_and_skill_frames_are_used_with_safe_fallbacks():
    pygame.init()
    try:
        manager = AssetManager(pygame)
        fonts = FontBook(pygame)
        theme = Theme(font_book=fonts, assets=manager)
        surface = pygame.Surface((240, 180))
        draw_card(surface, pygame, pygame.Rect(8, 8, 70, 88), theme, {"rank": 14, "suit": "Hearts"})
        card = {"skill_number": 15, "name": "Flash", "strength": 1, "effect_summary": "hidden"}
        layout = skill_card_layout(fonts, pygame.Rect(90, 8, 140, 150), card)
        assert "#" not in " ".join(layout["title_lines"])
        assert skill_card_style(13) == "gold"
        assert skill_card_style(14) == "silver"
        assert skill_card_style(25) == "silver"
    finally:
        pygame.quit()


def test_video_player_is_optional_and_releases_decoder_resources():
    pygame.init()
    try:
        manager = AssetManager(pygame)
        player = VideoPlayer(pygame, manager.path_for("background.menu.video"))
        opened = player.open()
        assert opened == player.available
        player.update(0.2)
        player.draw(pygame.Surface((320, 180)))
        player.close()
        assert not player.available
    finally:
        pygame.quit()


def test_missing_menu_video_keeps_static_background_fallback():
    pygame.init()
    try:
        manager = AssetManager(pygame)
        player = VideoPlayer(pygame, manager.root / "missing-menu-loop.mp4")
        assert player.open() is False
        surface = pygame.Surface((320, 180))
        assert player.draw(surface) is False
        fallback = manager.load_image("background.menu", surface.get_size(), fit="cover")
        assert fallback is not None
    finally:
        pygame.quit()


def test_provided_menu_video_decodes_and_loops_when_media_wheel_is_installed():
    pytest = __import__("pytest")
    pytest.importorskip("imageio_ffmpeg")
    pygame.init()
    try:
        manager = AssetManager(pygame)
        player = VideoPlayer(pygame, manager.path_for("background.menu.video"))
        assert player.open() is True
        assert player.available is True
        first = player._frame_surface.copy()
        surface = pygame.Surface((320, 180))
        for _ in range(210):
            player.update(1 / 24)
            player.draw(surface)
        # The 8-second source has looped after this controlled presentation
        # clock advance; the frame should still be a valid decoded surface.
        assert player.available is True
        assert player._frame_surface.get_size() == (1280, 720)
        assert player.draw(surface) is True
        assert first.get_size() == player._frame_surface.get_size()
        player.close()
    finally:
        pygame.quit()


def test_audio_manager_degrades_without_device_and_deduplicates_requests():
    pygame.init()
    try:
        manager = AssetManager(pygame)
        audio = AudioManager(pygame, manager, clock=lambda: 10.0)
        audio.set_volumes(music=0.2, sfx=0.4, muted=True)
        assert audio.play_music("audio.music.menu") is False
        assert audio.play_sfx("audio.sfx.card_play", min_interval=0.1) is False
        audio.shutdown()
        assert not audio.available
    finally:
        pygame.quit()


def test_authoritative_round_event_starts_one_fast_four_way_deal_animation():
    pygame.init()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        view = preview_view("normal")
        view["current_phase"] = "bidding"
        scene.set_view(view)
        event = {"event_type": "ROUND_STARTED", "payload": {"round_number": 2}}
        assert scene.handle_server_event(event)
        assert scene.animations.active_count == 52
        scene.handle_server_event(event)
        assert scene.animations.active_count == 52
        scene.update_animations(2.0)
        assert scene.animations.active_count == 0
    finally:
        pygame.quit()


def test_mid_game_scenario_view_does_not_fake_a_new_deal():
    pygame.init()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        view = preview_view("normal")
        scene.set_view(view)
        scene.handle_server_event({"event_type": "ROUND_STARTED", "payload": {"round_number": 2}})
        assert scene.animations.active_count == 0
    finally:
        pygame.quit()
