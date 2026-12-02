"""Audit realized ordinary-turn resource income without changing training."""

import argparse
import json
from pathlib import Path

import torch

from tta.agents.random_agent import RandomAgent
from tta.ai.income_reward import OrdinaryIncomeRecorder, income_reward
from tta.ai.lite_train import load_checkpoint, play_selfplay
from tta.engine.game import TTAGame


def audit_game(seed: int, *, source: str, sampled_actions: list | None = None,
               max_actions: int = 3000) -> dict:
    game = TTAGame(2, seed=seed)
    agents = [RandomAgent(seed * 2 + seat + 1) for seat in range(2)]
    recorder = OrdinaryIncomeRecorder(game)
    turns = []
    excluded_event_credits = {resource: 0 for resource in ("food", "ore")}
    action_index = 0
    while game.phase != "game_over" and action_index < max_actions:
        actor = game.decision_player_ids()[0]
        legal_actions = game.legal_actions(actor)
        action = (sampled_actions[action_index] if sampled_actions is not None
                  else agents[actor].decide({}, legal_actions))
        if action not in legal_actions:
            raise ValueError(f"{source} seed {seed} action {action_index} is not legal")
        phase = game.phase
        age = game.current_age
        science_before = game.players[actor].science
        recorder.begin_step()
        game.apply(actor, action)
        income = recorder.settled_income(actor, action, phase, science_before)
        if income is not None:
            turns.append({"step": action_index + 1, "seat": actor, "age": age,
                          **income})
            recorder.credits[actor] = {"food": 0, "ore": 0}
        for player_credits in recorder.credits:
            for resource in excluded_event_credits:
                excluded_event_credits[resource] += player_credits[resource]
        action_index += 1
    if game.phase != "game_over":
        raise RuntimeError(f"{source} seed {seed} hit action limit {max_actions}")
    if sampled_actions is not None and action_index != len(sampled_actions):
        raise ValueError("sample count differs from replayed game")
    totals = [{resource: sum(turn[resource] for turn in turns if turn["seat"] == seat)
               for resource in ("food", "ore", "science")} for seat in range(2)]
    return {"source": source, "seed": seed, "actions": action_index,
            "scores": [player.culture for player in game.players],
            "turns": turns, "totals": totals,
            "excluded_event_credits": excluded_event_credits}


def diagnose_income(seeds: tuple[int, ...], checkpoints: tuple[Path, ...], *,
                    device: str = "cpu", max_actions: int = 3000,
                    unit_scales: tuple[float, ...] = (.001, .003, .01)) -> dict:
    if not seeds or len(set(seeds)) != len(seeds) or any(type(seed) is not int for seed in seeds):
        raise ValueError("distinct integer seeds are required")
    if not unit_scales or any(scale <= 0 for scale in unit_scales) or max_actions <= 0:
        raise ValueError("positive scales and action limit are required")
    torch.set_num_threads(1)
    runs = []
    for seed in seeds:
        runs.append(audit_game(seed, source="random", max_actions=max_actions))
    for checkpoint in checkpoints:
        model, tensorizer, _, _, _ = load_checkpoint(
            checkpoint, learning_rate=.0001, device=device)
        for seed in seeds:
            samples, game_report = play_selfplay(
                model, tensorizer, seed=seed, max_actions=max_actions)
            actions = [sample.decision.actions[sample.action_index] for sample in samples]
            run = audit_game(seed, source=str(checkpoint), sampled_actions=actions,
                             max_actions=max_actions)
            if run["scores"] != game_report["scores"]:
                raise ValueError("replayed scores differ from sampled game")
            runs.append(run)
    for run in runs:
        run["equal_unit_scale_probe"] = {
            str(scale): [round(scale * sum(total.values()), 6)
                         for total in run["totals"]] for scale in unit_scales}
        run["income_v1_scale_probe"] = {
            str(scale): [round(sum(income_reward(turn, age=turn["age"], scale=scale)
                                   for turn in run["turns"] if turn["seat"] == seat), 6)
                         for seat in range(2)] for scale in unit_scales}
    return {"version": "income_reward_diagnostic_v1", "seeds": list(seeds),
            "checkpoints": [str(path) for path in checkpoints],
            "unit_scales": list(unit_scales),
            "limitations": ["Only realized ordinary-turn food/ore production and science gain",
                            "Food needed for consumption is still credited; stock changes are not used",
                            "Production from events and resource action cards is excluded",
                            "Equal per-unit weights are scale probes, not reward recommendations",
                            "No PPO update or model input uses this report"],
            "runs": runs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", nargs="+", type=int, required=True)
    parser.add_argument("--checkpoint", action="append", type=Path, default=[])
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--max-actions", type=int, default=3000)
    parser.add_argument("--unit-scales", nargs="+", type=float,
                        default=(.001, .003, .01))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists")
    report = diagnose_income(tuple(args.seeds), tuple(args.checkpoint),
                             device=args.device, max_actions=args.max_actions,
                             unit_scales=tuple(args.unit_scales))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"saved {len(report['runs'])} income audits to {args.output}")


if __name__ == "__main__":
    main()
