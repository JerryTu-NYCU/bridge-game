import random

import pytest

from bridge_game.game.actions import ActionRequest, ActionType
from bridge_game.game.engine import GameEngine, GamePhase
from bridge_game.players.player import Player
from bridge_game.players.team import Team
from bridge_game.skills.effects import ScoreModifier, apply_score_modifiers
from bridge_game.skills.engine import SkillEngine
from bridge_game.skills.instance import SkillLocation
from bridge_game.skills.pool import SkillPool
from bridge_game.skills.registry import build_default_registry


PLAYER_IDS = ("P1", "P2", "P3", "P4")


def make_players_and_teams():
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
    return players, teams


def test_default_registry_has_25_definitions_and_27_physical_instances():
    registry = build_default_registry()
    pool = SkillPool(registry=registry, random_source=random.Random(7))

    assert len(registry) == 25
    assert len(pool.instances) == 27
    assert sum(item.skill_number == 13 for item in pool.instances.values()) == 3
    assert all(
        sum(item.skill_number == number for item in pool.instances.values()) == 1
        for number in range(1, 26)
        if number != 13
    )
    assert all(not item.definition.implemented for item in pool.instances.values())
    assert pool.assert_conservation()


def test_skill_pool_secret_candidates_and_conservation():
    pool = SkillPool(random_source=random.Random(3))
    reward = pool.reserve_reward(1)
    offers = pool.draw_candidates(PLAYER_IDS)

    assert reward is not None
    assert set().union(*offers.values())
    assert sum(len(cards) for cards in offers.values()) == 12
    assert len(set().union(*offers.values())) == 12
    assert pool.available_count() == 14

    with pytest.raises(ValueError):
        pool.finalize_selections({PLAYER_IDS[0]: next(iter(offers[PLAYER_IDS[1]]))})

    selections = {player_id: cards[0] for player_id, cards in offers.items()}
    pool.finalize_selections(selections)
    assert sum(item.location == SkillLocation.HELD for item in pool.instances.values()) == 4
    assert sum(item.location == SkillLocation.OFFER for item in pool.instances.values()) == 0
    assert sum(item.location == SkillLocation.REWARD for item in pool.instances.values()) == 1
    pool.claim_reward(PLAYER_IDS[0], reward)
    assert len(pool.held_ids(PLAYER_IDS[0])) == 2
    assert pool.assert_conservation()


def test_skill_pool_rejects_duplicate_or_wrong_owner_transitions():
    pool = SkillPool()
    pool._move("skill_01_1", SkillLocation.HELD, owner_player_id="P1")

    with pytest.raises(ValueError):
        pool.transfer_held("P2", "P3", "skill_01_1")
    with pytest.raises(ValueError):
        pool.activate("P2", "skill_01_1", "effect-1")
    pool.transfer_held("P1", "P2", "skill_01_1")
    with pytest.raises(ValueError):
        pool.transfer_held("P1", "P3", "skill_01_1")
    assert pool.get("skill_01_1").owner_player_id == "P2"
    assert pool.assert_conservation()


def test_skill_engine_all_four_secret_submissions_ignore_stale_revision():
    players, teams = make_players_and_teams()
    engine = GameEngine(
        players,
        teams,
        random_source=random.Random(11),
        skills_enabled=True,
    )
    engine.begin_round()
    assert engine.phase == GamePhase.SKILL_SELECTION
    initial_revision = engine.state_revision
    window_id = engine.action_window
    views = {
        player.player_id: engine.build_player_view(player.player_id).to_dict()
        for player in players
    }

    for index, player in enumerate(players):
        candidate = views[player.player_id]["skill_candidates"][0]["instance_id"]
        result = engine.handle_action(
            player.player_id,
            ActionRequest(
                request_id=f"select-{index}",
                action_type=ActionType.SELECT_SKILL,
                parameters={"window_id": window_id, "instance_id": candidate},
                expected_action_window=window_id,
                expected_state_revision=initial_revision,
            ),
        )
        assert result.accepted

    assert engine.phase == GamePhase.BIDDING
    assert engine.action_window != window_id
    assert all(len(player.hand) == 13 for player in players)
    assert engine.skill_engine.pool.assert_conservation()


def test_skill_view_is_private_and_shared_reward_is_public():
    players, teams = make_players_and_teams()
    engine = GameEngine(
        players,
        teams,
        random_source=random.Random(13),
        skills_enabled=True,
    )
    engine.begin_round()
    first = engine.build_player_view("P1").to_dict()
    second = engine.build_player_view("P2").to_dict()

    first_ids = {item["instance_id"] for item in first["skill_candidates"]}
    second_ids = {item["instance_id"] for item in second["skill_candidates"]}
    all_offer_ids = {
        instance_id
        for instance in engine.skill_engine.pool.instances.values()
        if instance.location == SkillLocation.OFFER
        for instance_id in (instance.instance_id,)
    }
    assert first_ids and second_ids
    assert first_ids.isdisjoint(second_ids)
    assert first_ids | second_ids <= all_offer_ids
    assert first["skill_reward"] == second["skill_reward"]
    assert "skill_pool" not in first
    assert "skill_candidates" not in first["players"][0]


