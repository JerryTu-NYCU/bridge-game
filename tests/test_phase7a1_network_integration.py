import pytest

from bridge_game.testing.scenarios import run_scenario


@pytest.mark.parametrize(
    "scenario_name,skill_number",
    (
        ("scenario_01", 1),
        ("scenario_03", 3),
        ("scenario_08", 8),
        ("scenario_10", 10),
        ("scenario_11", 11),
    ),
)
def test_phase7a1_skills_complete_over_real_tcp(scenario_name, skill_number):
    try:
        results = run_scenario(
            scenario_name,
            port=0,
            seed={
                "scenario_01": 9101,
                "scenario_03": 9300,
                "scenario_08": 9401,
                "scenario_10": 9301,
                "scenario_11": 9403,
            }[scenario_name],
            timeout=35,
        )
    except OSError as error:
        pytest.skip(f"TCP sockets are unavailable in this environment: {error}")

    assert all(result.completed for result in results)
    assert all(result.error is None for result in results)
    assert all(len(result.round_results) == 4 for result in results)
    assert all(result.trick_count == 52 for result in results)
    observed = {
        int(str(event.get("skill_id", "")).split("_")[-1])
        for result in results
        for event in result.skill_activations
        if str(event.get("skill_id", "")).split("_")[-1].isdigit()
    }
    assert skill_number in observed
