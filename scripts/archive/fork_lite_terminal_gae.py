"""Fork an income_v1 lite run into terminal-only GAE at an existing checkpoint."""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path

import torch


def fork_terminal_gae(source_checkpoint: Path, source_report: Path,
                      output_dir: Path, *, gae_lambda: float = .95) -> tuple[Path, Path]:
    if not 0 <= gae_lambda <= 1:
        raise ValueError("GAE lambda must be in [0, 1]")
    source_checkpoint = source_checkpoint.resolve()
    source_report = source_report.resolve()
    output_dir = output_dir.resolve()
    payload = torch.load(source_checkpoint, map_location="cpu", weights_only=True)
    report = json.loads(source_report.read_text(encoding="utf-8"))
    iteration = payload["iteration"]
    if payload["config"] != report["config"]:
        raise ValueError("source checkpoint and report configurations differ")
    if payload["config"].get("reward_mode") != "income_v1":
        raise ValueError("source checkpoint must use income_v1")
    if len(report["iterations"]) < iteration:
        raise ValueError("source report ends before checkpoint iteration")
    recorded = report["iterations"][iteration - 1]["checkpoint"]
    if recorded is None or Path(recorded).resolve() != source_checkpoint:
        raise ValueError("source report does not identify the source checkpoint")
    if output_dir == source_checkpoint.parent or output_dir.exists():
        raise FileExistsError("fork output directory must be new")

    config = deepcopy(payload["config"])
    for key in ("reward_mode", "income_scale", "early_destroy_penalty",
                "destroy_penalty_actions", "war_culture_scale"):
        config.pop(key, None)
    config["terminal_gae"] = True
    config["gae_lambda"] = gae_lambda
    forked_payload = deepcopy(payload)
    forked_payload["config"] = config
    forked_report = deepcopy(report)
    forked_report["config"] = config
    forked_report["iterations"] = report["iterations"][:iteration]
    forked_report["fork"] = {"source_checkpoint": str(source_checkpoint),
                             "source_report": str(source_report),
                             "after_iteration": iteration,
                             "optimizer_and_rng_copied": True,
                             "reward_from_next_iteration": "terminal_gae",
                             "gae_lambda_from_next_iteration": gae_lambda}

    output_dir.mkdir(parents=True)
    checkpoint = output_dir / f"checkpoint-iteration-{iteration}.pt"
    new_report = output_dir / "report.json"
    torch.save(forked_payload, checkpoint)
    new_report.write_text(json.dumps(forked_report, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    return checkpoint, new_report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-checkpoint", type=Path, required=True)
    parser.add_argument("--source-report", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--gae-lambda", type=float, default=.95)
    args = parser.parse_args()
    checkpoint, report = fork_terminal_gae(args.source_checkpoint, args.source_report,
                                           args.output_dir, gae_lambda=args.gae_lambda)
    print(json.dumps({"checkpoint": str(checkpoint), "report": str(report)}))


if __name__ == "__main__":
    main()
