"""Kidnap targets, civil-card transfer, and the same-turn reward."""

from copy import deepcopy
import json

import pytest

from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.engine.actions import (
    BuildMilitaryUnit, ConcedeAggression, DeclareAggression, DefendAggression, EndTurn,
    PlayActionCard, SkipPoliticalAction, SubmitAttackChoice, TakeCard,
    action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame


def ready_game():
    kidnap = next(card for card, _ in AGE_I_MILITARY_INVENTORY
                  if card.id == "kidnap")
    game = TTAGame(2, age_i_military_cards=(kidnap,) * 8,
                   seed=91, _preordered=True)
    for _ in range(2):
        game.apply(game.current_player, EndTurn())
    for _ in range(2):
        actor = game.current_player
        game.apply(actor, SkipPoliticalAction())
        game.apply(actor, EndTurn())
    game.players[0].military_hand.append(game.military_decks[1].pop(0))
    game.players[0].technologies["warriors"].workers = 3
    return game


def test_replay_preserves_kidnapped_card_choice(monkeypatch):
    game = TTAGame(2, seed=0)
    replay = game.to_jsonl() + json.dumps({
        "type": "action", "player_id": 0, "action": "submit_attack_choice",
        "choice": "kidnap_card", "card_id": "cartography",
    }) + "\n"
    actions = []
    monkeypatch.setattr(TTAGame, "apply", lambda self, seat, action: actions.append(action))
    TTAGame.from_jsonl(replay)
    assert actions == [SubmitAttackChoice("kidnap_card", card_id="cartography")]


def civil_instance(game, card_id):
    return next(key for key, instance in game.cards.items()
                if instance.card.id == card_id)


def attacks(game):
    return [action for action in game.legal_actions(0)
            if isinstance(action, DeclareAggression)]


def test_target_requires_a_card_attacker_may_take():
    game = ready_game()
    assert attacks(game) == []
    tech = civil_instance(game, "irrigation")
    game.players[1].civil_hand.append(tech)
    assert attacks(game)
    game.players[0].civil_hand.extend([civil_instance(game, "code_of_laws")]
                                      * game.players[0].civil_hand_limit)
    assert attacks(game) == []
    game.players[0].civil_hand.clear()
    game.players[0].technologies["irrigation"] = deepcopy(
        game.players[0].technologies["agriculture"])
    assert attacks(game) == []
    game.players[0].technologies.pop("irrigation")
    game.players[0].civil_hand.append(next(
        key for key, instance in game.cards.items()
        if instance.card.id == "irrigation" and key != tech))
    assert attacks(game) == []
    game.players[0].civil_hand.clear()
    game.players[0].leader_ages_taken.add(1)
    game.players[1].civil_hand = [key for key, instance in game.cards.items()
                                 if instance.card.kind.value == "leader"
                                 and instance.card.age == 1][:1]
    assert attacks(game) == []
    game.players[1].civil_hand.append(civil_instance(game, "cultural_heritage_i"))
    assert attacks(game)
    game.players[0].technologies["warriors"].workers = 0
    assert attacks(game) == []


def test_success_steals_chosen_instance_and_playing_it_this_turn_scores_three():
    game = ready_game()
    action_card = civil_instance(game, "cultural_heritage_i")
    tech = civil_instance(game, "irrigation")
    game.players[1].civil_hand.extend((action_card, tech))
    game.apply(0, attacks(game)[0])
    game.apply(1, ConcedeAggression())
    assert game.phase == "attack_choice"
    options = game.legal_actions(0)
    assert {action.card_id for action in options} == {"cultural_heritage_i", "irrigation"}
    assert action_from_data(action_to_data(options[0])) == options[0]
    before = deepcopy(game.__dict__)
    with pytest.raises(IllegalAction):
        game.apply(0, SubmitAttackChoice("kidnap_card", card_id="missing"))
    assert game.__dict__ == before
    game.apply(0, SubmitAttackChoice("kidnap_card", card_id="cultural_heritage_i"))
    assert action_card in game.players[0].civil_hand
    assert action_card not in game.players[1].civil_hand
    assert action_card not in game.players[0].action_cards_taken_this_turn
    assert game.observation(0)["last_aggression_result"]["stolen_card"]["card_id"] == "cultural_heritage_i"
    assert PlayActionCard("cultural_heritage_i") in game.legal_actions(0)
    before_culture = game.players[0].culture
    game.apply(0, PlayActionCard("cultural_heritage_i"))
    assert game.players[0].culture == before_culture + 5  # printed 2 + kidnap 3
    assert not game.players[0].kidnapped_cards_this_turn


def test_unplayed_card_loses_bonus_at_turn_end_and_defense_prevents_theft():
    game = ready_game()
    card = civil_instance(game, "cultural_heritage_i")
    game.players[1].civil_hand.append(card)
    game.apply(0, attacks(game)[0])
    game.apply(1, ConcedeAggression())
    game.apply(0, SubmitAttackChoice("kidnap_card", card_id="cultural_heritage_i"))
    game.apply(0, EndTurn())
    assert not game.players[0].kidnapped_cards_this_turn
    game.apply(1, SkipPoliticalAction())
    game.apply(1, EndTurn())
    game.apply(0, SkipPoliticalAction())
    before = game.players[0].culture
    game.apply(0, PlayActionCard("cultural_heritage_i"))
    assert game.players[0].culture == before + 2

    defended = ready_game()
    defended.players[1].civil_hand.append(card)
    defended.players[1].technologies["warriors"].workers = 2
    defended.apply(0, attacks(defended)[0])
    defense_card = defended.military_decks[1].pop(0)
    defended.players[1].military_hand.append(defense_card)
    defended.apply(1, DefendAggression((defense_card,)))
    assert card in defended.players[1].civil_hand
    assert not defended.players[0].kidnapped_cards_this_turn
