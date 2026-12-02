"""Audit a checkpoint against legal, seat-scoped human policy labels."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

import torch

from tta.ai.curation import position_decision, position_entries
from tta.ai.lite_train import load_checkpoint
from tta.engine.actions import action_to_data


REQUIRED_STATE_FIELDS = (
    "players/players/*/production/strength",
    "players/players/*/resources/science",
    "players/players/*/actions/available_civil_actions",
    "public/pending_wars/length",
)


def diagnose(dataset: Path, checkpoint: Path) -> dict:
    torch.set_num_threads(1)
    model, tensorizer, _, iteration, _ = load_checkpoint(
        checkpoint, learning_rate=.0001, device="cpu")
    model.eval()
    missing = sorted(set(REQUIRED_STATE_FIELDS) - set(tensorizer.state_fields))
    if missing:
        raise ValueError(f"checkpoint lacks required state fields: {missing}")
    entries = {entry["id"]: entry for entry in position_entries(dataset)}
    labels = [json.loads(line) for line in (dataset / "labels.jsonl").read_text(
        encoding="utf-8").splitlines() if line.strip()]
    rows = []
    groups = defaultdict(list)
    for label in labels:
        entry = entries[label["id"]]
        game, seat, decision = position_decision(dataset, entry)
        actions = [action_to_data(action) for action in decision.actions]
        matches = [index for index, action in enumerate(actions)
                   if action == label["chosen_action"]]
        if len(matches) != 1:
            raise ValueError(f"label is not uniquely legal: {label['id']}")
        chosen_index = matches[0]
        with torch.inference_mode():
            logits, _ = model(tensorizer.transform([decision], device="cpu"))
            probabilities = torch.softmax(logits[0], dim=-1)
        top_index = int(probabilities.argmax())
        chosen_probability = float(probabilities[chosen_index])
        rank = int((probabilities > probabilities[chosen_index]).sum()) + 1
        observation = game.observation(seat)
        own = observation["players"][seat]
        opponents = [player for player in observation["players"]
                     if player["player_id"] != seat]
        legal_kinds = {action["type"] for action in actions}
        row = {"id": label["id"], "seed": entry["seed"], "age": game.current_age,
               "phase": game.phase, "chosen": label["chosen_action"],
               "top_action": actions[top_index], "top_probability": float(probabilities[top_index]),
               "chosen_probability": chosen_probability, "chosen_rank": rank,
               "legal_count": len(actions), "legal_kinds": sorted(legal_kinds),
               "science": own["science"],
               "science_production": own["science_production"],
               "civil_actions_available": own["available_civil_actions"],
               "own_strength": own["strength"],
               "opponent_strengths": [player["strength"] for player in opponents],
               "strength_gap": own["strength"] - max(player["strength"] for player in opponents)}
        rows.append(row)
        groups[label["chosen_action"]["type"]].append(row)
    by_chosen_kind = {kind: {"count": len(items),
                              "top1": sum(item["chosen_rank"] == 1 for item in items),
                              "mean_chosen_probability": sum(item["chosen_probability"]
                                                             for item in items) / len(items)}
                      for kind, items in sorted(groups.items())}
    opportunities = {}
    for name, predicate in (
        ("research_legal", lambda row: "develop_technology" in row["legal_kinds"]),
        ("government_change_legal", lambda row: "change_government" in row["legal_kinds"]),
        ("end_turn_with_civil_action", lambda row: row["chosen"]["type"] == "end_turn"
         and row["civil_actions_available"] > 0),
        ("war_legal_while_weaker", lambda row: "declare_war" in row["legal_kinds"]
         and row["strength_gap"] < 0),
    ):
        items = [row for row in rows if predicate(row)]
        opportunities[name] = {"count": len(items),
                               "top1": sum(item["chosen_rank"] == 1 for item in items),
                               "ids": [item["id"] for item in items]}
    return {"checkpoint": str(checkpoint), "iteration": iteration,
            "dataset": str(dataset), "count": len(rows),
            "required_state_fields_present": list(REQUIRED_STATE_FIELDS),
            "by_chosen_kind": by_chosen_kind, "opportunities": opportunities,
            "positions": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    report = diagnose(args.dataset, args.checkpoint)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "positions"},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
