"""Batch model smoke tests keep reproducible failure context."""

import pytest

pytest.importorskip("torch")

from scripts.check_transformer_games import check_games


def test_model_game_checker_records_action_limit(tmp_path):
    report = check_games((2,), (0,), (1,), max_actions=1,
                         archive_dir=tmp_path)
    run = report["runs"][0]
    assert run["status"] == "action_limit"
    assert run["actions"] == 1
    assert run["max_legal_actions"] > 0
    assert (tmp_path / "players-2-seed-1.jsonl").exists()


def test_model_game_checker_requires_independent_seeds():
    with pytest.raises(ValueError, match="disjoint"):
        check_games((2,), (0,), (0,))
