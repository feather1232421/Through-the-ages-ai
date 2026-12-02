"""Collect replayable positions, label legal moves, and train by imitation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

from tta.ai.curation import (add_label, imitation_update, import_position,
                             labeled_decisions,
                             position_decision, position_entries, save_position)
from tta.ai.lite_train import (load_checkpoint, save_checkpoint,
                               upgrade_civil_selection_checkpoint)
from tta.ai.tensorization import encode_decision, sample_action
from tta.engine.actions import action_to_data
from tta.engine.game import TTAGame


def sample_positions(*, dataset: Path, checkpoint: Path, seeds: list[int],
                     max_positions: int, min_steps: int, min_actions: int,
                     max_probability: float, device: str) -> list[dict]:
    if min(max_positions, min_actions) <= 0 or min_steps < 0:
        raise ValueError("position count, action limit and minimum steps must be valid")
    if not 0 < max_probability <= 1:
        raise ValueError("max probability must be in (0, 1]")
    torch.set_num_threads(1)
    model, tensorizer, _, _, _ = load_checkpoint(checkpoint, learning_rate=0.0001,
                                                 device=device)
    model.eval()
    entries = []
    for seed in seeds:
        game = TTAGame(2, seed=seed)
        generators = [torch.Generator(device=device).manual_seed(seed * 100 + seat)
                      for seat in range(2)]
        while game.phase != "game_over" and len(game.action_history) < 3000:
            seat = game.decision_player_ids()[0]
            legal = game.legal_actions(seat)
            decision = encode_decision(game.observation(seat), seat, legal)
            with torch.inference_mode():
                logits, _ = model(tensorizer.transform([decision], device=device))
                probability = torch.softmax(logits[0], dim=-1)
                if (len(game.action_history) >= min_steps
                        and len(legal) >= min_actions
                        and len({item["kind"] for item in decision.candidates}) >= 2
                        and float(probability.max()) <= max_probability):
                    entry = save_position(dataset, game, seed=seed,
                                          checkpoint=str(checkpoint))
                    entries.append(entry)
                    print(f"saved {entry['id']} ({len(legal)} legal actions)", flush=True)
                    break
                action, _, _ = sample_action(logits[0], decision,
                                             generator=generators[seat])
            game.apply(seat, action)
        if len(entries) >= max_positions:
            break
    return entries


def sample_branches(*, dataset: Path, checkpoint: Path, max_positions: int,
                    per_seed: int, device: str) -> list[dict]:
    if min(max_positions, per_seed) <= 0:
        raise ValueError("position limits must be positive")
    torch.set_num_threads(1)
    model, tensorizer, _, _, _ = load_checkpoint(checkpoint, learning_rate=0.0001,
                                                 device=device)
    model.eval()
    labels_path = dataset / "labels.jsonl"
    labels = {row["id"]: row["chosen_action"] for row in (
        json.loads(line) for line in labels_path.read_text(encoding="utf-8").splitlines()
        if line.strip())}
    existing = position_entries(dataset)
    existing_sources = {entry.get("source_position_id") for entry in existing}
    candidates: dict[int, list[tuple[float, dict, int]]] = {}
    for entry in existing:
        if entry["checkpoint"] != "human-opening" or entry["id"] not in labels:
            continue
        _, _, decision = position_decision(dataset, entry)
        chosen = [index for index, action in enumerate(decision.actions)
                  if action_to_data(action) == labels[entry["id"]]]
        if len(chosen) != 1:
            raise ValueError(f"human label is not one legal action: {entry['id']}")
        if len(decision.actions) < 2:
            continue
        with torch.inference_mode():
            logits, _ = model(tensorizer.transform([decision], device=device))
        preferred = int(logits[0].argmax())
        if preferred == chosen[0]:
            continue
        if entry["id"] in existing_sources:
            continue
        margin = float(logits[0, preferred] - logits[0, chosen[0]])
        candidates.setdefault(entry["seed"], []).append((margin, entry, preferred))
    ranked = []
    for rows in candidates.values():
        ranked.extend(sorted(rows, key=lambda row: -row[0])[:per_seed])
    ranked.sort(key=lambda row: -row[0])
    saved = []
    for _, source, preferred in ranked:
        if len(saved) >= max_positions:
            break
        game, seat, decision = position_decision(dataset, source)
        game.apply(seat, decision.actions[preferred])
        if game.phase == "game_over":
            continue
        entry = save_position(dataset, game, seed=source["seed"],
                              checkpoint=str(checkpoint), source_entry=source)
        saved.append(entry)
        print(f"saved {entry['id']} from {source['id']}", flush=True)
    return saved


def label_positions(dataset: Path) -> None:
    labels_path = dataset / "labels.jsonl"
    done = ({json.loads(line)["id"] for line in labels_path.read_text(encoding="utf-8").splitlines()
             if line.strip()} if labels_path.exists() else set())
    for entry in position_entries(dataset):
        if entry["id"] in done:
            continue
        game, seat, decision = position_decision(dataset, entry)
        observation = game.observation(seat)
        print(f"\n{entry['id']} | age {observation['current_age']} | "
              f"phase {observation['phase']} | seat {seat}")
        for player in observation["players"]:
            print(f"seat {player['player_id']}: culture {player['culture']}, "
                  f"science {player['science']}, food {player['food']}, "
                  f"ore {player['ore']}, strength {player['strength']} | "
                  f"production C/S/F/O "
                  f"{player['culture_production']}/{player['science_production']}/"
                  f"{player['food_production']}/{player['ore_production']}")
        current = observation["players"][seat]
        print(f"government {current['government']} | leader "
              f"{(current['leader'] or {}).get('name_en', 'none')} | "
              f"actions civil/military "
              f"{current['available_civil_actions']}/{current['available_military_actions']}")
        print("civil hand: " + ", ".join(
            f"{index}:{card['name_en']}" for index, card in enumerate(current["civil_hand"])))
        print("military hand: " + ", ".join(
            f"{index}:{card['name_en']}" for index, card in enumerate(current["military_hand"])))
        print("civil row: " + ", ".join(
            f"{index}:{card['name_en']}({observation['civil_row_costs'][index]})"
            for index, card in enumerate(observation["civil_row"]) if card is not None))
        if current["unfinished_wonder"] is not None:
            print(f"unfinished wonder: {current['unfinished_wonder']['name_en']} "
                  f"{current['unfinished_wonder_progress']}")
        for index, action in enumerate(decision.actions):
            print(f"[{index}] {json.dumps(action_to_data(action), ensure_ascii=False)}")
        while True:
            answer = input("action index / v=view seat observation / s=skip / q=quit: ").strip()
            if answer == "v":
                print(json.dumps(observation, ensure_ascii=False, indent=2))
            elif answer == "s":
                break
            elif answer == "q":
                return
            else:
                try:
                    index = int(answer)
                    add_label(dataset, entry, index)
                    break
                except (ValueError, IndexError) as error:
                    print(error)


def train_labels(*, dataset: Path, checkpoint: Path, output: Path,
                 device: str, epochs: int, learning_rate: float) -> dict:
    if output.exists() or output.with_suffix(".json").exists():
        raise FileExistsError("imitation checkpoint or report already exists")
    torch.set_num_threads(1)
    model, tensorizer, _, iteration, config = load_checkpoint(
        checkpoint, learning_rate=learning_rate, device=device)
    if "public/civil_selection/length" not in tensorizer.state_fields:
        raise ValueError("legacy checkpoint lacks selected civil cards; run upgrade-state first")
    examples = labeled_decisions(dataset)
    optimizer, metrics = imitation_update(model, tensorizer, examples,
                                          learning_rate=learning_rate, epochs=epochs)
    model_config = {name: config[name] for name in ("width", "heads", "layers")}
    imitation_config = {**config, "imitation_source": str(checkpoint)}
    save_checkpoint(output, model, optimizer, tensorizer, iteration=iteration,
                    config=imitation_config, model_config=model_config)
    report = {"source_checkpoint": str(checkpoint), "output_checkpoint": str(output),
              "dataset": str(dataset), "learning_rate": learning_rate,
              "epochs": epochs, **metrics}
    output.with_suffix(".json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    sample = commands.add_parser("sample")
    sample.add_argument("--dataset", type=Path, required=True)
    sample.add_argument("--checkpoint", type=Path, required=True)
    sample.add_argument("--seeds", type=int, nargs="+", required=True)
    sample.add_argument("--max-positions", type=int, default=20)
    sample.add_argument("--min-steps", type=int, default=40)
    sample.add_argument("--min-actions", type=int, default=4)
    sample.add_argument("--max-probability", type=float, default=0.7)
    sample.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    branches = commands.add_parser("sample-branches")
    branches.add_argument("--dataset", type=Path, required=True)
    branches.add_argument("--checkpoint", type=Path, required=True)
    branches.add_argument("--max-positions", type=int, default=6)
    branches.add_argument("--per-seed", type=int, default=2)
    branches.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    imported = commands.add_parser("import")
    imported.add_argument("--dataset", type=Path, required=True)
    imported.add_argument("--replay", type=Path, required=True)
    imported.add_argument("--seed", type=int, required=True,
                          help="group id for keeping one game's labels in one split")
    imported.add_argument("--action-count", type=int, required=True,
                          help="number of applied actions before the labeled decision")
    label = commands.add_parser("label")
    label.add_argument("--dataset", type=Path, required=True)
    train = commands.add_parser("train")
    train.add_argument("--dataset", type=Path, required=True)
    train.add_argument("--checkpoint", type=Path, required=True)
    train.add_argument("--output", type=Path, required=True)
    train.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    train.add_argument("--epochs", type=int, default=3)
    train.add_argument("--learning-rate", type=float, default=0.00001)
    web = commands.add_parser("web")
    web.add_argument("--dataset", type=Path, required=True)
    web.add_argument("--port", type=int, default=8765)
    upgrade = commands.add_parser("upgrade-state")
    upgrade.add_argument("--checkpoint", type=Path, required=True)
    upgrade.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "sample":
        entries = sample_positions(dataset=args.dataset, checkpoint=args.checkpoint,
                                   seeds=args.seeds, max_positions=args.max_positions,
                                   min_steps=args.min_steps, min_actions=args.min_actions,
                                   max_probability=args.max_probability, device=args.device)
        print(f"saved {len(entries)} positions")
    elif args.command == "sample-branches":
        entries = sample_branches(dataset=args.dataset, checkpoint=args.checkpoint,
                                  max_positions=args.max_positions,
                                  per_seed=args.per_seed, device=args.device)
        print(f"saved {len(entries)} branch positions")
    elif args.command == "import":
        entry = import_position(args.dataset, args.replay.read_text(encoding="utf-8"),
                                seed=args.seed, action_count=args.action_count)
        print(f"saved {entry['id']}")
    elif args.command == "label":
        label_positions(args.dataset)
    elif args.command == "web":
        import uvicorn
        from tta.ai.curation_web import create_app

        web_dist = Path(__file__).resolve().parents[1] / "web" / "dist"
        app = create_app(args.dataset, web_dist)
        print(f"Open http://127.0.0.1:{args.port}/curate", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=args.port)
    elif args.command == "upgrade-state":
        upgrade_civil_selection_checkpoint(args.checkpoint, args.output)
        print(f"saved {args.output}")
    else:
        report = train_labels(dataset=args.dataset, checkpoint=args.checkpoint,
                              output=args.output, device=args.device,
                              epochs=args.epochs, learning_rate=args.learning_rate)
        print(json.dumps({"train_positions": report["train_positions"],
                          "validation_positions": report["validation_positions"],
                          "best_validation_loss": report["best_validation_loss"]}))


if __name__ == "__main__":
    main()
