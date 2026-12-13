import pytest

from bridge_game.testing.scenarios import run_scenario


@pytest.mark.parametrize(
    "scenario_name,skill_number",
    (("scenario_14", 14), ("scenario_19", 19), ("scenario_21", 21)),
)
def test_phase7b1_scenarios_complete_over_real_tcp(scenario_name, skill_number):
    try:
        results = run_scenario(
            scenario_name,
            port=0,
            seed=719 if skill_number == 19 else 9800 + skill_number,
            timeout=60,
        )
    except OSError as error:
        pytest.skip(f"TCP sockets are unavailable in this environment: {error}")

    assert all(result.completed for result in results)
    assert all(result.error is None for result in results)
    assert all(len(result.round_results) == 4 for result in results)
    assert all(result.trick_count == 52 for result in results)
    observed = {
        event.get("skill_number")
        for result in results
        for event in result.skill_resolutions
    }
    assert skill_number in observed


@pytest.mark.parametrize(
    "scenario_name,skill_number",
    (("scenario_15", 15), ("scenario_18", 18), ("scenario_23", 23), ("scenario_24", 24)),
)
def test_phase7b2_representative_skills_resolve_over_real_tcp(scenario_name, skill_number):
    try:
        results = run_scenario(
            scenario_name,
            port=0,
            seed=9100 + skill_number,
            timeout=60,
        )
    except OSError as error:
        pytest.skip(f"TCP sockets are unavailable in this environment: {error}")

    assert all(result.completed and result.error is None for result in results)
    observed = {
        event.get("skill_number")
        for result in results
        for event in result.skill_resolutions
    }
    assert skill_number in observed


@pytest.mark.parametrize(
    "scenario_name,skill_number,seed",
    (("scenario_12", 12, 912), ("scenario_22", 22, 922), ("scenario_25", 25, 925)),
)
def test_phase7c_representative_skills_resolve_over_real_tcp(scenario_name, skill_number, seed):
    try:
        results = run_scenario(
            scenario_name,
            port=0,
            seed=seed,
            timeout=60,
        )
    except OSError as error:
        pytest.skip(f"TCP sockets are unavailable in this environment: {error}")

    assert all(result.completed and result.error is None for result in results)
    assert all(len(result.round_results) == 4 for result in results)
    assert all(result.trick_count == 52 for result in results)
    observed = {
        event.get("skill_number")
        for result in results
        for event in result.skill_resolutions
    }
    assert skill_number in observed
