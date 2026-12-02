"""Compare two lite checkpoints on unseen seeds and rotating seats."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

from battle import run_battle
from tta.agents.transformer_agent import TransformerAgent
from tta.ai.lite_train import archive_failure, evaluate_random, load_checkpoint


def evaluate_checkpoints(candidate_path: Path, opponent_path: Path, *,
                         seeds: tuple[int, ...], device: str = "cpu",
                         max_actions: int = 3000,
                         archive_dir: Path | None = None,
                         include_random: bool = True,
                         replay_dir: Path | None = None) -> dict:
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("evaluation seeds must be distinct and nonempty")
    torch.set_num_threads(1)
    candidate, candidate_tensorizer, _, _, _ = load_checkpoint(
        candidate_path, learning_rate=0.0001, device=device)
    opponent, opponent_tensorizer, _, _, _ = load_checkpoint(
        opponent_path, learning_rate=0.0001, device=device)
    # Each agent owns its tensorizer: different observation versions can play
    # the same engine game, which is necessary to evaluate schema migrations.
    random_baseline = (evaluate_random(opponent, opponent_tensorizer, seeds=seeds,
                                       max_actions=max_actions, archive_dir=archive_dir,
                                       record_dir=replay_dir / "opponent-random"
                                       if replay_dir is not None else None)
                       if include_random else None)
    random_candidate = (evaluate_random(candidate, candidate_tensorizer, seeds=seeds,
                                        max_actions=max_actions, archive_dir=archive_dir,
                                        record_dir=replay_dir / "candidate-random"
                                        if replay_dir is not None else None)
                        if include_random else None)
    runs = []
    for seed in seeds:
        for candidate_seat in range(2):
            opponent_seat = 1 - candidate_seat
            agents = [None, None]
            agents[candidate_seat] = TransformerAgent(candidate_seat, candidate_tensorizer,
                                                      candidate, seed=seed * 100)
            agents[opponent_seat] = TransformerAgent(opponent_seat, opponent_tensorizer,
                                                     opponent, seed=seed * 100 + 1)
            label = f"checkpoint-seed-{seed}-seat-{candidate_seat}"
            record_path = (replay_dir / "head-to-head" / f"{label}.jsonl"
                           if replay_dir is not None else None)

            def save_failure(match):
                import sys

                error = sys.exception() or RuntimeError("evaluation action limit")
                archive_failure(match.game, archive_dir, label=label, error=error,
                                numeric_mode=candidate_tensorizer.numeric_mode)

            result = run_battle(agents, seed=seed, max_actions=max_actions,
                                on_failure=save_failure, record_path=record_path)
            if not result.completed:
                error = RuntimeError(f"{label} hit action limit")
                save_failure(result.match)
                raise error
            winners = [row["player_id"] for row in result.match.game.final_standings()
                       if row["rank"] == 1]
            runs.append({"seed": seed, "candidate_seat": candidate_seat,
                         "actions": result.actions, "winner_seats": winners,
                         "replay": str(record_path) if record_path is not None else None,
                         "scores": [player.culture for player in result.match.game.players]})
    return {"candidate_checkpoint": str(candidate_path),
            "opponent_checkpoint": str(opponent_path),
            "numeric_mode": candidate_tensorizer.numeric_mode,
            "opponent_numeric_mode": opponent_tensorizer.numeric_mode,
            "seeds": list(seeds), "random_opponent": random_baseline,
            "random_candidate": random_candidate,
            "head_to_head": {"runs": runs,
                             "candidate_outright_wins": sum(
                                 row["winner_seats"] == [row["candidate_seat"]]
                                 for row in runs),
                             "tied_games": sum(len(row["winner_seats"]) > 1 for row in runs)}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--opponent", type=Path, required=True)
    parser.add_argument("--seed-start", type=int, default=2000000)
    parser.add_argument("--seed-count", type=int, default=32)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--max-actions", type=int, default=3000)
    parser.add_argument("--head-to-head-only", action="store_true")
    parser.add_argument("--replay-dir", type=Path,
                        help="save each completed game JSONL; defaults beside the report")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.seed_count <= 0 or args.output.exists():
        parser.error("seed-count must be positive and output must not exist")
    report = evaluate_checkpoints(args.candidate, args.opponent,
                                  seeds=tuple(range(args.seed_start,
                                                    args.seed_start + args.seed_count)),
                                  device=args.device, max_actions=args.max_actions,
                                  archive_dir=args.output.parent / "failures",
                                  include_random=not args.head_to_head_only,
                                  replay_dir=(args.replay_dir or args.output.parent
                                              / f"{args.output.stem}-replays"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    summary = {"candidate_head_to_head_wins": report["head_to_head"]["candidate_outright_wins"],
               "games_per_comparison": args.seed_count * 2}
    if not args.head_to_head_only:
        summary.update(candidate_random_wins=report["random_candidate"]["model_outright_wins"],
                       opponent_random_wins=report["random_opponent"]["model_outright_wins"])
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
