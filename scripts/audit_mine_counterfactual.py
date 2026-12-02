"""Compare an observed move with building a mine from the same replay position.

This is a paired rollout diagnostic, not a causal estimate of training gradients.
Both branches start from the identical hidden game state and use the same policy
checkpoints and fresh policy sampling seeds after the fork.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import sys

import torch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from tta.agents.transformer_agent import TransformerAgent
from tta.ai.lite_train import load_checkpoint
from tta.engine.actions import Build, action_from_data, action_to_data
from tta.engine.game import TTAGame


def replay_positions(path: Path, *, seat: int, max_index: int = 80):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    setup = [row for row in rows if row.get("type") != "action"]
    moves = [row for row in rows if row.get("type") == "action"]
    game = TTAGame.from_jsonl("\n".join(json.dumps(row) for row in setup))
    candidates = []
    for index, row in enumerate(moves):
        actor = row["player_id"]
        original = action_from_data({**row, "type": row["action"]})
        if index < max_index and actor == seat:
            alternatives = [action for action in game.legal_actions(actor)
                            if isinstance(action, Build)
                            and game.players[actor].technologies[action.technology_id]
                            .card.kind.value == "mine" and action != original]
            if alternatives:
                candidates.append((index, deepcopy(game), original, alternatives))
        game.apply(actor, original)
    if game.phase != "game_over":
        raise ValueError("replay did not reach game over")
    return candidates, [game.observation(seat)["players"][seat]["ore_production"]
                        for seat in range(2)]


def rollout(game: TTAGame, first_action, *, models, seat_seeds: tuple[int, int],
            max_actions: int = 3000) -> dict:
    # The archived future random-result overrides are valid only for the
    # historical action sequence. Branches may change the event pool.
    game._forced_refill_order = None
    game._forced_military_refills = {}
    game._forced_event_promotions = {}
    game.apply(game.decision_player_ids()[0], first_action)
    agents = [TransformerAgent(seat, models[seat][1], models[seat][0],
                               seed=seat_seeds[seat]) for seat in range(2)]
    while game.phase != "game_over" and len(game.action_history) < max_actions:
        actor = game.decision_player_ids()[0]
        action = agents[actor].decide(game.observation(actor), game.legal_actions(actor))
        game.apply(actor, action)
    if game.phase != "game_over":
        raise RuntimeError("rollout hit action limit")
    winners = [row["player_id"] for row in game.final_standings() if row["rank"] == 1]
    return {"scores": [player.culture for player in game.players],
            "ore_production": [game.observation(seat)["players"][seat]["ore_production"]
                               for seat in range(2)],
            "winner_seats": winners, "actions": len(game.action_history)}


def audit(report_path: Path, *, run_index: int, action_index: int | None,
          rollouts: int, seed_start: int, max_index: int = 80) -> dict:
    if rollouts < 1:
        raise ValueError("rollouts must be positive")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    run = report["head_to_head"]["runs"][run_index]
    candidate_seat = run["candidate_seat"]
    replay = Path(run["replay"])
    candidates, original_final_ore = replay_positions(
        replay, seat=candidate_seat, max_index=max_index)
    if action_index is None:
        if original_final_ore[candidate_seat] > 2:
            raise ValueError("candidate final ore production exceeds 2; choose another run")
        if not candidates:
            raise ValueError("no legal mine-build alternative in search window")
        index, position, original, alternatives = candidates[0]
    else:
        matches = [item for item in candidates if item[0] == action_index]
        if not matches:
            raise ValueError("requested index is not a candidate position")
        index, position, original, alternatives = matches[0]
    mine_action = next((action for action in alternatives
                        if action.technology_id == "bronze"), alternatives[0])
    torch.set_num_threads(1)
    paths = [Path(report["candidate_checkpoint"]), Path(report["opponent_checkpoint"])]
    loaded = [load_checkpoint(path, learning_rate=.0001, device="cpu")[:2]
              for path in paths]
    models = [loaded[0] if seat == candidate_seat else loaded[1] for seat in range(2)]
    pairs = []
    for offset in range(rollouts):
        seeds = (seed_start + 2 * offset, seed_start + 2 * offset + 1)
        baseline = rollout(deepcopy(position), original, models=models, seat_seeds=seeds)
        mine = rollout(deepcopy(position), mine_action, models=models, seat_seeds=seeds)
        pairs.append({"seat_seeds": seeds, "observed_action": baseline,
                      "build_mine": mine,
                      "culture_delta": mine["scores"][candidate_seat]
                      - baseline["scores"][candidate_seat],
                      "ore_production_delta": mine["ore_production"][candidate_seat]
                      - baseline["ore_production"][candidate_seat],
                      "win_delta": int(candidate_seat in mine["winner_seats"])
                      - int(candidate_seat in baseline["winner_seats"])})
    return {"source_report": str(report_path), "source_replay": str(replay),
            "run_index": run_index, "action_index": index, "candidate_seat": candidate_seat,
            "original_final_ore_production": original_final_ore[candidate_seat],
            "observed_action": action_to_data(original),
            "mine_action": action_to_data(mine_action),
            "rollouts": rollouts, "pairs": pairs,
            "mean_culture_delta": sum(pair["culture_delta"] for pair in pairs) / rollouts,
            "mean_ore_production_delta": sum(pair["ore_production_delta"]
                                             for pair in pairs) / rollouts,
            "mean_win_delta": sum(pair["win_delta"] for pair in pairs) / rollouts,
            "note": "Paired policy rollouts diverge after the first move; this is a local diagnostic, not a proof that the original move caused the historical outcome."}


def find_candidates(report_path: Path, *, count: int, max_index: int) -> list[dict]:
    """Find low-ore games with an early non-mine build that could build bronze."""
    if count < 1:
        raise ValueError("candidate count must be positive")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    found = []
    for run_index, run in enumerate(report["head_to_head"]["runs"]):
        seat = run["candidate_seat"]
        positions, final_ore = replay_positions(
            Path(run["replay"]), seat=seat, max_index=max_index)
        if final_ore[seat] > 2:
            continue
        for action_index, _, original, alternatives in positions:
            if (isinstance(original, Build) and original.technology_id != "bronze"
                    and any(isinstance(action, Build)
                            and action.technology_id == "bronze"
                            for action in alternatives)):
                found.append({"run_index": run_index, "action_index": action_index,
                              "candidate_seat": seat,
                              "candidate_won": seat in run["winner_seats"],
                              "original_final_ore_production": final_ore[seat],
                              "observed_action": action_to_data(original)})
                break
        if len(found) >= count:
            break
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path,
                        help="JSON config; explicit command-line options override it")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--run-index", type=int)
    parser.add_argument("--action-index", type=int)
    parser.add_argument("--rollouts", type=int)
    parser.add_argument("--seed-start", type=int)
    parser.add_argument("--max-index", type=int)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--find-candidates", type=int,
                        help="list early low-ore candidate positions without rollouts")
    args = parser.parse_args()
    config = {}
    if args.config is not None:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        allowed = {"report", "run_index", "action_index", "rollouts", "seed_start",
                   "max_index", "output", "output_dir"}
        if not isinstance(config, dict) or set(config) - allowed:
            parser.error("config must be an object with known option names")

    def option(name: str, default=None):
        explicit = getattr(args, name)
        return explicit if explicit is not None else config.get(name, default)

    report = option("report")
    run_index = option("run_index")
    if report is None or (run_index is None and args.find_candidates is None):
        parser.error("provide report and run_index in the config or command line")
    report_path = Path(report)
    if not report_path.is_absolute():
        report_path = PROJECT_ROOT / report_path
    if args.find_candidates is not None:
        print(json.dumps(find_candidates(
            report_path, count=args.find_candidates,
            max_index=option("max_index", 80)), ensure_ascii=False, indent=2))
        return
    output = option("output")
    if output is None:
        output_dir = Path(option("output_dir", "runs/analysis/mine-counterfactual"))
        if not output_dir.is_absolute():
            output_dir = PROJECT_ROOT / output_dir
        output = output_dir / f"mine-audit-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    else:
        output = Path(output)
        if not output.is_absolute():
            output = PROJECT_ROOT / output
    if output.exists():
        parser.error("output path already exists")
    result = audit(report_path, run_index=run_index, action_index=option("action_index"),
                   rollouts=option("rollouts", 4), seed_start=option("seed_start", 9000000),
                   max_index=option("max_index", 80))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    print(json.dumps({key: result[key] for key in (
        "action_index", "candidate_seat", "observed_action", "mine_action",
        "rollouts", "mean_culture_delta", "mean_ore_production_delta", "mean_win_delta")},
        ensure_ascii=False))
    print(f"Saved: {output}")


if __name__ == "__main__":
    main()
