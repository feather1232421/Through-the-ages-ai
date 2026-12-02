"""Run repeatable 2–4 agent battles with every agent occupying every seat.

Agents are checkpoint paths, ``rule``, ``rule-dynamic`` or ``random``. For example::

    python -m scripts.battle_agents --agent first.pt --agent second.pt \
        --seed-start 7908000 --seed-count 64 --output runs/battles/battle.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

from battle import run_battle
from tta.agents import RandomAgent, RuleAgent
from tta.agents.transformer_agent import TransformerAgent
from tta.ai.lite_train import load_checkpoint


def identities_by_seat(count: int, rotation: int) -> list[int]:
    """A cyclic seat assignment that gives each identity every seat once."""
    if count not in (2, 3, 4) or not 0 <= rotation < count:
        raise ValueError("battle requires 2–4 agents and a valid rotation")
    return [(seat - rotation) % count for seat in range(count)]


def battle_agents(agent_specs: list[str], *, seeds: list[int], device: str = "cpu",
                  max_actions: int = 3000, replay_dir: Path | None = None,
                  failure_dir: Path | None = None) -> dict:
    if len(agent_specs) not in (2, 3, 4):
        raise ValueError("battle requires 2–4 agents")
    if not seeds or len(seeds) != len(set(seeds)):
        raise ValueError("seeds must be distinct and nonempty")
    if max_actions <= 0:
        raise ValueError("max_actions must be positive")
    torch.set_num_threads(1)
    loaded = []
    for spec in agent_specs:
        if spec.lower() in {"random", "rule", "rule-dynamic"}:
            loaded.append(None)
        else:
            model, tensorizer, _, _, _ = load_checkpoint(
                Path(spec), learning_rate=0.0001, device=device)
            loaded.append((model, tensorizer))
    runs = []
    count = len(agent_specs)
    for seed in seeds:
        for rotation in range(count):
            assignment = identities_by_seat(count, rotation)
            agents = []
            for seat, identity in enumerate(assignment):
                agent_seed = seed * 100 + identity
                checkpoint = loaded[identity]
                if checkpoint is None:
                    spec = agent_specs[identity].lower()
                    if spec == "random":
                        agents.append(RandomAgent(agent_seed))
                    else:
                        agents.append(RuleAgent(agent_seed, dynamic_economy=spec == "rule-dynamic"))
                else:
                    agents.append(TransformerAgent(seat, checkpoint[1], checkpoint[0], seed=agent_seed))
            label = f"seed-{seed}-rotation-{rotation}"
            replay = replay_dir / f"{label}.jsonl" if replay_dir is not None else None

            def save_failure(match):
                if failure_dir is None:
                    return
                failure_dir.mkdir(parents=True, exist_ok=True)
                path = failure_dir / f"{label}.jsonl"
                if path.exists():
                    raise FileExistsError(path)
                path.write_text(match.game.to_jsonl(), encoding="utf-8")

            result = run_battle(agents, seed=seed, max_actions=max_actions,
                                on_failure=save_failure, record_path=replay)
            if not result.completed:
                save_failure(result.match)
                raise RuntimeError(f"{label} hit action limit {max_actions}")
            winners = [row["player_id"] for row in result.match.game.final_standings()
                       if row["rank"] == 1]
            runs.append({"seed": seed, "rotation": rotation,
                         "identity_by_seat": assignment, "winner_seats": winners,
                         "scores": [player.culture for player in result.match.game.players],
                         "actions": result.actions, "seconds": result.elapsed_seconds,
                         "replay": str(replay) if replay is not None else None})
    summary = []
    for identity, spec in enumerate(agent_specs):
        seats = [run["identity_by_seat"].index(identity) for run in runs]
        scores = [run["scores"][seat] for run, seat in zip(runs, seats)]
        wins = sum(run["winner_seats"] == [seat] for run, seat in zip(runs, seats))
        ties = sum(seat in run["winner_seats"] and len(run["winner_seats"]) > 1
                   for run, seat in zip(runs, seats))
        summary.append({"identity": identity, "agent": spec, "wins": wins,
                        "ties": ties, "losses": len(runs) - wins - ties,
                        "score_rate": sum(
                            1 / len(run["winner_seats"])
                            if seat in run["winner_seats"] else 0
                            for run, seat in zip(runs, seats)) / len(runs),
                        "mean_culture": sum(scores) / len(scores)})
    return {"agents": agent_specs, "seeds": seeds, "players": count,
            "games": len(runs), "runs": runs, "summary": summary}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", action="append", required=True,
                        help="checkpoint path, 'rule', 'rule-dynamic' or 'random'; repeat 2–4 times in identity order")
    seed_group = parser.add_mutually_exclusive_group(required=True)
    seed_group.add_argument("--seed", type=int, action="append",
                            help="one seed; repeat to select specific seeds")
    seed_group.add_argument("--seed-start", type=int,
                            help="first seed of a consecutive range")
    parser.add_argument("--seed-count", type=int, default=1,
                        help="number of seeds when --seed-start is set")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--max-actions", type=int, default=3000)
    parser.add_argument("--replay-dir", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if len(args.agent) not in (2, 3, 4) or args.seed_count <= 0 or args.output.exists():
        parser.error("provide 2–4 agents, positive seed count, and a new output path")
    if args.seed is not None and args.seed_count != 1:
        parser.error("--seed-count only applies to --seed-start")
    seeds = args.seed if args.seed is not None else list(
        range(args.seed_start, args.seed_start + args.seed_count))
    report = battle_agents(args.agent, seeds=seeds, device=args.device,
                           max_actions=args.max_actions,
                           replay_dir=args.replay_dir or args.output.parent /
                           f"{args.output.stem}-replays",
                           failure_dir=args.output.parent / "failures")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(json.dumps({"games": report["games"], "summary": report["summary"]},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
