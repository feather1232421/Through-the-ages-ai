"""Printed card effects are opt-in and old checkpoint inputs remain intact."""

import math

import pytest
import torch

from scripts.migrate_card_effect_observation import migrate
from tta.ai.card_effect_observation import CARD_EFFECT_FIELD, uses_card_effects
from tta.ai.lite_train import (create_model, create_tensorizer, load_checkpoint,
                               save_checkpoint)
from tta.ai.tensorization import encode_decision
from tta.engine.game import TTAGame


def _decisions():
    game = TTAGame(2, seed=0)
    seat = game.decision_player_ids()[0]
    observation = game.observation(seat)
    theology = {"id": "theology", "age": 1, "kind": "technology"}
    observation["civil_row"][0] = theology
    observation["players"][seat]["civil_hand"].append(theology)
    legal = game.legal_actions(seat)
    return (encode_decision(observation, seat, legal),
            encode_decision(observation, seat, legal, card_effects=True))


def test_printed_effects_are_only_in_opted_in_input():
    legacy, expanded = _decisions()
    assert "printed" not in legacy.state["public"]["civil_row"][0]
    assert expanded.state["public"]["civil_row"][0]["printed"] == {
        "technology_kind": "temple", "research_cost": 2, "build_cost": 5,
        "food": 0, "ore": 0, "science_production": 0,
        "culture_production": 1, "strength": 0, "happiness": 2,
    }
    hand = expanded.state["players"]["players"][0]["civil_hand"]
    assert any(card.get("printed", {}).get("happiness") == 2 for card in hand)


def test_migration_copies_old_weights_and_encodes_new_fields(tmp_path):
    torch.manual_seed(23)
    old_tensorizer = create_tensorizer(numeric_mode="signed_log1p_v1")
    model_config = {"width": 32, "heads": 4, "layers": 1}
    old_model = create_model(old_tensorizer, model_config=model_config)
    source = tmp_path / "old.pt"
    output = tmp_path / "new.pt"
    save_checkpoint(source, old_model, torch.optim.Adam(old_model.parameters()),
                    old_tensorizer, iteration=2400,
                    config={**model_config, "numeric_mode": "signed_log1p_v1"},
                    model_config=model_config)

    result = migrate(source, output)
    assert result["source_iteration"] == 2400
    assert not uses_card_effects(old_tensorizer)
    new_model, new_tensorizer, optimizer, iteration, _ = load_checkpoint(
        output, learning_rate=3e-5)
    assert iteration == 0
    assert uses_card_effects(new_tensorizer)
    assert CARD_EFFECT_FIELD in new_tensorizer.state_fields
    assert optimizer.state_dict()["state"] == {}

    old_state = old_model.state_dict()
    new_state = new_model.state_dict()
    for name, old_value in old_state.items():
        if name == "state_type_embedding.weight":
            for field, old_index in old_tensorizer.state_fields.items():
                assert torch.equal(old_value[old_index], new_state[name][
                    new_tensorizer.state_fields[field]])
        else:
            assert torch.equal(old_value, new_state[name])

    legacy, expanded = _decisions()
    old_tensorizer.transform([legacy])
    inputs = new_tensorizer.transform([expanded])
    index = new_tensorizer.state_fields["public/civil_row/*/printed/happiness"]
    locations = (inputs.state_type[0] == index).nonzero().flatten()
    assert len(locations) >= 1
    assert float(inputs.state_numeric[0, locations[0], 0]) == pytest.approx(
        math.log2(3))
    logits, value = new_model(inputs)
    assert logits.isfinite().any()
    assert value.isfinite().all()
