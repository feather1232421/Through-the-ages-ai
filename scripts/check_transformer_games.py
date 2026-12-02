"""Run seeded, untrained Transformer games to audit inference coverage.

Run from the repository root: python -m scripts.check_transformer_games
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

from battle import run_battle
from scripts.check_training_vocabulary import _decisions
from tta.agents.base import Observation
from tta.agents.transformer_agent import TransformerAgent
from tta.ai.tensorization import DecisionTensorizer
from tta.ai.transformer import ActionConditionedTransformer
from tta.engine.actions import Action


class MeasuredTransformerAgent(TransformerAgent):
    def __init__(self, player_id: int, tensorizer: DecisionTensorizer,
                 model: ActionConditionedTransformer, seed: int) -> None:
        super().__init__(player_id, tensorizer, model, seed=seed)
        self.max_legal_actions = 0

    def decide(self, observation: Observation,
               legal_actions: tuple[Action, ...]) -> Action:
        self.max_legal_actions = max(self.max_legal_actions, len(legal_actions))
        return super().decide(observation, legal_actions)


def check_games(player_counts: tuple[int, ...], train_seeds: tuple[int, ...],
                eval_seeds: tuple[int, ...], *, model_seed: int = 17,
                max_actions: int = 3000, archive_dir: Path = Path("runs/analysis/transformer-failures")) -> dict:
    if not player_counts or any(count not in (2, 3, 4) for count in player_counts):
        raise ValueError("player counts must be 2, 3 or 4")
    if not train_seeds or not eval_seeds or set(train_seeds) & set(eval_seeds):
        raise ValueError("training and evaluation seeds must be nonempty and disjoint")
    if max_actions <= 0:
        raise ValueError("max_actions must be positive")

    torch.set_num_threads(1)
    torch.manual_seed(model_seed)
    training = [decision for count in player_counts for seed in train_seeds
                for _, _, _, decision in _decisions(count, seed)]
    tensorizer = DecisionTensorizer(training)
    model = ActionConditionedTransformer(
        **tensorizer.model_kwargs, width=32, heads=4, layers=1,
    ).eval()
    runs = []
    for player_count in player_counts:
        for seed in eval_seeds:
            agents = [MeasuredTransformerAgent(player_id, tensorizer, model,
                                                seed=seed * 100 + player_id)
                      for player_id in range(player_count)]
            failure: dict = {}

            def save_failure(match):
                archive = archive_dir / f"players-{player_count}-seed-{seed}.jsonl"
                archive.parent.mkdir(parents=True, exist_ok=True)
                archive.write_text(match.game.to_jsonl(), encoding="utf-8")
                failure.update({"phase": match.game.phase,
                                "actions": len(match.game.action_history),
                                "player_id": match.game.decision_player_ids()[0],
                                "archive": str(archive)})

            try:
                result = run_battle(agents, seed=seed, max_actions=max_actions,
                                    on_failure=save_failure)
                if not result.completed:
                    save_failure(result.match)
                row = {"players": player_count, "seed": seed,
                       "status": "completed" if result.completed else "action_limit",
                       "actions": result.actions,
                       "seconds": round(result.elapsed_seconds, 2),
                       "phase_counts": result.phase_counts}
                if failure:
                    row.update(failure)
            except Exception as error:
                row = {"players": player_count, "seed": seed, "status": "error",
                       "error": f"{type(error).__name__}: {error}", **failure}
            row["max_legal_actions"] = max(agent.max_legal_actions for agent in agents)
            runs.append(row)
            print(f"{player_count}p seed {seed}: {row['status']} after "
                  f"{row.get('actions', 0)} actions" +
                  (f" ({row['error']})" if "error" in row else ""), flush=True)
    return {"train_seeds": train_seeds, "eval_seeds": eval_seeds,
            "player_counts": player_counts, "model_seed": model_seed,
            "agent_seed_formula": "game_seed * 100 + player_id",
            "training_decisions": len(training),
            "vocabulary_sizes": {name: len(entries)
                                 for name, entries in tensorizer.vocabulary().items()},
            "runs": runs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--players", type=int, nargs="+", default=(2, 3, 4))
    parser.add_argument("--train-seeds", type=int, nargs="+", default=tuple(range(5)))
    parser.add_argument("--eval-seeds", type=int, nargs="+", default=tuple(range(12, 17)))
    parser.add_argument("--model-seed", type=int, default=17)
    parser.add_argument("--max-actions", type=int, default=3000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = check_games(tuple(args.players), tuple(args.train_seeds),
                         tuple(args.eval_seeds), model_seed=args.model_seed,
                         max_actions=args.max_actions)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    if any(run["status"] != "completed" for run in report["runs"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
