"""Training-loop contracts, kept separate from engine-rule tests."""

from copy import deepcopy
import json
import math
import subprocess

import pytest

torch = pytest.importorskip("torch")

from scripts.train_lite import _prevent_windows_sleep, _source_status, run_training
from tta.ai.lite_train import (TrainingSample, create_model, create_tensorizer,
                               economic_potentials, economic_targets, filter_opening_actions,
                               load_checkpoint, play_selfplay, ppo_update, save_checkpoint,
                               terminal_rewards)
from tta.engine.actions import Destroy, DisbandMilitaryUnit, EndTurn
from tta.ai.tensorization import encode_decision
from tta.engine.game import TTAGame


def test_cached_ppo_update_matches_direct_encoding():
    torch.manual_seed(17)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    game = TTAGame(2, seed=0)
    seat = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(seat), seat,
                               game.legal_actions(seat))
    prepared = tensorizer.transform([decision])
    with torch.inference_mode():
        logits, values = model(prepared)
        log_probs = torch.log_softmax(logits[0], dim=0)
    samples = [TrainingSample(decision, seat, index, float(log_probs[index]),
                              float(values[0]), reward)
               for index, reward in ((0, .5), (1, -.5))]
    cached_samples = [TrainingSample(sample.decision, sample.player_id,
                                     sample.action_index, sample.old_log_probability,
                                     sample.old_value, sample.reward,
                                     prepared_inputs=prepared)
                      for sample in samples]
    cached_model = deepcopy(model)
    direct_optimizer = torch.optim.Adam(model.parameters(), lr=.0003)
    cached_optimizer = torch.optim.Adam(cached_model.parameters(), lr=.0003)
    torch.manual_seed(23)
    ppo_update(model, tensorizer, direct_optimizer, samples, batch_size=2)
    torch.manual_seed(23)
    ppo_update(cached_model, tensorizer, cached_optimizer, cached_samples, batch_size=2)
    for name, value in model.state_dict().items():
        assert torch.equal(value, cached_model.state_dict()[name]), name


def test_sleep_prevention_is_opt_in_and_windows_only(monkeypatch):
    with _prevent_windows_sleep(False):
        pass
    monkeypatch.setattr("scripts.train_lite.sys.platform", "linux")
    with pytest.raises(ValueError, match="Windows"):
        with _prevent_windows_sleep(True):
            pass


def test_source_status_allows_source_copy_without_git_history(monkeypatch):
    def no_git_history(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 128, "", "not a git repository")

    monkeypatch.setattr("scripts.train_lite.subprocess.run", no_git_history)
    assert _source_status() == {"revision": None, "working_tree_dirty": None}


def test_terminal_rewards_share_ties_and_center_two_seats():
    assert terminal_rewards([{"player_id": 0, "rank": 1},
                             {"player_id": 1, "rank": 2}], 2) == (0.5, -0.5)
    assert terminal_rewards([{"player_id": 0, "rank": 1},
                             {"player_id": 1, "rank": 1}], 2) == (0.0, 0.0)


def test_economic_targets_include_opponent_steps_between_own_decisions():
    targets, advantages = economic_targets(
        [0, 1, 0], [.2, .3, .4], [(1., .5), (2., 3.), (4., 5.)], gae_lambda=.5)
    assert targets == pytest.approx([5.2, 8., 4.])
    assert advantages == pytest.approx([5., 7.7, 3.6])
    with pytest.raises(ValueError, match="align"):
        economic_targets([0], [], [(1., 0.)])


def test_terminal_gae_with_lambda_one_keeps_only_terminal_result():
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    samples, report = play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                                    reward_mode="terminal", terminal_gae=True,
                                    gae_lambda=1.)
    assert len(samples) == report["actions"]
    assert all(sample.reward == pytest.approx(report["rewards"][sample.player_id])
               for sample in samples)
    assert all(sample.advantage == pytest.approx(sample.reward - sample.old_value)
               for sample in samples)
    assert report["terminal_gae"]["gae_lambda"] == 1.


