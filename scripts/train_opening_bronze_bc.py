"""Rule-guided BC for opening Bronze builds; collect only opening prefixes.

The collection-time logit bias is temporary. The saved checkpoint contains
only the learned policy, which is evaluated without the bias.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path

import torch

from tta.ai.lite_train import load_checkpoint, save_checkpoint
from tta.ai.tensorization import EncodedDecision, encode_decision, sample_action
from tta.engine.actions import Build, EndTurn
from tta.engine.game import TTAGame


@dataclass(frozen=True)
class BronzeExample:
    decision: EncodedDecision
    target_indices: tuple[int, ...]
    seed: int
    seat: int


def bronze_indices(decision: EncodedDecision) -> tuple[int, ...]:
    return tuple(index for index, action in enumerate(decision.actions)
                 if isinstance(action, Build) and action.technology_id == "bronze")


def bronze_probability(logits: torch.Tensor, indices: tuple[int, ...]) -> float:
    return float(torch.softmax(logits, dim=-1)[list(indices)].sum()) if indices else 0.


def collect_opening(model, tensorizer, *, seeds: range, device: str,
                    logit_bias: float, max_actions: int = 100
                    ) -> tuple[list[BronzeExample], dict]:
    if logit_bias < 0 or max_actions <= 0:
        raise ValueError("logit bias must be nonnegative and action limit positive")
    examples: list[BronzeExample] = []
    stats = {"games": 0, "seats_with_legal_bronze": 0,
             "first_turn_bronze": 0, "first_turn_bronze_without_target": 0,
             "actions": 0}
    model.eval()
    for seed in seeds:
        game = TTAGame(2, seed=seed)
        generators = [torch.Generator(device=device).manual_seed(seed * 100 + seat)
                      for seat in range(2)]
        first_turn_done = [False, False]
        target_saved = [False, False]
        built_bronze = [False, False]
        for _ in range(max_actions):
            if all(first_turn_done) or game.phase == "game_over":
                break
            seat = game.decision_player_ids()[0]
            age, phase = game.current_age, game.phase
            decision = encode_decision(game.observation(seat), seat,
                                       game.legal_actions(seat))
            target = (bronze_indices(decision) if age == 1
                      and phase == "civil_action" and not first_turn_done[seat]
                      and not built_bronze[seat] else ())
            if target and not target_saved[seat]:
                examples.append(BronzeExample(decision, target, seed, seat))
                target_saved[seat] = True
                stats["seats_with_legal_bronze"] += 1
            with torch.inference_mode():
                logits, _ = model(tensorizer.transform([decision], device=device))
                sampling_logits = logits[0].clone()
                if target:
                    sampling_logits[list(target)] += logit_bias
                action, _, _ = sample_action(sampling_logits, decision,
                                             generator=generators[seat])
            game.apply(seat, action)
            stats["actions"] += 1
            if (age == 1 and phase == "civil_action" and isinstance(action, Build)
                    and action.technology_id == "bronze" and not first_turn_done[seat]):
                built_bronze[seat] = True
            if age == 1 and phase == "civil_action" and isinstance(action, EndTurn):
                first_turn_done[seat] = True
        else:
            raise RuntimeError(f"opening seed {seed} exceeded {max_actions} actions")
        if not all(first_turn_done):
            raise RuntimeError(f"opening seed {seed} did not finish both first Age I turns")
        stats["games"] += 1
        stats["first_turn_bronze"] += sum(built_bronze)
        stats["first_turn_bronze_without_target"] += sum(
            built_bronze[seat] and not target_saved[seat] for seat in range(2))
    return examples, stats


def _target_mask(examples: list[BronzeExample], width: int,
                 device: torch.device) -> torch.Tensor:
    mask = torch.zeros((len(examples), width), dtype=torch.bool, device=device)
    for row, example in enumerate(examples):
        mask[row, list(example.target_indices)] = True
    return mask


def train_bronze_bc(model, tensorizer, examples: list[BronzeExample], *,
                    validation_seeds: set[int], learning_rate: float,
                    epochs: int, batch_size: int, anchor_weight: float,
                    seed: int = 17) -> tuple[torch.optim.Optimizer, dict]:
    if (len(examples) < 2 or not validation_seeds or learning_rate <= 0
            or epochs <= 0 or batch_size <= 0 or anchor_weight < 0):
        raise ValueError("invalid BC data or training settings")
    train = [item for item in examples if item.seed not in validation_seeds]
    validation = [item for item in examples if item.seed in validation_seeds]
    if not train or not validation:
        raise ValueError("train and validation need legal Bronze examples")
    device = next(model.parameters()).device
    anchor = deepcopy(model).eval()
    for parameter in anchor.parameters():
        parameter.requires_grad_(False)
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    generator = torch.Generator().manual_seed(seed)

    def measure() -> dict[str, float]:
        losses, probabilities = [], []
        correct = 0
        model.eval()
        with torch.inference_mode():
            for item in validation:
                inputs = tensorizer.transform([item.decision], device=device)
                logits, _ = model(inputs)
                log_probs = torch.log_softmax(logits[0], dim=-1)
                losses.append(float(-torch.logsumexp(
                    log_probs[list(item.target_indices)], dim=0)))
                probabilities.append(bronze_probability(logits[0], item.target_indices))
                correct += int(int(logits[0].argmax()) in item.target_indices)
        return {"bronze_nll": sum(losses) / len(losses),
                "bronze_probability": sum(probabilities) / len(probabilities),
                "bronze_top1": correct / len(validation)}

    history = [{"epoch": 0, **measure()}]
    best_loss = history[0]["bronze_nll"]
    best_state = deepcopy(model.state_dict())
    best_optimizer_state = deepcopy(optimizer.state_dict())
    for epoch in range(1, epochs + 1):
        order = torch.randperm(len(train), generator=generator).tolist()
        model.eval()
        for start in range(0, len(order), batch_size):
            group = [train[index] for index in order[start:start + batch_size]]
            inputs = tensorizer.transform([item.decision for item in group],
                                          device=device)
            target_mask = _target_mask(group, inputs.action_mask.shape[1], device)
            logits, _ = model(inputs)
            with torch.inference_mode():
                old_logits, _ = anchor(inputs)
            new_log = torch.log_softmax(logits, dim=-1)
            old_log = torch.log_softmax(old_logits, dim=-1)
            bc_loss = -torch.logsumexp(new_log.masked_fill(~target_mask, -torch.inf),
                                       dim=-1).mean()
            kl = (old_log.exp() * (old_log.masked_fill(~inputs.action_mask, 0)
                                  - new_log.masked_fill(~inputs.action_mask, 0))).sum(-1).mean()
            loss = bc_loss + anchor_weight * kl
            if not torch.isfinite(loss):
                raise ValueError("non-finite Bronze BC loss")
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=True)
            optimizer.step()
        metrics = {"epoch": epoch, **measure()}
        history.append(metrics)
        if metrics["bronze_nll"] < best_loss:
            best_loss = metrics["bronze_nll"]
            best_state = deepcopy(model.state_dict())
            best_optimizer_state = deepcopy(optimizer.state_dict())
    model.load_state_dict(best_state)
    optimizer.load_state_dict(best_optimizer_state)
    return optimizer, {"train_positions": len(train),
                       "validation_positions": len(validation),
                       "train_seeds": len({item.seed for item in train}),
                       "validation_seeds": len({item.seed for item in validation}),
                       "history": history, "best_validation_bronze_nll": best_loss}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--seed-start", type=int, required=True)
    parser.add_argument("--seed-count", type=int, default=300)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--logit-bias", type=float, default=8.)
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    parser.add_argument("--anchor-weight", type=float, default=.2)
    args = parser.parse_args()
    if (args.seed_count < 10 or args.logit_bias < 0 or args.epochs <= 0
            or args.batch_size <= 0 or args.learning_rate <= 0
            or args.anchor_weight < 0):
        parser.error("need at least 10 seeds and valid nonnegative settings")
    if args.output.exists() or args.report.exists() or args.output.resolve() == args.source.resolve():
        parser.error("source must differ from new, unused output paths")
    torch.set_num_threads(1)
    model, tensorizer, _, iteration, config = load_checkpoint(
        args.source, learning_rate=args.learning_rate, device=args.device)
    seeds = range(args.seed_start, args.seed_start + args.seed_count)
    validation_seeds = set(list(seeds)[-max(2, args.seed_count // 5):])
    examples, collection = collect_opening(
        model, tensorizer, seeds=seeds, device=args.device,
        logit_bias=args.logit_bias)
    holdout_seeds = range(min(validation_seeds), max(validation_seeds) + 1)
    _, holdout_before = collect_opening(
        model, tensorizer, seeds=holdout_seeds, device=args.device, logit_bias=0.)
    optimizer, training = train_bronze_bc(
        model, tensorizer, examples, validation_seeds=validation_seeds,
        learning_rate=args.learning_rate, epochs=args.epochs,
        batch_size=args.batch_size, anchor_weight=args.anchor_weight)
    _, holdout_after = collect_opening(
        model, tensorizer, seeds=holdout_seeds, device=args.device, logit_bias=0.)
    model_config = {name: config[name] for name in ("width", "heads", "layers")}
    output_config = {**config, "opening_bronze_bc": {
        "source": str(args.source), "seed_start": args.seed_start,
        "seed_count": args.seed_count, "logit_bias": args.logit_bias,
        "epochs": args.epochs, "anchor_weight": args.anchor_weight}}
    save_checkpoint(args.output, model, optimizer, tensorizer,
                    iteration=iteration, config=output_config,
                    model_config=model_config)
    report = {"source": str(args.source), "output": str(args.output),
              "iteration": iteration, "collection": collection,
              "holdout_unbiased_before": holdout_before,
              "holdout_unbiased_after": holdout_after,
              "training": training, "validation_seed_start": min(validation_seeds),
              "limitations": ["Synthetic Bronze labels are a targeted rule, not human demonstrations",
                              "Only opening prefixes were collected; battle strength requires independent evaluation",
                              "Saved optimizer is for BC; use a fresh optimizer for any later PPO run"]}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(json.dumps({"collection": collection, "training": training,
                      "holdout_unbiased_before": holdout_before,
                      "holdout_unbiased_after": holdout_after},
                     ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
