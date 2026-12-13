import pytest

from bridge_game.testing.scenarios import run_scenario


@pytest.mark.parametrize(
    "scenario_name,skill_numbers",
    (
        ("scenario_17_05", {5, 17}),
        ("scenario_20", {20}),
        ("scenario_16_final", {16}),
        ("scenario_17_20", {17, 20}),
    ),
)
def test_phase6b_scenarios_complete_over_real_tcp(scenario_name, skill_numbers):
    try:
        results = run_scenario(
            scenario_name,
            port=0,
            seed=8600 + len(scenario_name),
            timeout=30,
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
    assert skill_numbers <= observed