def test_economic_selfplay_keeps_terminal_result_and_reports_shaping():
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    samples, report = play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                                    reward_mode="economic_v1")
    initial = economic_potentials(TTAGame(2, seed=0))
    reward_report = report["economic_reward"]
    assert len(samples) == report["actions"]
    assert all(sample.advantage is not None and math.isfinite(sample.reward)
               for sample in samples)
    assert reward_report["potential_totals"] == pytest.approx([-value for value in initial])
    assert reward_report["full_episode_rewards"] == pytest.approx([
        report["rewards"][seat] + .03 * (
            reward_report["potential_totals"][seat]
            + reward_report["corruption_penalty_totals"][seat])
        for seat in range(2)])
    assert any(value < 0 for value in reward_report["corruption_penalty_totals"])


@pytest.mark.parametrize("device", ["cpu", pytest.param("cuda", marks=pytest.mark.skipif(
    not torch.cuda.is_available(), reason="CUDA unavailable"))])
@pytest.mark.parametrize("use_prepared_inputs", (False, True))
def test_lite_model_updates_and_checkpoint_restores(tmp_path, device,
                                                    use_prepared_inputs):
    torch.manual_seed(17)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer).to(device)
    assert sum(parameter.numel() for parameter in model.parameters()) == 81762
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    model.eval()
    with torch.inference_mode():
        inputs = tensorizer.transform([decision], device=device)
        cpu_inputs = tensorizer.transform([decision])
        for name, tensor in vars(inputs).items():
            assert torch.equal(tensor.cpu(), getattr(cpu_inputs, name))
        logits, values = model(inputs)
        # Replaying each sample at its collection temperature must give ratio 1.
        temperatures = (1.0, 3.0)
        old_log_probs = [torch.log_softmax(logits[0] / t, dim=0)
                         for t in temperatures]
    samples = [TrainingSample(decision, player_id, index,
                              float(old_log_probs[index][index]), float(values[0]), reward,
                              temperature=temperatures[index],
                              prepared_inputs=cpu_inputs if use_prepared_inputs else None)
               for index, reward in ((0, 0.5), (1, -0.5))]
    optimizer = torch.optim.Adam(model.parameters(), lr=0.0003)
    before = model.action_head[0].weight.detach().clone()
    metrics = ppo_update(model, tensorizer, optimizer, samples, batch_size=2)
    assert metrics["updates"] == 1
    assert all(math.isfinite(value) for value in metrics.values())
    assert abs(metrics["approx_kl"]) < 1e-5
    assert not torch.equal(before, model.action_head[0].weight)

    path = tmp_path / "checkpoint.pt"
    config = {"train_seed": 0, "learning_rate": 0.0003}
    save_checkpoint(path, model, optimizer, tensorizer, iteration=1, config=config)
    expected_rng = torch.get_rng_state().clone()
    expected_cuda_rng = torch.cuda.get_rng_state() if device == "cuda" else None
    restored, restored_tensorizer, restored_optimizer, iteration, saved_config = load_checkpoint(
        path, learning_rate=0.0003, device=device,
    )
    assert iteration == 1 and saved_config == {"width": 32, "heads": 4,
                                              "layers": 1, **config}
    assert restored_tensorizer.vocabulary() == tensorizer.vocabulary()
    assert restored_optimizer.state_dict()["state"]
    for name, parameter in model.state_dict().items():
        assert torch.equal(parameter, restored.state_dict()[name])
    assert torch.equal(torch.get_rng_state(), expected_rng)
    if expected_cuda_rng is not None:
        assert torch.equal(torch.cuda.get_rng_state(), expected_cuda_rng)
    metrics = ppo_update(restored, restored_tensorizer, restored_optimizer, samples,
                         batch_size=2)
    assert all(math.isfinite(value) for value in metrics.values())


