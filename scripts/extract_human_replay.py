"""Select verified human demonstrations from a mixed human/model replay."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from tta.ai.curation import add_label, save_position
from tta.ai.tensorization import encode_decision
from tta.engine.actions import action_from_data, action_to_data
from tta.engine.game import TTAGame


def extract(replay: Path, dataset: Path, *, seed: int, max_per_group: int = 4,
            max_age: int = 3, all_choices: bool = False) -> dict:
    if max_per_group < 1:
        raise ValueError("max_per_group must be positive")
    if max_age < 0:
        raise ValueError("max_age must be nonnegative")
    rows = [json.loads(line) for line in replay.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    metadata = next((row for row in rows if row.get("type") == "match_metadata"), None)
    if metadata is None or metadata.get("seat_types", []).count("human") != 1:
        raise ValueError("replay must identify exactly one human seat")
    human_seat = metadata["seat_types"].index("human")
    setup = [row for row in rows if row.get("type") in ("setup", "random_results")]
    game = TTAGame.from_jsonl("\n".join(json.dumps(row, ensure_ascii=False)
                                          for row in setup) + "\n")
    action_rows = [row for row in rows if row.get("type") == "action"]
    candidates = []
    skipped = Counter()
    for action_count, row in enumerate(action_rows):
        seat = game.decision_player_ids()[0]
        if seat != row["player_id"]:
            raise ValueError(f"decision seat mismatch at action {action_count}")
        action = action_from_data({**row, "type": row["action"]})
        legal = game.legal_actions(seat)
        matches = [index for index, candidate in enumerate(legal)
                   if candidate == action]
        if len(matches) != 1:
            raise ValueError(f"recorded action is not uniquely legal at {action_count}")
        if seat == human_seat:
            if not all_choices and game.current_age > max_age:
                skipped["late_age"] += 1
            elif len(legal) < 2:
                skipped["forced"] += 1
            else:
                observation = game.observation(seat)
                decision = encode_decision(observation, seat, legal)
                if not all_choices and len({item["kind"] for item in decision.candidates}) < 2:
                    skipped["single_kind"] += 1
                else:
                    candidates.append({"action_count": action_count,
                                       "age": observation["current_age"],
                                       "phase": observation["phase"],
                                       "kind": action_to_data(action)["type"],
                                       "action": action_to_data(action),
                                       "legal_count": len(legal)})
        game.apply(seat, action)
    if len(game.action_history) != len(action_rows):
        raise ValueError("replay action count changed")

    groups = Counter()
    selected = []
    for item in candidates:
        group = (item["age"], item["kind"])
        if not all_choices and groups[group] >= max_per_group:
            skipped["group_cap"] += 1
            continue
        groups[group] += 1
        selected.append(item)

    dataset.mkdir(parents=True, exist_ok=True)
    report = {"source": str(replay), "seed": seed, "human_seat": human_seat,
              "all_choices": all_choices, "max_age": None if all_choices else max_age,
              "max_per_age_action": None if all_choices else max_per_group,
              "source_terminal": game.phase == "game_over",
              "total_actions": len(action_rows), "candidate_count": len(candidates),
              "selected_count": len(selected), "skipped": dict(skipped),
              "selected": selected}
    report_path = dataset / "human-replay-selection.json"
    if report_path.exists() or (dataset / "positions.jsonl").exists():
        raise FileExistsError("output dataset already contains a selection")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    selected_counts = {item["action_count"] for item in selected}
    game = TTAGame.from_jsonl("\n".join(json.dumps(row, ensure_ascii=False)
                                          for row in setup) + "\n")
    for action_count, row in enumerate(action_rows):
        seat = game.decision_player_ids()[0]
        action = action_from_data({**row, "type": row["action"]})
        if action_count in selected_counts:
            entry = save_position(dataset, game, seed=seed, checkpoint="human-replay")
            index = next(index for index, candidate in enumerate(game.legal_actions(seat))
                         if candidate == action)
            add_label(dataset, entry, index)
        game.apply(seat, action)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--max-per-group", type=int, default=4)
    parser.add_argument("--max-age", type=int, default=3)
    parser.add_argument("--all-choices", action="store_true",
                        help="Keep every non-forced human decision across all ages and action kinds.")
    args = parser.parse_args()
    report = extract(args.replay, args.dataset, seed=args.seed,
                     max_per_group=args.max_per_group, max_age=args.max_age,
                     all_choices=args.all_choices)
    print(json.dumps({key: value for key, value in report.items() if key != "selected"},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
