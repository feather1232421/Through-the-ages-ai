"""Opening-only rule-guided Bronze imitation."""

import pytest

pytest.importorskip("torch")

from scripts.train_opening_bronze_bc import bronze_indices, collect_opening, train_bronze_bc
from tta.ai.lite_train import create_model, create_tensorizer
from tta.engine.actions import Build


def test_opening_collection_and_grouped_bc_stop_before_full_games():
    import torch

    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    examples, stats = collect_opening(model, tensorizer, seeds=range(3),
                                      device="cpu", logit_bias=6.)
    assert stats["games"] == 3
    assert stats["actions"] < 3 * 100
    assert len(examples) >= 2
    assert len({item.seed for item in examples}) >= 2
    assert all(item.target_indices == bronze_indices(item.decision)
               for item in examples)
    assert all(isinstance(item.decision.actions[index], Build)
               and item.decision.actions[index].technology_id == "bronze"
               for item in examples for index in item.target_indices)
    validation_seed = max(item.seed for item in examples)
    _, metrics = train_bronze_bc(model, tensorizer, examples,
                                 validation_seeds={validation_seed},
                                 learning_rate=1e-5, epochs=1, batch_size=2,
                                 anchor_weight=.2)
    assert metrics["train_positions"] > 0
    assert metrics["validation_positions"] > 0
    assert all(0 <= row["bronze_probability"] <= 1 for row in metrics["history"])
