"""Train a configurable Transformer on two-seat self-play with terminal-reward PPO.

Run from the repository root: python -m scripts.train_lite --iterations 1
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager, nullcontext
import ctypes
import hashlib
from functools import partial
import json
from math import isfinite
import multiprocessing as mp
from pathlib import Path
import pickle
import subprocess
import sys

import torch

from tta.ai.income_v6 import RULES as V6_RULES
from tta.ai.income_reward import (INCOME_V3_AGE_III_FACTOR,
                                  INCOME_V3_DEVELOP_MULTIPLIER,
                                  INCOME_V3_TAKE_MULTIPLIER,
                                  INCOME_V4_UNUSED_CIVIL_PENALTY,
                                  INCOME_V4_CORRUPTION_PENALTY,
                                  INCOME_V4_UPRISING_PENALTY,
                                  INCOME_V4_GOVERNMENT_CIVIL_BONUS,
                                  INCOME_V4_POPULATION_BONUS,
                                  INCOME_V5_CIVIL_CAPACITY_BONUS,
                                  INCOME_V5_CIVIL_CAPACITY_CAP,
                                  INCOME_V5_DISCONTENT_PENALTY)
from tta.ai.lite_train import (create_model, create_tensorizer, evaluate_random,
                               load_checkpoint, play_selfplay, ppo_update,
                               save_checkpoint, synchronized_time)


_COLLECT_MODEL = None
_COLLECT_TENSORIZER = None


def _init_collect_worker(checkpoint: Path, learning_rate: float, device: str) -> None:
    global _COLLECT_MODEL, _COLLECT_TENSORIZER
    torch.set_num_threads(1)
    _COLLECT_MODEL, _COLLECT_TENSORIZER, _, _, _ = load_checkpoint(
        checkpoint, learning_rate=learning_rate, device=device)


def _collect_worker(seed: int, *, model_state: dict[str, torch.Tensor],
                    max_actions: int, archive_dir: Path,
                    temperature: float,
                    opening_mode: str = "standard", opening_filter_actions: int, reward_mode: str,
                    economic_scale: float, gae_lambda: float, income_scale: float,
                    value_target: str = "gae",
                    ore_weights: tuple[float, float, float, float] | None,
                    food_weights: tuple[float, float, float, float] | None,
                    terminal_gae: bool, early_destroy_penalty: float,
                    destroy_penalty_actions: int, war_culture_scale: float,
                    opening_bronze_bonus: float = 0.,
                    unused_civil_penalty: float = INCOME_V4_UNUSED_CIVIL_PENALTY,
                    corruption_penalty_scale: float = INCOME_V4_CORRUPTION_PENALTY,
                    uprising_penalty: float = INCOME_V4_UPRISING_PENALTY,
                    discontent_penalty: float = INCOME_V5_DISCONTENT_PENALTY,
                    government_civil_bonus: float = INCOME_V4_GOVERNMENT_CIVIL_BONUS,
                    population_bonus: float = INCOME_V4_POPULATION_BONUS,
                    civil_capacity_bonus: float = INCOME_V5_CIVIL_CAPACITY_BONUS,
                    pack_result: bool = False):
    _COLLECT_MODEL.load_state_dict(model_state)
    result = play_selfplay(
        _COLLECT_MODEL, _COLLECT_TENSORIZER, seed=seed, max_actions=max_actions, temperature=temperature,
        archive_dir=archive_dir, opening_filter_actions=opening_filter_actions, opening_mode=opening_mode,
        reward_mode=reward_mode, economic_scale=economic_scale,
        gae_lambda=gae_lambda, income_scale=income_scale, value_target=value_target,
        ore_weights=ore_weights,
        food_weights=food_weights,
        terminal_gae=terminal_gae, early_destroy_penalty=early_destroy_penalty,
        destroy_penalty_actions=destroy_penalty_actions,
        war_culture_scale=war_culture_scale,
        opening_bronze_bonus=opening_bronze_bonus,
        unused_civil_penalty=unused_civil_penalty,
        corruption_penalty_scale=corruption_penalty_scale,
        uprising_penalty=uprising_penalty,
        discontent_penalty=discontent_penalty,
        government_civil_bonus=government_civil_bonus,
        population_bonus=population_bonus,
        civil_capacity_bonus=civil_capacity_bonus)
    # Returning thousands of tiny tensors through a Linux process pool creates
    # one shared-memory handle per storage. Pack each game into one byte payload
    # so the queue carries data rather than thousands of file descriptors.
    return pickle.dumps(result, protocol=pickle.HIGHEST_PROTOCOL) if pack_result else result


def _source_status() -> dict[str, str | bool | None]:
    """Record Git provenance when available, including in source-only copies."""
    unavailable = {"revision": None, "working_tree_dirty": None}
    try:
        revision = subprocess.run(["git", "rev-parse", "HEAD"], check=False,
                                  capture_output=True, text=True)
        if revision.returncode or not revision.stdout.strip():
            return unavailable
        status = subprocess.run(["git", "status", "--porcelain"], check=False,
                                capture_output=True, text=True)
        if status.returncode:
            return {"revision": revision.stdout.strip(), "working_tree_dirty": None}
    except OSError:
        return unavailable
    return {"revision": revision.stdout.strip(),
            "working_tree_dirty": bool(status.stdout.strip())}


def _write_report(path: Path, report: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    temporary.replace(path)


@contextmanager
def _prevent_windows_sleep(enabled: bool):
    if not enabled:
        yield
        return
    if sys.platform != "win32":
        raise ValueError("--prevent-sleep is only supported on Windows")
    set_execution_state = ctypes.windll.kernel32.SetThreadExecutionState
    set_execution_state.argtypes = [ctypes.c_uint]
    set_execution_state.restype = ctypes.c_uint
    if not set_execution_state(0x80000001):
        raise OSError("failed to prevent Windows system sleep")
    try:
        yield
    finally:
        set_execution_state(0x80000000)


def run_training(*, iterations: int, games_per_iteration: int, train_seed: int,
                 eval_seeds: tuple[int, ...], model_seed: int, batch_size: int,
                 epochs: int, max_actions: int, learning_rate: float,
                 checkpoint: Path, report_path: Path, resume: bool = False,
                 temperature: float | None = None,
                 width: int = 32, heads: int = 4, layers: int = 1,
                 value_hidden_width: int = 0,
                 device: str = "cpu", eval_every: int = 1,
                 numeric_mode: str = "raw", opening_mode: str = "standard", opening_filter_actions: int = 0,
                 init_checkpoint: Path | None = None, demo_pack: Path | None = None,
                 keep_init_optimizer: bool = False,
                 reward_mode: str = "terminal", economic_scale: float = .03,
                 gae_lambda: float = .95, income_scale: float = .001,
                 value_target: str = "gae",
                 ore_weights: tuple[float, float, float, float] | None = None,
                 food_weights: tuple[float, float, float, float] | None = None,
                 terminal_gae: bool = False,
                 early_destroy_penalty: float = 0.,
                 destroy_penalty_actions: int = 60,
                 war_culture_scale: float = 0.,
                 opening_bronze_bonus: float | None = None,
                 unused_civil_penalty: float = INCOME_V4_UNUSED_CIVIL_PENALTY,
                 corruption_penalty_scale: float = INCOME_V4_CORRUPTION_PENALTY,
                 uprising_penalty: float = INCOME_V4_UPRISING_PENALTY,
                 discontent_penalty: float = INCOME_V5_DISCONTENT_PENALTY,
                 government_civil_bonus: float = INCOME_V4_GOVERNMENT_CIVIL_BONUS,
                 population_bonus: float = INCOME_V4_POPULATION_BONUS,
                 civil_capacity_bonus: float = INCOME_V5_CIVIL_CAPACITY_BONUS,
                 migrate_eval_seeds: bool = False,
                 checkpoint_every: int = 1,
                 random_eval: bool = False,
                 collection_workers: int = 1,
                 persistent_collection_workers: bool = True) -> dict:
    if temperature is not None and (not isfinite(temperature) or temperature <= 0):
        raise ValueError("temperature must be positive and finite")
    if value_target not in ("gae", "mc"):
        raise ValueError("value_target must be gae or mc")
    if min(iterations, games_per_iteration, batch_size, epochs, max_actions) <= 0:
        raise ValueError("iterations, games, batch, epochs and action limit must be positive")
    if learning_rate <= 0 or not eval_seeds or len(set(eval_seeds)) != len(eval_seeds):
        raise ValueError("learning rate and distinct evaluation seeds are required")
    train_seeds = {train_seed + index for index in range(iterations * games_per_iteration)}
    if train_seeds & set(eval_seeds):
        raise ValueError("training and evaluation game seeds must be disjoint")
    if eval_every <= 0:
        raise ValueError("eval_every must be positive")
    if checkpoint_every <= 0:
        raise ValueError("checkpoint interval must be positive")
    if not 1 <= collection_workers <= games_per_iteration:
        raise ValueError("collection workers must be within games per iteration")
    if migrate_eval_seeds and not resume:
        raise ValueError("evaluation seed migration requires resume")
    if opening_bronze_bonus is None:
        opening_bronze_bonus = .03 if reward_mode == "income_v6" else 0.
    if opening_filter_actions < 0:
        raise ValueError("opening filter action limit must be nonnegative")
    if reward_mode not in ("terminal", "economic_v1", "income_v1", "income_v2", "income_v3", "income_v4", "income_v5", "income_v6"):
        raise ValueError("unknown reward mode")
    if (economic_scale <= 0 or income_scale <= 0 or early_destroy_penalty < 0
            or war_culture_scale < 0 or opening_bronze_bonus < 0
            or (ore_weights is not None and (len(ore_weights) != 4 or
                                             any(weight < 0 for weight in ore_weights)))
            or (food_weights is not None and (len(food_weights) != 4 or
                                              any(weight < 0 for weight in food_weights)))
            or destroy_penalty_actions < 0 or not 0 <= gae_lambda <= 1
            or min(unused_civil_penalty, corruption_penalty_scale,
                   uprising_penalty, discontent_penalty,
                   government_civil_bonus, population_bonus,
                   civil_capacity_bonus) < 0):
        raise ValueError("reward scales and GAE lambda must be valid")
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
    if init_checkpoint is not None and init_checkpoint.resolve() == checkpoint.resolve():
        raise ValueError("initial and output checkpoints must differ")
    if device not in ("cpu", "cuda"):
        raise ValueError("device must be cpu or cuda")
    if device == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA requested but unavailable; use --device cpu")
    model_config = {"width": width, "heads": heads, "layers": layers}
    if value_hidden_width < 0:
        raise ValueError("value_hidden_width must be nonnegative")
    if value_hidden_width:
        model_config["value_hidden_width"] = value_hidden_width
    config = {"games_per_iteration": games_per_iteration, "train_seed": train_seed,
              "eval_seeds": list(eval_seeds), "model_seed": model_seed,
              "batch_size": batch_size, "epochs": epochs,
              "max_actions": max_actions, "learning_rate": learning_rate,
              **model_config, "device": device, "eval_every": eval_every,
              "numeric_mode": numeric_mode}
    if opening_mode != "standard":
        config["opening_mode"] = opening_mode
    if opening_filter_actions:
        config["opening_filter_actions"] = opening_filter_actions
    if value_target != "gae":
        config["value_target"] = value_target
    if terminal_gae:
        config.update(terminal_gae=True, gae_lambda=gae_lambda)
    if reward_mode == "economic_v1":
        config.update(reward_mode=reward_mode, economic_scale=economic_scale,
                      gae_lambda=gae_lambda)
    elif reward_mode in ("income_v1", "income_v2", "income_v3", "income_v4", "income_v5", "income_v6"):
        config.update(reward_mode=reward_mode, income_scale=income_scale,
                      gae_lambda=gae_lambda)
        if ore_weights is not None:
            config["ore_weights"] = list(ore_weights)
        if food_weights is not None:
            config["food_weights"] = list(food_weights)
        if reward_mode in ("income_v3", "income_v4", "income_v5", "income_v6"):
            if reward_mode == "income_v6":
                config["income_v6_rules"] = V6_RULES
            else:
                config["income_v3_progress"] = {
                    "take": INCOME_V3_TAKE_MULTIPLIER,
                    "develop": INCOME_V3_DEVELOP_MULTIPLIER,
                    "age_iii_factor": INCOME_V3_AGE_III_FACTOR}
            if opening_bronze_bonus:
                config["opening_bronze_bonus"] = opening_bronze_bonus
            if reward_mode == "income_v4":
                config["income_v4_shaping"] = {
                    "unused_civil": unused_civil_penalty,
                    "corruption": corruption_penalty_scale,
                    "uprising": uprising_penalty,
                    "government_civil_bonus": government_civil_bonus,
                    "population_bonus": population_bonus}
            elif reward_mode in ("income_v5", "income_v6"):
                config["income_v5_shaping"] = {
                    "unused_civil": unused_civil_penalty,
                    "corruption": corruption_penalty_scale,
                    "uprising": uprising_penalty,
                    "discontent": discontent_penalty,
                    "civil_capacity_bonus": civil_capacity_bonus,
                    "civil_capacity_cap": INCOME_V5_CIVIL_CAPACITY_CAP,
                    "population_bonus": population_bonus}
        if early_destroy_penalty:
            config.update(early_destroy_penalty=early_destroy_penalty,
                          destroy_penalty_actions=destroy_penalty_actions)
        if war_culture_scale:
            config["war_culture_scale"] = war_culture_scale
    if init_checkpoint is not None:
        config["init_checkpoint"] = str(init_checkpoint)
    demo = None
    if demo_pack is not None:
        from scripts.ppo_demo import DemoLoss
        config["auxiliary_bc"] = dict(sha256=hashlib.sha256(demo_pack.read_bytes()).hexdigest(),
                                      interval=8, batch=8, weight=0.02)
        demo = DemoLoss(demo_pack, model_seed)
    if keep_init_optimizer:
        if init_checkpoint is None:
            raise ValueError("keep_init_optimizer needs an initial checkpoint")
        config["keep_init_optimizer"] = True
    archive_dir = checkpoint.parent / "failures"
    torch.set_num_threads(1)
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    if resume:
        model, tensorizer, optimizer, completed, saved_config = load_checkpoint(
            checkpoint, learning_rate=learning_rate, device=device,
        )
        saved_config = {"device": "cpu", "eval_every": 1,
                        "numeric_mode": tensorizer.numeric_mode, "temperature": 1.0, **saved_config}
        if temperature is None:
            temperature = saved_config["temperature"]
        config["temperature"] = temperature
        previous_eval_seeds = saved_config["eval_seeds"]
        migration = None
        if saved_config != config and migrate_eval_seeds:
            compatible_config = {**saved_config, "eval_seeds": config["eval_seeds"]}
            if compatible_config == config and previous_eval_seeds != config["eval_seeds"]:
                migration = {"after_iteration": completed,
                             "old_eval_seeds": previous_eval_seeds,
                             "new_eval_seeds": config["eval_seeds"]}
        if saved_config != config and migration is None:
            raise ValueError("resume configuration differs from checkpoint")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if len(report["iterations"]) > completed:
            if any(row["checkpoint"] is not None and Path(row["checkpoint"]).exists()
                   for row in report["iterations"][completed:]):
                raise ValueError("report contains a newer saved checkpoint")
            report["iterations"] = report["iterations"][:completed]
            _write_report(report_path, report)
        if len(report["iterations"]) != completed:
            raise ValueError("report and checkpoint iteration differ")
        schedule = {"after_iteration": completed, "every": checkpoint_every}
        if not report.get("checkpoint_schedule") or report["checkpoint_schedule"][-1] != schedule:
            report.setdefault("checkpoint_schedule", []).append(schedule)
        evaluation_schedule = {"after_iteration": completed, "enabled": random_eval}
        if (not report.get("random_eval_segments")
                or report["random_eval_segments"][-1] != evaluation_schedule):
            report.setdefault("random_eval_segments", []).append(evaluation_schedule)
        if migration is not None:
            migrations = report.setdefault("eval_seed_migrations", [])
            if not migrations or migrations[-1] != migration:
                migrations.append(migration)
    else:
        if checkpoint.exists() or report_path.exists():
            raise FileExistsError("checkpoint or report exists; use --resume or new paths")
        if temperature is None:
            temperature = 3.0
        config["temperature"] = temperature
        if init_checkpoint is None:
            torch.manual_seed(model_seed)
            tensorizer = create_tensorizer(numeric_mode=numeric_mode)
            model = create_model(tensorizer, model_config=model_config).to(device)
        else:
            model, tensorizer, optimizer, _, source_config = load_checkpoint(
                init_checkpoint, learning_rate=learning_rate, device=device)
            if (tensorizer.numeric_mode != numeric_mode
                    or source_config.get("value_hidden_width", 0) != value_hidden_width
                    or any(source_config[name] != value
                           for name, value in model_config.items())):
                raise ValueError("initial checkpoint model configuration differs")
            if not keep_init_optimizer:
                torch.manual_seed(model_seed)
        if not keep_init_optimizer:
            optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
        else:
            for group in optimizer.param_groups:
                group["lr"] = learning_rate
        completed = 0
        started = synchronized_time(device)
        baseline = (evaluate_random(model, tensorizer, seeds=eval_seeds,
                                    max_actions=max_actions, archive_dir=archive_dir)
                    if random_eval else None)
        baseline_seconds = synchronized_time(device) - started
        report = {"config": config, "source": _source_status(),
                  "torch_version": torch.__version__,
                  "device_name": (torch.cuda.get_device_name() if device == "cuda" else "cpu"),
                  "baseline_seconds": baseline_seconds,
                  "parameter_count": sum(parameter.numel()
                                                            for parameter in model.parameters()),
                  "vocabulary_sizes": {name: len(entries) for name, entries
                                       in tensorizer.vocabulary().items()},
                  "baseline": baseline,
                  "checkpoint_schedule": [{"after_iteration": 0,
                                           "every": checkpoint_every}],
                  "random_eval_segments": [{"after_iteration": 0,
                                            "enabled": random_eval}],
                  "iterations": []}
        _write_report(report_path, report)
        save_checkpoint(checkpoint, model, optimizer, tensorizer,
                        iteration=0, config=config, model_config=model_config)

    previous_updates = sum(row["update"]["updates"] for row in report["iterations"])
    make_pool = partial(ProcessPoolExecutor, max_workers=collection_workers,
                        initializer=_init_collect_worker, initargs=(checkpoint, learning_rate, device),
                        mp_context=mp.get_context("spawn"))

    reuse_pool = persistent_collection_workers and collection_workers > 1
    with (make_pool() if reuse_pool else nullcontext(None)) as run_pool:
        for iteration in range(completed, iterations):
            save_this_iteration = ((iteration + 1) % checkpoint_every == 0
                                   or iteration + 1 == iterations)
            next_checkpoint = (checkpoint.parent / f"checkpoint-iteration-{iteration + 1}.pt"
                               if save_this_iteration else None)
            if next_checkpoint is not None and next_checkpoint.exists():
                raise FileExistsError(f"checkpoint already exists: {next_checkpoint}")
            started = synchronized_time(device)
            samples = []
            games = []
            seeds = [train_seed + iteration * games_per_iteration + game_index
                     for game_index in range(games_per_iteration)]
            if collection_workers == 1:
                collected_games = [play_selfplay(
                    model, tensorizer, seed=seed, max_actions=max_actions, temperature=temperature,
                    archive_dir=archive_dir,
                    opening_filter_actions=opening_filter_actions, opening_mode=opening_mode,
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
                    civil_capacity_bonus=civil_capacity_bonus,
                ) for seed in seeds]
            else:
                pack_results = sys.platform != "win32"
                model_state = {name: value.detach().cpu() for name, value
                               in model.state_dict().items()}
                worker = partial(
                    _collect_worker, model_state=model_state, max_actions=max_actions, temperature=temperature,
                    archive_dir=archive_dir,
                    opening_filter_actions=opening_filter_actions, opening_mode=opening_mode,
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
                    civil_capacity_bonus=civil_capacity_bonus,
                    pack_result=pack_results)
                # map is exhausted before PPO mutates the policy. Each task loads this
                # iteration's snapshot even when its process also played an earlier one.
                with (nullcontext(run_pool) if run_pool is not None else make_pool()) as pool:
                    returned_games = pool.map(worker, seeds)
                    collected_games = ([pickle.loads(payload) for payload in returned_games]
                                       if pack_results else list(returned_games))
            for game_index, (game_samples, game_report) in enumerate(collected_games):
                samples.extend(game_samples)
                games.append(game_report)
                print(f"iteration {iteration + 1}: collected game {game_index + 1}/"
                      f"{games_per_iteration}, {len(game_samples)} decisions", flush=True)
            collected = synchronized_time(device)
            update = ppo_update(model, tensorizer, optimizer, samples,
                                batch_size=batch_size, epochs=epochs, demo_loss=demo,
                                previous_updates=previous_updates)
            previous_updates += update["updates"]
            updated = synchronized_time(device)
            evaluation = None
            if random_eval and ((iteration + 1) % eval_every == 0
                                or iteration + 1 == iterations):
                evaluation = evaluate_random(model, tensorizer, seeds=eval_seeds,
                                             max_actions=max_actions, archive_dir=archive_dir)
            evaluated = synchronized_time(device)
            row = {"iteration": iteration + 1,
                   "checkpoint": str(next_checkpoint) if next_checkpoint is not None else None,
                   "collection_workers": collection_workers,
                   "persistent_collection_workers": reuse_pool,
                   "games": games,
                   "decisions": len(samples), "update": update,
                   "evaluation": evaluation,
                   "timing": {"collection_seconds": collected - started,
                              "update_seconds": updated - collected,
                              "evaluation_seconds": evaluated - updated},
                   "cuda_peak_allocated_bytes": (torch.cuda.max_memory_allocated()
                                                 if device == "cuda" else 0)}
            if device == "cuda":
                row["cuda_allocated_bytes"] = torch.cuda.memory_allocated()
                row["cuda_reserved_bytes"] = torch.cuda.memory_reserved()
            report["iterations"].append(row)
            _write_report(report_path, report)
            if next_checkpoint is not None:
                save_checkpoint(next_checkpoint, model, optimizer, tensorizer,
                                iteration=iteration + 1, config=config, model_config=model_config)
            result = (f"model wins vs Random {evaluation['model_outright_wins']}/{len(evaluation['runs'])}"
                      if evaluation is not None else "evaluation skipped")
            print(f"iteration {iteration + 1}: {len(samples)} decisions, "
                  f"{update['updates']} updates, {result}; timing={row['timing']}", flush=True)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=1,
                        help="total completed iterations, including a resumed run")
    parser.add_argument("--games-per-iteration", type=int, default=1)
    parser.add_argument("--collection-workers", type=int, default=1,
                        help="parallel game collection processes; 1 keeps serial collection")
    parser.add_argument("--persistent-collection-workers", action=argparse.BooleanOptionalAction,
                        default=True, help="reuse parallel workers across iterations (default); "
                        "disable to release their GPU memory before each PPO update")
    parser.add_argument("--train-seed", type=int, default=0)
    parser.add_argument("--eval-seeds", type=int, nargs="+", default=(100,))
    parser.add_argument("--model-seed", type=int, default=17)
    parser.add_argument("--temperature", type=float,
                        help="PPO self-play temperature (new runs: 3; resume: saved value)")
    parser.add_argument("--width", type=int, default=32)
    parser.add_argument("--heads", type=int, default=4)
    parser.add_argument("--layers", type=int, default=1)
    parser.add_argument("--value-hidden-width", type=int, default=0,
                        help="hidden value-head width; zero selects the original linear head")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--numeric-mode", choices=("raw", "signed_log1p_v1"), default="raw")
    parser.add_argument("--opening-mode", choices=("standard", "free", "bronze-philosophy"), default="standard")
    parser.add_argument("--opening-filter-actions", type=int, default=0,
                        help="forbid early bronze destruction and warrior disbanding")
    parser.add_argument("--reward-mode", choices=("terminal", "economic_v1", "income_v1", "income_v2", "income_v3", "income_v4", "income_v5", "income_v6"),
                        default="terminal")
    parser.add_argument("--economic-scale", type=float, default=.03)
    parser.add_argument("--income-scale", type=float, default=.001)
    parser.add_argument("--opening-bronze-bonus", type=float, default=None,
                        help="one-time income_v3/v4/v5 bonus for Bronze built on each player's first Age I turn")
    parser.add_argument("--unused-civil-penalty", type=float,
                        default=INCOME_V4_UNUSED_CIVIL_PENALTY,
                        help="income_v4/v5 penalty per unused white action at civil turn end")
    parser.add_argument("--corruption-penalty-scale", type=float,
                        default=INCOME_V4_CORRUPTION_PENALTY,
                        help="income_v4/v5 penalty per corruption resource due at turn end")
    parser.add_argument("--uprising-penalty", type=float,
                        default=INCOME_V4_UPRISING_PENALTY,
                        help="income_v4/v5 penalty for ending a turn in uprising")
    parser.add_argument("--discontent-penalty", type=float,
                        default=INCOME_V5_DISCONTENT_PENALTY,
                        help="income_v5 penalty per discontent worker at Age II/III civil turn end, unless uprising")
    parser.add_argument("--government-civil-bonus", type=float,
                        default=INCOME_V4_GOVERNMENT_CIVIL_BONUS,
                        help="income_v4 reward per extra white action from government adoption")
    parser.add_argument("--population-bonus", type=float,
                        default=INCOME_V4_POPULATION_BONUS,
                        help="income_v4/v5 reward per deliberate population action")
    parser.add_argument("--civil-capacity-bonus", type=float,
                        default=INCOME_V5_CIVIL_CAPACITY_BONUS,
                        help="income_v5 reward per newly reached white-action capacity up to six")
    parser.add_argument("--war-culture-scale", type=float, default=0.,
                        help="income_v1 reward per realized culture point transferred by war")
    parser.add_argument("--early-destroy-penalty", type=float, default=0.,
                        help="income_v1 penalty for each early Destroy action; 0 disables it")
    parser.add_argument("--destroy-penalty-actions", type=int, default=60,
                        help="number of global actions eligible for the destruction penalty")
    parser.add_argument("--gae-lambda", type=float, default=.95)
    parser.add_argument("--value-target", choices=("gae", "mc"), default="gae",
                        help="critic target; policy advantages still use --gae-lambda")
    parser.add_argument("--ore-weights", type=float, nargs=4,
                        metavar=("A_I", "II", "III_EARLY", "III_LATE"),
                        help="ordinary ore production weights; last value also applies to final age")
    parser.add_argument("--food-weights", type=float, nargs=4,
                        metavar=("A_I", "II", "III_EARLY", "III_LATE"),
                        help="ordinary food production weights; last value also applies to final age")
    parser.add_argument("--terminal-gae", action="store_true",
                        help="use GAE with only terminal rewards instead of Monte Carlo")
    parser.add_argument("--init-checkpoint", type=Path,
                        help="start a new run from model weights with a fresh optimizer")
    parser.add_argument("--eval-every", type=int, default=1,
                        help="evaluate every N iterations and on the final iteration")
    random_evaluation = parser.add_mutually_exclusive_group()
    random_evaluation.add_argument("--random-eval", dest="random_eval", action="store_true",
                                   help="enable Random baseline and periodic evaluation")
    random_evaluation.add_argument("--no-random-eval", dest="random_eval", action="store_false",
                                   help="skip Random evaluation (default)")
    parser.set_defaults(random_eval=False)
    parser.add_argument("--checkpoint-every", type=int, default=1,
                        help="save every N iterations and on the final iteration")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--max-actions", type=int, default=3000)
    parser.add_argument("--learning-rate", type=float, default=0.0003)
    parser.add_argument("--checkpoint", type=Path,
                        default=Path("runs/experiments/lite-train/checkpoint.pt"))
    parser.add_argument("--report", type=Path, default=Path("runs/experiments/lite-train/report.json"))
    parser.add_argument("--demo-pack", type=Path, help="verified demonstration pack for low-frequency auxiliary BC")
    parser.add_argument("--keep-init-optimizer", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--prevent-sleep", action="store_true",
                        help="keep Windows awake during training, without keeping the display on")
    parser.add_argument("--migrate-eval-seeds", action="store_true",
                        help="on resume only, replace evaluation seeds and record the change")
    args = parser.parse_args()
    with _prevent_windows_sleep(args.prevent_sleep):
        report = run_training(iterations=args.iterations,
                              games_per_iteration=args.games_per_iteration,
                              train_seed=args.train_seed,
                              eval_seeds=tuple(args.eval_seeds), model_seed=args.model_seed,
                              batch_size=args.batch_size, epochs=args.epochs,
                              max_actions=args.max_actions,
                              learning_rate=args.learning_rate,
                              checkpoint=args.checkpoint, report_path=args.report,
                              temperature=args.temperature,
                              resume=args.resume, width=args.width,
                              heads=args.heads, layers=args.layers,
                              value_hidden_width=args.value_hidden_width,
                              device=args.device, eval_every=args.eval_every,
                              numeric_mode=args.numeric_mode,
                              opening_filter_actions=args.opening_filter_actions, opening_mode=args.opening_mode,
                              init_checkpoint=args.init_checkpoint, demo_pack=args.demo_pack,
                              keep_init_optimizer=args.keep_init_optimizer,
                              reward_mode=args.reward_mode,
                              economic_scale=args.economic_scale,
                              gae_lambda=args.gae_lambda, value_target=args.value_target,
                              terminal_gae=args.terminal_gae,
                              income_scale=args.income_scale,
                              ore_weights=(tuple(args.ore_weights)
                                           if args.ore_weights is not None else None),
                              food_weights=(tuple(args.food_weights)
                                            if args.food_weights is not None else None),
                              early_destroy_penalty=args.early_destroy_penalty,
                              destroy_penalty_actions=args.destroy_penalty_actions,
                              war_culture_scale=args.war_culture_scale,
                              opening_bronze_bonus=args.opening_bronze_bonus,
                              unused_civil_penalty=args.unused_civil_penalty,
                              corruption_penalty_scale=args.corruption_penalty_scale,
                              uprising_penalty=args.uprising_penalty,
                              discontent_penalty=args.discontent_penalty,
                              government_civil_bonus=args.government_civil_bonus,
                              population_bonus=args.population_bonus,
                              civil_capacity_bonus=args.civil_capacity_bonus,
                              migrate_eval_seeds=args.migrate_eval_seeds,
                              checkpoint_every=args.checkpoint_every,
                              random_eval=args.random_eval,
                              collection_workers=args.collection_workers,
                              persistent_collection_workers=args.persistent_collection_workers)
    print(json.dumps({"parameter_count": report["parameter_count"],
                      "completed_iterations": len(report["iterations"]),
                      "checkpoint": (report["iterations"][-1].get("checkpoint")
                                     if report["iterations"] else str(args.checkpoint)),
                      "report": str(args.report)},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
