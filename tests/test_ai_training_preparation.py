"""Numeric preprocessing and failure archives, separate from engine tests."""

import json
import math

import pytest

torch = pytest.importorskip("torch")

from tta.ai.lite_train import (create_model, create_tensorizer, evaluate_random,
                               load_checkpoint, play_selfplay, save_checkpoint)
from tta.ai.tensorization import DecisionTensorizer, encode_decision
from tta.engine.game import TTAGame


def test_signed_log_preserves_order_sign_and_large_values():
    tensorizer = create_tensorizer(numeric_mode="signed_log1p_v1")
    values = [-1e300, -100, -1, 0, 1, 100, 1e300]
    encoded = [tensorizer.numeric_value(value) for value in values]
    assert encoded == sorted(encoded)
    assert encoded[2:5] == [-1, 0, 1]
    assert encoded[0] == -encoded[-1]
    assert all(math.isfinite(value) for value in encoded)
    for value in (float("nan"), float("inf"), -float("inf")):
        with pytest.raises(ValueError, match="finite"):
            tensorizer.numeric_value(value)
    with pytest.raises(ValueError, match="float32"):
        create_tensorizer().numeric_value(1e300)
    with pytest.raises(ValueError, match="unsupported numeric"):
        create_tensorizer(numeric_mode="unknown")


def test_preprocessing_changes_only_numeric_tensors_and_not_actions():
    decisions = []
    for players in (2, 3):
        game = TTAGame(players, seed=7)
        seat = game.decision_player_ids()[0]
        decisions.append(encode_decision(game.observation(seat), seat, game.legal_actions(seat)))
    raw = DecisionTensorizer(decisions).transform(decisions)
    normalized = DecisionTensorizer(decisions, numeric_mode="signed_log1p_v1").transform(decisions)
    for name, original in vars(raw).items():
        result = getattr(normalized, name)
        if name in ("state_numeric", "detail_value", "action_numeric"):
            expected = original.sign() * original.abs().log1p() / math.log(2)
            assert torch.allclose(result, expected)
        else:
            assert torch.equal(result, original)
    assert torch.equal(normalized.state_numeric[~normalized.state_mask],
                       raw.state_numeric[~raw.state_mask])


def test_checkpoint_preserves_numeric_version_and_legacy_raw(tmp_path):
    tensorizer = create_tensorizer(numeric_mode="signed_log1p_v1")
    model = create_model(tensorizer)
    optimizer = torch.optim.Adam(model.parameters())
    path = tmp_path / "checkpoint.pt"
    save_checkpoint(path, model, optimizer, tensorizer, iteration=0,
                    config={"numeric_mode": "signed_log1p_v1"})
    _, restored, _, _, _ = load_checkpoint(path, learning_rate=0.0001)
    assert restored.numeric_mode == tensorizer.numeric_mode
    payload = torch.load(path, weights_only=True)
    payload["numeric_mode"] = "unknown"
    torch.save(payload, path)
    with pytest.raises(ValueError):
        load_checkpoint(path, learning_rate=0.0001)
    payload["format_version"] = 1
    payload.pop("numeric_mode")
    payload["config"] = {}
    torch.save(payload, path)
    _, restored, _, _, _ = load_checkpoint(path, learning_rate=0.0001)
    assert restored.numeric_mode == "raw"


@pytest.mark.parametrize("evaluation", [False, True])
@pytest.mark.parametrize("injected_error", [False, True])
def test_failure_archives_replay_and_raise(tmp_path, monkeypatch, evaluation, injected_error):
    tensorizer = create_tensorizer(numeric_mode="signed_log1p_v1")
    model = create_model(tensorizer)
    if injected_error:
        def fail(*args, **kwargs):
            raise RuntimeError("injected encoding failure")
        monkeypatch.setattr(tensorizer, "transform", fail)
    for _ in range(2):
        with pytest.raises(RuntimeError, match="injected|action limit"):
            if evaluation:
                evaluate_random(model, tensorizer, seeds=(7,), max_actions=1,
                                archive_dir=tmp_path)
            else:
                play_selfplay(model, tensorizer, seed=7, max_actions=1,
                              archive_dir=tmp_path)
    archives = list(tmp_path.glob("*.jsonl"))
    assert len(archives) == 2
    for archive in archives:
        replay = TTAGame.from_jsonl(archive.read_text(encoding="utf-8"))
        metadata = json.loads(archive.with_suffix(".json").read_text(encoding="utf-8"))
        assert len(replay.action_history) == metadata["actions"]
        assert replay.phase == metadata["phase"]
        assert metadata["numeric_mode"] == "signed_log1p_v1"
