"""Political aggression and atomic defense."""

from copy import deepcopy
import json

import pytest

from tta.agents import HumanAgent
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.engine.actions import (
    BuildMilitaryUnit, ConcedeAggression, DeclareAggression, DefendAggression,
    SubmitAttackChoice,
    EndTurn, SkipPoliticalAction, action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.match import TTAMatch, UndoUnavailable


def card(card_id):
    return next(item for item, _ in AGE_I_MILITARY_INVENTORY if item.id == card_id)


def aggression_game():
    game = TTAGame(2, age_i_military_cards=(
        card("plunder"), card("legion"), card("military_bonus_i"), card("barbarians"),
    ), seed=31, _preordered=True)
    game.apply(0, EndTurn())
    game.apply(1, EndTurn())
    game.apply(0, SkipPoliticalAction())
    build = next(action for action in game.legal_actions(0)
                 if isinstance(action, BuildMilitaryUnit))
    game.apply(0, build)
    game.apply(0, EndTurn())
    game.apply(1, SkipPoliticalAction())
    game.apply(1, EndTurn())
    assert game.phase == "political_action" and game.current_player == 0
    return game


def test_declaration_targets_only_weaker_and_pays_printed_red():
    game = aggression_game()
    attack = next(action for action in game.legal_actions(0)
                  if isinstance(action, DeclareAggression))
    assert attack.target_player_id == 1
    equal = aggression_game()
    equal.players[0].technologies["warriors"].workers = 1
    assert not any(isinstance(a, DeclareAggression) for a in equal.legal_actions(0))
    assert action_from_data(action_to_data(attack)) == attack
    before = deepcopy(game.__dict__)
    with pytest.raises(IllegalAction):
        game.apply(0, DeclareAggression(attack.instance_id, 0))
    assert game.__dict__ == before

    red_before = game.players[0].available_military_actions
    game.apply(0, attack)
    assert game.phase == "aggression_defense" and game.current_player == 1
    assert game.turn_owner_id == 0
    assert game.observation(1)["turn_owner_id"] == 0
    assert not game.action_phase_started
    assert game.players[0].available_military_actions == red_before - 1
    assert attack.instance_id not in game.players[0].military_hand
    assert game.legal_actions(0) == ()
    view = game.observation(1)
    assert view["pending_aggression"]["card"]["id"] == "plunder"
    assert view["players"][0]["military_hand"] is None


def test_defense_bonus_and_concession_resume_attackers_action_phase():
    game = aggression_game()
    attack = next(a for a in game.legal_actions(0) if isinstance(a, DeclareAggression))
    game.apply(0, attack)
    bonus = next(key for key in game.players[1].military_hand
                 if game.military_draw_cards[key].id == "military_bonus_i")
    assert game.players[0].base_strength - game.players[1].base_strength == 1
    assert DefendAggression((bonus,)) in game.legal_actions(1)
    assert ConcedeAggression() in game.legal_actions(1)
    assert action_from_data(action_to_data(DefendAggression((bonus,)))) == DefendAggression((bonus,))
    with pytest.raises(ValueError):
        action_from_data({"type": "defend_aggression", "instance_ids": [bonus, 1]})

    before = deepcopy(game.__dict__)
    with pytest.raises(IllegalAction):
        game.apply(1, DefendAggression((attack.instance_id,)))
    assert game.__dict__ == before
    game.apply(1, DefendAggression((bonus,)))
    assert game.phase == "civil_action" and game.current_player == 0
    assert game.turn_owner_id == 0
    assert game.last_aggression_result["defended"] is True
    assert game.action_phase_started
    assert bonus in game.discarded_military
    assert attack.instance_id in game.discarded_military
    assert game.observation(0)["discarded_military_counts"]["1:military_bonus_i"] == 1
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)

    conceded = aggression_game()
    attack = next(a for a in conceded.legal_actions(0) if isinstance(a, DeclareAggression))
    conceded.apply(0, attack)
    hand_before = list(conceded.players[1].military_hand)
    conceded.apply(1, ConcedeAggression())
    assert conceded.last_aggression_result["defended"] is False
    assert conceded.players[1].military_hand == hand_before
    assert conceded.phase == "attack_choice"
    conceded.apply(0, next(a for a in conceded.legal_actions(0)
                           if isinstance(a, SubmitAttackChoice)))
    assert conceded.phase == "civil_action"
    assert TTAGame.from_jsonl(conceded.to_jsonl()).observation(0) == conceded.observation(0)


