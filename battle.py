"""Run complete, headless games between 2–4 agents.

``python battle.py`` benchmarks one RandomAgent game at each player count.
Import ``run_battle`` to supply other agents through the shared decide API.
"""

from __future__ import annotations

import argparse
from collections import Counter
import cProfile
from dataclasses import dataclass
import json
from pathlib import Path
import pstats
from time import perf_counter
from typing import Callable, Sequence

from tta.agents import RandomAgent, RuleAgent
from tta.agents.base import Agent
from tta.match import DecisionRequest, TTAMatch
from tta.engine.game import TTAGame


@dataclass(frozen=True)
class BattleResult:
    match: TTAMatch
    actions: int
    elapsed_seconds: float
    phase_counts: dict[str, int]

    @property
    def completed(self) -> bool:
        return self.match.game.phase == "game_over"


def run_battle(
    agents: Sequence[Agent | RuleAgent], *, seed: int = 0, max_actions: int = 20_000,
    on_failure: Callable[[TTAMatch], None] | None = None,
    record_path: Path | None = None,
) -> BattleResult:
    """Play without UI delays; stop at game over or the action safety limit.

    Agents that use observations see only their own view and legal actions.
    The exact RandomAgent baseline ignores observation, so this headless runner
    skips constructing it. The match retains the final state and JSONL record.
    """
    if len(agents) not in (2, 3, 4):
        raise ValueError("battle requires 2, 3 or 4 agents")
    if max_actions <= 0:
        raise ValueError("max_actions must be positive")
    if record_path is not None and record_path.exists():
        raise FileExistsError(record_path)

    started = perf_counter()
    match = TTAMatch(TTAGame(len(agents), seed=seed), agents)
    actions = 0
    phase_counts: Counter[str] = Counter()
    try:
        while match.game.phase != "game_over" and actions < max_actions:
            player_id = match.game.decision_player_ids()[0]
            agent = match.agents[player_id]
            phase = match.game.phase
            if type(agent) is RandomAgent:
                legal_actions = match.game.legal_actions(player_id)
                match._step_request(DecisionRequest(player_id, {}, legal_actions))
            else:
                match.step(player_id)
            actions += 1
            phase_counts[phase] += 1
    except Exception:
        if on_failure is not None:
            on_failure(match)
        raise
    result = BattleResult(match, actions, perf_counter() - started, dict(phase_counts))
    if record_path is not None and result.completed:
        record_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = record_path.with_name(record_path.name + ".tmp")
        if record_path.exists() or temporary.exists():
            raise FileExistsError(record_path)
        temporary.write_text(match.game.to_jsonl(), encoding="utf-8")
        temporary.replace(record_path)
    return result


def run_random_batch(player_counts: Sequence[int], seeds: Sequence[int], *,
                     max_actions: int = 20_000,
                     archive_dir: Path = Path("runs/battle-failures"),
                     record_dir: Path | None = None) -> dict:
    """Evaluate fixed Random identities at every seat for each game seed."""
    if not seeds or len(set(seeds)) != len(seeds) or any(type(seed) is not int for seed in seeds):
        raise ValueError("seeds must be distinct integers")
    if not player_counts or any(count not in (2, 3, 4) for count in player_counts):
        raise ValueError("player counts must be 2, 3 or 4")
    if len(set(player_counts)) != len(player_counts):
        raise ValueError("player counts must be distinct")
    if max_actions <= 0:
        raise ValueError("max_actions must be positive")
    runs = []
    for count in player_counts:
        for seed in seeds:
            for rotation in range(count):
                identity_by_seat = [(seat - rotation) % count for seat in range(count)]
                agents = [RandomAgent(seed * count + identity + 1)
                          for identity in identity_by_seat]
                archive = archive_dir / f"players-{count}-seed-{seed}-rotation-{rotation}.jsonl"
                record_path = (record_dir / f"players-{count}-seed-{seed}-rotation-{rotation}.jsonl"
                               if record_dir is not None else None)
                failed_actions = None
                archived = False

                def save_failure(match: TTAMatch) -> None:
                    nonlocal failed_actions, archived
                    failed_actions = len(match.game.action_history)
                    archive.parent.mkdir(parents=True, exist_ok=True)
                    archive.write_text(match.game.to_jsonl(), encoding="utf-8")
                    archived = True

                started = perf_counter()
                try:
                    result = run_battle(agents, seed=seed, max_actions=max_actions,
                                        on_failure=save_failure, record_path=record_path)
                except Exception as error:
                    runs.append({"players": count, "seed": seed, "rotation": rotation,
                                 "identity_by_seat": identity_by_seat, "status": "error",
                                 "error": f"{type(error).__name__}: {error}",
                                 "actions": failed_actions,
                                 "archive": str(archive) if archived else None,
                                 "seconds": perf_counter() - started})
                    continue
                if not result.completed:
                    save_failure(result.match)
                scores = ([player.culture for player in result.match.game.players]
                          if result.completed else None)
                winners = ([row["player_id"] for row in result.match.game.final_standings()
                            if row["rank"] == 1] if result.completed else [])
                runs.append({"players": count, "seed": seed, "rotation": rotation,
                             "identity_by_seat": identity_by_seat,
                             "status": "completed" if result.completed else "action_limit",
                             "actions": result.actions, "phase_counts": result.phase_counts,
                             "seconds": result.elapsed_seconds, "scores": scores,
                             "winner_seats": winners,
                             "record": str(record_path) if result.completed and record_path else None,
                             "archive": str(archive) if not result.completed else None})

    summary = {}
    for count in player_counts:
        group = [run for run in runs if run["players"] == count]
        completed = [run for run in group if run["status"] == "completed"]
        identities = []
        for identity in range(count):
            scores = [run["scores"][run["identity_by_seat"].index(identity)]
                      for run in completed]
            wins = [run for run in completed
                    if run["identity_by_seat"].index(identity) in run["winner_seats"]]
            outright_wins = sum(len(run["winner_seats"]) == 1 for run in wins)
            tied_wins = sum(len(run["winner_seats"]) > 1 for run in wins)
            identities.append({"identity": identity, "completed": len(scores),
                               "average_culture": sum(scores) / len(scores) if scores else None,
                               "outright_wins": outright_wins, "tied_wins": tied_wins,
                               "outright_win_rate": outright_wins / len(scores) if scores else None,
                               "tied_win_rate": tied_wins / len(scores) if scores else None})
        seats = []
        for seat in range(count):
            seat_scores = [run["scores"][seat] for run in completed]
            outright_wins = sum(run["winner_seats"] == [seat] for run in completed)
            tied_wins = sum(seat in run["winner_seats"] and
                            len(run["winner_seats"]) > 1 for run in completed)
            seats.append({"seat": seat, "average_culture":
                          sum(seat_scores) / len(seat_scores) if seat_scores else None,
                          "outright_win_rate": outright_wins / len(completed) if completed else None,
                          "tied_win_rate": tied_wins / len(completed) if completed else None})
        summary[str(count)] = {
            "games": len(group), "completed": len(completed),
            "completion_rate": len(completed) / len(group),
            "errors": sum(run["status"] == "error" for run in group),
            "action_limits": sum(run["status"] == "action_limit" for run in group),
            "average_actions": (sum(run["actions"] for run in completed) / len(completed)
                                if completed else None),
            "average_seconds": (sum(run["seconds"] for run in completed) / len(completed)
                                if completed else None),
            "phase_actions": dict(sum((Counter(run["phase_counts"]) for run in completed),
                                      Counter())),
            "identities": identities,
            "seats": seats,
        }
    return {"seeds": list(seeds), "max_actions": max_actions,
            "runs": runs, "summary": summary}


