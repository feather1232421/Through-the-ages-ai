"""Fork an income_v4 run at a saved checkpoint with a new unused-white penalty.

The model, Adam optimizer and PyTorch RNG states are copied unchanged. Only the
reward configuration for subsequent iterations is changed.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path

import torch


def fork_income_v4(source_checkpoint: Path, source_report: Path,
                   output_dir: Path, *, unused_civil_penalty: float) -> tuple[Path, Path]:
    if unused_civil_penalty < 0:
        raise ValueError("unused civil penalty must be nonnegative")
    source_checkpoint = source_checkpoint.resolve()
    source_report = source_report.resolve()
    output_dir = output_dir.resolve()
    payload = torch.load(source_checkpoint, map_location="cpu", weights_only=True)
    report = json.loads(source_report.read_text(encoding="utf-8"))
    iteration = payload["iteration"]
    if iteration <= 0 or len(report["iterations"]) < iteration:
        raise ValueError("source report does not contain the checkpoint iteration")
    if payload["config"] != report["config"]:
        raise ValueError("source checkpoint and report configurations differ")
    if payload["config"].get("reward_mode") != "income_v4":
        raise ValueError("source checkpoint must use income_v4")
    if "income_v4_shaping" not in payload["config"]:
        raise ValueError("source checkpoint lacks income_v4 shaping configuration")
    recorded = report["iterations"][iteration - 1].get("checkpoint")
    if recorded is None or Path(recorded).resolve() != source_checkpoint:
        raise ValueError("source report does not identify the source checkpoint")
    if output_dir == source_checkpoint.parent or output_dir.exists():
        raise FileExistsError("fork output directory must be new")

    old_penalty = payload["config"]["income_v4_shaping"]["unused_civil"]
    config = deepcopy(payload["config"])
    config["income_v4_shaping"]["unused_civil"] = unused_civil_penalty
    forked_payload = {**payload, "config": config}
    forked_report = deepcopy(report)
    forked_report["config"] = config
    forked_report["iterations"] = report["iterations"][:iteration]
    checkpoint = output_dir / f"checkpoint-iteration-{iteration}.pt"
    new_report = output_dir / "report.json"
    forked_report["iterations"][-1]["checkpoint"] = str(checkpoint)
    forked_report["fork"] = {
        "source_checkpoint": str(source_checkpoint),
        "source_report": str(source_report),
        "after_iteration": iteration,
        "optimizer_and_rng_copied": True,
        "unused_civil_penalty_before": old_penalty,
        "unused_civil_penalty_after": unused_civil_penalty,
    }

    output_dir.mkdir(parents=True)
    try:
        torch.save(forked_payload, checkpoint)
        new_report.write_text(json.dumps(forked_report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    except Exception:
        checkpoint.unlink(missing_ok=True)
        new_report.unlink(missing_ok=True)
        output_dir.rmdir()
        raise
    return checkpoint, new_report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-checkpoint", type=Path, required=True)
    parser.add_argument("--source-report", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--unused-civil-penalty", type=float, default=0.)
    args = parser.parse_args()
    checkpoint, report = fork_income_v4(
        args.source_checkpoint, args.source_report, args.output_dir,
        unused_civil_penalty=args.unused_civil_penalty)
    print(json.dumps({"checkpoint": str(checkpoint), "report": str(report)},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
