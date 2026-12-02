"""Compare development opportunities and unspent resources in complete games."""

import argparse
import json
from pathlib import Path

import torch

from tta.agents.random_agent import RandomAgent
from tta.ai.lite_train import load_checkpoint, play_selfplay
from tta.engine.actions import (Build, BuildWonder, EndTurn, IncreasePopulation,
                                PlayBuildActionCard, PlayPopulationActionCard,
                                PlayUpgradeActionCard, PlayWonderActionCard, Upgrade)
from tta.engine.game import TTAGame


CONSTRUCTION_ACTIONS = (Build, Upgrade, BuildWonder, PlayBuildActionCard,
                        PlayUpgradeActionCard, PlayWonderActionCard)
POPULATION_ACTIONS = (IncreasePopulation, PlayPopulationActionCard)


def decision_entry(game: TTAGame, actor: int, action, legal_actions: tuple) -> dict | None:
    if not isinstance(action, EndTurn) or game.phase != "civil_action":
        return None
    player = game.observation(actor)["players"][actor]
    construction_options = {type(candidate).__name__ for candidate in legal_actions
                            if isinstance(candidate, CONSTRUCTION_ACTIONS)
                            and not (isinstance(candidate, BuildWonder)
                                     and candidate.target_player_id is not None)}
    population_options = {type(candidate).__name__ for candidate in legal_actions
                          if isinstance(candidate, POPULATION_ACTIONS)}
    return {"step": len(game.action_history) + 1, "seat": actor,
            "age": game.current_age,
            "ore": player["ore"], "food": player["food"],
            "corruption": player["corruption"],
            "construction_options": sorted(construction_options),
            "population_options": sorted(population_options)}


def summarize_game(source: str, seed: int, game: TTAGame, entries: list[dict],
                   development_decisions: int, development_chosen: int) -> dict:
    if game.phase != "game_over":
        raise RuntimeError(f"{source} seed {seed} did not reach game over")
    return {"source": source, "seed": seed, "actions": len(game.action_history),
            "scores": [player.culture for player in game.players],
            "development_decisions": development_decisions,
            "development_chosen": development_chosen,
            "end_turns": len(entries),
            "end_turn_with_construction_option": sum(
                bool(entry["construction_options"]) for entry in entries),
            "end_turn_with_population_option": sum(
                bool(entry["population_options"]) for entry in entries),
            "end_turn_with_ore_at_least_4_and_construction_option": sum(
                entry["ore"] >= 4 and bool(entry["construction_options"])
                for entry in entries),
            "end_turn_with_corruption_and_option": sum(
                entry["corruption"] > 0 and bool(entry["construction_options"]
                                                 or entry["population_options"])
                for entry in entries),
            "ore_at_end_turn": {"sum": sum(entry["ore"] for entry in entries),
                                "max": max((entry["ore"] for entry in entries), default=0)},
            "food_at_end_turn": {"sum": sum(entry["food"] for entry in entries),
                                 "max": max((entry["food"] for entry in entries), default=0)},
            "end_turn_details": entries}


def audit_random(seed: int, *, max_actions: int) -> dict:
    game = TTAGame(2, seed=seed)
    agents = [RandomAgent(seed * 2 + seat + 1) for seat in range(2)]
    entries = []
    development_decisions = development_chosen = 0
    while game.phase != "game_over" and len(game.action_history) < max_actions:
        actor = game.decision_player_ids()[0]
        legal_actions = game.legal_actions(actor)
        action = agents[actor].decide({}, legal_actions)
        if game.phase == "civil_action" and any(
                isinstance(candidate, CONSTRUCTION_ACTIONS + POPULATION_ACTIONS)
                for candidate in legal_actions):
            development_decisions += 1
            development_chosen += isinstance(action, CONSTRUCTION_ACTIONS + POPULATION_ACTIONS)
        entry = decision_entry(game, actor, action, legal_actions)
        if entry is not None:
            entries.append(entry)
        game.apply(actor, action)
    return summarize_game("random", seed, game, entries,
                          development_decisions, development_chosen)


def audit_model(model, tensorizer, seed: int, *, max_actions: int) -> dict:
    samples, game_report = play_selfplay(model, tensorizer, seed=seed,
                                         max_actions=max_actions)
    game = TTAGame(2, seed=seed)
    entries = []
    development_decisions = development_chosen = 0
    for sample in samples:
        actor = game.decision_player_ids()[0]
        action = sample.decision.actions[sample.action_index]
        legal_actions = game.legal_actions(actor)
        if actor != sample.player_id or action not in legal_actions:
            raise ValueError("sampled action differs from reconstructed legal decision")
        if game.phase == "civil_action" and any(
                isinstance(candidate, CONSTRUCTION_ACTIONS + POPULATION_ACTIONS)
                for candidate in legal_actions):
            development_decisions += 1
            development_chosen += isinstance(action, CONSTRUCTION_ACTIONS + POPULATION_ACTIONS)
        entry = decision_entry(game, actor, action, legal_actions)
        if entry is not None:
            entries.append(entry)
        game.apply(actor, action)
    if len(samples) != game_report["actions"]:
        raise ValueError("sample count differs from model game report")
    summary = summarize_game("model", seed, game, entries,
                             development_decisions, development_chosen)
    if summary["scores"] != game_report["scores"]:
        raise ValueError("reconstructed scores differ from model game report")
    return summary


def diagnose_spending(checkpoint: Path, seeds: tuple[int, ...], *,
                      max_actions: int = 3000) -> dict:
    if not seeds or len(set(seeds)) != len(seeds) or max_actions <= 0:
        raise ValueError("distinct seeds and positive action limit are required")
    torch.set_num_threads(1)
    model, tensorizer, _, _, _ = load_checkpoint(checkpoint, learning_rate=.0001,
                                                 device="cpu")
    runs = []
    for seed in seeds:
        runs.extend((audit_random(seed, max_actions=max_actions),
                     audit_model(model, tensorizer, seed, max_actions=max_actions)))
        print(f"seed {seed}: Random and model complete", flush=True)
    return {"version": "spending_diagnostic_v1", "checkpoint": str(checkpoint),
            "seeds": list(seeds), "max_actions": max_actions,
            "limitations": ["Legal development alternatives are not necessarily good investments",
                            "Random and model trajectories diverge after actions",
                            "Construction options can cost no ore or use food; legality is not quality",
                            "Ore threshold 4 is a probe, not an optimal savings target",
                            "Only two-seat games and ordinary civil-action end turns"],
            "runs": runs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--seeds", nargs="+", type=int, required=True)
    parser.add_argument("--max-actions", type=int, default=3000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists")
    report = diagnose_spending(args.checkpoint, tuple(args.seeds),
                               max_actions=args.max_actions)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"saved {len(report['runs'])} game audits to {args.output}")


if __name__ == "__main__":
    main()
