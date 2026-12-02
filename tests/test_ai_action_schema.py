"""Contract tests for AI action fields, separate from engine rules."""

from copy import deepcopy

import pytest

pytest.importorskip("torch")

from tta.ai.action_schema import action_field_paths
from tta.ai.tensorization import DecisionTensorizer, _action_leaves, encode_decision
from tta.engine.game import TTAGame


def _opening_decision():
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    return encode_decision(game.observation(player_id), player_id,
                           game.legal_actions(player_id))


def test_action_vocabulary_is_independent_of_observed_samples():
    decision = _opening_decision()
    tensorizer = DecisionTensorizer([decision])
    assert set(tensorizer.detail_fields) == action_field_paths()
    assert "blue_loss/from_technologies/*/1" in tensorizer.detail_fields
    assert "units/*/0" in tensorizer.detail_fields
    assert "technology_ids/*" in tensorizer.detail_fields


def test_optional_nested_fields_and_large_values_use_declared_paths():
    decision = _opening_decision()
    tensorizer = DecisionTensorizer([decision])
    expanded = deepcopy(decision)
    card = next(row["card"] for row in expanded.state["public"]["civil_row"]
                if row["card"] is not None)
    expanded.candidates[0]["params"] = {
        "card": card,
        "cards": [card] * 20,
        "bonus_cards": [card],
        "cook_cards": [card],
        "payment": [["bronze", 10000]],
        "food_payment": [["agriculture", 10000]],
        "resource_gain": [["bronze", 10000]],
        "food_gain": [["agriculture", 10000]],
        "gain": [["bronze", 10000]],
        "units": [["warriors", 10000]] * 20,
        "blue_loss": {"from_bank": 10000,
                      "from_technologies": [["bronze", 10000]]},
        "technology_ids": ["warriors"] * 20,
    }
    leaves = _action_leaves(expanded.candidates[0]["params"])
    assert {field for field, *_ in leaves} <= action_field_paths()
    assert {position for field, _, _, position in leaves
            if field == "units/*/1"} == set(range(1, 21))
    inputs = tensorizer.transform([expanded])
    assert inputs.detail_mask[0, 0].sum().item() == len(leaves)
    assert inputs.detail_value[0, 0].max().item() == 10000


def test_fitting_rejects_unreviewed_nested_action_path():
    decision = _opening_decision()
    decision.candidates[0]["params"]["payment"] = {"new_layout": 1}
    with pytest.raises(KeyError, match="unreviewed action field"):
        DecisionTensorizer([decision])


def test_fitting_rejects_unreviewed_action_kind():
    decision = _opening_decision()
    decision.candidates[0]["kind"] = "invented_action"
    with pytest.raises(KeyError, match="unreviewed action kind"):
        DecisionTensorizer([decision])
