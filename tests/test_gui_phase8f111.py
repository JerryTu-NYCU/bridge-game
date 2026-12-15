"""Phase 8F.1.11 trusted practice selectors and scenario setup."""

import os
import random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from bridge_game.game.engine import GameEngine, GamePhase
from bridge_game.gui.scenes.shell import (
    CustomPracticeScene,
    PracticeScenarioScene,
    PracticeSetupScene,
    SceneManager,
)
from bridge_game.gui.settings import GuiSettings, SettingsStore
from bridge_game.gui.theme import FontBook, LOGICAL_SIZE, Theme
from bridge_game.players.player import Player
from bridge_game.players.team import Team
from bridge_game.testing.scenarios import configure_custom_scenario
from bridge_game.gui.practice import practice_combinations, practice_scenarios, scenario_catalog


def _context(tmp_path):
    pygame.init()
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
    return context, SceneManager(pygame, theme, fonts, context)


def test_practice_catalog_exposes_all_25_skills_and_existing_scenarios():
    items = practice_scenarios()
    assert len(items) == 25
    assert {item.skill_number for item in items} == set(range(1, 26))
    assert {item.scenario_id for item in items}.issubset(set(scenario_catalog()))
    assert all(item.name and item.effect_summary and item.purpose for item in items)


def test_scenario_selector_renders_and_selects_all_skill_entries(tmp_path):
    context, manager = _context(tmp_path)
    try:
        scene = manager.switch(PracticeScenarioScene)
        surface = pygame.Surface(LOGICAL_SIZE)
        scene.draw(surface)
        assert len(scene.items) == len(practice_scenarios()) + len(practice_combinations())
        for item in scene.items:
            scene.selected = item
            scene.draw(surface)
            assert item.scenario_id in scene.buttons or item is scene.selected
    finally:
        pygame.quit()


def test_practice_selector_includes_existing_combination_scenarios():
    assert {item.scenario_id for item in practice_combinations()} >= {
        "scenario_18_13", "scenario_23_24", "scenario_all_multipliers"
    }


def test_custom_practice_editor_enforces_physical_card_counts(tmp_path):
    context, manager = _context(tmp_path)
    try:
        scene = manager.switch(CustomPracticeScene)
        surface = pygame.Surface(LOGICAL_SIZE)
        scene.draw(surface)
        scene.assignments["P1"] = [13, 13, 13]
        scene.assignments["P2"] = [13]
        scene.draw(surface)
        assert sum(values.count(13) for values in scene.assignments.values()) == 4
        assert len(scene.assignments["P1"]) == 3
    finally:
        pygame.quit()


def test_custom_scenario_preserves_27_card_conservation_and_three_offers():
    players = [
        Player("P1", "A", "North"), Player("P2", "B", "East"),
        Player("P3", "C", "South"), Player("P4", "D", "West"),
    ]
    teams = [Team("T0", players[0], players[2], team_id="T0"), Team("T1", players[1], players[3], team_id="T1")]
    engine = GameEngine(players, teams, random_source=random.Random(8111), skills_enabled=True)
    engine.begin_round()
    assert engine.phase is GamePhase.SKILL_SELECTION
    configure_custom_scenario(engine, {"P1": [13, 13, 15], "P2": [17], "P3": [5], "P4": [24]})
    window = engine.skill_engine.windows.active_secret_window
    assert all(len(choice) == 3 for choice in window.allowed_choices.values())
    assert len({instance_id for choices in window.allowed_choices.values() for instance_id in choices}) == 12
    engine.skill_engine.pool.assert_conservation()


def test_practice_setup_dispatches_selected_scenario_and_fixed_seed_to_session(tmp_path):
    class SessionSpy:
        network = None
        info = None

        def __init__(self):
            self.calls = []

        def start_practice(self, *args, **kwargs):
            self.calls.append((args, kwargs))

    context, manager = _context(tmp_path)
    session = SessionSpy()
    context["session"] = session
    try:
        scene = manager.switch(PracticeSetupScene)
        scene.mode = "scenario"
        scene.selected_scenario = practice_scenarios()[10]
        scene.seed.value = "81111"
        surface = pygame.Surface(LOGICAL_SIZE)
        scene.draw(surface)
        scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (640, 504), "button": 1}))
        assert session.calls
        _args, kwargs = session.calls[0]
        assert kwargs["scenario"] == "scenario_11"
        assert kwargs["seed"] == 81111
        assert kwargs["practice_mode"] == "scenario"
    finally:
        pygame.quit()
