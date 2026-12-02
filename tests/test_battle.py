"""Headless battle must leave normal agent and web observations intact."""

import json
from unittest.mock import patch

import pytest

from battle import run_battle, run_random_batch
from tta.agents import RandomAgent
from tta.engine.game import TTAGame


def test_original_random_agent_needs_no_presentation_observation():
    with patch.object(TTAGame, "observation", side_effect=AssertionError(
            "battle should not build a RandomAgent observation")):
        result = run_battle([RandomAgent(1), RandomAgent(2)], seed=3,
                            max_actions=3)
    assert result.actions == 3
    assert len(result.match.game.action_history) == 3


def test_other_agents_still_receive_normal_observation():
    class InspectingAgent:
        def __init__(self):
            self.observation = None

        def decide(self, observation, legal_actions):
            self.observation = observation
            return legal_actions[0]

    agent = InspectingAgent()
    result = run_battle([agent, RandomAgent(2)], seed=3, max_actions=1)
    assert result.actions == 1
    assert agent.observation is not None
    assert "action_log" in agent.observation


def test_battle_saves_completed_jsonl_without_overwriting(tmp_path):
    record_path = tmp_path / "replays" / "game.jsonl"
    result = run_battle([RandomAgent(1), RandomAgent(2)], seed=3,
                        record_path=record_path)
    replay = TTAGame.from_jsonl(record_path.read_text(encoding="utf-8"))
    assert result.completed and replay.phase == "game_over"
    assert len(replay.action_history) == result.actions
    assert [player.culture for player in replay.players] == [
        player.culture for player in result.match.game.players]
    with pytest.raises(FileExistsError):
        run_battle([RandomAgent(1), RandomAgent(2)], seed=3,
                   record_path=record_path)


def test_battle_does_not_record_incomplete_game(tmp_path):
    record_path = tmp_path / "incomplete.jsonl"
    result = run_battle([RandomAgent(1), RandomAgent(2)], seed=3,
                        max_actions=1, record_path=record_path)
    assert not result.completed and not record_path.exists()


def test_random_batch_rotates_seats_and_counts_completed_results(tmp_path):
    report = run_random_batch((2,), (3, 4), archive_dir=tmp_path)
    assert len(report["runs"]) == 4
    for seed in (3, 4):
        rotations = [run for run in report["runs"] if run["seed"] == seed]
        assert [run["identity_by_seat"] for run in rotations] == [[0, 1], [1, 0]]
        assert all(run["status"] == "completed" for run in rotations)
        assert all(sum(run["phase_counts"].values()) == run["actions"] for run in rotations)
    summary = report["summary"]["2"]
    assert summary["completion_rate"] == 1
    assert sum(summary["phase_actions"].values()) == sum(
        run["actions"] for run in report["runs"])
    assert all(row["completed"] == 4 for row in summary["identities"])
    assert not list(tmp_path.iterdir())
    json.dumps(report)


def test_random_batch_archives_limits_without_awarding_wins(tmp_path):
    report = run_random_batch((2,), (3,), max_actions=1, archive_dir=tmp_path)
    assert report["summary"]["2"]["completed"] == 0
    assert report["summary"]["2"]["action_limits"] == 2
    for run in report["runs"]:
        assert run["status"] == "action_limit"
        assert run["scores"] is None and run["winner_seats"] == []
        assert run["archive"] and (tmp_path / run["archive"].split("\\")[-1]).exists()


def test_random_batch_archives_partial_game_on_exception(tmp_path):
    with patch.object(TTAGame, "legal_actions", side_effect=RuntimeError("broken")):
        report = run_random_batch((2,), (3,), archive_dir=tmp_path)
    assert report["summary"]["2"]["errors"] == 2
    assert all(run["error"] == "RuntimeError: broken" for run in report["runs"])
    assert len(list(tmp_path.glob("*.jsonl"))) == 2


def test_random_batch_rejects_repeated_seeds(tmp_path):
    with pytest.raises(ValueError, match="distinct"):
        run_random_batch((2,), (3, 3), archive_dir=tmp_path)
