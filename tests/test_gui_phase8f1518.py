"""Phase 8F.1.5–8F.1.8 table, pile and privacy regressions."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.gui.app import create_scene
from bridge_game.gui.layout import (
    ACTION_PANEL,
    HAND,
    SKILLS,
    TABLE,
    TableLayout,
    floating_panel_rect,
    trick_pile_rects,
)
from bridge_game.gui.preview import preview_view
from bridge_game.gui.theme import LOGICAL_SIZE


def _surface():
    pygame.init()
    return pygame.Surface(LOGICAL_SIZE)


def test_full_table_layout_exposes_one_shared_geometry_source():
    layout = TableLayout()
    assert layout.table == TABLE
    assert layout.hand == HAND
    assert layout.skills == SKILLS
    assert layout.action == ACTION_PANEL
    assert TABLE[2] > 1000
    assert set(layout.trick_piles()) == {"top", "left", "right", "bottom"}
    assert len({tuple(rect) for rect in trick_pile_rects(TABLE).values()}) == 4
    assert floating_panel_rect("skill_selection") != floating_panel_rect("action")


def test_candidate_cards_are_central_and_keep_two_click_selection():
    surface = _surface()
    try:
        scene, _, _ = create_scene(pygame, "skill_selection")
        scene.draw(surface)
        assert scene._skill_rects[0].centerx > 190
        point = scene._skill_rects[0].center
        assert scene.handle_mouse(point, pressed=True)["type"] == "SELECT_SKILL_CARD"
        scene.draw(surface)
        assert scene.handle_mouse(point, pressed=True)["type"] == "CONFIRM_SKILL_SELECTION"
    finally:
        pygame.quit()


def test_completed_tricks_project_to_player_piles_without_duplicate_animation():
    surface = _surface()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        before = preview_view("normal")
        after = preview_view("normal")
        after["completed_tricks"] = [*before["completed_tricks"], {"trick_number": 6, "winner_id": "P3"}]
        after["last_completed_trick"] = {
            "trick_number": 6,
            "winner_id": "P3",
            "plays": [
                {"player_id": "P1", "card": {"suit": "Hearts", "rank": 2}},
                {"player_id": "P2", "card": {"suit": "Hearts", "rank": 4}},
                {"player_id": "P3", "card": {"suit": "Hearts", "rank": 6}},
                {"player_id": "P4", "card": {"suit": "Hearts", "rank": 8}},
            ],
        }
        after["current_trick"] = {"trick_number": 7, "plays": []}
        scene.set_view(before)
        scene.set_view(after)
        scene.draw(surface)
        assert len(scene._trick_piles["P3"]) == 1
        active = scene.animations.active_count
        scene.set_view(after)
        assert scene.animations.active_count == active
    finally:
        pygame.quit()


def test_history_permission_flips_piles_and_opens_only_authorized_detail():
    surface = _surface()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        view = preview_view("normal")
        view["private_history_access"] = True
        view["private_trick_history"] = [{
            "trick_number": 1,
            "winner_id": "P3",
            "plays": [
                {"player_id": "P1", "card": {"suit": "Clubs", "rank": 2}},
                {"player_id": "P2", "card": {"suit": "Clubs", "rank": 4}},
                {"player_id": "P3", "card": {"suit": "Clubs", "rank": 6}},
                {"player_id": "P4", "card": {"suit": "Clubs", "rank": 8}},
            ],
        }]
        view["completed_tricks"] = [{"trick_number": 1, "winner_id": "P3"}]
        scene.set_view(view)
        scene.draw(surface)
        assert scene.view_model.history_access
        assert scene._trick_piles["P3"][0]["plays"]
        assert scene.handle_mouse(scene._pile_rects["bottom"].center, pressed=True)["panel"] == "pile_detail"
        scene.draw(surface)
        # A view without the permission loses the authorized detail and does
        # not retain a client-side copy as a fallback.
        view["private_history_access"] = False
        view["private_trick_history"] = []
        scene.set_view(view)
        assert not scene.view_model.history_access
        assert scene._pile_hit(scene._pile_rects["bottom"].center) is None
    finally:
        pygame.quit()


def test_animation_off_keeps_final_pile_state_without_blocking():
    surface = _surface()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        scene.set_animation_speed("off")
        view = preview_view("normal")
        view["completed_tricks"] = [*view["completed_tricks"], {"trick_number": 6, "winner_id": "P3"}]
        scene.set_view(preview_view("normal"))
        scene.set_view(view)
        scene.draw(surface)
        assert scene.animations.active_count == 0
        assert len(scene._trick_piles["P3"]) == 1
    finally:
        pygame.quit()


def test_new_secret_exchange_window_clears_previous_local_choices():
    surface = _surface()
    try:
        scene, _, _ = create_scene(pygame, "normal")
        first = preview_view("normal")
        first["action_window"] = "skill-exchange:r1:w1"
        first["skill_window"] = {"phase": "SKILL_EXCHANGE", "choice_count": 1}
        first["skill_actions"] = ["SUBMIT_SECRET_CHOICE"]
        scene.set_view(first)
        scene.draw(surface)
        scene.selected_cards.add(0)
        second = dict(first)
        second["action_window"] = "skill-exchange:r2:w2"
        second["state_revision"] += 1
        scene.set_view(second)
        assert scene.selected_cards == set()
    finally:
        pygame.quit()
