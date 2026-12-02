"""Audit hypothetical economic shaping on saved human and model openings."""

import argparse
import json
from pathlib import Path

from tta.ai.reward_diagnostics import (corruption_penalty, describe, economic_components,
                                       potential_delta, settled_corruption)
from tta.engine.actions import action_from_data
from tta.engine.game import TTAGame


def snapshot(game: TTAGame, food_mode: str, science_weight: float) -> list[dict]:
    return [economic_components(next(player for player in game.observation(seat)["players"]
                                     if player["player_id"] == seat), food_mode=food_mode,
                                science_weight=science_weight)
            for seat in range(len(game.players))]


def summarize(name: str, seed: int, snapshots: list[list[dict]], actors: list[int],
              actions: list[dict], settlements: list[dict], scales: list[float],
              corruption_weights: tuple[float, float] = (.1, .1)) -> dict:
    steps = []
    for index, (before, after, actor, action) in enumerate(
            zip(snapshots, snapshots[1:], actors, actions)):
        changes = [{key: after[seat][key] - before[seat][key] for key in before[seat]}
                   for seat in range(len(before))]
        deltas = [potential_delta(sum(first.values()), sum(last.values()))
                  for first, last in zip(before, after)]
        penalty = corruption_penalty(settlements[index],
                                     ore_weight=corruption_weights[0],
                                     food_weight=corruption_weights[1])
        steps.append({"step": index + 1, "actor": actor, "action": action,
                      "settled_corruption": settlements[index],
                      "corruption_penalty": penalty,
                      "component_changes": changes,
                      "deltas": deltas,
                      "candidate_deltas": [value + (penalty if seat == actor else 0.)
                                           for seat, value in enumerate(deltas)]})
    seats = []
    for seat in range(len(snapshots[0])):
        deltas = [step["deltas"][seat] for step in steps]
        partial_returns = [sum(deltas[index:]) for index in range(len(deltas))]
        candidate_deltas = [step["candidate_deltas"][seat] for step in steps]
        candidate_partial_returns = [sum(candidate_deltas[index:])
                                     for index in range(len(candidate_deltas))]
        seats.append({"seat": seat, "initial": snapshots[0][seat], "final": snapshots[-1][seat],
                      "scales": [{"scale": scale,
                                  "step_rewards": describe([scale * value for value in deltas]),
                                  "partial_returns": describe([scale * value for value in partial_returns]),
                                  "candidate_step_rewards": describe(
                                      [scale * value for value in candidate_deltas]),
                                  "candidate_partial_returns": describe(
                                      [scale * value for value in candidate_partial_returns]),
                                  "absolute_sum_over_terminal_magnitude":
                                      scale * sum(abs(value) for value in deltas) / .5,
                                  "candidate_absolute_sum_over_terminal_magnitude":
                                      scale * sum(abs(value) for value in candidate_deltas) / .5}
                                 for scale in scales]})
    return {"source": name, "seed": seed, "actions": len(steps), "seats": seats,
            "negative_actor_steps": [step for step in steps if step["deltas"][step["actor"]] < -1e-9],
            "steps": steps}


def diagnose(dataset: Path, model_report: Path, scales: list[float],
             food_mode: str = "reserve", science_weight: float = 1.35,
             corruption_weights: tuple[float, float] = (.1, .1)) -> dict:
    if not scales or any(scale <= 0 for scale in scales):
        raise ValueError("scales must be positive")
    runs = []
    for path in sorted((dataset / "openings").glob("seed-*.jsonl")):
        seed = int(path.stem.removeprefix("seed-"))
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
        setup = [row for row in rows if row.get("type") in ("setup", "random_results")]
        moves = [row for row in rows if row.get("type") == "action"]
        snapshots, actors, settlements = [], [], []
        for count in range(len(moves) + 1):
            game = TTAGame.from_jsonl("\n".join(json.dumps(row) for row in setup + moves[:count]))
            snapshots.append(snapshot(game, food_mode, science_weight))
            if count < len(moves):
                actor = game.decision_player_ids()[0]
                actors.append(actor)
                next_game = TTAGame.from_jsonl("\n".join(json.dumps(row) for row in
                                                setup + moves[:count + 1]))
                before_player = game.observation(actor)["players"][actor]
                settlements.append(settled_corruption(game.phase, before_player, moves[count],
                                                       next_game.phase))
        runs.append(summarize("human", seed, snapshots, actors, moves, settlements, scales,
                              corruption_weights))
    report = json.loads(model_report.read_text(encoding="utf-8"))
    for run in report["runs"]:
        game = TTAGame(2, seed=run["seed"])
        snapshots, actors, actions, settlements = [snapshot(game, food_mode, science_weight)], [], [], []
        for row in run["opening"]["actions"]:
            actor = game.decision_player_ids()[0]
            action = action_from_data(row["action"])
            if actor != row["seat"] or action not in game.legal_actions(actor):
                raise ValueError("model opening action is not legal in reconstructed position")
            before_phase = game.phase
            before_player = game.observation(actor)["players"][actor]
            game.apply(actor, action)
            settlements.append(settled_corruption(before_phase, before_player,
                                                   row["action"], game.phase))
            snapshots.append(snapshot(game, food_mode, science_weight))
            actors.append(actor)
            actions.append(row["action"])
        runs.append(summarize(run["model"], run["seed"], snapshots, actors, actions,
                              settlements, scales, corruption_weights))
    return {"version": "economic_diagnostic_v5", "food_mode": food_mode, "gamma": 1,
            "weights": {"science_production": science_weight, "culture_production": .6,
                        "civil_actions": .8, "wonder_capital": .35, "ore_stock": .1,
                        "corruption_ore": corruption_weights[0],
                        "corruption_food": corruption_weights[1]},
            "limitations": ["Opening prefixes, not complete returns or GAE advantages",
                            "Different seeds and lengths; no causal policy ranking",
                            "Corruption penalty is an experimental extra reward, not potential-based shaping",
                            "Military, stockpiled science/culture and card options are not valued",
                            "Wonder capital is a generic cost-based proxy; card-specific abilities are incomplete",
                            "Food forecast assumes ordinary production; token limits, uprising and special effects may differ",
                            "Food timing and longer-term deficits require multi-step evaluation",
                            "Identical before/after model prefixes are correlated samples",
                            "Terminal potential must be zero for complete-episode shaping"],
            "runs": runs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--model-report", type=Path, required=True)
    parser.add_argument("--scales", nargs="+", type=float, default=[.01, .03, .1])
    parser.add_argument("--food-mode", choices=("reserve", "balance", "legacy"), default="reserve")
    parser.add_argument("--science-weight", type=float, default=1.35)
    parser.add_argument("--corruption-ore-weight", type=float, default=.1)
    parser.add_argument("--corruption-food-weight", type=float, default=.1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists")
    report = diagnose(args.dataset, args.model_report, args.scales, args.food_mode,
                      args.science_weight,
                      (args.corruption_ore_weight, args.corruption_food_weight))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"saved {len(report['runs'])} trajectory audits to {args.output}")


if __name__ == "__main__":
    main()
