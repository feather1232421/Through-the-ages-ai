"""The first AI public block uses only a decision seat's authorized view."""

from copy import deepcopy
import json

import pytest

from tta.ai import (UNKNOWN_CARD_ID, encode_players_area, encode_private_known_area,
                    encode_public_area)
from tta.agents import RandomAgent
from tta.engine.game import TTAGame


@pytest.mark.parametrize("player_count", (2, 3, 4))
def test_public_area_has_fixed_row_and_relative_turn_order(player_count):
    game = TTAGame(player_count, seed=7, starting_player=player_count - 1)
    actor = 1
    view = game.observation(actor)
    encoded = encode_public_area(view, actor)

    assert encoded["player_count"] == player_count
    assert encoded["turn_owner_offset"] == (game.turn_owner_id - actor) % player_count
    assert encoded["starting_player_offset"] == encoded["turn_owner_offset"]
    assert encoded["phase"] == "opening"
    assert len(encoded["civil_row"]) == 13
    assert [slot["card"]["card_id"] for slot in encoded["civil_row"]] == [
        card["card_id"] for card in view["civil_row"]
    ]
    assert all(slot["take_cost"] is None for slot in encoded["civil_row"]
               if view["current_player"] != actor)
    assert encoded["events"]["current"]["by_age"] == [player_count + 2, 0, 0, 0]
    json.dumps(encoded)


def test_public_area_masks_other_seats_cost_and_ignores_private_faces():
    game = TTAGame(3, seed=11)
    view = game.observation(1)
    baseline = encode_public_area(view, 1)
    with_hidden_changes = deepcopy(view)
    with_hidden_changes["players"][0]["military_hand"] = [
        {"id": "secret_card", "instance_id": "secret_instance"}
    ]
    with_hidden_changes["joan_peek_card"] = {"id": "hidden_top_event"}
    with_hidden_changes["fleming_last_peek"] = {"cards": [{"id": "hidden_hand"}]}
    with_hidden_changes["action_log"] = [{"label": "secret_log"}]
    with_hidden_changes["civil_row"][0]["rules_zh"] = "secret_rules"
    assert encode_public_area(with_hidden_changes, 1) == baseline
    assert "secret" not in json.dumps(baseline)


def test_public_area_includes_selected_leaders_and_wonders_without_hidden_order():
    game = TTAGame(2, seed=17)
    view = game.observation(0)
    encoded = encode_public_area(view, 0)
    expected = {card["card_id"] for group in view["civil_card_selection"]
                for card in (*group["leaders"], *group["wonders"])}
    assert {card["card_id"] for card in encoded["civil_selection"]} == expected
    assert all(set(card) == {"card_id", "age", "kind"}
               for card in encoded["civil_selection"])
    reordered = deepcopy(view)
    reordered["civil_card_selection"].reverse()
    for group in reordered["civil_card_selection"]:
        group["leaders"].reverse()
        group["wonders"].reverse()
    assert encode_public_area(reordered, 0) == encoded


def test_public_area_counts_past_cards_and_encodes_pending_roles():
    view = TTAGame(3, seed=5).observation(2)
    view["past_events"] = [
        {"id": "legion", "age": 1, "kind": "tactic"},
        {"id": "legion", "age": 1, "kind": "tactic"},
        {"id": "pestilence", "age": 1, "kind": "event"},
    ]
    view["future_event_count"] = 2
    view["future_events_by_age"] = [{"age": 1, "count": 1},
                                    {"age": 3, "count": 1}]
    view["future_event_origins_by_age"] = [
        {"source": "player", "player_id": 0, "age": 1, "count": 1},
        {"source": "player", "player_id": 2, "age": 3, "count": 1},
    ]
    view["pending_pact"] = {
        "card": {"id": "trade_routes_agreement", "age": 1,
                 "kind": "treaty", "instance_id": "military-secret-index"},
        "proposer_id": 0, "target_player_id": 2,
        "a_player_id": 0, "b_player_id": 2,
    }
    encoded = encode_public_area(view, 2)
    assert encoded["events"]["past_by_card"] == {
        "1:legion": 2, "1:pestilence": 1,
    }
    assert encoded["events"]["future"]["by_age"] == [0, 1, 0, 1]
    assert encoded["events"]["future"]["origins_by_age"][0]["player_offset"] == 1
    assert encoded["pending"]["pact"]["proposer_offset"] == 1
    assert encoded["pending"]["pact"]["target_offset"] == 0
    assert "military-secret-index" not in json.dumps(encoded)


def test_public_area_requires_a_valid_decision_seat():
    view = TTAGame(2, seed=1).observation(0)
    for actor in (-1, 2, True):
        with pytest.raises(ValueError):
            encode_public_area(view, actor)


