"""Merge seat-swapped lite evaluation batches and estimate a paired score interval."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np


def merge_reports(paths: list[Path], *, seed_start: int, seed_count: int) -> tuple[dict, dict]:
    parts = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    if not parts:
        raise ValueError("at least one evaluation report is required")
    merged = parts[0].copy()
    for part in parts[1:]:
        for key in ("candidate_checkpoint", "opponent_checkpoint", "numeric_mode",
                    "opponent_numeric_mode"):
            if part[key] != merged[key]:
                raise ValueError(f"evaluation parts disagree on {key}")
    seeds = [seed for part in parts for seed in part["seeds"]]
    if seeds != list(range(seed_start, seed_start + seed_count)):
        raise ValueError("evaluation seeds do not match the requested consecutive range")
    runs = [run for part in parts for run in part["head_to_head"]["runs"]]
    if [(run["seed"], run["candidate_seat"]) for run in runs] != [
        (seed, seat) for seed in seeds for seat in (0, 1)
    ]:
        raise ValueError("head-to-head games do not cover both seats for each seed")
    if any(not Path(run["replay"]).is_file() for run in runs):
        raise ValueError("a head-to-head replay is missing")
    wins = sum(run["winner_seats"] == [run["candidate_seat"]] for run in runs)
    ties = sum(len(run["winner_seats"]) > 1 for run in runs)
    merged["seeds"] = seeds
    merged["head_to_head"] = {"runs": runs, "candidate_outright_wins": wins,
                              "tied_games": ties}
    points = np.asarray([
        sum(0.5 if len(run["winner_seats"]) > 1 else
            float(run["candidate_seat"] in run["winner_seats"])
            for run in runs[index:index + 2]) / 2
        for index in range(0, len(runs), 2)
    ])
    rng = np.random.default_rng(20261116)
    interval = np.quantile(
        rng.choice(points, size=(20000, len(points)), replace=True).mean(axis=1),
        [0.025, 0.975],
    )
    summary = {"wins": wins, "losses": len(runs) - wins - ties, "ties": ties,
               "score_rate": float(points.mean()),
               "paired_bootstrap_95pct": [float(value) for value in interval]}
    return merged, summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parts", type=Path, nargs="+", required=True)
    parser.add_argument("--seed-start", type=int, required=True)
    parser.add_argument("--seed-count", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.seed_count <= 0 or args.output.exists():
        parser.error("seed-count must be positive and output must not exist")
    report, summary = merge_reports(args.parts, seed_start=args.seed_start,
                                    seed_count=args.seed_count)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