def test_face_down_defense_discard_does_not_reveal_identity():
    game = aggression_game()
    attack = next(a for a in game.legal_actions(0) if isinstance(a, DeclareAggression))
    game.apply(0, attack)
    ordinary = next(key for key in game.players[1].military_hand
                    if game.military_draw_cards[key].kind.value != "bonus")
    assert DefendAggression((ordinary,)) in game.legal_actions(1)
    game.apply(1, DefendAggression((ordinary,)))
    other_view = json.dumps(game.observation(0))
    assert ordinary not in other_view
    assert "1:legion" not in game.observation(0)["discarded_military_counts"]


def test_response_blocks_undo_across_players_and_result():
    match = TTAMatch(aggression_game(), [HumanAgent(), HumanAgent()])
    attack = next(a for a in match.game.legal_actions(0) if isinstance(a, DeclareAggression))
    match.submit_human_action(0, attack)
    assert not match.can_undo(1)
    with pytest.raises(UndoUnavailable):
        match.undo(1)
    match.submit_human_action(1, ConcedeAggression())
    assert not match.can_undo(0)
    with pytest.raises(UndoUnavailable):
        match.undo(0)
    match.submit_human_action(0, next(a for a in match.game.legal_actions(0)
                                      if isinstance(a, SubmitAttackChoice)))
    from tta.engine.actions import TakeCard
    next_action = next(a for a in match.game.legal_actions(0) if isinstance(a, TakeCard))
    match.submit_human_action(0, next_action)
    assert match.can_undo(0)
    match.undo(0)
    assert match.game.last_aggression_result["defended"] is False



def test_defense_needs_enough_cards_and_respects_permanent_red_limit():
    game = aggression_game()
    game.players[0].technologies["warriors"].workers = 4
    attack = next(a for a in game.legal_actions(0) if isinstance(a, DeclareAggression))
    game.apply(0, attack)
    ordinary, bonus = game.players[1].military_hand
    assert game.military_draw_cards[bonus].kind.value == "bonus"
    assert DefendAggression((ordinary,)) not in game.legal_actions(1)
    assert DefendAggression((bonus,)) not in game.legal_actions(1)
    assert DefendAggression((ordinary, bonus)) in game.legal_actions(1)
    game.apply(1, DefendAggression((ordinary, bonus)))
    counts = game.observation(0)["discarded_military_counts"]
    assert counts["1:military_bonus_i"] == 1
    assert "1:legion" not in counts
    assert ordinary not in json.dumps(game.observation(0))
    game = aggression_game()
    game.players[0].technologies["warriors"].workers = 5
    attack = next(a for a in game.legal_actions(0) if isinstance(a, DeclareAggression))
    game.apply(0, attack)
    extra = game.military_decks[1].pop(0)
    game.players[1].military_hand.append(extra)
    assert all(not isinstance(a, DefendAggression) for a in game.legal_actions(1))


def test_gandhi_cost_and_nostradamus_defense_are_applied_by_engine():
    game = aggression_game()
    game.players[0].leader_card_id = "mahatma_gandhi"
    assert not any(isinstance(a, DeclareAggression) for a in game.legal_actions(0))
    game.players[0].leader_card_id = None
    game.players[1].leader_card_id = "mahatma_gandhi"
    assert not any(isinstance(a, DeclareAggression) for a in game.legal_actions(0))
    game.players[0].temporary_military_actions = 2
    game.players[0].available_military_actions = 4
    attack = next(a for a in game.legal_actions(0) if isinstance(a, DeclareAggression))
    game.apply(0, attack)
    assert game.players[0].available_military_actions == 0
    assert game.pending_aggression["red_cost"] == 4

    game = aggression_game()
    game.players[1].leader_card_id = "nostradamus"
    attack = next(a for a in game.legal_actions(0) if isinstance(a, DeclareAggression))
    game.apply(0, attack)
    assert game.pending_aggression["defender_strength"] == game.players[1].base_strength + 3
    assert DefendAggression(()) in game.legal_actions(1)
    assert action_from_data(action_to_data(DefendAggression(()))) == DefendAggression(())
    game.apply(1, DefendAggression(()))
    assert game.last_aggression_result["defended"] is True