@pytest.mark.parametrize(("settings", "expected_lifetimes"), [
    ({}, ["opened", "closed"]),
    ({"persistent_collection_workers": False}, ["opened", "closed", "opened", "closed"]),
])
def test_collection_refreshes_weights_and_closes_on_error(tmp_path, monkeypatch, settings, expected_lifetimes):
    import pickle
    import scripts.train_lite as training

    lifetimes = []
    snapshots = []

    class RecordingPool:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            lifetimes.append("opened")
            return self

        def map(self, worker, seeds):
            assert worker.keywords["temperature"] == 3.0
            state = worker.keywords["model_state"]
            snapshots.append(next(iter(state.values())).clone())
            if len(snapshots) == 2:
                raise RuntimeError("collection failed")
            games = [([None], {"seed": seed}) for seed in seeds]
            return [pickle.dumps(game) for game in games] if worker.keywords["pack_result"] else games

        def __exit__(self, *_):
            lifetimes.append("closed")

    def update(model, *args, **kwargs):
        with torch.no_grad():
            next(model.parameters()).add_(1)
        return {"updates": 1}

    monkeypatch.setattr(training, "ProcessPoolExecutor", RecordingPool)
    monkeypatch.setattr(training, "ppo_update", update)
    with pytest.raises(RuntimeError, match="collection failed"):
        run_training(iterations=2, collection_workers=2, **settings,
                     games_per_iteration=2, train_seed=0, eval_seeds=(100,), model_seed=17,
                     batch_size=2, epochs=1, max_actions=3000, learning_rate=.0003,
                     checkpoint=tmp_path/"initial.pt", report_path=tmp_path/"report.json")
    assert lifetimes == expected_lifetimes
    assert torch.equal(snapshots[0] + 1, snapshots[1])
    assert len(json.loads((tmp_path/"report.json").read_text())["iterations"]) == 1


def test_evaluation_interval_timing_and_resume(tmp_path, monkeypatch, capsys):
    import scripts.train_lite as training

    evaluations = []

    def evaluate(*args, **kwargs):
        evaluations.append(kwargs["seeds"])
        return {"model_outright_wins": 0, "runs": [{}, {}]}

    monkeypatch.setattr(training, "evaluate_random", evaluate)
    monkeypatch.setattr(training, "play_selfplay", lambda *args, **kwargs: (
        [None], {"seed": kwargs["seed"]}))
    monkeypatch.setattr(training, "ppo_update", lambda *args, **kwargs: {"updates": 1})
    config = dict(games_per_iteration=2, train_seed=0, eval_seeds=(1000000,),
                  model_seed=17, batch_size=2, epochs=1, max_actions=3000,
                  learning_rate=0.0003, checkpoint=tmp_path / "checkpoint.pt",
                  report_path=tmp_path / "report.json", eval_every=2)
    report = run_training(iterations=3, random_eval=True, **config)
    assert "model wins vs Random 0/2" in capsys.readouterr().out
    assert len(evaluations) == 3
    assert report["iterations"][0]["evaluation"] is None
    assert report["iterations"][1]["evaluation"] is not None
    assert report["iterations"][2]["evaluation"] is not None
    assert all(seconds >= 0 for row in report["iterations"]
               for seconds in row["timing"].values())
    checkpoint_paths = [tmp_path / f"checkpoint-iteration-{iteration}.pt"
                        for iteration in (1, 2, 3)]
    assert all(path.exists() for path in checkpoint_paths)
    assert (tmp_path / "checkpoint.pt").exists()
    report = run_training(iterations=4, resume=True, random_eval=True,
                          **{**config, "checkpoint": checkpoint_paths[-1]})
    assert len(evaluations) == 4
    assert report["iterations"][-1]["games"] == [{"seed": 6}, {"seed": 7}]
    assert report["iterations"][-1]["checkpoint"] == str(
        tmp_path / "checkpoint-iteration-4.pt")
    assert (tmp_path / "checkpoint-iteration-4.pt").exists()


def test_random_evaluation_can_be_disabled_on_resume(tmp_path, monkeypatch):
    import scripts.train_lite as training

    evaluations = []

    def evaluate(*args, **kwargs):
        evaluations.append(tuple(kwargs["seeds"]))
        return {"model_outright_wins": 0, "runs": []}

    monkeypatch.setattr(training, "evaluate_random", evaluate)
    monkeypatch.setattr(training, "play_selfplay", lambda *args, **kwargs: (
        [None], {"seed": kwargs["seed"]}))
    monkeypatch.setattr(training, "ppo_update", lambda *args, **kwargs: {"updates": 1})
    config = dict(games_per_iteration=1, train_seed=0, eval_seeds=(1000000,),
                  model_seed=17, batch_size=2, epochs=1, max_actions=3000,
                  learning_rate=.0003, checkpoint=tmp_path / "checkpoint.pt",
                  report_path=tmp_path / "report.json")
    report = run_training(iterations=1, random_eval=True, **config)
    assert len(evaluations) == 2
    assert report["baseline"] is not None
    report = run_training(iterations=2, resume=True, random_eval=False,
                          **{**config, "checkpoint": tmp_path / "checkpoint-iteration-1.pt"})
    assert len(evaluations) == 2
    assert report["iterations"][1]["evaluation"] is None
    assert report["random_eval_segments"][-1] == {
        "after_iteration": 1, "enabled": False}
    assert report["config"]["eval_seeds"] == [1000000]


