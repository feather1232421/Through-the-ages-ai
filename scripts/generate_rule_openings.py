"""Generate replayable RuleAgent opening positions for PPO continuation sampling."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from scripts.build_trusted_curriculum_pack import RewardContext, board_summary, check_roundtrip
from scripts.train_trusted_curriculum import write_json
from tta.agents.rule_agent import RuleAgent
from tta.engine.game import TTAGame


def population(board):
    return board.worker_pool + sum(tech.workers for tech in board.technologies.values())


def generate_position(seed, focal, target, *, dynamic_economy=False):
    # Begin in the same deterministic continuation mode as the replay collector.
    game = TTAGame.from_jsonl(TTAGame(2, seed=seed).to_jsonl())
    agents = [RuleAgent(seed * 2 + seat, dynamic_economy=dynamic_economy) for seat in range(2)]
    context = RewardContext.new(game)
    board = game.players[focal]
    initial_population = population(board)
    bronze = growth = philosophy = False
    while game.phase != "game_over":
        turn = context.v6.turn[focal]
        if turn > 2 and not (bronze and growth and philosophy):
            break
        actor = game.decision_player_ids()[0]
        if (turn == target and actor == focal and game.phase == "civil_action"
                and bronze and growth and philosophy):
            return game, context, []
        action = agents[actor].decision(game, actor)
        context.apply(game, actor, action)
        if turn == 1:
            bronze |= board.technologies["bronze"].workers >= 3
        if turn <= 2:
            growth |= population(board) > initial_population
            philosophy |= board.technologies["philosophy"].workers >= 2
        if context.v6.turn[focal] > target:
            break
    missing = [name for name, done in (("bronze", bronze), ("population", growth),
                                       ("philosophy", philosophy)) if not done]
    return game, context, missing or ["no_civil_decision_at_cut"]


def generate(output, start, count, *, dynamic_economy=False):
    if count < 1:
        raise ValueError("count must be positive")
    output.mkdir(parents=True, exist_ok=False)
    (output / "positions").mkdir()
    entries, missed = [], []
    for i in range(count):
        seed, focal, target = start + i, i % 2, (2, 3, 5)[i // 2 % 3]
        game, context, missing = generate_position(seed, focal, target, dynamic_economy=dynamic_economy)
        if missing:
            missed.append(dict(seed=seed, seat=focal, turn=target, missing=missing))
            continue
        replay = check_roundtrip(game, context).encode("utf8")
        key = f"rule-{seed}-s{focal}-t{target}"
        prefix = f"positions/{key}"
        (output / (prefix + ".jsonl")).write_bytes(replay)
        write_json(output / (prefix + "-context.json"), context.export())
        entries.append(dict(id=key, seed=seed, focal_seat=focal, own_turn=target,
                            independent_split_group=f"game-{seed}", family="rule_opening",
                            replay=prefix + ".jsonl", replay_sha256=sha256(replay).hexdigest(),
                            context=prefix + "-context.json", action_count=len(game.action_history),
                            state=board_summary(game, focal),
                            civil_row=[game.cards[c].card.id for c in game.public_board.civil_row if c]))
    manifest = dict(schema_version=1, seed_start=start, dynamic_economy=dynamic_economy, attempted=count, entries=entries,
                    missed=missed, accepted_by_turn=dict(Counter(e["own_turn"] for e in entries)))
    write_json(output / "manifest.json", manifest)
    print(f"{len(entries)}/{count} starts verified; turns {manifest['accepted_by_turn']}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed-start", type=int, required=True)
    parser.add_argument("--count", type=int, default=256)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dynamic-economy", action="store_true", help="use the experimental resource budget for ages I/II")
    args = parser.parse_args()
    generate(args.output, args.seed_start, args.count, dynamic_economy=args.dynamic_economy)