def _profile_breakdown(profiler: cProfile.Profile, actions: int) -> None:
    """Report non-overlapping portions of a profiled battle run."""
    stats = pstats.Stats(profiler)

    def cumulative(module: str, function: str) -> float:
        return sum(values[3] for (filename, _, name), values in stats.stats.items()
                   if filename.replace("\\", "/").endswith(module) and name == function)

    total = cumulative("battle.py", "run_battle")
    parts = (
        ("game_setup", cumulative("tta/engine/game.py", "__init__")),
        ("legal_actions", cumulative("tta/engine/game.py", "legal_actions")),
        ("observation", cumulative("tta/engine/game.py", "observation")),
        ("agent_decide", cumulative("tta/agents/random_agent.py", "decide")),
        ("engine_apply", cumulative("tta/engine/game.py", "_apply_with_legal_actions")),
    )
    other = max(0.0, total - sum(seconds for _, seconds in parts))
    print(f"profile_total_seconds={total:.3f} actions={actions} "
          "(cProfile timings include profiler overhead)")
    for name, seconds in (*parts, ("match_other", other)):
        share = 100 * seconds / total if total else 0.0
        per_action_ms = 1000 * seconds / actions if actions else 0.0
        print(f"  {name}: seconds={seconds:.3f} "
              f"share={share:.1f}% ms_per_action={per_action_ms:.3f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Time headless RandomAgent games")
    parser.add_argument("--players", type=int, nargs="+", choices=(2, 3, 4),
                        default=(2, 3, 4), help="player counts to run (default: 2 3 4)")
    parser.add_argument("--seed", type=int, default=0, help="game and agent seed")
    parser.add_argument("--max-actions", type=int, default=20_000,
                        help="stop an unfinished game after this many atomic actions")
    parser.add_argument("--profile", action="store_true",
                         help="show legal/observation/decision/apply time shares")
    parser.add_argument("--batch-seeds", type=int, nargs="+",
                        help="evaluate these seeds with every agent seat rotation")
    parser.add_argument("--archive-dir", type=Path, default=Path("runs/battle-failures"),
                        help="store JSONL for interrupted batch games")
    parser.add_argument("--record-dir", type=Path,
                        help="save completed game JSONL replays here without overwriting existing files")
    args = parser.parse_args()

    if args.batch_seeds is not None:
        if args.profile:
            parser.error("--profile only supports single games")
        print(json.dumps(run_random_batch(args.players, args.batch_seeds,
                                          max_actions=args.max_actions,
                                          archive_dir=args.archive_dir,
                                          record_dir=args.record_dir), ensure_ascii=False,
                         indent=2))
        return

    for count in args.players:
        agents = [RandomAgent(args.seed + seat + 1) for seat in range(count)]
        profiler = cProfile.Profile() if args.profile else None
        if profiler is None:
            result = run_battle(
                agents, seed=args.seed, max_actions=args.max_actions,
                record_path=(args.record_dir / f"players-{count}-seed-{args.seed}.jsonl"
                             if args.record_dir is not None else None))
        else:
            result = profiler.runcall(
                run_battle, agents, seed=args.seed, max_actions=args.max_actions,
                record_path=(args.record_dir / f"players-{count}-seed-{args.seed}.jsonl"
                             if args.record_dir is not None else None))
        scores = [player.culture for player in result.match.game.players]
        status = "finished" if result.completed else "action_limit"
        winners = [row["player_id"] + 1 for row in result.match.game.final_standings()
                   if row["rank"] == 1]
        print(f"players={count} agents=Random status={status} "
              f"actions={result.actions} seconds={result.elapsed_seconds:.3f} "
              f"culture={scores} winners={winners}", flush=True)
        if profiler is not None:
            _profile_breakdown(profiler, result.actions)


if __name__ == "__main__":
    main()