def test_new_training_skips_random_evaluation_by_default(tmp_path, monkeypatch):
    import scripts.train_lite as training

    def unexpected_evaluation(*args, **kwargs):
        raise AssertionError("Random evaluation must be opt-in")

    monkeypatch.setattr(training, "evaluate_random", unexpected_evaluation)
    monkeypatch.setattr(training, "play_selfplay", lambda *args, **kwargs: (
        [None], {"seed": kwargs["seed"]}))
    monkeypatch.setattr(training, "ppo_update", lambda *args, **kwargs: {"updates": 1})
    report = run_training(iterations=1, games_per_iteration=1, train_seed=0,
                          eval_seeds=(1000000,), model_seed=17, batch_size=2,
                          epochs=1, max_actions=3000, learning_rate=.0003,
                          checkpoint=tmp_path / "checkpoint.pt",
                          report_path=tmp_path / "report.json")
    assert report["baseline"] is None
    assert report["iterations"][0]["evaluation"] is None
    assert report["random_eval_segments"] == [{"after_iteration": 0,
                                               "enabled": False}]


def test_checkpoint_interval_discards_unsaved_report_tail_on_resume(tmp_path, monkeypatch):
    import scripts.train_lite as training

    monkeypatch.setattr(training, "evaluate_random", lambda *args, **kwargs: {
        "model_outright_wins": 0, "runs": []})
    monkeypatch.setattr(training, "play_selfplay", lambda *args, **kwargs: (
        [None], {"seed": kwargs["seed"]}))
    monkeypatch.setattr(training, "ppo_update", lambda *args, **kwargs: {"updates": 1})
    config = dict(games_per_iteration=1, train_seed=0, eval_seeds=(1000000,),
                  model_seed=17, batch_size=2, epochs=1, max_actions=3000,
                  learning_rate=.0003, checkpoint=tmp_path / "checkpoint.pt",
                  report_path=tmp_path / "report.json", checkpoint_every=2)
    report = run_training(iterations=4, **config)
    assert [row["checkpoint"] is not None for row in report["iterations"]] == [
        False, True, False, True]
    assert not (tmp_path / "checkpoint-iteration-1.pt").exists()
    assert (tmp_path / "checkpoint-iteration-2.pt").exists()
    report["iterations"].extend((
        {"iteration": 5, "checkpoint": None},
        {"iteration": 6, "checkpoint": str(tmp_path / "checkpoint-iteration-6.pt")},
    ))
    config["report_path"].write_text(json.dumps(report), encoding="utf-8")
    report = run_training(iterations=8, resume=True,
                          **{**config, "checkpoint": tmp_path / "checkpoint-iteration-4.pt"})
    assert [row["games"][0]["seed"] for row in report["iterations"][4:]] == [4, 5, 6, 7]
    assert [row["checkpoint"] is not None for row in report["iterations"][4:]] == [
        False, True, False, True]
    assert (tmp_path / "checkpoint-iteration-6.pt").exists()
    assert (tmp_path / "checkpoint-iteration-8.pt").exists()
    assert report["checkpoint_schedule"][-1] == {"after_iteration": 4, "every": 2}


