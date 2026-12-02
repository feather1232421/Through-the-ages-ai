"""Preserve training state when changing only the v4 unused-white penalty."""

import json

import pytest

torch = pytest.importorskip("torch")

from scripts.fork_lite_income_v4 import fork_income_v4


def test_fork_preserves_optimizer_and_rng_and_changes_only_penalty(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    checkpoint = source / "checkpoint-iteration-2.pt"
    report_path = source / "report.json"
    config = {"reward_mode": "income_v4",
              "income_v4_shaping": {"unused_civil": .001, "corruption": .001}}
    payload = {"iteration": 2, "config": config,
               "model": {"weight": torch.tensor([1., 2.])},
               "optimizer": {"moment": torch.tensor([.25])},
               "rng": torch.tensor([3, 4], dtype=torch.uint8)}
    torch.save(payload, checkpoint)
    report = {"config": config, "iterations": [
        {"iteration": 1, "checkpoint": None},
        {"iteration": 2, "checkpoint": str(checkpoint)}]}
    report_path.write_text(json.dumps(report), encoding="utf-8")

    fork_dir = tmp_path / "without-white-penalty"
    fork_checkpoint, fork_report = fork_income_v4(
        checkpoint, report_path, fork_dir, unused_civil_penalty=0.)
    result = torch.load(fork_checkpoint, map_location="cpu", weights_only=True)
    new_report = json.loads(fork_report.read_text(encoding="utf-8"))

    assert result["iteration"] == 2
    assert result["config"]["income_v4_shaping"] == {
        "unused_civil": 0., "corruption": .001}
    assert torch.equal(result["model"]["weight"], payload["model"]["weight"])
    assert torch.equal(result["optimizer"]["moment"], payload["optimizer"]["moment"])
    assert torch.equal(result["rng"], payload["rng"])
    assert new_report["config"] == result["config"]
    assert new_report["iterations"][-1]["checkpoint"] == str(fork_checkpoint)
    assert new_report["fork"]["optimizer_and_rng_copied"] is True
    assert torch.load(checkpoint, map_location="cpu", weights_only=True)["config"] == config
    with pytest.raises(FileExistsError):
        fork_income_v4(checkpoint, report_path, fork_dir, unused_civil_penalty=0.)


def test_fork_rejects_mismatched_report(tmp_path):
    checkpoint = tmp_path / "checkpoint.pt"
    report_path = tmp_path / "report.json"
    config = {"reward_mode": "income_v4",
              "income_v4_shaping": {"unused_civil": .001}}
    torch.save({"iteration": 1, "config": config}, checkpoint)
    report_path.write_text(json.dumps({"config": config,
                                       "iterations": [{"checkpoint": "wrong.pt"}]}),
                           encoding="utf-8")
    with pytest.raises(ValueError, match="does not identify"):
        fork_income_v4(checkpoint, report_path, tmp_path / "fork",
                       unused_civil_penalty=0.)
