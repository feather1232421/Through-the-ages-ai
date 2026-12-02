"""Paired self-play opening summaries, separate from engine tests."""

import pytest

torch = pytest.importorskip("torch")

from scripts.compare_selfplay_openings import compare_openings, opening_summary
from tta.ai.lite_train import TrainingSample, create_model, create_tensorizer, save_checkpoint
from tta.ai.tensorization import encode_decision
from tta.engine.game import TTAGame


def test_opening_summary_uses_seat_scoped_state_and_selected_action():
    game = TTAGame(2, seed=7)
    seat = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(seat), seat, game.legal_actions(seat))
    sample = TrainingSample(decision, seat, 0, 0.0, 0.0, 0.0)
    summary = opening_summary([sample], opening_actions=40)
    assert summary["actions_observed"] == 1
    assert summary["action_counts"] == {"take_card": 1}
    assert summary["players_before_last_action"][str(seat)]["bronze_workers"] == 2
    assert summary["players_before_last_action"][str(1 - seat)]["agriculture_workers"] == 2


def test_compare_openings_rejects_schema_mismatch(tmp_path):
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    before = tmp_path / "before.pt"
    save_checkpoint(before, model, torch.optim.Adam(model.parameters()), tensorizer,
                    iteration=0, config={})
    other = create_tensorizer(numeric_mode="signed_log1p_v1")
    after = tmp_path / "after.pt"
    other_model = create_model(other)
    save_checkpoint(after, other_model, torch.optim.Adam(other_model.parameters()), other,
                    iteration=0, config={})
    with pytest.raises(ValueError, match="schemas differ"):
        compare_openings(before, after, seeds=(11,))
