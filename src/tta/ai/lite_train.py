"""Small, reproducible two-seat self-play PPO experiment."""

from __future__ import annotations

from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path
from time import perf_counter
import sys
import traceback
from typing import Any, Mapping, Sequence
from uuid import uuid4

import torch

from tta.agents.random_agent import RandomAgent
from tta.agents.transformer_agent import TransformerAgent
from tta.ai.card_effect_observation import uses_card_effects
from tta.engine.actions import (Action, Build, BuildMilitaryUnit, Destroy, DisbandMilitaryUnit,
                                EndTurn, TakeCard, SubmitEventChoice, IncreasePopulation, PlayPopulationActionCard, PlayBuildActionCard,
                                action_to_data)
from tta.ai.income_reward import (OrdinaryIncomeRecorder, income_reward,
                                  income_reward_v2, income_v3_progress_event,
                                  income_v4_government_reward,
                                  income_v4_population_reward, income_v4_turn_penalties,
                                  income_v5_civil_capacity_reward,
                                  opening_bronze_reward,
                                  INCOME_V4_UNUSED_CIVIL_PENALTY,
                                  INCOME_V4_CORRUPTION_PENALTY,
                                  INCOME_V4_UPRISING_PENALTY,
                                  INCOME_V4_GOVERNMENT_CIVIL_BONUS,
                                  INCOME_V4_POPULATION_BONUS,
                                  INCOME_V5_CIVIL_CAPACITY_BONUS,
                                  INCOME_V5_CIVIL_CAPACITY_CAP,
                                  INCOME_V5_DISCONTENT_PENALTY)
from tta.ai.income_v6 import V6Rewards
from tta.ai.war_reward import resolved_war_culture_reward
from tta.ai.tensorization import (DecisionTensorizer, EncodedDecision, encode_decision,
                                  sample_action)
from tta.ai.transformer import ActionConditionedTransformer, TransformerInputs
from tta.ai.reward_diagnostics import (corruption_penalty, economic_components,
                                       potential_delta, settled_corruption)
from tta.engine.game import TTAGame


MODEL_CONFIG = {"width": 32, "heads": 4, "layers": 1}
CHECKPOINT_VERSION = 2
INFERENCE_CHECKPOINT_FORMAT = "tta-lite-inference-v1"