@pytest.mark.parametrize("actor", (0, 1, 2))
def test_shared_military_state_is_relative_and_ignores_entity_ids(actor):
    view = TTAGame(3, seed=5).observation(actor)
    face = {"id": "legion", "age": 1, "kind": "tactic", "instance_id": "secret-key"}
    pact_face = {**face, "id": "trade_routes_agreement", "kind": "treaty"}
    war_face = {**face, "id": "war_over_territory", "kind": "war"}
    view["common_tactics"] = [{"card": face, "sun_tzu_legacy": True}]
    view["active_pacts"] = [{"card": pact_face, "instance_id": "secret-key",
                             "proposer_id": 0, "target_player_id": 2,
                             "a_player_id": 2, "b_player_id": 0,
                             "exchange_used_player_ids": [2]}]
    view["pending_wars"] = [{"card": war_face, "instance_id": "secret-key",
                              "attacker_id": 1, "defender_id": 2,
                              "red_cost": 5, "happiness_penalty": 2}]
    view["pending_technology_war"] = {"winner_id": 1, "loser_id": 2,
                                       "turn_player_id": 0, "stage": "winner_choice",
                                       "science_limit": 4, "secret": "hidden"}
    view["pending_himeji_war"] = {"card": war_face, "attacker_id": 1,
                                  "defender_id": 2, "participants": [1, 2],
                                  "choices": {1: "secret-key"}}
    encoded = encode_public_area(view, actor)
    assert encoded["common_tactics"] == [{"card": {"card_id": "legion", "age": 1,
                                                    "kind": "tactic"},
                                           "sun_tzu_legacy": True}]
    assert encoded["active_pacts"][0]["a_offset"] == (2 - actor) % 3
    assert encoded["active_pacts"][0]["exchange_used_offsets"] == [(2 - actor) % 3]
    assert encoded["pending_wars"][0]["attacker_offset"] == (1 - actor) % 3
    assert encoded["pending"]["technology_war"]["winner_offset"] == (1 - actor) % 3
    assert encoded["pending"]["himeji_war"]["submitted_offsets"] == [(1 - actor) % 3]
    assert "secret" not in json.dumps(encoded)


def test_private_knowledge_stays_out_of_public_and_other_seats():
    game = TTAGame(3, seed=5)
    own = game.military_decks[1].pop(0)
    game.fleming_last_peek[1] = {"target_player_id": 2, "instance_ids": (own,),
                                "epoch": 1}
    owner_view = game.observation(1)
    owner_view["joan_peek_card"] = owner_view["fleming_last_peek"]["cards"][0]
    owner_view["nostradamus_seen_events"] = [
        {"card": owner_view["joan_peek_card"], "pile": "current"}]
    private = encode_private_known_area(owner_view, 1)
    card_id = game.military_draw_cards[own].id
    assert private["fleming_last_peek"] == {
        "target_offset": 1, "cards": [{"age": 1, "card_id": card_id}]}
    assert private["joan_top_event"]["card_id"] == card_id
    assert private["nostradamus_seen_events"][0]["pile"] == "current"
    assert own not in json.dumps(private)
    assert encode_public_area(owner_view, 1) == encode_public_area(game.observation(1), 1)
    for other in (0, 2):
        other_private = encode_private_known_area(game.observation(other), other)
        assert other_private["fleming_last_peek"] is None
        assert other_private["joan_top_event"] is None
        assert other_private["nostradamus_seen_events"] == []


def test_private_area_requires_valid_seat():
    view = TTAGame(2, seed=1).observation(0)
    for actor in (-1, 2, True):
        with pytest.raises(ValueError):
            encode_private_known_area(view, actor)


def test_player_area_rotates_seats_and_keeps_hidden_military_ages():
    game = TTAGame(3, seed=13)
    own_card = game.military_decks[1].pop(0)
    rival_card = game.military_decks[2].pop(0)
    game.players[1].military_hand.append(own_card)
    game.players[0].military_hand.append(rival_card)
    civil_card = game.public_board.civil_row[0]
    game.players[0].civil_hand.append(civil_card)
    game.public_board.civil_row[0] = None

    view = game.observation(1)
    encoded = encode_players_area(view, 1)["players"]
    assert len(encoded) == 3
    assert [player["offset"] for player in encoded] == [0, 1, 2]
    assert encoded[0]["military_hand"] == [
        {"age": 1, "card_id": game.military_draw_cards[own_card].id}
    ]
    assert encoded[2]["military_hand"] == [
        {"age": 2, "card_id": UNKNOWN_CARD_ID}
    ]
    assert encoded[2]["civil_hand"][0]["card_id"] == game.cards[civil_card].card.id
    assert "military-" not in json.dumps(encoded)

    leaked_view = deepcopy(view)
    leaked_view["players"][0]["military_hand"] = [
        {"id": "secret_military", "age": 2, "instance_id": rival_card}
    ]
    assert encode_players_area(leaked_view, 1)["players"] == encoded


def test_player_area_treats_hand_order_as_a_multiset():
    game = TTAGame(2, seed=17)
    cards = [game.military_decks[1].pop(0), game.military_decks[1].pop(0)]
    game.players[0].military_hand.extend(cards)
    first = encode_players_area(game.observation(0), 0)
    game.players[0].military_hand.reverse()
    second = encode_players_area(game.observation(0), 0)
    assert first == second


def test_player_area_requires_a_valid_decision_seat():
    view = TTAGame(2, seed=1).observation(0)
    for actor in (-1, 2, True):
        with pytest.raises(ValueError):
            encode_players_area(view, actor)


def test_public_area_encodes_every_decision_in_a_complete_game():
    game = TTAGame(4, seed=0)
    agents = [RandomAgent(seat + 1) for seat in range(4)]
    seen_phases = set()
    for _ in range(3000):
        if game.phase == "game_over":
            break
        actor = game.decision_player_ids()[0]
        view = game.observation(actor)
        encoded = encode_public_area(view, actor)
        player_area = encode_players_area(view, actor)
        assert encoded["turn_owner_offset"] == (game.turn_owner_id - actor) % 4
        assert len(encoded["civil_row"]) == 13
        json.dumps(encoded)
        assert len(player_area["players"]) == 4
        json.dumps(player_area)
        json.dumps(encode_private_known_area(view, actor))
        seen_phases.add(game.phase)
        game.apply(actor, agents[actor].decide({}, game.legal_actions(actor)))
    assert game.phase == "game_over"
    assert {"opening", "political_action", "civil_action"} <= seen_phases
