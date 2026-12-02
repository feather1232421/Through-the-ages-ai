"""Audit economic potentials across complete two-seat Random games."""

import argparse
import json
from pathlib import Path

from scripts.diagnose_rewards import settled_corruption, snapshot, summarize
from tta.agents.random_agent import RandomAgent
from tta.engine.actions import action_to_data
from tta.engine.game import TTAGame


def diagnose_random_games(seeds: tuple[int, ...], scales: tuple[float, ...], *,
                          max_actions: int = 3000, science_weight: float = 1.35,
                          corruption_weights: tuple[float, float] = (.1, .1)) -> dict:
    if not seeds or len(set(seeds)) != len(seeds) or any(type(seed) is not int for seed in seeds):
        raise ValueError("distinct integer seeds are required")
    if not scales or any(scale <= 0 for scale in scales) or max_actions <= 0:
        raise ValueError("positive scales and action limit are required")
    runs = []
    for seed in seeds:
        game = TTAGame(2, seed=seed)
        agents = [RandomAgent(seed * 2 + seat + 1) for seat in range(2)]
        snapshots = [snapshot(game, "reserve", science_weight)]
        actors, actions, settlements, completions = [], [], [], []
        while game.phase != "game_over" and len(actions) < max_actions:
            actor = game.decision_player_ids()[0]
            action = agents[actor].decide({}, game.legal_actions(actor))
            before_phase = game.phase
            before_player = game.observation(actor)["players"][actor]
            before_wonders = [len(player.completed_wonders) for player in game.players]
            action_data = action_to_data(action)
            game.apply(actor, action)
            actors.append(actor)
            actions.append(action_data)
            settlements.append(settled_corruption(before_phase, before_player,
                                                   action_data, game.phase))
            snapshots.append(snapshot(game, "reserve", science_weight))
            for seat, previous in enumerate(before_wonders):
                if len(game.players[seat].completed_wonders) > previous:
                    wonder_instance = game.players[seat].completed_wonders[-1]
                    completions.append({"step": len(actions), "seat": seat,
                                        "card_id": game.cards[wonder_instance].card.id,
                                        "capital_change": (snapshots[-1][seat]["wonder_capital"] -
                                                           snapshots[-2][seat]["wonder_capital"])})
        if game.phase != "game_over":
            raise RuntimeError(f"seed {seed} hit action limit {max_actions}")
        summary = summarize("random", seed, snapshots, actors, actions, settlements,
                            list(scales), corruption_weights)
        standings = game.final_standings()
        winners = {row["player_id"] for row in standings if row["rank"] == 1}
        summary["scores"] = [player.culture for player in game.players]
        summary["terminal_rewards"] = [(1 / len(winners) if seat in winners else 0) - .5
                                       for seat in range(2)]
        summary["terminal_correction"] = [-sum(seat.values()) for seat in snapshots[-1]]
        summary["completed_wonders"] = completions
        summary["corruption_paid"] = {
            resource: sum(step["settled_corruption"][resource] for step in summary["steps"])
            for resource in ("ore", "food")}
        summary["unpriced_corruption_steps"] = [
            step["step"] for step in summary["steps"]
            if any(step["settled_corruption"].values())
            and step["deltas"][step["actor"]] >= 0]
        summary["corrected_shaping_total"] = [
            sum(step["deltas"][seat] for step in summary["steps"])
            + summary["terminal_correction"][seat] for seat in range(2)]
        summary["corruption_penalty_total"] = [
            sum(step["corruption_penalty"] for step in summary["steps"]
                if step["actor"] == seat) for seat in range(2)]
        summary["candidate_corrected_total"] = [
            summary["corrected_shaping_total"][seat]
            + summary["corruption_penalty_total"][seat] for seat in range(2)]
        runs.append(summary)
    return {"version": "economic_full_game_diagnostic_v2", "seeds": list(seeds),
            "scales": list(scales), "science_weight": science_weight,
            "corruption_weights": {"ore": corruption_weights[0],
                                   "food": corruption_weights[1]},
            "limitations": ["Random games only; no policy-strength conclusions",
                            "Candidate corruption penalty is not potential-based and may overlap stock value",
                            "Terminal correction must be applied to potential shaping in training",
                            "No GAE or policy updates are performed"],
            "runs": runs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", nargs="+", type=int, required=True)
    parser.add_argument("--scales", nargs="+", type=float, default=[.01, .03, .1])
    parser.add_argument("--max-actions", type=int, default=3000)
    parser.add_argument("--science-weight", type=float, default=1.35)
    parser.add_argument("--corruption-ore-weight", type=float, default=.1)
    parser.add_argument("--corruption-food-weight", type=float, default=.1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists")
    report = diagnose_random_games(tuple(args.seeds), tuple(args.scales),
                                   max_actions=args.max_actions,
                                   science_weight=args.science_weight,
                                   corruption_weights=(args.corruption_ore_weight,
                                                       args.corruption_food_weight))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"saved {len(report['runs'])} complete-game audits to {args.output}")


if __name__ == "__main__":
    main()
