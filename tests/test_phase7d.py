import random

from bridge_game.game.engine import GameEngine, GamePhase
from bridge_game.players.player import Player
from bridge_game.players.team import Team
from bridge_game.skills.instance import SkillLocation
from bridge_game.testing.scenarios import configure_scenario


def make_skill_engine():
    players = [
        Player("P1", "Alice", "North"),
        Player("P2", "Bob", "East"),
        Player("P3", "Carol", "South"),
        Player("P4", "Dave", "West"),
    ]
    teams = [
        Team("North / South", players[0], players[2], team_id="T0"),
        Team("East / West", players[1], players[3], team_id="T1"),
    ]
    return GameEngine(
        players,
        teams,
        random_source=random.Random(12051),
        skills_enabled=True,
    )


def test_trusted_scenario_replacement_keeps_reward_out_of_candidates():
    engine = make_skill_engine()
    engine.begin_round()
    assert engine.phase is GamePhase.SKILL_SELECTION

    configure_scenario(engine, "scenario_15_21")

    reward_id = engine.skill_engine.reward_instance_id
    assert reward_id is not None
    assert engine.skill_engine.pool.get(reward_id).location is SkillLocation.REWARD
    assert reward_id not in {
        instance_id
        for choice_ids in engine.skill_engine.windows.active_secret_window.allowed_choices.values()
        for instance_id in choice_ids
    }
    engine.skill_engine.pool.assert_conservation()

