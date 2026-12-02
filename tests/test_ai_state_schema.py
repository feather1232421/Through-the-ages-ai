"""Contract tests for the AI state-field schema, separate from engine rules."""

from copy import deepcopy

import pytest

pytest.importorskip("torch")

from tta.ai.state_schema import state_field_paths
from tta.ai.tensorization import DecisionTensorizer, encode_decision, _state_leaves
from tta.engine.game import TTAGame


def _opening_decision(player_count: int = 2):
    game = TTAGame(player_count, seed=0)
    player_id = game.decision_player_ids()[0]
    return encode_decision(game.observation(player_id), player_id,
                           game.legal_actions(player_id))


@pytest.mark.parametrize("player_count", (2, 3, 4))
def test_opening_paths_match_static_state_schema(player_count):
    decision = _opening_decision(player_count)
    observed = {field for field, *_ in _state_leaves(decision.state)}
    assert observed <= state_field_paths()
    assert set(DecisionTensorizer([decision]).state_fields) == state_field_paths()
    assert len(decision.state["public"]["civil_selection"]) >= 40
    assert "public/civil_selection/*/card_id" in state_field_paths()


def test_optional_response_and_private_paths_are_predeclared():
    decision = _opening_decision()
    tensorizer = DecisionTensorizer([decision])
    expanded = deepcopy(decision)
    public = expanded.state["public"]
    card = deepcopy(next(row["card"] for row in public["civil_row"]
                         if row["card"] is not None))
    public["pending"].update({
        "event": {"card": card, "revealer_offset": 1,
                  "submitted_offsets": [0], "candidates": [card]},
        "pact": {"card": card, "proposer_offset": 1, "target_offset": 0,
                 "a_offset": 1, "b_offset": 0},
        "aggression": {"card": card, "attacker_offset": 1,
                       "defender_offset": 0, "attacker_strength": 4,
                       "defender_strength": 2},
        "colonization": {"card": card, "revealer_offset": 1, "stage": "send",
                         "bid": 2, "winner_offset": 0, "active_offsets": [0, 1]},
        "attack_choice": {"card": card, "attacker_offset": 1,
                          "defender_offset": 0, "chooser_offset": 0,
                          "raid_step": 1},
        "technology_war": {"turn_owner_offset": 1, "winner_offset": 1,
                           "loser_offset": 0, "science_limit": 3,
                           "stage": "winner_choice"},
        "himeji_war": {"card": card, "attacker_offset": 1,
                       "defender_offset": 0, "participant_offsets": [0, 1],
                       "submitted_offsets": [1]},
    })
    public["active_pacts"] = [{"card": card, "proposer_offset": 0,
                               "target_offset": 1, "a_offset": 0, "b_offset": 1,
                               "exchange_used_offsets": [0]}]
    public["pending_wars"] = [{"card": card, "attacker_offset": 0,
                                "defender_offset": 1, "red_cost": 2,
                                "happiness_penalty": 0}]
    private = expanded.state["private"]
    private["joan_top_event"] = card
    private["nostradamus_seen_events"] = [{"card": card, "pile": "future"}]
    private["fleming_last_peek"] = {"target_offset": 1,
                                   "cards": [{"card_id": card["card_id"],
                                              "age": card["age"]}]}
    expanded.state["players"]["players"][0]["status"][
        "wonder_abilities_used_this_turn"] = [card["card_id"]]

    inputs = tensorizer.transform([expanded])
    assert inputs.state_mask.any()
    assert {field for field, *_ in _state_leaves(expanded.state)} <= state_field_paths()
    assert "public/pending/technology_war/stage" in tensorizer.state_fields
    assert "public/pending/himeji_war/participant_offsets/*" in tensorizer.state_fields


def test_fitting_rejects_unreviewed_state_path():
    decision = _opening_decision()
    decision.state["public"]["new_rule_field"] = 1
    with pytest.raises(KeyError, match="unreviewed state field"):
        DecisionTensorizer([decision])
