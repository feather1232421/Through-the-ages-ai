"""Replayable human labels and imitation updates, separate from engine tests."""

import json
import math

import pytest

torch = pytest.importorskip("torch")

from scripts.curate_lite import sample_branches, sample_positions, train_labels
from scripts.extract_human_replay import extract
from scripts.diagnose_policy_opportunities import diagnose
from scripts.merge_curation_datasets import merge_datasets
from tta.ai.curation import (add_label, import_position, imitation_update,
                             labeled_decisions,
                             position_decision, position_entries, save_position)
from tta.ai.lite_train import create_model, create_tensorizer, load_checkpoint, save_checkpoint
from tta.ai.tensorization import encode_decision
from tta.engine.actions import EndTurn
from tta.engine.game import TTAGame


def test_position_replays_only_seat_decision_and_label_must_be_legal(tmp_path):
    game = TTAGame(2, seed=7)
    entry = save_position(tmp_path, game, seed=7, checkpoint="source.pt")
    replay, seat, decision = position_decision(tmp_path, entry)
    assert seat == game.decision_player_ids()[0]
    assert decision == encode_decision(game.observation(seat), seat, game.legal_actions(seat))
    assert replay.observation(seat) == game.observation(seat)
    assert entry["replay"].startswith("positions/")

    with pytest.raises(ValueError, match="not legal"):
        add_label(tmp_path, entry, len(decision.actions))
    label = add_label(tmp_path, entry, 0)
    assert label["id"] == entry["id"]
    assert labeled_decisions(tmp_path)[0][1] == 0
    with pytest.raises(ValueError, match="already labeled"):
        add_label(tmp_path, entry, 1)
    labels = tmp_path / "labels.jsonl"
    label["chosen_action"] = {"type": "not_an_action"}
    labels.write_text(json.dumps(label) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not one unique legal action"):
        labeled_decisions(tmp_path)


def test_import_replay_prefix_keeps_selected_decision(tmp_path):
    game = TTAGame(2, seed=11)
    first_seat = game.decision_player_ids()[0]
    game.apply(first_seat, game.legal_actions(first_seat)[0])
    replay = game.to_jsonl()
    entry = import_position(tmp_path, replay, seed=11, action_count=0)
    restored, seat, decision = position_decision(tmp_path, entry)
    assert len(restored.action_history) == 0
    assert seat == first_seat
    assert decision.actions == TTAGame(2, seed=11).legal_actions(first_seat)
    with pytest.raises(ValueError, match="outside replay"):
        import_position(tmp_path, replay, seed=12, action_count=2)


def test_human_replay_extraction_keeps_only_human_legal_choices(tmp_path):
    game = TTAGame(2, seed=11)
    for _ in range(24):
        if game.phase == "game_over":
            break
        seat = game.decision_player_ids()[0]
        legal = game.legal_actions(seat)
        action = next((candidate for candidate in legal if isinstance(candidate, EndTurn)),
                      legal[0])
        game.apply(seat, action)
    rows = game.to_jsonl().splitlines()
    rows.insert(1, json.dumps({"type": "match_metadata",
                               "seat_types": ["human", "model"]}))
    replay = tmp_path / "game.jsonl"
    replay.write_text("\n".join(rows) + "\n", encoding="utf-8")
    dataset = tmp_path / "dataset"
    report = extract(replay, dataset, seed=11, max_per_group=2)
    assert report["selected_count"] > 0
    assert report["selected_count"] == len(position_entries(dataset))
    assert report["selected_count"] == len(labeled_decisions(dataset))
    assert all(entry["seat"] == 0 for entry in position_entries(dataset))
    assert all(item["age"] <= 3 for item in report["selected"])
    with pytest.raises(FileExistsError, match="already contains"):
        extract(replay, dataset, seed=11, max_per_group=2)


def test_merge_uses_only_labeled_positions_and_preserves_provenance(tmp_path):
    sources = []
    for seed in (7, 8):
        source = tmp_path / f"source-{seed}"
        first = save_position(source, TTAGame(2, seed=seed), seed=seed,
                              checkpoint="human-opening")
        add_label(source, first, 0)
        game = TTAGame(2, seed=seed + 20)
        save_position(source, game, seed=seed + 20, checkpoint="unlabeled")
        sources.append(source)
    output = tmp_path / "combined"
    report = merge_datasets(sources, output)
    assert report["labels"] == 2
    assert report["game_seeds"] == [7, 8]
    assert len(position_entries(output)) == len(labeled_decisions(output)) == 2
    provenance = [json.loads(line) for line in (output / "provenance.jsonl").read_text(
        encoding="utf-8").splitlines()]
    assert {item["source_dataset"] for item in provenance} == {str(source) for source in sources}
    with pytest.raises(FileExistsError):
        merge_datasets(sources, output)


def test_policy_diagnostic_scores_only_labeled_legal_actions(tmp_path):
    dataset = tmp_path / "dataset"
    entry = save_position(dataset, TTAGame(2, seed=7), seed=7,
                          checkpoint="human-opening")
    add_label(dataset, entry, 0)
    save_position(dataset, TTAGame(2, seed=8), seed=8, checkpoint="unlabeled")
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    checkpoint = tmp_path / "model.pt"
    save_checkpoint(checkpoint, model, torch.optim.Adam(model.parameters()), tensorizer,
                    iteration=1, config={})
    report = diagnose(dataset, checkpoint)
    assert report["count"] == 1
    assert report["positions"][0]["id"] == entry["id"]
    assert report["positions"][0]["chosen_rank"] >= 1
    assert report["positions"][0]["legal_count"] > 1


def test_imitation_uses_seed_holdout_and_saves_separate_checkpoint(tmp_path):
    for seed in (7, 8, 9):
        entry = save_position(tmp_path, TTAGame(2, seed=seed), seed=seed,
                              checkpoint="source.pt")
        add_label(tmp_path, entry, 0)
    tensorizer = create_tensorizer(numeric_mode="signed_log1p_v1")
    model = create_model(tensorizer)
    source = tmp_path / "source.pt"
    save_checkpoint(source, model, torch.optim.Adam(model.parameters()), tensorizer,
                    iteration=8, config={"numeric_mode": "signed_log1p_v1"})
    output = tmp_path / "imitated.pt"
    report = train_labels(dataset=tmp_path, checkpoint=source, output=output,
                          device="cpu", epochs=2, learning_rate=0.00001)
    assert report["train_positions"] == 2
    assert report["validation_positions"] == 1
    assert set(report["train_game_seeds"]).isdisjoint(report["validation_game_seeds"])
    assert all(math.isfinite(item["loss"]) for item in report["history"])
    assert output.exists() and output.with_suffix(".json").exists()
    _, restored, _, iteration, config = load_checkpoint(output, learning_rate=0.00001)
    assert iteration == 8
    assert restored.numeric_mode == "signed_log1p_v1"
    assert config["imitation_source"] == str(source)
    assert source.exists()
    with pytest.raises(FileExistsError):
        train_labels(dataset=tmp_path, checkpoint=source, output=output,
                     device="cpu", epochs=1, learning_rate=0.00001)


def test_sampling_creates_replayable_position(tmp_path):
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    checkpoint = tmp_path / "source.pt"
    save_checkpoint(checkpoint, model, torch.optim.Adam(model.parameters()), tensorizer,
                    iteration=0, config={})
    entries = sample_positions(dataset=tmp_path / "dataset", checkpoint=checkpoint,
                               seeds=[13], max_positions=1, min_steps=0,
                               min_actions=2, max_probability=1, device="cpu")
    assert len(entries) == 1
    _, _, decision = position_decision(tmp_path / "dataset", entries[0])
    assert len(decision.actions) >= 2


def test_branch_sampling_stays_one_move_from_human_openings(tmp_path):
    dataset = tmp_path / "dataset"
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    model.eval()
    checkpoint = tmp_path / "source.pt"
    save_checkpoint(checkpoint, model, torch.optim.Adam(model.parameters()), tensorizer,
                    iteration=0, config={})
    sources = []
    for seed in (7, 8):
        game = TTAGame(2, seed=seed)
        source = save_position(dataset, game, seed=seed, checkpoint="human-opening")
        _, seat, decision = position_decision(dataset, source)
        with torch.inference_mode():
            logits, _ = model(tensorizer.transform([decision]))
        preferred = int(logits[0].argmax())
        add_label(dataset, source, (preferred + 1) % len(decision.actions))
        sources.append(source)

    branches = sample_branches(dataset=dataset, checkpoint=checkpoint,
                               max_positions=2, per_seed=1, device="cpu")
    assert len(branches) == 2
    assert {entry["seed"] for entry in branches} == {7, 8}
    for entry in branches:
        source = next(row for row in sources if row["id"] == entry["source_position_id"])
        source_game, _, _ = position_decision(dataset, source)
        branched_game, seat, decision = position_decision(dataset, entry)
        assert len(branched_game.action_history) == len(source_game.action_history) + 1
        assert seat == branched_game.decision_player_ids()[0]
        assert decision == encode_decision(branched_game.observation(seat), seat,
                                           branched_game.legal_actions(seat))
    assert sample_branches(dataset=dataset, checkpoint=checkpoint,
                           max_positions=2, per_seed=1, device="cpu") == []
    assert len(position_entries(dataset)) == 4
