"""Legacy inference and explicit migration of strategic observation fields."""

from copy import deepcopy
from dataclasses import fields
from types import SimpleNamespace

import pytest

torch = pytest.importorskip("torch")

from tta.ai.lite_train import (create_model, create_tensorizer, load_checkpoint,
                               save_checkpoint, upgrade_observation_checkpoint)
from tta.ai.tensorization import DecisionTensorizer, encode_decision
from tta.engine.game import TTAGame


def test_old_inputs_are_unchanged_and_migration_preserves_learned_parameters(tmp_path, monkeypatch):
    torch.set_num_threads(1)
    current = create_tensorizer(numeric_mode="signed_log1p_v1")
    vocabulary = current.vocabulary()
    new_paths = {"public/final_turns_remaining", "public/nobel_prize_established",
                 "players/players/*/status/technologies_developed_this_turn"}
    old_fields = sorted(path for path in vocabulary["state_fields"]
                        if path not in new_paths and not path.startswith("private/own_prepared_events/"))
    vocabulary["state_fields"] = {path: i for i, path in enumerate(old_fields, 1)}
    legacy = DecisionTensorizer.from_vocabulary(vocabulary, numeric_mode=current.numeric_mode)
    model_config = {"width": 32, "heads": 4, "layers": 1}
    old_model = create_model(legacy, model_config=model_config).eval()
    game = TTAGame(2, seed=0)
    decision = encode_decision(game.observation(0), 0, game.legal_actions(0))
    baseline = deepcopy(decision)
    baseline.state["public"].pop("final_turns_remaining")
    baseline.state["public"].pop("nobel_prize_established")
    baseline.state["private"].pop("own_prepared_events")
    for player in baseline.state["players"]["players"]:
        player["status"].pop("technologies_developed_this_turn")
    expected = legacy.transform([baseline])
    actual = legacy.transform([decision])
    for field in fields(actual):
        assert torch.equal(getattr(expected, field.name), getattr(actual, field.name))
    # Compatibility filtering must not modify the shared encoded decision.
    assert "own_prepared_events" in decision.state["private"]
    assert current.transform([decision]).state_mask.sum() > actual.state_mask.sum()

    source, output = tmp_path / "old.pt", tmp_path / "new.pt"
    save_checkpoint(source, old_model, torch.optim.Adam(old_model.parameters()), legacy,
                    iteration=512, config={"numeric_mode": current.numeric_mode},
                    model_config=model_config)
    upgrade_observation_checkpoint(source, output)
    model, tensorizer, optimizer, iteration, config = load_checkpoint(output, learning_rate=.00001)
    assert iteration == 512
    assert config["observation_upgrade_source"] == str(source)
    assert tensorizer.vocabulary() == current.vocabulary()
    assert optimizer.state_dict()["state"] == {}
    for name, weight in old_model.state_dict().items():
        if name != "state_type_embedding.weight":
            assert torch.equal(weight, model.state_dict()[name])
    for path, index in legacy.state_fields.items():
        assert torch.equal(old_model.state_type_embedding.weight[index],
                           model.state_type_embedding.weight[tensorizer.state_fields[path]])
    model.eval()
    logits, values = model(tensorizer.transform([decision]))
    loss = -logits.log_softmax(-1)[0, 0] + values.square().mean()
    loss.backward()
    assert torch.isfinite(loss)
    assert torch.isfinite(model.state_type_embedding.weight.grad).all()
    with pytest.raises(FileExistsError):
        upgrade_observation_checkpoint(source, output)
    with pytest.raises(ValueError, match="already encodes"):
        upgrade_observation_checkpoint(output, tmp_path / "again.pt")

    # Evaluation must let each checkpoint use its own schema in both seats.
    import scripts.evaluate_lite as evaluation
    seat_schemas = []

    def battle(agents, **kwargs):
        seat_schemas.append(["private/own_prepared_events/length" in agent.tensorizer.state_fields
                             for agent in agents])
        for agent in agents:
            with torch.inference_mode():
                scores, _ = agent.model(agent.tensorizer.transform([decision]))
            assert torch.isfinite(scores).all()
        finished = TTAGame(2, seed=kwargs["seed"])
        finished.phase = "game_over"
        return SimpleNamespace(completed=True, actions=0,
                               match=SimpleNamespace(game=finished))

    monkeypatch.setattr(evaluation, "run_battle", battle)
    report = evaluation.evaluate_checkpoints(output, source, seeds=(9000000,), include_random=False)
    assert seat_schemas == [[True, False], [False, True]]
    assert report["head_to_head"]["tied_games"] == 2


def test_new_memory_and_clock_values_reach_tensor_inputs():
    tensorizer = create_tensorizer()
    game = TTAGame(2, seed=0)
    decision = encode_decision(game.observation(0), 0, game.legal_actions(0))
    modified = deepcopy(decision)
    modified.state["public"]["final_turns_remaining"] = 1
    modified.state["private"]["own_prepared_events"] = [
        {"card": {"card_id": "barbarians", "age": 1, "kind": "event"},
         "pile": "current", "count": 1, "revealed_count": 0}]
    inputs = tensorizer.transform([decision, modified])
    clock = inputs.state_type == tensorizer.state_fields["public/final_turns_remaining"]
    assert inputs.state_numeric[1, clock[1], 0].item() == 1
    card = inputs.state_type == tensorizer.state_fields["private/own_prepared_events/*/card/card_id"]
    assert inputs.state_card[1, card[1]].item() == tensorizer.categories["barbarians"]
