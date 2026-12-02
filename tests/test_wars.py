"""War declaration and delayed strength verdict."""
from copy import deepcopy

import pytest

from tta.agents import HumanAgent
from tta.cards.military.age_ii import AGE_II_MILITARY_INVENTORY
from tta.engine.actions import (
    DeclareWar, EndTurn, SkipPoliticalAction, action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.match import TTAMatch, UndoUnavailable


def military(card_id):
    return next(card for card, _ in AGE_II_MILITARY_INVENTORY if card.id == card_id)


def war_game(player_count=2):
    sample = TTAGame(player_count, seed=51)
    tiny_age_i = next(item.card for item in sample.cards.values()
                      if item.card.age == 1 and item.card.kind.value == "action")
    cards = (
        military("military_bonus_ii"), military("military_bonus_ii"),
        military("war_over_territory"), military("military_bonus_ii"),
        military("war_over_territory"), military("military_bonus_ii"),
        military("acceptance_of_supremacy"), military("promise_of_military_protection"),
        military("military_bonus_ii"), military("military_bonus_ii"),
    )
    game = TTAGame(player_count, age_i_cards=(tiny_age_i,),
                   age_i_military_cards=(), age_ii_military_cards=cards,
                   seed=51, _preordered=True)
    for seat in range(player_count):
        game.apply(seat, EndTurn())
    for _ in range(12):
        if (game.current_age == 2 and game.current_player == 0
                and game.phase == "political_action"
                and any(isinstance(a, DeclareWar) for a in game.legal_actions(0))):
            return game
        end_current_turn(game)
    raise AssertionError("did not reach a legal Age II war")


def end_current_turn(game):
    seat = game.current_player
    if game.phase == "political_action":
        game.apply(seat, SkipPoliticalAction())
    game.apply(seat, EndTurn())
    while game.phase == "military_discard":
        game.apply(seat, game.legal_actions(seat)[0])


def war_action(game, target=1):
    return next(a for a in game.legal_actions(game.current_player)
                if isinstance(a, DeclareWar) and a.target_player_id == target)


def test_declaration_is_atomic_pays_red_and_stays_in_own_turn():
    game = war_game()
    action = war_action(game)
    assert action_from_data(action_to_data(action)) == action
    before = deepcopy(game.__dict__)
    with pytest.raises(IllegalAction):
        game.apply(0, DeclareWar(action.instance_id, 0))
    assert game.__dict__ == before
    before_red = game.players[0].available_military_actions
    game.apply(0, action)
    assert game.current_player == 0 and game.phase == "civil_action"
    assert game.players[0].available_military_actions == before_red - 2
    assert action.instance_id not in game.players[0].military_hand
    assert game.pending_wars[0]["defender_id"] == 1
    assert game.last_war_result is None
    assert game.observation(1)["pending_wars"][0]["card"]["id"] == "war_over_territory"
    assert game.observation(1)["players"][0]["military_hand"] is None


def test_war_waits_for_attackers_next_turn_and_uses_then_current_strength():
    game = war_game()
    action = war_action(game)
    game.apply(0, action)
    end_current_turn(game)
    assert game.current_player == 1 and game.last_war_result is None
    assert 0 in game.pending_wars
    game.players[1].technologies["warriors"].workers += 1
    end_current_turn(game)
    assert game.current_player == 0 and game.phase == "political_action"
    assert game.last_war_result["winner_id"] == 1
    assert game.last_war_result["strength_difference"] == 1
    assert not game.pending_wars
    assert action.instance_id in game.discarded_military
    assert game.observation(0)["discarded_military_counts"]["2:war_over_territory"] == 1


def test_tie_has_no_winner_and_jsonl_replays_verdict():
    game = war_game()
    action = war_action(game)
    game.apply(0, action)
    end_current_turn(game)
    end_current_turn(game)
    result = game.last_war_result
    assert result["attacker_strength"] == result["defender_strength"]
    assert result["winner_id"] is None and result["loser_id"] is None
    assert result["strength_difference"] == 0
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)




def test_attacker_wins_using_strength_at_resolution():
    game = war_game()
    game.apply(0, war_action(game))
    game.players[0].technologies["warriors"].workers += 2
    end_current_turn(game)
    end_current_turn(game)
    assert game.last_war_result["winner_id"] == 0
    assert game.last_war_result["loser_id"] == 1
    assert game.last_war_result["strength_difference"] == 2


