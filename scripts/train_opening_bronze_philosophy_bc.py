"""Teach the first Age I turn Bronze and second Age I turn Philosophy.

Teacher forcing only constructs BC examples. Holdout rollouts and the saved
checkpoint use the learned policy without any forced actions.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path

import torch

from tta.ai.lite_train import load_checkpoint, save_checkpoint
from tta.ai.tensorization import EncodedDecision, encode_decision, sample_action
from tta.engine.actions import Build, EndTurn, IncreasePopulation
from tta.engine.game import TTAGame


@dataclass(frozen=True)
class OpeningExample:
    decision: EncodedDecision
    target_indices: tuple[int, ...]
    target: str
    seed: int
    seat: int


def build_indices(decision: EncodedDecision, technology_id: str) -> tuple[int, ...]:
    return tuple(index for index, action in enumerate(decision.actions)
                 if isinstance(action, Build)
                 and action.technology_id == technology_id)


def collect_opening(model, tensorizer, *, seeds: range, device: str,
                    teacher_force: bool, max_actions: int = 160
                    ) -> tuple[list[OpeningExample], dict]:
    if max_actions <= 0:
        raise ValueError("action limit must be positive")
    examples: list[OpeningExample] = []
    stats: dict[str, int] = defaultdict(int)
    model.eval()
    for seed in seeds:
        game = TTAGame(2, seed=seed)
        generators = [torch.Generator(device=device).manual_seed(seed * 100 + seat)
                      for seat in range(2)]
        age_i_turns_done = [0, 0]
        built_bronze = [False, False]
        built_philosophy = [False, False]
        first_turn_population_done = [False, False]
        target_saved = [{"bronze": False, "philosophy": False}
                        for _ in range(2)]
        had_legal = [{"bronze": False, "philosophy": False}
                     for _ in range(2)]
        for _ in range(max_actions):
            if all(turns >= 2 for turns in age_i_turns_done):
                break
            if game.phase == "game_over":
                raise RuntimeError(f"opening seed {seed} ended before both second Age I turns")
            seat = game.decision_player_ids()[0]
            age, phase = game.current_age, game.phase
            observation = game.observation(seat)
            decision = encode_decision(observation, seat,
                                       game.legal_actions(seat))
            target = None
            if age == 1 and phase == "civil_action":
                if age_i_turns_done[seat] == 0 and not built_bronze[seat]:
                    target = "bronze"
                elif (age_i_turns_done[seat] == 1 and built_bronze[seat]
                      and not built_philosophy[seat]):
                    target = "philosophy"
            population_indices = ()
            first_turn_population = None
            birth_pattern = (seed * 2 + seat) % 4
            if (teacher_force and age == 1 and phase == "civil_action"
                    and age_i_turns_done[seat] == 0
                    and not first_turn_population_done[seat]
                    and ((birth_pattern == 0 and not built_bronze[seat])
                         or (birth_pattern == 1 and built_bronze[seat]))):
                population_indices = tuple(
                    index for index, action in enumerate(decision.actions)
                    if isinstance(action, IncreasePopulation))
                if population_indices:
                    target = None
                    first_turn_population = ("before_bronze" if birth_pattern == 0
                                             else "after_bronze")
            indices = build_indices(decision, target) if target else ()
            if indices:
                had_legal[seat][target] = True
                if teacher_force and not target_saved[seat][target]:
                    examples.append(OpeningExample(decision, indices, target,
                                                   seed, seat))
                    target_saved[seat][target] = True
            if (teacher_force and target == "philosophy" and not indices
                    and observation["players"][seat]["worker_pool"] == 0):
                population_indices = tuple(
                    index for index, action in enumerate(decision.actions)
                    if isinstance(action, IncreasePopulation))
            with torch.inference_mode():
                logits, _ = model(tensorizer.transform([decision], device=device))
                sampling_logits = logits[0].clone()
                forced_indices = indices or population_indices
                if teacher_force and forced_indices:
                    sampling_logits.fill_(-1e9)
                    sampling_logits[list(forced_indices)] = logits[0][list(forced_indices)]
                action, _, _ = sample_action(sampling_logits, decision,
                                             generator=generators[seat])
            if population_indices:
                if first_turn_population:
                    first_turn_population_done[seat] = True
                    stats[f"unlabeled_population_first_turn_{first_turn_population}"] += 1
                else:
                    stats["unlabeled_population_second_turn"] += 1
            game.apply(seat, action)
            stats["actions"] += 1
            if age == 1 and phase == "civil_action":
                if isinstance(action, Build) and action.technology_id == "bronze" \
                        and age_i_turns_done[seat] == 0:
                    built_bronze[seat] = True
                if isinstance(action, Build) and action.technology_id == "philosophy" \
                        and age_i_turns_done[seat] == 1:
                    built_philosophy[seat] = True
                if isinstance(action, EndTurn):
                    age_i_turns_done[seat] += 1
        else:
            raise RuntimeError(f"opening seed {seed} exceeded {max_actions} actions")
        if not all(turns >= 2 for turns in age_i_turns_done):
            raise RuntimeError(f"opening seed {seed} did not finish both second Age I turns")
        stats["games"] += 1
        for seat in range(2):
            stats["seats_with_legal_bronze"] += had_legal[seat]["bronze"]
            stats["seats_with_legal_philosophy_after_bronze"] += had_legal[seat]["philosophy"]
            stats["first_turn_bronze"] += built_bronze[seat]
            stats["second_turn_philosophy_after_bronze"] += built_philosophy[seat]
            stats["bronze_without_legal_followup"] += (
                built_bronze[seat] and not had_legal[seat]["philosophy"])
    return examples, dict(stats)


def train_opening_bc(model, tensorizer, examples: list[OpeningExample], *,
                     validation_seeds: set[int], learning_rate: float,
                     epochs: int, batch_size: int, anchor_weight: float,
                     seed: int = 17) -> tuple[torch.optim.Optimizer, dict]:
    if (len(examples) < 2 or not validation_seeds or learning_rate <= 0
            or epochs <= 0 or batch_size <= 0 or anchor_weight < 0):
        raise ValueError("invalid BC data or training settings")
    train = [item for item in examples if item.seed not in validation_seeds]
    validation = [item for item in examples if item.seed in validation_seeds]
    if not train or not validation or any(
            not any(item.target == target for item in group)
            for group in (train, validation) for target in ("bronze", "philosophy")):
        raise ValueError("train and validation each need both Bronze and Philosophy examples")
    device = next(model.parameters()).device
    anchor = deepcopy(model).eval()
    for parameter in anchor.parameters():
        parameter.requires_grad_(False)
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    generator = torch.Generator().manual_seed(seed)

    def measure() -> dict[str, float]:
        values = defaultdict(list)
        model.eval()
        with torch.inference_mode():
            for item in validation:
                logits, _ = model(tensorizer.transform([item.decision], device=device))
                log_probs = torch.log_softmax(logits[0], dim=-1)
                probability = log_probs[list(item.target_indices)].exp().sum().item()
                values[f"{item.target}_probability"].append(probability)
                values[f"{item.target}_top1"].append(
                    float(int(logits[0].argmax()) in item.target_indices))
                values[f"{item.target}_nll"].append(-float(torch.logsumexp(
                    log_probs[list(item.target_indices)], dim=0)))
        return {key: sum(samples) / len(samples)
                for key, samples in values.items()}

    history = [{"epoch": 0, **measure()}]
    best_loss = sum(history[0][f"{target}_nll"]
                    for target in ("bronze", "philosophy"))
    best_state = deepcopy(model.state_dict())
    best_optimizer_state = deepcopy(optimizer.state_dict())
    for epoch in range(1, epochs + 1):
        order = torch.randperm(len(train), generator=generator).tolist()
        model.train()
        for start in range(0, len(order), batch_size):
            group = [train[index] for index in order[start:start + batch_size]]
            inputs = tensorizer.transform([item.decision for item in group],
                                          device=device)
            target_mask = torch.zeros_like(inputs.action_mask)
            for row, item in enumerate(group):
                target_mask[row, list(item.target_indices)] = True
            logits, _ = model(inputs)
            with torch.inference_mode():
                old_logits, _ = anchor(inputs)
            new_log = torch.log_softmax(logits, dim=-1)
            old_log = torch.log_softmax(old_logits, dim=-1)
            example_losses = -torch.logsumexp(
                new_log.masked_fill(~target_mask, -torch.inf), dim=-1)
            # Bronze is easy to collect, while the Philosophy state requires
            # the model's other actions to leave a worker and an urban slot.
            # Give both labels comparable weight even when the sample counts differ.
            bc_loss = torch.stack([
                example_losses[[item.target == target for item in group]].mean()
                for target in ("bronze", "philosophy")
                if any(item.target == target for item in group)
            ]).mean()
            kl = (old_log.exp() * (old_log.masked_fill(~inputs.action_mask, 0)
                                  - new_log.masked_fill(~inputs.action_mask, 0))).sum(-1).mean()
            loss = bc_loss + anchor_weight * kl
            if not torch.isfinite(loss):
                raise ValueError("non-finite opening BC loss")
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=True)
            optimizer.step()
        metrics = {"epoch": epoch, **measure()}
        history.append(metrics)
        total_loss = sum(metrics[f"{target}_nll"]
                         for target in ("bronze", "philosophy"))
        if total_loss < best_loss:
            best_loss = total_loss
            best_state = deepcopy(model.state_dict())
            best_optimizer_state = deepcopy(optimizer.state_dict())
    model.load_state_dict(best_state)
    optimizer.load_state_dict(best_optimizer_state)
    return optimizer, {"train_positions": len(train),
                       "validation_positions": len(validation),
                       "train_seeds": len({item.seed for item in train}),
                       "validation_seeds": len({item.seed for item in validation}),
                       "history": history, "best_validation_nll_sum": best_loss}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--seed-start", type=int, required=True)
    parser.add_argument("--seed-count", type=int, default=300)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    parser.add_argument("--anchor-weight", type=float, default=.2)
    args = parser.parse_args()
    if (args.seed_count < 10 or args.epochs <= 0 or args.batch_size <= 0
            or args.learning_rate <= 0 or args.anchor_weight < 0):
        parser.error("need at least 10 seeds and valid nonnegative settings")
    if args.output.exists() or args.report.exists() or args.output.resolve() == args.source.resolve():
        parser.error("source must differ from new, unused output paths")
    torch.set_num_threads(1)
    model, tensorizer, _, iteration, config = load_checkpoint(
        args.source, learning_rate=args.learning_rate, device=args.device)
    seeds = range(args.seed_start, args.seed_start + args.seed_count)
    validation_seeds = set(list(seeds)[-max(2, args.seed_count // 5):])
    examples, collection = collect_opening(
        model, tensorizer, seeds=seeds, device=args.device, teacher_force=True)
    holdout = range(args.seed_start + args.seed_count,
                    args.seed_start + args.seed_count + max(2, args.seed_count // 5))
    _, before = collect_opening(model, tensorizer, seeds=holdout,
                                device=args.device, teacher_force=False)
    optimizer, training = train_opening_bc(
        model, tensorizer, examples, validation_seeds=validation_seeds,
        learning_rate=args.learning_rate, epochs=args.epochs,
        batch_size=args.batch_size, anchor_weight=args.anchor_weight)
    _, after = collect_opening(model, tensorizer, seeds=holdout,
                               device=args.device, teacher_force=False)
    output_config = {**config, "opening_bronze_philosophy_bc": {
        "source": str(args.source), "seed_start": args.seed_start,
        "seed_count": args.seed_count, "epochs": args.epochs,
        "anchor_weight": args.anchor_weight}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    save_checkpoint(args.output, model, optimizer, tensorizer,
                    iteration=iteration, config=output_config,
                    model_config={key: config[key] for key in ("width", "heads", "layers")})
    report = {"source": str(args.source), "output": str(args.output),
              "iteration": iteration, "collection": collection,
              "holdout_unbiased_before": before, "holdout_unbiased_after": after,
              "training": training, "validation_seed_start": min(validation_seeds),
              "holdout_seed_start": holdout.start,
              "limitations": ["Synthetic opening labels encode a rule, not human demonstrations",
                              "Opening holdout uses independent seeds; battle strength needs full games",
                              "Saved optimizer is for BC; use a fresh optimizer for later PPO"]}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(json.dumps({"collection": collection, "training": training,
                      "holdout_unbiased_before": before,
                      "holdout_unbiased_after": after}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
