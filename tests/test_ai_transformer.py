"""The optional Transformer scores legal candidates without a global action head."""

from dataclasses import replace

import pytest

torch = pytest.importorskip("torch")

from tta.ai.transformer import ActionConditionedTransformer, TransformerInputs


def model() -> ActionConditionedTransformer:
    return ActionConditionedTransformer(
        card_count=32, action_kind_count=16, detail_type_count=16,
        state_type_count=8, state_numeric_size=3, action_numeric_size=4,
        width=32, heads=4, layers=1,
    ).eval()


def inputs() -> TransformerInputs:
    return TransformerInputs(
        state_type=torch.tensor([[1, 2, 3], [1, 2, 0]]),
        state_card=torch.tensor([[0, 4, 5], [0, 6, 0]]),
        state_owner=torch.tensor([[0, 1, 2], [0, 1, 0]]),
        state_slot=torch.tensor([[0, 1, 2], [0, 3, 0]]),
        state_numeric=torch.zeros(2, 3, 3),
        state_mask=torch.tensor([[True, True, True], [True, True, False]]),
        action_kind=torch.tensor([[1, 2, 3], [1, 2, 0]]),
        action_card=torch.tensor([[4, 5, 0], [6, 0, 0]]),
        action_target=torch.tensor([[0, 1, 0], [0, 2, 0]]),
        action_slot=torch.tensor([[1, 2, 0], [3, 0, 0]]),
        action_numeric=torch.zeros(2, 3, 4),
        action_mask=torch.tensor([[True, True, True], [True, True, False]]),
        detail_type=torch.tensor([[[1, 2], [3, 0], [0, 0]],
                                  [[2, 0], [4, 0], [0, 0]]]),
        detail_category=torch.zeros(2, 3, 2, dtype=torch.long),
        detail_position=torch.zeros(2, 3, 2, dtype=torch.long),
        detail_value=torch.tensor([[[1.0, 2.0], [3.0, 0.0], [0.0, 0.0]],
                                   [[1.0, 0.0], [4.0, 0.0], [0.0, 0.0]]]),
        detail_mask=torch.tensor([[[True, True], [True, False], [False, False]],
                                  [[True, False], [True, False], [False, False]]]),
    )


def test_variable_legal_action_count_and_backward():
    network = model()
    logits, values = network(inputs())
    assert logits.shape == (2, 3)
    assert values.shape == (2,)
    assert torch.isneginf(logits[1, 2])
    assert torch.isfinite(logits[0]).all()
    loss = -torch.log_softmax(logits, dim=1)[0, 1] + values.square().mean()
    loss.backward()
    assert network.action_head[0].weight.grad is not None
    assert torch.isfinite(network.action_head[0].weight.grad).all()


def test_candidate_order_only_reorders_scores():
    network = model()
    batch = inputs()
    original, original_value = network(batch)
    order = torch.tensor([1, 0, 2])
    reordered = replace(
        batch,
        action_kind=batch.action_kind[:, order],
        action_card=batch.action_card[:, order],
        action_target=batch.action_target[:, order],
        action_slot=batch.action_slot[:, order],
        action_numeric=batch.action_numeric[:, order],
        action_mask=batch.action_mask[:, order],
        detail_type=batch.detail_type[:, order],
        detail_category=batch.detail_category[:, order],
        detail_position=batch.detail_position[:, order],
        detail_value=batch.detail_value[:, order],
        detail_mask=batch.detail_mask[:, order],
    )
    moved, moved_value = network(reordered)
    assert torch.allclose(original[:, :2], moved[:, order[:2]])
    assert torch.allclose(original_value, moved_value)


def test_padded_state_token_cannot_change_prediction():
    network = model()
    batch = inputs()
    baseline, baseline_value = network(batch)
    changed = replace(batch, state_card=batch.state_card.clone())
    changed.state_card[1, 2] = 17
    logits, values = network(changed)
    assert torch.allclose(baseline[1, :2], logits[1, :2])
    assert torch.allclose(baseline_value, values)


def test_rejects_empty_legal_set():
    batch = inputs()
    empty = replace(batch, action_mask=torch.zeros_like(batch.action_mask))
    with pytest.raises(ValueError, match="legal action"):
        model()(empty)
