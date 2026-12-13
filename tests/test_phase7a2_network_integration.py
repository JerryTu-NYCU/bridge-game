import pytest

from bridge_game.testing.scenarios import run_scenario


@pytest.mark.parametrize(
    "scenario_name,skill_number",
    (
        ("scenario_04", 4),
        ("scenario_06", 6),
        ("scenario_09", 9),
    ),
)
def test_phase7a2_scenarios_complete_over_real_tcp(scenario_name, skill_number):
    try:
        results = run_scenario(
            scenario_name,
            port=0,
            seed=9700 + skill_number,
            timeout=30,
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