def test_all_pass_redeal_keeps_skills_and_does_not_restart_selection():
    players, teams = make_players_and_teams()
    engine = GameEngine(
        players,
        teams,
        random_source=random.Random(17),
        skills_enabled=True,
    )
    engine.begin_round()
    selections = {
        player.player_id: engine.build_player_view(player.player_id).skill_candidates[0]["instance_id"]
        for player in players
    }
    for index, player in enumerate(players):
        result = engine.handle_action(
            player.player_id,
            ActionRequest(
                request_id=f"choice-{index}",
                action_type=ActionType.SELECT_SKILL,
                parameters={"instance_id": selections[player.player_id]},
                expected_action_window=engine.action_window,
            ),
        )
        assert result.accepted
    held_before = {
        player.player_id: engine.skill_engine.inventory(player.player_id).instance_ids
        for player in players
    }
    reward_before = engine.skill_engine.reward_instance_id
    # Phase 7B-2 adds a real PRE_BIDDING window when a selected 18 is held.
    # This legacy all-pass test deliberately skips it before exercising the
    # original redeal invariant.
    while engine.phase == GamePhase.PRE_BIDDING:
        player = engine.current_player
        if player is None or engine.action_window is None:
            break
        result = engine.handle_action(
            player.player_id,
            ActionRequest(
                request_id=f"pre-pass-{player.player_id}",
                action_type=ActionType.SKIP_SKILL,
                parameters={"window_id": engine.action_window},
                expected_action_window=engine.action_window,
            ),
        )
        assert result.accepted
    for index, player in enumerate(players):
        result = engine.handle_action(
            player.player_id,
            ActionRequest(
                request_id=f"pass-{index}",
                action_type=ActionType.PASS,
                expected_action_window=engine.action_window,
            ),
        )
        assert result.accepted
    while engine.phase == GamePhase.PRE_BIDDING:
        player = engine.current_player
        if player is None or engine.action_window is None:
            break
        result = engine.handle_action(
            player.player_id,
            ActionRequest(
                request_id=f"redeal-pre-pass-{player.player_id}",
                action_type=ActionType.SKIP_SKILL,
                parameters={"window_id": engine.action_window},
                expected_action_window=engine.action_window,
            ),
        )
        assert result.accepted
    assert engine.phase == GamePhase.BIDDING
    assert engine.skill_engine.reward_instance_id == reward_before
    assert {
        player.player_id: engine.skill_engine.inventory(player.player_id).instance_ids
        for player in players
    } == held_before
    assert engine.skill_engine.windows.active_secret_window is None


def test_skill_pool_can_support_four_round_extreme_hold_capacity():
    skill_engine = SkillEngine(PLAYER_IDS, random_source=random.Random(23), enabled=True)
    for round_number in range(1, 5):
        window = skill_engine.start_round(round_number)
        selections = {
            player_id: skill_engine.candidates_for(player_id)[0].instance_id
            for player_id in PLAYER_IDS
        }
        for player_id in PLAYER_IDS:
            skill_engine.submit_selection(player_id, window.window_id, selections[player_id])
        if round_number <= 3:
            skill_engine.settle_reward(True, PLAYER_IDS[0])
        skill_engine.end_round()
    assert skill_engine.pool.assert_conservation()


def test_effect_resolver_disc_hook_and_score_modifier_rounding():
    skill_engine = SkillEngine(PLAYER_IDS, random_source=random.Random(29), enabled=True)
    skill_engine.start_round(1)
    for player_id in PLAYER_IDS:
        skill_engine.submit_selection(
            player_id,
            skill_engine.selection_window_id,
            skill_engine.candidates_for(player_id)[0].instance_id,
        )
    instance = skill_engine.inventory("P1").instances()[0]
    calls = []
    skill_engine.register_test_handler(
        instance.skill_id,
        lambda effect, event, context: calls.append(effect.effect_id) or True,
    )
    window = skill_engine.open_activation_window(
        "P1", instance.definition.activation_phase
    )
    _, effect = skill_engine.use_skill(
        "P1", window.window_id, instance.instance_id, {"target_player_ids": ["P2"]}
    )
    results = skill_engine.resolve_event("TRICK_END", "TEST_TRIGGER")
    assert calls == [effect.effect_id]
    assert results[0].success
    assert skill_engine.pool.get(instance.instance_id).location == SkillLocation.POOL

    assert apply_score_modifiers(
        {"P1": 100},
        [
            ScoreModifier("bonus", "P1", additive_points=20, multiplier="1.5"),
            ScoreModifier("extra", "P1", multiplier="1.25"),
        ],
    ) == {"P1": 225}
