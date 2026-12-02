"""Held-out vocabulary checks report their first unknown feature."""

from copy import deepcopy

import pytest

pytest.importorskip("torch")

from scripts import check_training_vocabulary as vocabulary_check
from tta.ai.tensorization import encode_decision
from tta.engine.game import TTAGame


def test_held_out_checker_reports_unknown_field(monkeypatch):
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))

    def decisions(player_count, seed):
        assert player_count == 2
        held_out = deepcopy(decision)
        if seed == 1:
            held_out.state["unexpected"] = 1
        yield 0, "opening", player_id, held_out

    monkeypatch.setattr(vocabulary_check, "_decisions", decisions)
    report = vocabulary_check.check_vocabulary((2,), (0,), (1,))
    assert report["training_decisions"] == 1
    assert report["evaluation_decisions"] == 1
    assert report["failures"] == 1
    assert report["first_failures"][0]["seed"] == 1
    assert "unseen state field" in report["first_failures"][0]["error"]


def test_checker_requires_independent_seeds():
    with pytest.raises(ValueError, match="disjoint"):
        vocabulary_check.check_vocabulary((2,), (0,), (0,))
