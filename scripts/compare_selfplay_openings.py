"""Compare sampled self-play openings before and after imitation training."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import torch

from tta.ai.lite_train import load_checkpoint, play_selfplay
from tta.engine.actions import action_to_data


def opening_summary(samples: list, *, opening_actions: int) -> dict:
    opening = samples[:opening_actions]
    actions = [action_to_data(item.decision.actions[item.action_index])
               for item in opening]
    counts = Counter(action["type"] for action in actions)
    last = opening[-1]
    state = last.decision.state
    player_count = state["public"]["player_count"]
    players = {}
    for player in state["players"]["players"]:
        seat = (last.player_id + player["offset"]) % player_count
        workers = {item["card"]["card_id"]: item["workers"]
                   for item in player["technologies"]}
        players[str(seat)] = {
            "worker_pool": player["banks"]["worker_pool"],
            "yellow_bank": player["banks"]["yellow_bank"],
            "food": player["resources"]["food"],
            "ore": player["resources"]["ore"],
            "food_production": player["production"]["food_production"],
            "ore_production": player["production"]["ore_production"],
            "corruption": player["upkeep"]["corruption"],
            "agriculture_workers": workers.get("agriculture", 0),
            "bronze_workers": workers.get("bronze", 0),
        }
    return {"actions_observed": len(opening), "action_counts": dict(sorted(counts.items())),
            "players_before_last_action": players,
            "actions": [{"seat": item.player_id, "action": action}
                        for item, action in zip(opening, actions)]}


def compare_openings(before_path: Path, after_path: Path, *, seeds: tuple[int, ...],
                     opening_actions: int = 40, max_actions: int = 3000,
                     device: str = "cpu", archive_dir: Path | None = None) -> dict:
    if not seeds or len(set(seeds)) != len(seeds) or min(opening_actions, max_actions) <= 0:
        raise ValueError("distinct seeds and positive action limits required")
    torch.set_num_threads(1)
    models = {}
    vocabulary = None
    numeric_mode = None
    for name, path in (("before", before_path), ("after", after_path)):
        model, tensorizer, _, _, _ = load_checkpoint(path, learning_rate=0.0001,
                                                     device=device)
        if vocabulary is not None and (vocabulary != tensorizer.vocabulary()
                                       or numeric_mode != tensorizer.numeric_mode):
            raise ValueError("checkpoint input schemas differ")
        vocabulary = tensorizer.vocabulary()
        numeric_mode = tensorizer.numeric_mode
        models[name] = (model, tensorizer)
    runs = []
    for seed in seeds:
        for name, (model, tensorizer) in models.items():
            samples, game_report = play_selfplay(
                model, tensorizer, seed=seed, max_actions=max_actions,
                archive_dir=archive_dir)
            runs.append({"seed": seed, "model": name,
                         "game": game_report,
                         "opening": opening_summary(samples, opening_actions=opening_actions)})
            print(f"seed {seed} {name}: {game_report['actions']} actions", flush=True)
    return {"before_checkpoint": str(before_path), "after_checkpoint": str(after_path),
            "seeds": list(seeds), "opening_actions": opening_actions,
            "max_actions": max_actions, "numeric_mode": numeric_mode, "runs": runs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--seed-start", type=int, default=6000000)
    parser.add_argument("--seed-count", type=int, default=3)
    parser.add_argument("--opening-actions", type=int, default=40)
    parser.add_argument("--max-actions", type=int, default=3000)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.seed_count <= 0 or args.output.exists():
        parser.error("seed-count must be positive and output must not exist")
    report = compare_openings(
        args.before, args.after,
        seeds=tuple(range(args.seed_start, args.seed_start + args.seed_count)),
        opening_actions=args.opening_actions, max_actions=args.max_actions,
        device=args.device, archive_dir=args.output.parent / "failures")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"saved {args.output}")


if __name__ == "__main__":
    main()
