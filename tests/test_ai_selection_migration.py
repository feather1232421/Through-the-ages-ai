"""Selected civil-card roster tokens and legacy checkpoint migration."""

import pytest

torch = pytest.importorskip("torch")

from tta.ai.lite_train import (create_model, create_tensorizer, load_checkpoint,
                               save_checkpoint, upgrade_civil_selection_checkpoint)
from tta.ai.tensorization import DecisionTensorizer, encode_decision
from tta.engine.game import TTAGame


def test_old_checkpoint_ignores_new_roster_until_explicit_upgrade(tmp_path):
    new_tensorizer = create_tensorizer()
    vocabulary = new_tensorizer.vocabulary()
    old_fields = sorted(field for field in vocabulary["state_fields"]
                        if not field.startswith("public/civil_selection/"))
    vocabulary["state_fields"] = {field: index for index, field in enumerate(old_fields, 1)}
    old_tensorizer = DecisionTensorizer.from_vocabulary(vocabulary)
    model_config = {"width": 32, "heads": 4, "layers": 1}
    old_model = create_model(old_tensorizer, model_config=model_config).eval()
    source = tmp_path / "old.pt"
    save_checkpoint(source, old_model, torch.optim.Adam(old_model.parameters()),
                    old_tensorizer, iteration=8, config={"numeric_mode": "raw"},
                    model_config=model_config)

    game = TTAGame(2, seed=7)
    seat = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(seat), seat, game.legal_actions(seat))
    old_inputs = old_tensorizer.transform([decision])
    new_inputs = new_tensorizer.transform([decision])
    assert int(new_inputs.state_mask.sum()) > int(old_inputs.state_mask.sum())
    assert torch.isfinite(old_model(old_inputs)[0]).all()

    output = tmp_path / "upgraded.pt"
    upgrade_civil_selection_checkpoint(source, output)
    upgraded_model, upgraded_tensorizer, _, iteration, config = load_checkpoint(
        output, learning_rate=0.00001)
    assert iteration == 8
    assert config["civil_selection_upgrade_source"] == str(source)
    assert upgraded_tensorizer.vocabulary() == new_tensorizer.vocabulary()
    old_weight = old_model.state_type_embedding.weight
    new_weight = upgraded_model.state_type_embedding.weight
    for field, old_index in old_tensorizer.state_fields.items():
        assert torch.equal(old_weight[old_index],
                           new_weight[upgraded_tensorizer.state_fields[field]])
    assert torch.isfinite(upgraded_model(new_inputs)[0]).all()
    with pytest.raises(FileExistsError):
        upgrade_civil_selection_checkpoint(source, output)
    with pytest.raises(ValueError, match="already encodes"):
        upgrade_civil_selection_checkpoint(output, tmp_path / "again.pt")
