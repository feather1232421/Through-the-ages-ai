"""Two-turn opening BC labels only Bronze and Philosophy builds."""

import pytest

pytest.importorskip("torch")

from scripts.train_opening_bronze_philosophy_bc import (build_indices,
                                                       collect_opening,
                                                       train_opening_bc)
from tta.ai.lite_train import create_model, create_tensorizer
from tta.engine.actions import Build


def test_two_turn_opening_collection_and_bc():
    import torch

    torch.set_num_threads(1)
    torch.manual_seed(0)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    examples, stats = collect_opening(model, tensorizer, seeds=range(4),
                                      device="cpu", teacher_force=True)
    assert stats["games"] == 4
    assert stats["first_turn_bronze"] == 8
    assert stats["second_turn_philosophy_after_bronze"] >= 2
    assert stats["unlabeled_population_first_turn_before_bronze"] == 2
    assert stats["unlabeled_population_first_turn_after_bronze"] == 2
    assert stats["unlabeled_population_second_turn"] <= 4
    assert {item.target for item in examples} == {"bronze", "philosophy"}
    assert all(item.target_indices == build_indices(item.decision, item.target)
               for item in examples)
    assert all(isinstance(item.decision.actions[index], Build)
               and item.decision.actions[index].technology_id == item.target
               for item in examples for index in item.target_indices)
    philosophy_seeds = sorted({item.seed for item in examples
                               if item.target == "philosophy"})
    assert len(philosophy_seeds) >= 2
    _, metrics = train_opening_bc(model, tensorizer, examples,
                                  validation_seeds={philosophy_seeds[-1]}, learning_rate=1e-5,
                                  epochs=1, batch_size=4, anchor_weight=.2)
    assert metrics["train_positions"] > 0
    assert metrics["validation_positions"] > 0
    assert all(0 <= row[f"{target}_probability"] <= 1
               for row in metrics["history"]
               for target in ("bronze", "philosophy"))