def test_resume_can_explicitly_migrate_overlapping_evaluation_seeds(tmp_path, monkeypatch):
    import scripts.train_lite as training

    monkeypatch.setattr(training, "evaluate_random", lambda *args, **kwargs: {
        "model_outright_wins": 0, "seeds": list(kwargs["seeds"]), "runs": []})
    monkeypatch.setattr(training, "play_selfplay", lambda *args, **kwargs: (
        [None], {"seed": kwargs["seed"]}))
    monkeypatch.setattr(training, "ppo_update", lambda *args, **kwargs: {"updates": 1})
    config = dict(games_per_iteration=1, train_seed=0, model_seed=17,
                  batch_size=2, epochs=1, max_actions=3000, learning_rate=.0003,
                  checkpoint=tmp_path / "checkpoint.pt", report_path=tmp_path / "report.json")
    run_training(iterations=1, eval_seeds=(2,), random_eval=True, **config)
    with pytest.raises(ValueError, match="disjoint"):
        run_training(iterations=4, eval_seeds=(2,), resume=True,
                     checkpoint=tmp_path / "checkpoint-iteration-1.pt",
                     **{key: value for key, value in config.items() if key != "checkpoint"})
    report = run_training(
        iterations=4, eval_seeds=(10,), resume=True, migrate_eval_seeds=True,
        random_eval=True,
        checkpoint=tmp_path / "checkpoint-iteration-1.pt",
        **{key: value for key, value in config.items() if key != "checkpoint"})
    assert report["config"]["eval_seeds"] == [2]
    assert report["eval_seed_migrations"] == [{
        "after_iteration": 1, "old_eval_seeds": [2], "new_eval_seeds": [10]}]
    assert report["iterations"][-1]["evaluation"]["seeds"] == [10]
    _, _, _, iteration, saved_config = load_checkpoint(
        tmp_path / "checkpoint-iteration-4.pt", learning_rate=.0003)
    assert iteration == 4 and saved_config["eval_seeds"] == [10]


def test_unavailable_cuda_fails_before_writing(tmp_path, monkeypatch):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(ValueError, match="CUDA requested"):
        run_training(iterations=1, games_per_iteration=1, train_seed=0,
                     eval_seeds=(1000000,), model_seed=17, batch_size=2,
                     epochs=1, max_actions=3000, learning_rate=0.0003,
                     checkpoint=tmp_path / "checkpoint.pt",
                     report_path=tmp_path / "report.json", device="cuda")
    assert not list(tmp_path.iterdir())


def test_training_rejects_overlapping_eval_seeds(tmp_path):
    with pytest.raises(ValueError, match="disjoint"):
        run_training(iterations=1, games_per_iteration=1, train_seed=4,
                     eval_seeds=(4,), model_seed=17, batch_size=2,
                     epochs=1, max_actions=10, learning_rate=0.0003,
                     checkpoint=tmp_path / "checkpoint.pt",
                     report_path=tmp_path / "report.json")


def test_opening_filter_only_blocks_named_actions_before_boundary():
    actions = (Destroy("bronze"), DisbandMilitaryUnit("warriors"),
               Destroy("iron"), DisbandMilitaryUnit("knights"), EndTurn())
    assert filter_opening_actions(actions, action_count=59,
                                  opening_filter_actions=60) == actions[2:]
    assert filter_opening_actions(actions, action_count=60,
                                  opening_filter_actions=60) == actions
    assert filter_opening_actions(actions, action_count=0,
                                  opening_filter_actions=0) == actions
    assert filter_opening_actions(actions[:2], action_count=0,
                                  opening_filter_actions=60) == actions[:2]


def test_guarded_selfplay_keeps_filtered_candidates_for_ppo():
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    samples, report = play_selfplay(model, tensorizer, seed=17, max_actions=3000,
                                    opening_filter_actions=60)
    assert report["opening_filter_actions"] == 60
    for sample in samples[:60]:
        assert all(not (isinstance(action, Destroy) and action.technology_id == "bronze")
                   and not (isinstance(action, DisbandMilitaryUnit)
                            and action.technology_id == "warriors")
                   for action in sample.decision.actions)
    with torch.inference_mode():
        for sample in samples[:5]:
            logits, _ = model(tensorizer.transform([sample.decision]))
            log_probability = torch.log_softmax(logits[0], dim=-1)[sample.action_index]
            assert float(log_probability) == pytest.approx(sample.old_log_probability,
                                                           abs=1e-6)


