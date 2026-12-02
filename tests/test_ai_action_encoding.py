"""Legal candidate features preserve decisions without exposing entity IDs."""

from copy import deepcopy
import json

import pytest

from tta.ai import encode_legal_actions
from tta.ai.action_encoding import ACTION_FAMILY_BY_TYPE
from tta.agents import RandomAgent
from tta.engine.actions import (ACTION_TYPES, DeclareAggression,
                                DefendAggression, DiscardMilitaryCard,
                                PrepareEvent, SendColonists, SubmitAttackChoice,
                                SubmitEventChoice)
from tta.engine.game import TTAGame


def test_every_engine_action_type_has_exactly_one_family():
    assert set(ACTION_FAMILY_BY_TYPE) == set(ACTION_TYPES)


@pytest.mark.parametrize("player_count", (2, 3, 4))
def test_opening_candidates_keep_legal_order_and_public_row_card(player_count):
    game = TTAGame(player_count, seed=7)
    actor = game.decision_player_ids()[0]
    view = game.observation(actor)
    actions = game.legal_actions(actor)
    encoded = encode_legal_actions(view, actor, actions)
    assert len(encoded) == len(actions)
    for candidate in encoded:
        if candidate["kind"] == "take_card":
            slot = candidate["params"]["slot"]
            assert candidate["params"]["row_card"]["card_id"] == (
                view["civil_row"][slot]["card_id"])
    assert encoded[-1] == {"family": "flow", "kind": "end_turn", "params": {}}
    assert "instance_id" not in json.dumps(encoded)


def test_military_instance_is_resolved_from_own_hand_only():
    game = TTAGame(2, seed=5)
    own = next(key for key in game.military_decks[1]
               if game.military_draw_cards[key].kind.value == "event")
    game.military_decks[1].remove(own)
    game.players[0].military_hand.append(own)
    view = game.observation(0)
    action = PrepareEvent(own)
    encoded = encode_legal_actions(view, 0, (action,))
    assert encoded[0]["params"]["card"]["card_id"] == game.military_draw_cards[own].id
    assert own not in json.dumps(encoded)

    rival_view = deepcopy(view)
    rival_view["players"][1]["military_hand"] = [
        {"instance_id": "military-secret", "id": "hidden_card", "age": 3,
         "kind": "event"}
    ]
    assert encode_legal_actions(rival_view, 0, (action,)) == encoded
    with pytest.raises(ValueError, match="unseen card"):
        encode_legal_actions(rival_view, 0, (DiscardMilitaryCard("military-secret"),))


def test_public_wonder_choice_and_target_use_cards_and_relative_seats():
    view = TTAGame(3, seed=7).observation(1)
    wonder = {"card_id": "test_wonder", "age": 0, "kind": "wonder"}
    view["players"][1]["completed_wonders"].append(wonder)
    military = {"instance_id": "military-1-test_aggression-0",
                "id": "test_aggression", "age": 1, "kind": "aggression"}
    view["players"][1]["military_hand"] = [military]
    actions = (
        SubmitEventChoice("ravages_of_time", "ruin_wonder",
                          instance_id="civil-0-test_wonder-0"),
        DeclareAggression(military["instance_id"], target_player_id=0),
    )
    encoded = encode_legal_actions(view, 1, actions)
    assert encoded[0]["params"]["card"] == {
        "card_id": "test_wonder", "age": 0, "kind": "wonder"}
    assert encoded[1]["params"]["target_player_offset"] == 2
    assert encoded[1]["params"]["card"]["card_id"] == "test_aggression"
    assert "instance_id" not in json.dumps(encoded)


def test_infiltrate_choice_resolves_only_visible_defender_target():
    view = TTAGame(3, seed=7).observation(0)
    view["pending_attack_choice"] = {
        "defender_id": 2,
        "card": {"id": "infiltrate", "age": 1, "kind": "aggression"},
    }
    view["players"][2]["unfinished_wonder"] = {
        "card_id": "visible_wonder", "age": 1, "kind": "wonder"}
    action = SubmitAttackChoice("infiltrate_wonder",
                                instance_id="civil-1-visible_wonder-0")
    encoded = encode_legal_actions(view, 0, (action,))
    assert encoded[0]["params"]["card"] == {
        "card_id": "visible_wonder", "age": 1, "kind": "wonder"}
    assert "civil-" not in json.dumps(encoded)
    with pytest.raises(ValueError, match="unseen card"):
        encode_legal_actions(view, 0, (SubmitAttackChoice(
            "infiltrate_wonder", instance_id="civil-1-hidden_wonder-0"),))


def test_multi_card_responses_keep_visible_faces_and_counts():
    game = TTAGame(2, seed=9)
    cards = [game.military_decks[1].pop(), game.military_decks[1].pop()]
    game.players[0].military_hand.extend(cards)
    view = game.observation(0)
    actions = (
        DefendAggression(tuple(cards)),
        SendColonists((("warriors", 1),), (cards[0],), cook_cards=(cards[1],)),
    )
    encoded = encode_legal_actions(view, 0, actions)
    assert [card["card_id"] for card in encoded[0]["params"]["cards"]] == [
        game.military_draw_cards[key].id for key in cards]
    assert encoded[1]["params"]["units"] == [["warriors", 1]]
    assert encoded[1]["params"]["bonus_cards"][0]["card_id"] == (
        game.military_draw_cards[cards[0]].id)
    assert encoded[1]["params"]["cook_cards"][0]["card_id"] == (
        game.military_draw_cards[cards[1]].id)
    assert all(key not in json.dumps(encoded) for key in cards)


def test_candidates_encode_every_decision_in_complete_game():
    game = TTAGame(4, seed=0)
    agents = [RandomAgent(seat + 1) for seat in range(4)]
    for _ in range(3000):
        if game.phase == "game_over":
            break
        actor = game.decision_player_ids()[0]
        actions = game.legal_actions(actor)
        encoded = encode_legal_actions(game.observation(actor), actor, actions)
        assert len(encoded) == len(actions)
        json.dumps(encoded)
        game.apply(actor, agents[actor].decide({}, actions))
    assert game.phase == "game_over"