def test_multiple_pending_wars_resolve_on_their_own_attackers_turns():
    game = war_game(3)
    first = war_action(game, 2)
    game.apply(0, first)
    end_current_turn(game)
    assert game.current_player == 1
    second_key = next(key for key, card in game.military_draw_cards.items()
                      if card.id == "war_over_territory" and key != first.instance_id)
    if second_key in game.military_decks[2]:
        game.military_decks[2].remove(second_key)
    for player in game.players:
        if second_key in player.military_hand:
            player.military_hand.remove(second_key)
    game.players[1].military_hand.append(second_key)
    game.apply(1, DeclareWar(second_key, 0))
    assert set(game.pending_wars) == {0, 1}
    end_current_turn(game)
    assert game.current_player == 2 and set(game.pending_wars) == {0, 1}
    end_current_turn(game)
    assert game.current_player == 0 and set(game.pending_wars) == {1}
    assert game.last_war_result["instance_id"] == first.instance_id
    end_current_turn(game)
    assert game.current_player == 1 and not game.pending_wars
    assert game.last_war_result["instance_id"] == second_key

def test_war_declaration_can_be_undone_until_end_turn():
    match = TTAMatch(war_game(), [HumanAgent(), HumanAgent()])
    action = war_action(match.game)
    before = deepcopy(match.game.__dict__)
    match.submit_human_action(0, action)
    assert match.can_undo(0)
    match.undo(0)
    assert match.game.__dict__ == before
    match.submit_human_action(0, action)
    match.submit_human_action(0, EndTurn())
    assert not match.can_undo(0)
    with pytest.raises(UndoUnavailable):
        match.undo(0)


def test_gandhi_surcharge_and_final_round_gate():
    game = war_game()
    game.players[0].leader_card_id = "mahatma_gandhi"
    assert not any(isinstance(a, DeclareWar) for a in game.legal_actions(0))
    game.players[0].leader_card_id = None
    game.players[1].leader_card_id = "mahatma_gandhi"
    assert not any(isinstance(a, DeclareWar) for a in game.legal_actions(0))
    game.players[0].available_military_actions = 5
    action = war_action(game)
    game.apply(0, action)
    assert game.pending_wars[0]["red_cost"] == 5
    assert game.players[0].available_military_actions == 0

    game = war_game()
    game.final_turns_remaining = 2
    assert not any(isinstance(a, DeclareWar) for a in game.legal_actions(0))
    game.final_turns_remaining = 3
    assert war_action(game)


def test_pact_attack_prohibitions_and_attack_ended_pact():
    game = war_game(3)
    pact_key = next(key for key, card in game.military_draw_cards.items()
                    if card.id == "acceptance_of_supremacy")
    if pact_key in game.military_decks[2]:
        game.military_decks[2].remove(pact_key)
    for player in game.players:
        if pact_key in player.military_hand:
            player.military_hand.remove(pact_key)
    game.active_pacts[1] = {
        "instance_id": pact_key, "proposer_id": 1, "target_player_id": 0,
        "a_player_id": 1, "b_player_id": 0,
    }
    assert not any(isinstance(a, DeclareWar) and a.target_player_id == 1
                   for a in game.legal_actions(0))
    assert war_action(game, 2)
    del game.active_pacts[1]

    pact_key = next(key for key, card in game.military_draw_cards.items()
                    if card.id == "promise_of_military_protection")
    if pact_key in game.military_decks[2]:
        game.military_decks[2].remove(pact_key)
    for player in game.players:
        if pact_key in player.military_hand:
            player.military_hand.remove(pact_key)
    game.active_pacts[1] = {
        "instance_id": pact_key, "proposer_id": 1, "target_player_id": 0,
        "a_player_id": 1, "b_player_id": 0,
    }
    game.apply(0, war_action(game, 1))
    assert not game.active_pacts
    assert pact_key in game.discarded_military
    assert pact_key in game.public_removed_pacts


@pytest.mark.parametrize("target", [True, 1.0, "1", None])
def test_invalid_war_target_payload(target):
    with pytest.raises(ValueError):
        action_from_data({"type": "declare_war", "instance_id": "x",
                          "target_player_id": target})
