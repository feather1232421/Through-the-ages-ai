"""Complete-game reward audits stay separate from engine rule tests."""

import pytest

from scripts.diagnose_reward_games import diagnose_random_games


def test_complete_random_game_exposes_unpriced_corruption_and_terminal_correction():
    report = diagnose_random_games((2,), (.03,))
    run = report["runs"][0]
    assert run["actions"] > 200
    assert run["corruption_paid"]["ore"] > 0
    assert run["corruption_paid"]["food"] > 0
    assert run["unpriced_corruption_steps"]
    assert run["completed_wonders"]
    assert all(completion["capital_change"] > 0
               for completion in run["completed_wonders"])
    assert sum(run["corruption_penalty_total"]) == pytest.approx(
        -.1 * sum(run["corruption_paid"].values()))
    for step in run["steps"]:
        paid = step["settled_corruption"]
        assert step["corruption_penalty"] == pytest.approx(
            -.1 * (paid["ore"] + paid["food"]))
        for seat in range(2):
            expected = step["deltas"][seat]
            if seat == step["actor"]:
                expected += step["corruption_penalty"]
            assert step["candidate_deltas"][seat] == pytest.approx(expected)
    for seat in range(2):
        assert run["corrected_shaping_total"][seat] == pytest.approx(
            -sum(run["seats"][seat]["initial"].values()))
        assert run["candidate_corrected_total"][seat] == pytest.approx(
            run["corrected_shaping_total"][seat]
            + run["corruption_penalty_total"][seat])
