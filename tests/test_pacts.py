"""Political pact lifecycle before printed ongoing effects."""
from copy import deepcopy

import pytest

from tta.agents import HumanAgent
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.engine.actions import (
    CancelPact, EndTurn, ExchangePactGoods, OfferPact, RespondPact, SkipPoliticalAction,
    action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.match import TTAMatch, UndoUnavailable


def military(card_id):
    return next(card for card, _ in AGE_I_MILITARY_INVENTORY if card.id == card_id)


def pact_game():
    cards = tuple(military(card_id) for card_id in (
        "trade_routes_agreement", "naval_trade_agreement", "open_borders_agreement",
        "military_bonus_i", "legion", "barbarians", "plunder", "foray",
    ))
    game = TTAGame(3, age_i_military_cards=cards, seed=17, _preordered=True)
    for seat in range(3):
        game.apply(seat, EndTurn())
    for seat in range(3):
        game.apply(seat, SkipPoliticalAction())
        game.apply(seat, EndTurn())
    assert game.phase == "political_action" and game.current_player == 0
    assert any(isinstance(a, OfferPact) for a in game.legal_actions(0))
    return game


def test_offer_response_roles_visibility_and_replay():
    game = pact_game()
    offer = next(a for a in game.legal_actions(0)
                 if isinstance(a, OfferPact) and a.target_player_id == 1
                 and not a.proposer_is_a)
    assert action_from_data(action_to_data(offer)) == offer
    before = deepcopy(game.__dict__)
    with pytest.raises(IllegalAction):
        game.apply(0, OfferPact(offer.instance_id, 0))
    assert game.__dict__ == before
    game.apply(0, offer)
    assert game.phase == "pact_response" and game.current_player == 1
    assert game.turn_owner_id == 0
    assert game.observation(1)["turn_owner_id"] == 0
    assert game.legal_actions(0) == ()
    assert set(game.legal_actions(1)) == {RespondPact(True), RespondPact(False)}
    assert game.observation(2)["pending_pact"]["card"]["id"] == "trade_routes_agreement"
    assert game.observation(1)["players"][0]["military_hand"] is None
    game.apply(1, RespondPact(True))
    pact = game.active_pacts[0]
    assert pact["a_player_id"] == 1 and pact["b_player_id"] == 0
    assert game.phase == "civil_action" and game.current_player == 0
    assert game.turn_owner_id == 0
    assert pact["instance_id"] not in game.players[0].military_hand
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


def test_trade_routes_exchange_replays_and_is_once_per_turn():
    game = pact_game()
    offer = next(action for action in game.legal_actions(0)
                 if isinstance(action, OfferPact)
                 and game.military_draw_cards[action.instance_id].id == "trade_routes_agreement"
                 and action.target_player_id == 1 and action.proposer_is_a)
    game.apply(0, offer)
    game.apply(1, RespondPact(True))
    exchange = ExchangePactGoods(0)
    assert exchange in game.legal_actions(0)
    assert game.observation(0)["active_pacts"][0]["exchange_used_player_ids"] == []
    game.apply(0, exchange)
    assert exchange not in game.legal_actions(0)
    assert game.observation(0)["active_pacts"][0]["exchange_used_player_ids"] == [0]
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


def test_rejection_returns_card_and_keeps_existing_pact():
    game = pact_game()
    first = next(a for a in game.legal_actions(0) if isinstance(a, OfferPact))
    game.apply(0, first)
    game.apply(first.target_player_id, RespondPact(True))
    game.apply(0, EndTurn())
    for seat in (1, 2):
        game.apply(seat, SkipPoliticalAction())
        game.apply(seat, EndTurn())
    second = next(a for a in game.legal_actions(0)
                  if isinstance(a, OfferPact) and a.instance_id != first.instance_id)
    game.apply(0, second)
    game.apply(second.target_player_id, RespondPact(False))
    assert second.instance_id in game.players[0].military_hand
    assert game.active_pacts[0]["instance_id"] == first.instance_id
    assert game.last_pact_result["accepted"] is False
    assert action_from_data(action_to_data(RespondPact(False))) == RespondPact(False)
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


def test_accepted_replacement_only_replaces_same_proposer_and_age_obsolete():
    game = pact_game()
    keys = [key for key in game.military_draw_cards if game.military_draw_cards[key].kind.value == "treaty"]
    for proposer, target, key in ((0, 1, keys[0]), (1, 2, keys[1])):
        for player in game.players:
            if key in player.military_hand:
                player.military_hand.remove(key)
        if key in game.military_decks[1]:
            game.military_decks[1].remove(key)
        game.players[proposer].military_hand.append(key)
        game.current_player = proposer
        game.phase = "political_action"
        game.action_phase_started = False
        game.apply(proposer, OfferPact(key, target))
        game.apply(target, RespondPact(True))
    assert len(game.active_pacts) == 2
    assert 0 in game.active_pacts and 1 in game.active_pacts
    replacement = keys[2]
    for player in game.players:
        if replacement in player.military_hand:
            player.military_hand.remove(replacement)
    if replacement in game.military_decks[1]:
        game.military_decks[1].remove(replacement)
    game.players[0].military_hand.append(replacement)
    game.current_player = 0
    game.phase = "political_action"
    game.action_phase_started = False
    game.apply(0, OfferPact(replacement, 2))
    game.apply(2, RespondPact(True))
    assert game.active_pacts[0]["instance_id"] == replacement
    assert game.active_pacts[1]["instance_id"] == keys[1]
    assert keys[0] in game.discarded_military
    assert keys[0] not in game.retired_military
    assert game.observation(0)["discarded_military_counts"]["1:trade_routes_agreement"] == 1
    game._resolve_end_of_age(1)
    assert len(game.active_pacts) == 2
    game._resolve_end_of_age(2)
    assert not game.active_pacts
    assert replacement in game.discarded_military and keys[1] in game.discarded_military


def test_cancel_is_undoable_but_response_is_boundary():
    game = pact_game()
    match = TTAMatch(game, [HumanAgent(), HumanAgent(), HumanAgent()])
    offer = next(a for a in game.legal_actions(0)
                 if isinstance(a, OfferPact) and a.target_player_id == 1)
    match.submit_human_action(0, offer)
    assert not match.can_undo(1)
    match.submit_human_action(1, RespondPact(True))
    assert not match.can_undo(0)
    with pytest.raises(UndoUnavailable):
        match.undo(0)
    match.game.apply(0, EndTurn())
    assert CancelPact(0) in match.game.legal_actions(1)
    match.game.apply(1, SkipPoliticalAction())
    match.game.apply(1, EndTurn())
    match.game.apply(2, SkipPoliticalAction())
    match.game.apply(2, EndTurn())
    assert match.game.current_player == 0 and match.game.phase == "political_action"
    cancel = CancelPact(0)
    assert cancel in match.game.legal_actions(0)
    cancelled_instance = match.game.active_pacts[0]["instance_id"]
    match.submit_human_action(0, cancel)
    assert match.can_undo(0)
    assert not match.game.active_pacts
    # The action stores the pact instance in the public discard for its era.
    assert cancelled_instance in match.game.discarded_military
    match.undo(0)
    assert 0 in match.game.active_pacts
    assert match.game.phase == "political_action"
    assert action_from_data(action_to_data(cancel)) == cancel


def test_two_player_deck_has_no_pact_actions():
    game = TTAGame(2, seed=2)
    for seat in range(2):
        game.apply(seat, EndTurn())
    assert not any(isinstance(a, OfferPact) for a in game.legal_actions(0))
    assert all(card.kind.value != "treaty" for card in game.military_draw_cards.values())


@pytest.mark.parametrize("payload", [
    {"type": "offer_pact", "instance_id": "x", "target_player_id": True},
    {"type": "offer_pact", "instance_id": "x", "target_player_id": 1, "proposer_is_a": 1},
    {"type": "respond_pact", "accept": 1},
    {"type": "cancel_pact", "proposer_id": True},
])
def test_invalid_payload(payload):
    with pytest.raises(ValueError):
        action_from_data(payload)



def test_age_ii_pact_survives_age_iii_and_obsoletes_in_age_iv():
    game = TTAGame(3, seed=29)
    key = next(key for key, card in game.military_draw_cards.items()
               if card.age == 2 and card.kind.value == "treaty")
    game.military_decks[2].remove(key)
    game.active_pacts[0] = {
        "instance_id": key, "proposer_id": 0, "target_player_id": 1,
        "a_player_id": 0, "b_player_id": 1,
    }
    game._resolve_end_of_age(2)
    assert game.active_pacts[0]["instance_id"] == key
    game._resolve_end_of_age(3)
    assert not game.active_pacts
    assert key in game.discarded_military


def test_four_player_pact_offer_is_legal():
    game = TTAGame(4, seed=31)
    for seat in range(4):
        game.apply(seat, EndTurn())
    key = next(key for key in game.military_decks[1]
               if game.military_draw_cards[key].kind.value == "treaty")
    game.military_decks[1].remove(key)
    game.players[0].military_hand.append(key)
    assert OfferPact(key, 3, True) in game.legal_actions(0)



def test_symmetric_pact_has_one_role_choice():
    game = TTAGame(3, seed=41)
    for seat in range(3):
        game.apply(seat, EndTurn())
    key = next(key for key in game.military_decks[1]
               if game.military_draw_cards[key].id == "open_borders_agreement")
    game.military_decks[1].remove(key)
    game.players[0].military_hand.append(key)
    assert OfferPact(key, 1, True) in game.legal_actions(0)
    assert OfferPact(key, 1, False) not in game.legal_actions(0)
