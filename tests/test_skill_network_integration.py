import pytest

from bridge_game.testing.simulation import run_bot_game


def test_four_bot_skill_framework_completes_real_tcp_game():
    try:
        report = run_bot_game(seed=707, timeout=30, skills_enabled=True)
    except OSError as error:
        pytest.skip(f"TCP sockets are unavailable in this environment: {error}")

    assert report.completed
    assert report.errors == []
    assert report.rounds == 4
    assert report.tricks == 52
    assert report.final_results_match