def archive_failure(game: TTAGame, directory: Path | None, *, label: str,
                    error: BaseException, numeric_mode: str) -> None:
    if directory is None:
        return
    try:
        directory.mkdir(parents=True, exist_ok=True)
        stem = directory / f"{label}-{uuid4().hex}"
        stem.with_suffix(".jsonl").write_text(game.to_jsonl(), encoding="utf-8")
        metadata = {"label": label, "phase": game.phase,
                    "decision_player_ids": list(game.decision_player_ids()),
                    "actions": len(game.action_history), "numeric_mode": numeric_mode,
                    "error": f"{type(error).__name__}: {error}",
                    "traceback": "".join(traceback.format_exception(error))}
        stem.with_suffix(".json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        error.add_note(f"failure archive: {stem}")
    except Exception as archive_error:
        error.add_note(f"failure archive could not be written: {archive_error}")


def synchronized_time(device: torch.device | str) -> float:
    if torch.device(device).type == "cuda":
        torch.cuda.synchronize(device)
    return perf_counter()


@dataclass(frozen=True)
class TrainingSample:
    decision: EncodedDecision
    player_id: int
    action_index: int
    old_log_probability: float
    old_value: float
    reward: float
    advantage: float | None = None
    prepared_inputs: TransformerInputs | None = None
    temperature: float = 1.0


def create_tensorizer(*, numeric_mode: str = "raw") -> DecisionTensorizer:
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    return DecisionTensorizer([decision], numeric_mode=numeric_mode)


def create_model(tensorizer: DecisionTensorizer, *,
                 model_config: Mapping[str, int] | None = None) -> ActionConditionedTransformer:
    return ActionConditionedTransformer(**tensorizer.model_kwargs,
                                        **(MODEL_CONFIG if model_config is None else model_config))


def terminal_rewards(standings: Sequence[Mapping[str, Any]],
                     player_count: int) -> tuple[float, ...]:
    winners = {row["player_id"] for row in standings if row["rank"] == 1}
    if not winners or any(seat not in range(player_count) for seat in winners):
        raise ValueError("invalid terminal standings")
    return tuple((1 / len(winners) if seat in winners else 0) - 1 / player_count
                 for seat in range(player_count))


def economic_potentials(game: TTAGame) -> tuple[float, ...]:
    return tuple(sum(economic_components(game.observation(seat)["players"][seat]).values())
                 for seat in range(len(game.players)))


def economic_targets(actors: Sequence[int], old_values: Sequence[float],
                     step_rewards: Sequence[Sequence[float]], *,
                     gae_lambda: float = .95,
                     value_target: str = "gae") -> tuple[list[float], list[float]]:
    if value_target not in ("gae", "mc"):
        raise ValueError("value_target must be gae or mc")
    if len(actors) != len(old_values) or len(actors) != len(step_rewards):
        raise ValueError("actors, values and step rewards must align")
    if not 0 <= gae_lambda <= 1:
        raise ValueError("GAE lambda must be in [0, 1]")
    player_count = len(step_rewards[0]) if step_rewards else 0
    if any(len(rewards) != player_count for rewards in step_rewards):
        raise ValueError("step reward seats must align")
    targets = [0.] * len(actors)
    advantages = [0.] * len(actors)
    for seat in range(player_count):
        next_index = len(actors)
        next_value = 0.
        running_advantage = 0.
        remaining_return = 0.
        for index in reversed([index for index, actor in enumerate(actors) if actor == seat]):
            interval_reward = sum(step_rewards[step][seat]
                                  for step in range(index, next_index))
            delta = interval_reward + next_value - old_values[index]
            running_advantage = delta + gae_lambda * running_advantage
            advantages[index] = running_advantage
            remaining_return += interval_reward
            targets[index] = (remaining_return if value_target == "mc"
                              else running_advantage + old_values[index])
            next_index = index
            next_value = old_values[index]
    return targets, advantages


def play_selfplay(model: ActionConditionedTransformer,
                  tensorizer: DecisionTensorizer, *, seed: int,
                  max_actions: int, archive_dir: Path | None = None,
                  temperature: float = 1.0,
                  opening_filter_actions: int = 0,
                  reward_mode: str = "terminal", economic_scale: float = .03,
                  gae_lambda: float = .95, income_scale: float = .001,
                  value_target: str = "gae",
                  ore_weights: tuple[float, float, float, float] | None = None,
                  food_weights: tuple[float, float, float, float] | None = None,
                  terminal_gae: bool = False,
                  early_destroy_penalty: float = 0., destroy_penalty_actions: int = 60,
                  war_culture_scale: float = 0., opening_bronze_bonus: float | None = None,
                  unused_civil_penalty: float = INCOME_V4_UNUSED_CIVIL_PENALTY,
                  corruption_penalty_scale: float = INCOME_V4_CORRUPTION_PENALTY,
                  uprising_penalty: float = INCOME_V4_UPRISING_PENALTY,
                  discontent_penalty: float = INCOME_V5_DISCONTENT_PENALTY,
                  government_civil_bonus: float = INCOME_V4_GOVERNMENT_CIVIL_BONUS,
                  population_bonus: float = INCOME_V4_POPULATION_BONUS,
                  civil_capacity_bonus: float = INCOME_V5_CIVIL_CAPACITY_BONUS,
                  opening_mode: str = "standard",
                  ) -> tuple[list[TrainingSample], dict[str, Any]]:
    if opening_bronze_bonus is None:
        opening_bronze_bonus = .03 if reward_mode == "income_v6" else 0.
    if value_target not in ("gae", "mc"):
        raise ValueError("value_target must be gae or mc")
    if max_actions <= 0 or opening_filter_actions < 0:
        raise ValueError("action limits must be valid")
    if reward_mode not in ("terminal", "economic_v1", "income_v1", "income_v2", "income_v3", "income_v4", "income_v5", "income_v6") or economic_scale <= 0:
        raise ValueError("reward mode and economic scale must be valid")
    if (income_scale <= 0 or early_destroy_penalty < 0 or destroy_penalty_actions < 0
            or war_culture_scale < 0 or opening_bronze_bonus < 0
            or (ore_weights is not None and (len(ore_weights) != 4 or
                                             any(weight < 0 for weight in ore_weights)))
            or (food_weights is not None and (len(food_weights) != 4 or
                                              any(weight < 0 for weight in food_weights)))
            or min(unused_civil_penalty, corruption_penalty_scale,
                   uprising_penalty, discontent_penalty,
                   government_civil_bonus, population_bonus,
                   civil_capacity_bonus) < 0):
        raise ValueError("income scale and destruction penalty must be valid")
    if early_destroy_penalty and reward_mode not in ("income_v1", "income_v2", "income_v3", "income_v4", "income_v5", "income_v6"):
        raise ValueError("early destruction penalty requires an income reward mode")
    if war_culture_scale and reward_mode not in ("income_v1", "income_v2", "income_v3", "income_v4", "income_v5", "income_v6"):
        raise ValueError("war culture reward requires an income reward mode")
    if opening_bronze_bonus and reward_mode not in ("income_v3", "income_v4", "income_v5", "income_v6"):
        raise ValueError("opening bronze bonus requires income_v3, income_v4 or income_v5 reward mode")
    if ore_weights is not None and reward_mode not in ("income_v2", "income_v3", "income_v4", "income_v5", "income_v6"):
        raise ValueError("ore weights require income_v2, income_v3, income_v4 or income_v5")
    if food_weights is not None and reward_mode not in ("income_v2", "income_v3", "income_v4", "income_v5", "income_v6"):
        raise ValueError("food weights require income_v2, income_v3, income_v4 or income_v5")
    if terminal_gae and reward_mode != "terminal":
        raise ValueError("terminal GAE requires terminal reward mode")
    if not 0 <= gae_lambda <= 1:
        raise ValueError("GAE lambda must be in [0, 1]")
    game = TTAGame(2, seed=seed)
    try:
        return _play_selfplay(model, tensorizer, game=game, seed=seed,
                              max_actions=max_actions, temperature=temperature,
                              opening_filter_actions=opening_filter_actions,
                              reward_mode=reward_mode, economic_scale=economic_scale,
                              gae_lambda=gae_lambda, income_scale=income_scale, value_target=value_target,
                              ore_weights=ore_weights,
                              food_weights=food_weights,
                              terminal_gae=terminal_gae,
                              early_destroy_penalty=early_destroy_penalty,
                              destroy_penalty_actions=destroy_penalty_actions,
                              war_culture_scale=war_culture_scale,
                              opening_bronze_bonus=opening_bronze_bonus,
                              unused_civil_penalty=unused_civil_penalty,
                              corruption_penalty_scale=corruption_penalty_scale,
                              uprising_penalty=uprising_penalty,
                              discontent_penalty=discontent_penalty,
                              government_civil_bonus=government_civil_bonus,
                              population_bonus=population_bonus,
                              civil_capacity_bonus=civil_capacity_bonus, opening_mode=opening_mode)
    except Exception as error:
        archive_failure(game, archive_dir, label=f"selfplay-seed-{seed}",
                        error=error, numeric_mode=tensorizer.numeric_mode)
        raise


def _opening_excluded(action: Action) -> bool:
    return ((isinstance(action, Destroy) and action.technology_id == "bronze")
            or (isinstance(action, DisbandMilitaryUnit)
                and action.technology_id == "warriors"))


def filter_opening_actions(actions: Sequence[Action], *, action_count: int,
                           opening_filter_actions: int) -> tuple[Action, ...]:
    if action_count < 0 or opening_filter_actions < 0:
        raise ValueError("action limits must be nonnegative")
    if action_count >= opening_filter_actions:
        return tuple(actions)
    filtered = tuple(action for action in actions if not _opening_excluded(action))
    return filtered or tuple(actions)


def opening_goal(action: Action) -> str | None:
    if isinstance(action, SubmitEventChoice) and action.effect_id == "development_of_civilization":
        if action.choice == "increase_population":
            return "population"
        if action.choice == "build" and action.technology_id == "philosophy":
            return "philosophy"
    if isinstance(action, (Build, PlayBuildActionCard)):
        return action.technology_id
    if isinstance(action, (IncreasePopulation, PlayPopulationActionCard)):
        return "population"
    return None


def early_destroy_reward(action: Action, *, action_count: int,
                         penalty: float, action_limit: int) -> float:
    return (-penalty if isinstance(action, Destroy) and action_count < action_limit
            else 0.)


def _play_selfplay(model: ActionConditionedTransformer,
                   tensorizer: DecisionTensorizer, *, game: TTAGame, seed: int,
                   max_actions: int, opening_filter_actions: int = 0,
                   temperature: float = 1.0,
                   reward_mode: str = "terminal", economic_scale: float = .03,
                   gae_lambda: float = .95, income_scale: float = .001,
                  value_target: str = "gae",
                   ore_weights: tuple[float, float, float, float] | None = None,
                   food_weights: tuple[float, float, float, float] | None = None,
                   terminal_gae: bool = False,
                   early_destroy_penalty: float = 0., destroy_penalty_actions: int = 60,
                   war_culture_scale: float = 0., opening_bronze_bonus: float = 0.,
                   unused_civil_penalty: float = INCOME_V4_UNUSED_CIVIL_PENALTY,
                   corruption_penalty_scale: float = INCOME_V4_CORRUPTION_PENALTY,
                   uprising_penalty: float = INCOME_V4_UPRISING_PENALTY,
                   discontent_penalty: float = INCOME_V5_DISCONTENT_PENALTY,
                   government_civil_bonus: float = INCOME_V4_GOVERNMENT_CIVIL_BONUS,
                   population_bonus: float = INCOME_V4_POPULATION_BONUS,
                   civil_capacity_bonus: float = INCOME_V5_CIVIL_CAPACITY_BONUS,
                  opening_mode: str = "standard",
                   initial_reward_context: Mapping[str, Any] | None = None,
                   ) -> tuple[list[TrainingSample], dict[str, Any]]:
    if not isfinite(temperature) or temperature <= 0:
        raise ValueError("temperature must be positive and finite")
    device = next(model.parameters()).device
    generators = [torch.Generator(device=device).manual_seed(seed * 100 + seat)
                  for seat in range(2)]
    model.eval()
    timing = {"prepare_seconds": 0.0, "inference_seconds": 0.0,
              "apply_seconds": 0.0}
    suppressed_candidates = 0
    filter_fallbacks = 0
    steps: list[tuple[EncodedDecision, int, int, float, float,
                      TransformerInputs]] = []
    step_rewards: list[tuple[float, ...]] = []
    potential_totals = [0., 0.]
    corruption_totals = [0., 0.]
    income_totals = [{"food": 0, "ore": 0, "science": 0} for _ in range(2)]
    income_reward_totals = [0., 0.]
    progress_reward_totals = [{"take": 0., "develop": 0.} for _ in range(2)]
    progress_event_counts = [{"take": 0, "develop": 0} for _ in range(2)]
    rewarded_progress = [set(), set()]
    first_age_i_turn_ended = [False, False]
    bronze_bonus_paid = [False, False]
    bronze_bonus_totals = [0., 0.]
    war_culture_reward_totals = [0., 0.]
    destroy_penalty_totals = [0., 0.]
    penalized_destroys = [0, 0]
    turn_penalty_totals = [{"unused_civil": 0., "corruption": 0.,
                            "uprising": 0., "discontent": 0.}
                           for _ in range(2)]
    turn_penalty_counts = [{"unused_civil": 0, "corruption": 0,
                            "uprising": 0, "discontent": 0}
                           for _ in range(2)]
    government_bonus_totals = [0., 0.]
    government_bonus_counts = [0, 0]
    civil_capacity_highs = [player.base_civil_actions for player in game.players]
    civil_capacity_bonus_totals = [0., 0.]
    civil_capacity_bonus_counts = [0, 0]
    civil_capacity_bonus_sources = [
        {key: 0. for key in ("government", "technology", "wonder", "colony", "leader", "other")}
        for _ in game.players]
    population_bonus_totals = [0., 0.]
    population_bonus_counts = [0, 0]
    v6 = V6Rewards(game.players) if reward_mode == "income_v6" else None
    if initial_reward_context is not None:
        if reward_mode != "income_v6" or opening_mode != "standard" or opening_filter_actions:
            raise ValueError("midgame context requires unfiltered standard income_v6")
        v6 = V6Rewards.from_context(game.players, initial_reward_context)
        bronze_bonus_paid = list(initial_reward_context["bronze_paid"])
        first_age_i_turn_ended = list(initial_reward_context["first_age_i_ended"])
        civil_capacity_highs = list(initial_reward_context["civil_capacity_highs"])
    initial_bronze_paid = list(bronze_bonus_paid)
    initial_v6_totals = [dict(x) for x in v6.totals] if v6 else []
    initial_v6_counts = [dict(x) for x in v6.counts] if v6 else []
    potentials = economic_potentials(game) if reward_mode == "economic_v1" else ()
    income_recorder = (OrdinaryIncomeRecorder(game)
                       if reward_mode in ("income_v1", "income_v2", "income_v3", "income_v4", "income_v5", "income_v6") else None)
    age_iii_deck_total = (len(game._setup_record["age_iii_civil_order"])
                          if reward_mode in ("income_v2", "income_v3", "income_v4", "income_v5", "income_v6") else None)
    if opening_mode not in ("standard", "free", "bronze-philosophy"):
        raise ValueError(f"unknown opening mode: {opening_mode}")
    ended = [0, 0]
    milestones = [{}, {}]
    unavailable = [[], []]
    end_steps = [[], []]
    first_sample = [None, None]
    while game.phase != "game_over" and len(steps) < max_actions:
        started = synchronized_time(device)
        player_id = game.decision_player_ids()[0]
        legal_actions = game.legal_actions(player_id)
        actions = filter_opening_actions(
            legal_actions, action_count=len(game.action_history),
            opening_filter_actions=opening_filter_actions)
        if len(game.action_history) < opening_filter_actions:
            suppressed_candidates += len(legal_actions) - len(actions)
            filter_fallbacks += int(bool(legal_actions)
                                    and all(_opening_excluded(action)
                                            for action in legal_actions))
        turn = ended[player_id] + 1
        goals = milestones[player_id]
        if opening_mode != "standard" and turn > 2 and first_sample[player_id] is None:
            first_sample[player_id] = len(steps)
        if (opening_mode == "bronze-philosophy" and game.phase == "event_choice"
                and turn <= 2 and "philosophy" not in goals):
            # Civilization's discount can satisfy either part of the opening.
            preferred = tuple(a for a in actions if opening_goal(a) in ("population", "philosophy"))
            actions = preferred or actions
        if opening_mode == "bronze-philosophy" and game.phase == "civil_action" and turn <= 2:
            if turn == 1 and "bronze" not in goals:
                target = "bronze"
            elif "population" not in goals:
                target = "population"
            elif turn == 2 and "philosophy" not in goals:
                target = "philosophy"
            else:
                target = None
            if target:
                preferred = tuple(a for a in actions if opening_goal(a) == target)
                if not preferred:
                    board = game.players[player_id]
                    unavailable[player_id].append({"step": len(steps), "turn": turn, "goal": target,
                                                   "workers": board.worker_pool, "ore": board.ore,
                                                   "food": board.food, "civil_actions": board.available_civil_actions})
                    if target == "philosophy" and not board.worker_pool:
                        preferred = tuple(a for a in actions if opening_goal(a) == "population")
                actions = preferred or actions
            elif turn == 1:
                # Keep the extra worker and bronze mine for next turn's lab.
                actions = tuple(a for a in actions if not isinstance(a, (Build, PlayBuildActionCard, BuildMilitaryUnit))
                                and not (isinstance(a, Destroy) and a.technology_id == "bronze")) or actions
        observation = game.observation(player_id)
        decision = encode_decision(observation, player_id, actions,
                                   card_effects=uses_card_effects(tensorizer))
        prepared_inputs = tensorizer.transform([decision])
        inputs = tensorizer.move_inputs(prepared_inputs, device=device)
        prepared = synchronized_time(device)
        with torch.inference_mode():
            logits, values = model(inputs)
            action, index, log_probability = sample_action(
                logits[0] / temperature, decision, generator=generators[player_id],
            )
        steps.append((decision, player_id, index, float(log_probability),
                      float(values[0]), prepared_inputs))
        inferred = synchronized_time(device)
        before_phase = game.phase
        before_civil_actions = game.players[player_id].base_civil_actions
        capacity_sources_before = (
            [(board.government.id, set(board.technologies),
              set(board.completed_wonders), set(board.colonies), board.leader)
             for board in game.players]
            if reward_mode in ("income_v5", "income_v6") else None)
        action_count = len(game.action_history)
        if income_recorder is not None:
            age = game.current_age
            age_iii_deck_remaining = (len(game.public_board.civil_deck)
                                      if age == 3 else None)
            science_before = game.players[player_id].science
            income_recorder.begin_step()
            pending_wars_before = set(game.pending_wars)
        progress_event = None
        if reward_mode in ("income_v3", "income_v4", "income_v5"):
            taken_card_id = None
            if isinstance(action, TakeCard):
                instance_id = game.public_board.civil_row[action.slot]
                taken_card_id = game.cards[instance_id].card.id
            progress_event = income_v3_progress_event(
                action, taken_card_id=taken_card_id,
                rewarded=rewarded_progress[player_id], income_scale=income_scale)
        bronze_reward = (opening_bronze_reward(
            action, age=age, phase=before_phase,
            first_age_i_turn_ended=first_age_i_turn_ended[player_id],
            already_rewarded=bronze_bonus_paid[player_id],
            bonus=opening_bronze_bonus) if opening_bronze_bonus else 0.)
        turn_penalties = (income_v4_turn_penalties(
            action, phase=before_phase, player=observation["players"][player_id],
            unused_civil_scale=unused_civil_penalty,
            corruption_scale=corruption_penalty_scale,
            uprising_scale=uprising_penalty, age=age,
            discontent_scale=(discontent_penalty if reward_mode in ("income_v5", "income_v6") else 0.))
            if reward_mode in ("income_v4", "income_v5", "income_v6") else None)
        population_reward = (income_v4_population_reward(
            action, scale=population_bonus) if reward_mode in ("income_v4", "income_v5", "income_v6") else 0.)
        if opening_mode != "standard" and before_phase in ("civil_action", "event_choice") and turn <= 2:
            goal = opening_goal(action)
            if goal in ("bronze", "population", "philosophy"):
                goals.setdefault(goal, turn)
            if isinstance(action, EndTurn):
                end_steps[player_id].append(len(steps) - 1)
                ended[player_id] += 1
        if v6 is None:
            game.apply(player_id, action)
        else:
            v6_amounts = v6.apply(game, player_id, action)
        population_bonus_totals[player_id] += population_reward
        population_bonus_counts[player_id] += int(population_reward > 0)
        government_reward = (income_v4_government_reward(
            action, before_civil_actions=before_civil_actions,
            after_civil_actions=game.players[player_id].base_civil_actions,
            scale=government_civil_bonus) if reward_mode == "income_v4" else 0.)
        government_bonus_totals[player_id] += government_reward
        government_bonus_counts[player_id] += int(government_reward > 0)
        civil_capacity_rewards = [0., 0.]
        if reward_mode in ("income_v5", "income_v6"):
            for seat, board in enumerate(game.players):
                bonus, civil_capacity_highs[seat] = income_v5_civil_capacity_reward(
                    civil_capacity_highs[seat], board.base_civil_actions,
                    scale=civil_capacity_bonus)
                civil_capacity_rewards[seat] = bonus
                civil_capacity_bonus_totals[seat] += bonus
                civil_capacity_bonus_counts[seat] += int(bonus > 0)
                if bonus:
                    old_government, old_technologies, old_wonders, old_colonies, old_leader = (
                        capacity_sources_before[seat])
                    source = ("government" if board.government.id != old_government else
                              "technology" if set(board.technologies) != old_technologies else
                              "wonder" if set(board.completed_wonders) != old_wonders else
                              "colony" if set(board.colonies) != old_colonies else
                              "leader" if board.leader != old_leader else "other")
                    civil_capacity_bonus_sources[seat][source] += bonus
        if turn_penalties is not None:
            for name, amount in turn_penalties.items():
                turn_penalty_totals[player_id][name] += amount
                turn_penalty_counts[player_id][name] += int(amount < 0)
        if bronze_reward:
            bronze_bonus_paid[player_id] = True
            bronze_bonus_totals[player_id] += bronze_reward
        if (opening_bronze_bonus and before_phase == "civil_action"
                and age == 1 and isinstance(action, EndTurn)):
            first_age_i_turn_ended[player_id] = True
        if progress_event is not None:
            stage, card_id, bonus = progress_event
            rewarded_progress[player_id].add((stage, card_id))
            progress_reward_totals[player_id][stage] += bonus
            progress_event_counts[player_id][stage] += 1
        if reward_mode == "economic_v1":
            terminal = game.phase == "game_over"
            after_potentials = (() if terminal else economic_potentials(game))
            paid = settled_corruption(before_phase, observation["players"][player_id],
                                      action_to_data(action), game.phase)
            penalty = corruption_penalty(paid)
            raw_rewards = []
            for seat in range(2):
                potential_change = potential_delta(
                    potentials[seat], 0 if terminal else after_potentials[seat],
                    terminal=terminal)
                potential_totals[seat] += potential_change
                if seat == player_id:
                    corruption_totals[seat] += penalty
                raw_rewards.append(economic_scale *
                                   (potential_change + (penalty if seat == player_id else 0.)))
            step_rewards.append(tuple(raw_rewards))
            potentials = after_potentials
        elif terminal_gae:
            step_rewards.append((0., 0.))
        elif income_recorder is not None:
            income = income_recorder.settled_income(
                player_id, action, before_phase, science_before)
            if income is None:
                gained_reward = 0.
            elif reward_mode in ("income_v2", "income_v3", "income_v4", "income_v5", "income_v6"):
                gained_reward = income_reward_v2(
                    income, age=age, scale=income_scale,
                    ore_weights=ore_weights,
                    food_weights=food_weights,
                    age_iii_deck_remaining=age_iii_deck_remaining,
                    age_iii_deck_total=age_iii_deck_total)
            else:
                gained_reward = income_reward(income, age=age, scale=income_scale)
            penalty_reward = early_destroy_reward(
                action, action_count=action_count,
                penalty=early_destroy_penalty, action_limit=destroy_penalty_actions)
            if income is not None:
                for resource, amount in income.items():
                    income_totals[player_id][resource] += amount
                income_reward_totals[player_id] += gained_reward
            destroy_penalty_totals[player_id] += penalty_reward
            penalized_destroys[player_id] += int(penalty_reward < 0)
            gained_reward += penalty_reward
            if progress_event is not None:
                gained_reward += progress_event[2]
            gained_reward += bronze_reward
            gained_reward += government_reward
            gained_reward += population_reward
            if turn_penalties is not None:
                gained_reward += sum(turn_penalties.values())
            war_rewards = resolved_war_culture_reward(
                pending_wars_before, set(game.pending_wars), game.last_war_result,
                player_count=2, scale=war_culture_scale)
            for seat in range(2):
                war_culture_reward_totals[seat] += war_rewards[seat]
            step_rewards.append(tuple((gained_reward if seat == player_id else 0.)
                                      + war_rewards[seat] + civil_capacity_rewards[seat]
                                      + (v6_amounts[seat] if v6 else 0.)
                                      for seat in range(2)))
        applied = synchronized_time(device)
        timing["prepare_seconds"] += prepared - started
        timing["inference_seconds"] += inferred - prepared
        timing["apply_seconds"] += applied - inferred
    if game.phase != "game_over":
        raise RuntimeError(f"self-play seed {seed} hit action limit {max_actions}")
    standings = game.final_standings()
    rewards = terminal_rewards(standings, 2)
    if reward_mode == "terminal" and not terminal_gae:
        samples = [TrainingSample(decision, player_id, index, old_log_probability,
                                  old_value, rewards[player_id],
                                  prepared_inputs=prepared_inputs, temperature=temperature)
                   for decision, player_id, index, old_log_probability, old_value,
                   prepared_inputs in steps]
    else:
        step_rewards[-1] = tuple(step_rewards[-1][seat] + rewards[seat]
                                 for seat in range(2))
        targets, advantages = economic_targets(
            [step[1] for step in steps], [step[4] for step in steps],
            step_rewards, gae_lambda=gae_lambda, value_target=value_target)
        samples = [TrainingSample(decision, player_id, index, old_log_probability,
                                  old_value, targets[step_index], advantages[step_index],
                                  prepared_inputs, temperature=temperature)
                   for step_index, (decision, player_id, index, old_log_probability,
                                    old_value, prepared_inputs) in enumerate(steps)]
    report = {"seed": seed, "actions": len(steps), "value_target": value_target,
              "temperature": temperature,
              "scores": [player.culture for player in game.players],
              "winner_seats": [row["player_id"] for row in standings if row["rank"] == 1],
              "rewards": list(rewards), "timing": timing,
              "opening_filter_actions": opening_filter_actions,
              "suppressed_candidates": suppressed_candidates,
              "filter_fallbacks": filter_fallbacks}
    if opening_mode != "standard":
        # GAE runs backwards per seat. Removing a prefix after target computation
        # preserves all intervening opponent rewards in every retained interval.
        samples = [sample for index, sample in enumerate(samples)
                   if first_sample[steps[index][1]] is not None
                   and index >= first_sample[steps[index][1]]]
        report["opening"] = {"mode": opening_mode, "milestones": milestones, "unavailable": unavailable,
                             "first_sample_step_zero_based": first_sample,
                             "end_turn_steps_zero_based": end_steps, "training_samples": len(samples),
                             "excluded_reward_before_first_sample": [
                                 sum(r[seat] for r in step_rewards[:first_sample[seat]])
                                 for seat in range(2)]}
    if reward_mode == "economic_v1":
        report["economic_reward"] = {"scale": economic_scale, "gae_lambda": gae_lambda,
                                     "potential_totals": potential_totals,
                                     "corruption_penalty_totals": corruption_totals,
                                     "full_episode_rewards": [
                                         sum(row[seat] for row in step_rewards)
                                         for seat in range(2)],
                                     "target_range": [min(targets), max(targets)],
                                     "advantage_range": [min(advantages), max(advantages)]}
    elif reward_mode in ("income_v1", "income_v2", "income_v3", "income_v4", "income_v5", "income_v6"):
        report["income_reward"] = {"scale": income_scale, "gae_lambda": gae_lambda,
                                    "war_culture_scale": war_culture_scale,
                                    "war_culture_reward_totals": war_culture_reward_totals,
                                    "early_destroy_penalty": early_destroy_penalty,
                                    "destroy_penalty_actions": destroy_penalty_actions,
                                    "penalized_destroys": penalized_destroys,
                                    "destroy_penalty_totals": destroy_penalty_totals,
                                    "income_totals": income_totals,
                                    "income_reward_totals": income_reward_totals,
                                    "full_episode_rewards": [
                                        rewards[seat] + income_reward_totals[seat]
                                        + destroy_penalty_totals[seat]
                                        + war_culture_reward_totals[seat]
                                        + sum(progress_reward_totals[seat].values())
                                        + bronze_bonus_totals[seat]
                                        + sum(turn_penalty_totals[seat].values())
                                        + government_bonus_totals[seat]
                                        + civil_capacity_bonus_totals[seat]
                                        + population_bonus_totals[seat]
                                        + (sum(v6.totals[seat].values())
                                           - sum(initial_v6_totals[seat].values()) if v6 else 0.)
                                        for seat in range(2)],
                                    "target_range": [min(targets), max(targets)],
                                    "advantage_range": [min(advantages), max(advantages)]}
        if reward_mode in ("income_v3", "income_v4", "income_v5", "income_v6"):
            report["income_reward"]["progress_reward_totals"] = progress_reward_totals
            report["income_reward"]["progress_event_counts"] = progress_event_counts
            if opening_bronze_bonus:
                report["income_reward"]["opening_bronze_bonus"] = opening_bronze_bonus
                report["income_reward"]["opening_bronze_bonus_totals"] = bronze_bonus_totals
                report["income_reward"]["opening_bronze_bonus_counts"] = [
                    int(paid and not initial) for paid, initial in
                    zip(bronze_bonus_paid, initial_bronze_paid)]
        if reward_mode in ("income_v4", "income_v5", "income_v6"):
            report["income_reward"]["turn_penalty_totals"] = turn_penalty_totals
            report["income_reward"]["turn_penalty_counts"] = turn_penalty_counts
            if reward_mode in ("income_v5", "income_v6"):
                report["income_reward"]["discontent_penalty"] = discontent_penalty
            if reward_mode == "income_v4":
                report["income_reward"]["government_civil_bonus"] = government_civil_bonus
                report["income_reward"]["government_bonus_totals"] = government_bonus_totals
                report["income_reward"]["government_bonus_counts"] = government_bonus_counts
            else:
                report["income_reward"]["civil_capacity_bonus"] = civil_capacity_bonus
                report["income_reward"]["civil_capacity_cap"] = INCOME_V5_CIVIL_CAPACITY_CAP
                report["income_reward"]["civil_capacity_bonus_totals"] = civil_capacity_bonus_totals
                report["income_reward"]["civil_capacity_bonus_counts"] = civil_capacity_bonus_counts
                report["income_reward"]["civil_capacity_bonus_sources"] = civil_capacity_bonus_sources
            report["income_reward"]["population_bonus"] = population_bonus
            report["income_reward"]["population_bonus_totals"] = population_bonus_totals
            report["income_reward"]["population_bonus_counts"] = population_bonus_counts
    elif terminal_gae:
        report["terminal_gae"] = {"gae_lambda": gae_lambda,
                                  "target_range": [min(targets), max(targets)],
                                  "advantage_range": [min(advantages), max(advantages)]}
    if v6:
        for name, counters, previous in (("v6_totals", v6.totals, initial_v6_totals),
                                          ("v6_counts", v6.counts, initial_v6_counts)):
            report["income_reward"][name] = [
                {key: value - old.get(key, 0) for key, value in current.items()
                 if value != old.get(key, 0)} for current, old in zip(counters, previous)]
    if initial_reward_context is not None:
        report["initial_reward_context"] = dict(initial_reward_context)
    return samples, report


def ppo_update(model: ActionConditionedTransformer,
               tensorizer: DecisionTensorizer, optimizer: torch.optim.Optimizer,
               samples: Sequence[TrainingSample], *, batch_size: int = 8,
               epochs: int = 1, clip_ratio: float = 0.2,
               value_coefficient: float = 0.5,
               entropy_coefficient: float = 0.01, demo_loss=None,
               previous_updates: int = 0) -> dict[str, float]:
    if not samples or batch_size <= 0 or epochs <= 0 or not 0 < clip_ratio < 1:
        raise ValueError("invalid PPO batch or clipping configuration")
    device = next(model.parameters()).device
    advantages = torch.tensor([sample.advantage if sample.advantage is not None
                               else sample.reward - sample.old_value for sample in samples],
                              dtype=torch.float32, device=device)
    advantages = (advantages - advantages.mean()) / advantages.std(unbiased=False).clamp_min(1e-6)
    model.eval()
    totals = {"policy_loss": 0.0, "value_loss": 0.0, "entropy": 0.0,
              "approx_kl": 0.0, "clip_fraction": 0.0}
    updates = 0
    demo_batches = 0
    demo_total = 0.0
    for _ in range(epochs):
        order = torch.randperm(len(samples)).tolist()
        for start in range(0, len(order), batch_size):
            indices = order[start:start + batch_size]
            group = [samples[index] for index in indices]
            if all(sample.prepared_inputs is not None for sample in group):
                inputs = tensorizer.collate_prepared(
                    [sample.prepared_inputs for sample in group], device=device)
            else:
                inputs = tensorizer.transform([sample.decision for sample in group],
                                              device=device)
            logits, values = model(inputs)
            temperatures = logits.new_tensor([sample.temperature for sample in group])
            log_probs = torch.log_softmax(logits / temperatures[:, None], dim=-1)
            chosen = torch.tensor([sample.action_index for sample in group],
                                  dtype=torch.long, device=device)
            new_log_probs = log_probs.gather(1, chosen[:, None]).squeeze(1)
            old_log_probs = torch.tensor([sample.old_log_probability for sample in group],
                                         dtype=torch.float32, device=device)
            returns = torch.tensor([sample.reward for sample in group],
                                   dtype=torch.float32, device=device)
            ratio = (new_log_probs - old_log_probs).exp()
            advantage = advantages[indices]
            policy_loss = -torch.minimum(ratio * advantage,
                                         ratio.clamp(1 - clip_ratio, 1 + clip_ratio)
                                         * advantage).mean()
            value_loss = (values - returns).square().mean()
            entropy = -(log_probs.exp() * log_probs.masked_fill(~inputs.action_mask, 0)).sum(-1).mean()
            loss = policy_loss + value_coefficient * value_loss - entropy_coefficient * entropy
            step = previous_updates + updates + 1
            if demo_loss is not None and step % 8 == 0:
                bc = demo_loss(model, tensorizer, step, device)
                loss = loss + 0.02 * bc
                demo_batches += 1
                demo_total += float(bc.detach())
            if not torch.isfinite(loss):
                raise ValueError("non-finite PPO loss")
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
            totals["policy_loss"] += float(policy_loss.detach())
            totals["value_loss"] += float(value_loss.detach())
            totals["entropy"] += float(entropy.detach())
            totals["approx_kl"] += float((old_log_probs - new_log_probs).mean().detach())
            totals["clip_fraction"] += float(((ratio - 1).abs() > clip_ratio).float().mean().detach())
            updates += 1
    model.eval()
    demo_stats = ({"bc_batches": demo_batches, "bc_examples": 8 * demo_batches,
                   "bc_loss": demo_total / demo_batches if demo_batches else None}
                  if demo_loss is not None else {})
    return {**demo_stats, **{name: value / updates for name, value in totals.items()},
            "updates": updates}


def save_checkpoint(path: Path, model: ActionConditionedTransformer,
                    optimizer: torch.optim.Optimizer, tensorizer: DecisionTensorizer,
                    *, iteration: int, config: Mapping[str, Any],
                    model_config: Mapping[str, int] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    architecture = dict(MODEL_CONFIG if model_config is None else model_config)
    if model.value_hidden_width:
        architecture["value_hidden_width"] = model.value_hidden_width
    elif architecture.get("value_hidden_width", 0):
        raise ValueError("checkpoint value-head configuration differs from model")
    torch.save({"format_version": CHECKPOINT_VERSION, "iteration": iteration,
                "numeric_mode": tensorizer.numeric_mode,
                "config": dict(config),
                "model_config": architecture,
                "vocabulary": tensorizer.vocabulary(),
                "model_state": model.state_dict(),
                "optimizer_state": optimizer.state_dict(),
                "torch_rng_state": torch.get_rng_state(),
                "cuda_rng_state": (torch.cuda.get_rng_state(next(model.parameters()).device)
                                   if next(model.parameters()).is_cuda else None)}, temporary)
    temporary.replace(path)


def load_checkpoint(path: Path, *, learning_rate: float,
                    device: torch.device | str = "cpu") -> tuple[
        ActionConditionedTransformer, DecisionTensorizer, torch.optim.Optimizer,
        int, dict[str, Any]]:
    payload = torch.load(path, map_location="cpu", weights_only=True)
    if payload["format_version"] not in (1, CHECKPOINT_VERSION):
        raise ValueError("unsupported lite-train checkpoint")
    numeric_mode = "raw" if payload["format_version"] == 1 else payload["numeric_mode"]
    if payload["config"].get("numeric_mode", numeric_mode) != numeric_mode:
        raise ValueError("checkpoint numeric mode mismatch")
    tensorizer = DecisionTensorizer.from_vocabulary(payload["vocabulary"],
                                                    numeric_mode=numeric_mode)
    model = create_model(tensorizer, model_config=payload["model_config"])
    model.load_state_dict(payload["model_state"])
    model.to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    optimizer.load_state_dict(payload["optimizer_state"])
    torch.set_rng_state(payload["torch_rng_state"])
    if torch.device(device).type == "cuda" and payload.get("cuda_rng_state") is not None:
        torch.cuda.set_rng_state(payload["cuda_rng_state"], device)
    saved_config = {**payload["model_config"], **payload["config"]}
    return model, tensorizer, optimizer, payload["iteration"], saved_config


def export_inference_checkpoint(source: Path, output: Path) -> None:
    """Strip training state from a trusted self-play checkpoint for release."""
    payload = torch.load(source, map_location="cpu", weights_only=True)
    if payload["format_version"] not in (1, CHECKPOINT_VERSION):
        raise ValueError("unsupported lite-train checkpoint")
    if source.resolve() == output.resolve():
        raise ValueError("release output must differ from the training checkpoint")
    numeric_mode = ("raw" if payload["format_version"] == 1
                    else payload["numeric_mode"])
    release = {
        "format": INFERENCE_CHECKPOINT_FORMAT,
        "iteration": payload["iteration"],
        "numeric_mode": numeric_mode,
        "model_config": payload["model_config"],
        "vocabulary": payload["vocabulary"],
        "model_state": payload["model_state"],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    torch.save(release, temporary)
    temporary.replace(output)


def load_inference_checkpoint(path: Path, *, device: torch.device | str = "cpu") -> tuple[
        ActionConditionedTransformer, DecisionTensorizer]:
    """Load release weights or a full training checkpoint without resuming PPO."""
    payload = torch.load(path, map_location="cpu", weights_only=True)
    if payload.get("format") == INFERENCE_CHECKPOINT_FORMAT:
        tensorizer = DecisionTensorizer.from_vocabulary(
            payload["vocabulary"], numeric_mode=payload["numeric_mode"])
        model = create_model(tensorizer, model_config=payload["model_config"])
        model.load_state_dict(payload["model_state"])
        model.to(device)
    else:
        model, tensorizer, _, _, _ = load_checkpoint(
            path, learning_rate=.0001, device=device)
    model.eval()
    return model, tensorizer


def upgrade_civil_selection_checkpoint(source: Path, output: Path, *,
                                       learning_rate: float = 0.00001) -> None:
    _upgrade_state_fields_checkpoint(
        source, output, learning_rate=learning_rate,
        required_fields={"public/civil_selection/length"},
        label="civil selection", metadata_key="civil_selection_upgrade_source")


def upgrade_observation_checkpoint(source: Path, output: Path, *,
                                   learning_rate: float = 0.00001) -> None:
    """Copy learned weights into the current observation schema; reset Adam.

    New field embeddings are initialized normally. Extra input tokens can
    change predictions immediately, so this is an initialization for a new
    fine-tuning run, not a behavior-preserving deployment conversion.
    """
    _upgrade_state_fields_checkpoint(
        source, output, learning_rate=learning_rate,
        required_fields={"private/own_prepared_events/length",
                         "public/final_turns_remaining", "public/nobel_prize_established",
                         "players/players/*/status/technologies_developed_this_turn"},
        label="event memory and endgame observations", metadata_key="observation_upgrade_source")


def upgrade_civil_deck_checkpoint(source: Path, output: Path, *, learning_rate: float = 3e-5) -> None:
    _upgrade_state_fields_checkpoint(
        source, output, learning_rate=learning_rate,
        required_fields={"public/remaining_civil_cards/entry"},
        label="current civil deck counts", metadata_key="civil_deck_upgrade_source",
        add_only_required=True)


def _upgrade_state_fields_checkpoint(source: Path, output: Path, *,
                                     learning_rate: float, required_fields: set[str],
                                     label: str, metadata_key: str, add_only_required: bool = False) -> None:
    if output.exists():
        raise FileExistsError(output)
    if learning_rate <= 0:
        raise ValueError("learning rate must be positive")
    old_model, old_tensorizer, _, iteration, config = load_checkpoint(
        source, learning_rate=learning_rate)
    if required_fields <= old_tensorizer.state_fields.keys():
        raise ValueError(f"checkpoint already encodes {label}")
    if add_only_required:
        vocabulary = old_tensorizer.vocabulary()
        fields = sorted(old_tensorizer.state_fields.keys() | required_fields)
        vocabulary["state_fields"] = {field: i for i, field in enumerate(fields, 1)}
        tensorizer = DecisionTensorizer.from_vocabulary(vocabulary, numeric_mode=old_tensorizer.numeric_mode)
    else:
        tensorizer = create_tensorizer(numeric_mode=old_tensorizer.numeric_mode)
    if not old_tensorizer.state_fields.keys() <= tensorizer.state_fields.keys():
        raise ValueError("checkpoint has state fields absent from current vocabulary")
    for name in ("categories", "detail_fields", "kinds"):
        if getattr(old_tensorizer, name) != getattr(tensorizer, name):
            raise ValueError(f"checkpoint {name} differs from current vocabulary")
    model_config = {name: config[name] for name in ("width", "heads", "layers")}
    model_config["value_hidden_width"] = old_model.value_hidden_width
    model = create_model(tensorizer, model_config=model_config)
    old_state = old_model.state_dict()
    state = model.state_dict()
    embedding_name = "state_type_embedding.weight"
    for name, value in old_state.items():
        if name == embedding_name:
            continue
        if state[name].shape != value.shape:
            raise ValueError(f"checkpoint parameter shape changed: {name}")
        state[name] = value.clone()
    state[embedding_name][0] = old_state[embedding_name][0]
    for field, old_index in old_tensorizer.state_fields.items():
        state[embedding_name][tensorizer.state_fields[field]] = (
            old_state[embedding_name][old_index])
    model.load_state_dict(state)
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    save_checkpoint(output, model, optimizer, tensorizer, iteration=iteration,
                    config={**config, metadata_key: str(source)},
                    model_config=model_config)


def evaluate_random(model: ActionConditionedTransformer,
                    tensorizer: DecisionTensorizer, *, seeds: Sequence[int],
                    max_actions: int, archive_dir: Path | None = None,
                    record_dir: Path | None = None) -> dict[str, Any]:
    from battle import run_battle

    runs = []
    for seed in seeds:
        for model_seat in range(2):
            random_seed = seed * 2 + 1
            record_path = (record_dir / f"seed-{seed}-seat-{model_seat}.jsonl"
                           if record_dir is not None else None)
            agents = [RandomAgent(random_seed) for _ in range(2)]
            agents[model_seat] = TransformerAgent(model_seat, tensorizer, model,
                                                  seed=seed * 100)
            def save_failure(match):
                error = sys.exception() or RuntimeError("evaluation action limit")
                archive_failure(match.game, archive_dir,
                                label=f"eval-seed-{seed}-seat-{model_seat}",
                                error=error, numeric_mode=tensorizer.numeric_mode)

            result = run_battle(agents, seed=seed, max_actions=max_actions,
                                on_failure=save_failure, record_path=record_path)
            if not result.completed:
                error = RuntimeError(f"evaluation seed {seed}, seat {model_seat} hit action limit")
                archive_failure(result.match.game, archive_dir,
                                label=f"eval-seed-{seed}-seat-{model_seat}",
                                error=error, numeric_mode=tensorizer.numeric_mode)
                raise error
            winners = [row["player_id"] for row in result.match.game.final_standings()
                       if row["rank"] == 1]
            runs.append({"seed": seed, "model_seat": model_seat,
                         "random_seed": random_seed, "model_seed": seed * 100,
                         "actions": result.actions, "scores": [player.culture
                                                                 for player in result.match.game.players],
                         "replay": str(record_path) if record_path is not None else None,
                         "winner_seats": winners})
    return {"runs": runs, "model_outright_wins": sum(row["winner_seats"] == [row["model_seat"]]
                                                     for row in runs),
            "model_tied_wins": sum(row["model_seat"] in row["winner_seats"]
                                   and len(row["winner_seats"]) > 1 for row in runs)}