def test_training_can_warm_start_with_fresh_optimizer_and_opening_filter(tmp_path,
                                                                          monkeypatch):
    import scripts.train_lite as training

    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    source = tmp_path / "imitation.pt"
    save_checkpoint(source, model, torch.optim.Adam(model.parameters()), tensorizer,
                    iteration=8, config={})
    monkeypatch.setattr(training, "evaluate_random", lambda *args, **kwargs: {
        "model_outright_wins": 0, "runs": [{}, {}],
    })
    windows = []

    def collect(*args, **kwargs):
        windows.append(kwargs["opening_filter_actions"])
        return [None], {"seed": kwargs["seed"]}

    monkeypatch.setattr(training, "play_selfplay", collect)
    monkeypatch.setattr(training, "ppo_update", lambda *args, **kwargs: {"updates": 0})
    config = dict(iterations=1, games_per_iteration=1, train_seed=23,
                  eval_seeds=(1000000,), model_seed=17, batch_size=2, epochs=1,
                  max_actions=3000, learning_rate=0.0001,
                  checkpoint=tmp_path / "new" / "checkpoint.pt",
                  report_path=tmp_path / "new" / "report.json",
                  init_checkpoint=source, opening_filter_actions=60)
    report = run_training(**config)
    assert windows == [60]
    assert report["config"]["init_checkpoint"] == str(source)
    assert report["config"]["opening_filter_actions"] == 60
    initial, _, optimizer, iteration, _ = load_checkpoint(
        config["checkpoint"], learning_rate=0.0001)
    assert iteration == 0 and not optimizer.state_dict()["state"]
    assert all(torch.equal(model.state_dict()[name], initial.state_dict()[name])
               for name in model.state_dict())


def test_256_wide_four_layer_model_has_expected_size_and_restores(tmp_path):
    tensorizer = create_tensorizer()
    model_config = {"width": 256, "heads": 4, "layers": 4}
    model = create_model(tensorizer, model_config=model_config)
    assert sum(parameter.numel() for parameter in model.parameters()) == 4055554
    optimizer = torch.optim.Adam(model.parameters(), lr=0.0003)
    checkpoint = tmp_path / "large-model.pt"
    save_checkpoint(checkpoint, model, optimizer, tensorizer, iteration=0,
                    config={"train_seed": 0}, model_config=model_config)
    restored, _, _, _, config = load_checkpoint(checkpoint, learning_rate=0.0003)
    assert sum(parameter.numel() for parameter in restored.parameters()) == 4055554
    assert config == {**model_config, "train_seed": 0}

def test_fixed_opening_bonus_is_excluded_from_ppo_targets(monkeypatch):
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    kwargs = dict(seed=8310000, max_actions=3000, reward_mode="income_v5",
                  opening_mode="bronze-philosophy")
    baseline, report = play_selfplay(model, tensorizer, **kwargs)
    # Inject a known reward on either legal bronze build, including a yellow card.
    def injected_bonus(action, *, phase, first_age_i_turn_ended, already_rewarded, bonus, **_):
        return bonus if (phase == "civil_action" and not first_age_i_turn_ended
                         and not already_rewarded and getattr(action, "technology_id", None) == "bronze") else 0.

    monkeypatch.setattr("tta.ai.lite_train.opening_bronze_reward", injected_bonus)
    changed, boosted = play_selfplay(model, tensorizer, opening_bronze_bonus=10., **kwargs)
    audit = report["opening"]
    assert 0 < len(baseline) == len(changed) < report["actions"]
    for seat, end in enumerate(audit["end_turn_steps_zero_based"]):
        assert len(end) == 2 and audit["first_sample_step_zero_based"][seat] > end[1]
        assert audit["milestones"][seat]["bronze"] == 1
        assert boosted["opening"]["excluded_reward_before_first_sample"][seat] == pytest.approx(
            audit["excluded_reward_before_first_sample"][seat] + 10.)
    assert [s.reward for s in baseline] == [s.reward for s in changed]
    assert [s.advantage for s in baseline] == [s.advantage for s in changed]


def test_civilization_discount_counts_for_opening_but_free_religion_is_optional():
    from tta.ai.lite_train import opening_goal
    from tta.engine.actions import SubmitEventChoice

    event = "development_of_civilization"
    assert opening_goal(SubmitEventChoice(event, "increase_population")) == "population"
    assert opening_goal(SubmitEventChoice(event, "build", technology_id="philosophy")) == "philosophy"
    assert opening_goal(SubmitEventChoice(event, "build", technology_id="religion")) is None
    assert opening_goal(SubmitEventChoice("development_of_religion", "build")) is None
