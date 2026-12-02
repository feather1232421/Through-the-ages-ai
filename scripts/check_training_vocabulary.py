"""Fit a decision vocabulary and check every step of held-out Random games.

Run from the repository root: python -m scripts.check_training_vocabulary
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from tta.agents.random_agent import RandomAgent
from tta.ai.tensorization import DecisionTensorizer, EncodedDecision, encode_decision
from tta.engine.game import TTAGame


def _decisions(player_count: int, seed: int):
    game = TTAGame(player_count, seed=seed)
    agents = [RandomAgent(seed * player_count + player_id + 1)
              for player_id in range(player_count)]
    step = 0
    while game.phase != "game_over":
        if step >= 20_000:
            raise RuntimeError(f"action limit: {player_count} players, seed {seed}")
        player_id = game.decision_player_ids()[0]
        legal_actions = game.legal_actions(player_id)
        decision = encode_decision(game.observation(player_id), player_id, legal_actions)
        yield step, game.phase, player_id, decision
        game.apply(player_id, agents[player_id].decide({}, legal_actions))
        step += 1


def check_vocabulary(player_counts: tuple[int, ...], train_seeds: tuple[int, ...],
                     eval_seeds: tuple[int, ...]) -> dict:
    if not player_counts or any(count not in (2, 3, 4) for count in player_counts):
        raise ValueError("player counts must be 2, 3 or 4")
    if not train_seeds or not eval_seeds or set(train_seeds) & set(eval_seeds):
        raise ValueError("training and evaluation seeds must be nonempty and disjoint")

    training: list[EncodedDecision] = []
    for player_count in player_counts:
        for seed in train_seeds:
            training.extend(decision for _, _, _, decision in _decisions(player_count, seed))
    tensorizer = DecisionTensorizer(training)

    error_counts: Counter[str] = Counter()
    first_failures: list[dict] = []
    runs = []
    for player_count in player_counts:
        for seed in eval_seeds:
            decisions = 0
            failures = 0
            max_legal_actions = 0
            for step, phase, player_id, decision in _decisions(player_count, seed):
                decisions += 1
                max_legal_actions = max(max_legal_actions, len(decision.actions))
                try:
                    tensorizer.transform([decision])
                except KeyError as error:
                    failures += 1
                    message = str(error)
                    error_counts[message] += 1
                    if len(first_failures) < 20:
                        first_failures.append({"players": player_count, "seed": seed,
                                               "step": step, "phase": phase,
                                               "player_id": player_id, "error": message})
            runs.append({"players": player_count, "seed": seed,
                         "decisions": decisions, "failures": failures,
                         "max_legal_actions": max_legal_actions})
    return {"train_seeds": train_seeds, "eval_seeds": eval_seeds,
            "player_counts": player_counts, "training_decisions": len(training),
            "vocabulary_sizes": {name: len(entries)
                                 for name, entries in tensorizer.vocabulary().items()},
            "evaluation_decisions": sum(run["decisions"] for run in runs),
            "failures": sum(run["failures"] for run in runs),
            "error_counts": dict(error_counts.most_common()),
            "first_failures": first_failures, "runs": runs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--players", type=int, nargs="+", default=(2, 3, 4))
    parser.add_argument("--train-seeds", type=int, nargs="+", default=tuple(range(5)))
    parser.add_argument("--eval-seeds", type=int, nargs="+", default=(5, 6, 7))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = check_vocabulary(tuple(args.players), tuple(args.train_seeds),
                              tuple(args.eval_seeds))
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    if report["failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
