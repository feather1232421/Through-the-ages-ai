"""Check migration equivalence and continuation of existing Adam state."""

import pytest

torch = pytest.importorskip("torch")

from scripts.migrate_lite_value_head import migrate
from tta.ai.lite_train import (create_model, create_tensorizer, save_checkpoint,
                               load_checkpoint, export_inference_checkpoint,
                               load_inference_checkpoint)
from tta.ai.tensorization import encode_decision
from tta.engine.game import TTAGame


def test_migrated_head_preserves_outputs_adam_rng_and_export(tmp_path):
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    config = {"width": 32, "heads": 4, "layers": 1}
    model = create_model(tensorizer, model_config=config).eval()
    optimizer = torch.optim.Adam(model.parameters(), lr=.00003)
    # Populate moments for every parameter, including the value LayerNorm.
    sum(p.square().sum() for p in model.parameters()).backward()
    optimizer.step()
    source, output = tmp_path / "old.pt", tmp_path / "new.pt"
    save_checkpoint(source, model, optimizer, tensorizer, iteration=1500,
                    config={**config, "learning_rate": .00003}, model_config=config)
    previous = torch.load(source, weights_only=True)
    migrate(source, output, hidden_width=16)
    migrated, tokenizer, updated_optimizer, iteration, saved_config = load_checkpoint(
        output, learning_rate=.1, device="cpu")
    migrated.eval()
    assert iteration == 1500 and saved_config["value_hidden_width"] == 16
    current = torch.load(output, weights_only=True)
    assert torch.equal(previous["torch_rng_state"], current["torch_rng_state"])
    assert updated_optimizer.param_groups[0]["lr"] == optimizer.param_groups[0]["lr"]
    old_params = dict(model.named_parameters())
    for name, param in migrated.named_parameters():
        if name.startswith(("value_head.1.", "value_head.3.")):
            assert param not in updated_optimizer.state
        else:
            assert torch.equal(param, old_params[name])
            for key, value in optimizer.state[old_params[name]].items():
                torch.testing.assert_close(updated_optimizer.state[param][key], value, rtol=0, atol=0)
    game = TTAGame(2, seed=7)
    seat = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(seat), seat, game.legal_actions(seat))
    inputs = tokenizer.transform([decision])
    with torch.no_grad():
        logits, values = model(inputs)
        new_logits, new_values = migrated(inputs)
    torch.testing.assert_close(new_logits, logits, rtol=0, atol=0)
    torch.testing.assert_close(new_values, values, atol=1e-6, rtol=1e-5)
    feature = torch.randn(64, 32)
    torch.testing.assert_close(migrated.value_head(feature), model.value_head(feature), atol=1e-6, rtol=1e-5)
    old_weight = migrated.value_head[1].weight.detach().clone()
    updated_optimizer.zero_grad()
    (migrated(inputs)[1] - 1).square().mean().backward()
    assert migrated.value_head[3].weight.grad[0, 2:].abs().sum() > 0
    updated_optimizer.step()
    assert not torch.equal(old_weight, migrated.value_head[1].weight)
    save_checkpoint(tmp_path / "continued.pt", migrated, updated_optimizer, tokenizer,
                    iteration=1501, config=saved_config, model_config=config)
    export_inference_checkpoint(tmp_path / "continued.pt", tmp_path / "release.pt")
    release, _ = load_inference_checkpoint(tmp_path / "release.pt")
    with torch.no_grad():
        torch.testing.assert_close(release(inputs)[1], migrated(inputs)[1])
    with pytest.raises(FileExistsError):
        migrate(source, output)
    with pytest.raises(ValueError, match="linear"):
        migrate(output, tmp_path / "twice.pt")
