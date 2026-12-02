"""Replayable, seat-scoped human choices for policy imitation."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any, Sequence

import torch
from torch.nn import functional as F

from tta.ai.tensorization import DecisionTensorizer, EncodedDecision, encode_decision
from tta.ai.transformer import ActionConditionedTransformer
from tta.engine.actions import action_to_data
from tta.engine.game import TTAGame


def position_decision(dataset: Path, entry: dict[str, Any]) -> tuple[
        TTAGame, int, EncodedDecision]:
    replay = dataset / entry["replay"]
    game = TTAGame.from_jsonl(replay.read_text(encoding="utf-8"))
    if len(game.action_history) != entry["action_count"]:
        raise ValueError(f"position {entry['id']} action count changed")
    if game.phase == "game_over":
        raise ValueError(f"position {entry['id']} is terminal")
    seat = game.decision_player_ids()[0]
    if seat != entry["seat"]:
        raise ValueError(f"position {entry['id']} decision seat changed")
    decision = encode_decision(game.observation(seat), seat, game.legal_actions(seat))
    return game, seat, decision


def save_position(dataset: Path, game: TTAGame, *, seed: int,
                  checkpoint: str, source_entry: dict[str, Any] | None = None) -> dict[str, Any]:
    if game.phase == "game_over":
        raise ValueError("cannot label a terminal position")
    seat = game.decision_player_ids()[0]
    action_count = len(game.action_history)
    position_id = f"seed-{seed}-action-{action_count}-seat-{seat}"
    if source_entry is not None:
        if source_entry["seed"] != seed or source_entry["action_count"] + 1 != action_count:
            raise ValueError("branch must be one action after its source position")
        position_id += f"-branch-from-{source_entry['action_count']}"
    replay = Path("positions") / f"{position_id}.jsonl"
    replay_path = dataset / replay
    if replay_path.exists():
        raise FileExistsError(replay_path)
    replay_path.parent.mkdir(parents=True, exist_ok=True)
    replay_path.write_text(game.to_jsonl(), encoding="utf-8")
    entry = {"id": position_id, "seed": seed, "seat": seat,
             "action_count": action_count, "phase": game.phase,
             "checkpoint": checkpoint, "replay": replay.as_posix()}
    if source_entry is not None:
        entry["source_position_id"] = source_entry["id"]
    position_decision(dataset, entry)
    with (dataset / "positions.jsonl").open("a", encoding="utf-8") as manifest:
        manifest.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def import_position(dataset: Path, replay_text: str, *, seed: int,
                    action_count: int) -> dict[str, Any]:
    rows = [json.loads(line) for line in replay_text.splitlines() if line.strip()]
    actions = [row for row in rows if row.get("type") == "action"]
    if not 0 <= action_count <= len(actions):
        raise ValueError("requested action count is outside replay")
    prefix = [row for row in rows if row.get("type") in ("setup", "random_results")]
    prefix.extend(actions[:action_count])
    game = TTAGame.from_jsonl("\n".join(json.dumps(row, ensure_ascii=False)
                                      for row in prefix) + "\n")
    return save_position(dataset, game, seed=seed, checkpoint="imported-replay")


def position_entries(dataset: Path) -> list[dict[str, Any]]:
    path = dataset / "positions.jsonl"
    entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
               if line.strip()]
    if len({entry["id"] for entry in entries}) != len(entries):
        raise ValueError("duplicate position id")
    return entries


def add_label(dataset: Path, entry: dict[str, Any], index: int) -> dict[str, Any]:
    _, _, decision = position_decision(dataset, entry)
    if not 0 <= index < len(decision.actions):
        raise ValueError("chosen action index is not legal")
    path = dataset / "labels.jsonl"
    if path.exists() and any(json.loads(line)["id"] == entry["id"]
                             for line in path.read_text(encoding="utf-8").splitlines()
                             if line.strip()):
        raise ValueError("position already labeled")
    label = {"id": entry["id"], "chosen_action": action_to_data(decision.actions[index])}
    with path.open("a", encoding="utf-8") as labels:
        labels.write(json.dumps(label, ensure_ascii=False) + "\n")
    return label


def labeled_decisions(dataset: Path) -> list[tuple[EncodedDecision, int, int]]:
    entries = {entry["id"]: entry for entry in position_entries(dataset)}
    path = dataset / "labels.jsonl"
    if not path.exists():
        raise ValueError("no human labels")
    seen = set()
    examples = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        label = json.loads(line)
        position_id = label["id"]
        if position_id in seen or position_id not in entries:
            raise ValueError(f"duplicate or unknown label: {position_id}")
        seen.add(position_id)
        entry = entries[position_id]
        _, _, decision = position_decision(dataset, entry)
        matches = [index for index, action in enumerate(decision.actions)
                   if action_to_data(action) == label["chosen_action"]]
        if len(matches) != 1:
            raise ValueError(f"label is not one unique legal action: {position_id}")
        examples.append((decision, matches[0], entry["seed"]))
    if not examples:
        raise ValueError("no human labels")
    return examples


def imitation_update(model: ActionConditionedTransformer,
                     tensorizer: DecisionTensorizer,
                     examples: Sequence[tuple[EncodedDecision, int, int]], *,
                     learning_rate: float = 0.00001, epochs: int = 3,
                     batch_size: int = 4, anchor_weight: float = 0.1,
                     seed: int = 17) -> tuple[torch.optim.Optimizer, dict[str, Any]]:
    if len(examples) < 2 or min(epochs, batch_size) <= 0 or learning_rate <= 0:
        raise ValueError("at least two labeled decisions and positive training settings required")
    if anchor_weight < 0:
        raise ValueError("anchor weight must be nonnegative")
    game_seeds = sorted({item[2] for item in examples})
    if len(game_seeds) < 2:
        raise ValueError("train and validation need separate game seeds")
    validation_seeds = set(game_seeds[-max(1, len(game_seeds) // 5):])
    train = [item for item in examples if item[2] not in validation_seeds]
    validation = [item for item in examples if item[2] in validation_seeds]
    device = next(model.parameters()).device
    anchor = deepcopy(model).eval()
    for parameter in anchor.parameters():
        parameter.requires_grad_(False)
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    generator = torch.Generator().manual_seed(seed)

    def validation_metrics() -> dict[str, float]:
        losses = []
        correct = 0
        model.eval()
        with torch.inference_mode():
            for decision, index, _ in validation:
                inputs = tensorizer.transform([decision], device=device)
                logits, _ = model(inputs)
                losses.append(float(-torch.log_softmax(logits[0], dim=-1)[index]))
                correct += int(int(logits[0].argmax()) == index)
        return {"loss": sum(losses) / len(losses),
                "top1": correct / len(validation)}

    history = [{"epoch": 0, **validation_metrics()}]
    best_loss = history[0]["loss"]
    best_state = deepcopy(model.state_dict())
    best_optimizer_state = deepcopy(optimizer.state_dict())
    for epoch in range(1, epochs + 1):
        model.eval()
        order = torch.randperm(len(train), generator=generator).tolist()
        for start in range(0, len(order), batch_size):
            group = [train[index] for index in order[start:start + batch_size]]
            inputs = tensorizer.transform([item[0] for item in group], device=device)
            targets = torch.tensor([item[1] for item in group], device=device)
            logits, _ = model(inputs)
            with torch.inference_mode():
                old_logits, _ = anchor(inputs)
            new_log = torch.log_softmax(logits, dim=-1)
            old_log = torch.log_softmax(old_logits, dim=-1)
            old_probability = old_log.exp()
            kl = (old_probability * (old_log.masked_fill(~inputs.action_mask, 0)
                                     - new_log.masked_fill(~inputs.action_mask, 0))).sum(-1).mean()
            loss = F.cross_entropy(logits, targets) + anchor_weight * kl
            if not torch.isfinite(loss):
                raise ValueError("non-finite imitation loss")
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
        metrics = {"epoch": epoch, **validation_metrics()}
        history.append(metrics)
        if metrics["loss"] < best_loss:
            best_loss = metrics["loss"]
            best_state = deepcopy(model.state_dict())
            best_optimizer_state = deepcopy(optimizer.state_dict())
    model.load_state_dict(best_state)
    optimizer.load_state_dict(best_optimizer_state)
    return optimizer, {"train_positions": len(train), "validation_positions": len(validation),
                       "train_game_seeds": sorted(set(item[2] for item in train)),
                       "validation_game_seeds": sorted(validation_seeds),
                       "best_validation_loss": best_loss, "history": history}
