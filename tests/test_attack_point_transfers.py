"""Printed point transfers for the first aggression and war effects."""

from copy import deepcopy

import pytest

from tta.cards.military.age_ii import AGE_II_MILITARY_INVENTORY
from tta.cards.military.age_iii import AGE_III_MILITARY_INVENTORY
from tta.cards.civil.age_i_technologies import BREAD_AND_CIRCUSES
from tta.cards.civil.age_i_mix import WONDER_POOL as AGE_I_WONDERS
from tta.cards.models import CardInstance
from tta.cards.civil.age_i_technologies import CODE_OF_LAWS, CARTOGRAPHY
from tta.cards.civil.age_ii_technologies import JUSTICE_SYSTEM
from tta.agents import HumanAgent
from tta.engine.actions import (
    ChooseHimejiUnit, ConcedeAggression, DeclareAggression, DeclareWar, DefendAggression,
    EndTurn, SkipPoliticalAction, SubmitTechnologyWar, action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.engine.player_board import BlueTokenLoss, TechnologyState
from tta.match import TTAMatch


def military(card_id):
    return next(card for card, _ in (
        AGE_II_MILITARY_INVENTORY + AGE_III_MILITARY_INVENTORY
    ) if card.id == card_id)


def ready_game(card_id):
    card = military(card_id)
    cards = ((card,) * 8 + (military("military_bonus_ii"),)
             if card_id == "spy" else (card,) * 8)
    options = {f"age_{'ii' if card.age == 2 else 'iii'}_military_cards": cards}
    game = TTAGame(2, seed=73, _preordered=True, **options)
    for _ in range(2):
        game.apply(game.current_player, EndTurn())
    for _ in range(2):
        actor = game.current_player
        game.apply(actor, SkipPoliticalAction())
        game.apply(actor, EndTurn())
    game.current_age = card.age
    game.players[0].military_hand.append(
        game.military_decks[card.age].pop(0))
    game.players[0].technologies["warriors"].workers = 3
    game.players[0].available_military_actions = 3
    return game


def end_turn(game):
    actor = game.current_player
    if game.phase == "political_action":
        game.apply(actor, SkipPoliticalAction())
    game.apply(actor, EndTurn())
    while game.phase == "military_discard":
        game.apply(actor, game.legal_actions(actor)[0])


def give_himeji(game, player_id):
    card = next(card for card in AGE_I_WONDERS if card.id == "himeji_castle")
    key = f"himeji-test-{player_id}"
    game.cards[key] = CardInstance(key, card)
    player = game.players[player_id]
    player.wonder_card_ids[key] = card.id
    player.complete_wonder(key)


def test_himeji_aggression_attacker_chooses_on_declaration_and_sacrifices_on_failure():
    game = ready_game("spy")
    game.players[0].technologies["warriors"].workers = 1
    game.players[1].technologies["warriors"].workers = 3
    assert not any(isinstance(action, DeclareAggression) for action in game.legal_actions(0))
    give_himeji(game, 0)
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, DeclareAggression) and action.himeji_unit_id == "warriors")
    assert action_from_data(action_to_data(action)) == action
    before_culture = game.players[0].culture
    before_yellow = game.players[0].yellow_bank
    game.apply(0, action)
    assert game.players[0].culture == before_culture + 3
    assert game.observation(1)["pending_aggression"]["himeji_attacker_unit_id"] == "warriors"
    # A successful defense does not cancel the attacker's promised sacrifice.
    defense = next(action for action in game.legal_actions(1)
                   if isinstance(action, DefendAggression) and action.instance_ids)
    game.apply(1, defense)
    assert game.last_aggression_result["defended"]
    assert game.players[0].yellow_bank == before_yellow + 1
    assert game.players[0].technologies["warriors"].workers == 0


def test_himeji_aggression_defender_chooses_during_defense():
    game = ready_game("spy")
    give_himeji(game, 1)
    game.players[0].technologies["warriors"].workers = 4
    attack = next(action for action in game.legal_actions(0)
                  if isinstance(action, DeclareAggression))
    game.apply(0, attack)
    defense = DefendAggression((), "warriors")
    assert defense in game.legal_actions(1)
    assert action_from_data(action_to_data(defense)) == defense
    before_yellow = game.players[1].yellow_bank
    game.apply(1, defense)
    assert game.last_aggression_result["defended"]
    assert game.last_aggression_result["himeji_defender_unit_id"] == "warriors"
    assert game.players[1].yellow_bank == before_yellow + 1
    assert game.players[1].technologies["warriors"].workers == 0


def test_himeji_war_choice_waits_until_verdict_and_both_sides_may_choose():
    game = ready_game("war_over_territory")
    give_himeji(game, 0)
    give_himeji(game, 1)
    war = next(action for action in game.legal_actions(0) if isinstance(action, DeclareWar))
    game.apply(0, war)
    assert game.phase == "civil_action"
    end_turn(game)
    end_turn(game)
    assert game.phase == "war_himeji" and game.current_player == 0
    assert game.last_war_result is None
    choice = ChooseHimejiUnit("warriors")
    assert action_from_data(action_to_data(choice)) == choice
    culture = game.players[0].culture
    yellow = [player.yellow_bank for player in game.players]
    game.apply(0, choice)
    assert game.phase == "war_himeji" and game.current_player == 1
    assert game.last_war_result is None
    game.apply(1, choice)
    assert game.last_war_result["himeji_attacker_unit_id"] == "warriors"
    assert game.last_war_result["himeji_defender_unit_id"] == "warriors"
    assert game.players[0].culture == culture + 3
    assert all(player.technologies["warriors"].workers == (2 if index == 0 else 0)
               for index, player in enumerate(game.players))
    assert [player.yellow_bank for player in game.players] == [yellow[0], yellow[1] + 2]


def test_spy_transfers_only_available_science_after_concession():
    game = ready_game("spy")
    game.players[0].science = 1
    game.players[1].science = 3
    attack = next(action for action in game.legal_actions(0)
                  if isinstance(action, DeclareAggression))
    game.apply(0, attack)
    assert game.players[0].science == 1
    game.apply(1, ConcedeAggression())
    assert (game.players[0].science, game.players[1].science) == (4, 0)
    assert game.last_aggression_result["transfer_amount"] == 3
    assert game.observation(0)["last_aggression_result"]["transfer_kind"] == "science"


def test_spy_defended_does_not_transfer_science():
    game = ready_game("spy")
    game.players[1].science = 8
    bonus = military("military_bonus_ii")
    # Add a registered bonus card to the defender's hidden hand.
    key = next(key for key, card in game.military_draw_cards.items()
               if card.id == bonus.id)
    if key in game.military_decks[2]:
        game.military_decks[2].remove(key)
    game.players[1].military_hand.append(key)
    attack = next(action for action in game.legal_actions(0)
                  if isinstance(action, DeclareAggression))
    game.apply(0, attack)
    game.apply(1, DefendAggression((key,)))
    assert game.players[1].science == 8
    assert "transfer_amount" not in game.last_aggression_result


def test_armed_intervention_transfers_at_most_seven_culture():
    game = ready_game("armed_intervention")
    game.players[0].culture = 1
    game.players[1].culture = 10
    attack = next(action for action in game.legal_actions(0)
                  if isinstance(action, DeclareAggression))
    game.apply(0, attack)
    game.apply(1, ConcedeAggression())
    assert (game.players[0].culture, game.players[1].culture) == (8, 3)
    assert game.last_aggression_result["transfer_amount"] == 7


def test_war_over_culture_transfers_five_plus_strength_difference():
    game = ready_game("war_over_culture")
    game.players[0].culture = 1
    game.players[1].culture = 10
    war = next(action for action in game.legal_actions(0)
               if isinstance(action, DeclareWar))
    game.apply(0, war)
    assert game.players[1].culture == 10
    end_turn(game)
    assert game.last_war_result is None
    end_turn(game)
    assert game.last_war_result["winner_id"] == 0
    assert game.last_war_result["strength_difference"] == 2
    assert game.last_war_result["transfer_amount"] == 7
    assert (game.players[0].culture, game.players[1].culture) == (8, 3)


def test_war_over_culture_defender_can_win_and_take_only_available_culture():
    game = ready_game("war_over_culture")
    game.players[0].culture = 4
    game.players[1].culture = 1
    war = next(action for action in game.legal_actions(0)
               if isinstance(action, DeclareWar))
    game.apply(0, war)
    game.players[1].technologies["warriors"].workers = 4
    end_turn(game)
    end_turn(game)
    assert game.last_war_result["winner_id"] == 1
    assert game.last_war_result["transfer_amount"] == 4
    assert (game.players[0].culture, game.players[1].culture) == (0, 5)


def test_war_over_culture_tie_moves_no_culture():
    game = ready_game("war_over_culture")
    game.players[1].technologies["warriors"].workers = 3
    game.players[1].culture = 10
    war = next(action for action in game.legal_actions(0)
               if isinstance(action, DeclareWar))
    game.apply(0, war)
    end_turn(game)
    end_turn(game)
    assert game.last_war_result["winner_id"] is None
    assert "transfer_amount" not in game.last_war_result
    assert game.players[1].culture == 10


def technology_war_verdict(game):
    war = next(action for action in game.legal_actions(0)
               if isinstance(action, DeclareWar))
    game.apply(0, war)
    end_turn(game)
    end_turn(game)


def test_technology_war_code_of_laws_needs_six_and_replaces_science():
    game = ready_game("war_over_technology")
    game.players[0].technologies["warriors"].workers = 7
    game.players[1].technologies[CODE_OF_LAWS.id] = TechnologyState(CODE_OF_LAWS)
    game.players[1].science = 10
    technology_war_verdict(game)
    assert game.phase == "technology_war"
    assert game.observation(0)["pending_technology_war"]["science_limit"] == 6
    take_card = SubmitTechnologyWar((CODE_OF_LAWS.id,))
    assert take_card in game.legal_actions(0)
    assert action_from_data(action_to_data(take_card)) == take_card
    science_before = (game.players[0].science, game.players[1].science)
    before = deepcopy(game.__dict__)
    with pytest.raises(IllegalAction):
        game.apply(0, SubmitTechnologyWar(("justice_system",)))
    assert game.__dict__ == before
    game.apply(0, take_card)
    assert CODE_OF_LAWS.id in game.players[0].technologies
    assert CODE_OF_LAWS.id not in game.players[1].technologies
    assert (game.players[0].science, game.players[1].science) == science_before
    assert game.last_war_result["science_transferred"] == 0
    assert game.phase == "political_action" and game.current_player == 0


def test_technology_war_below_printed_cost_only_takes_available_science():
    game = ready_game("war_over_technology")
    game.players[0].technologies["warriors"].workers = 6
    game.players[1].technologies[CODE_OF_LAWS.id] = TechnologyState(CODE_OF_LAWS)
    game.players[1].science = 3
    technology_war_verdict(game)
    assert game.last_war_result["strength_difference"] == 5
    assert game.phase == "political_action"
    assert CODE_OF_LAWS.id in game.players[1].technologies
    assert 0 < game.last_war_result["science_transferred"] < 5
    assert game.players[1].science == 0


def test_technology_war_multiple_blue_technologies_share_one_budget():
    game = ready_game("war_over_technology")
    game.players[0].technologies["warriors"].workers = 12
    loser = game.players[1]
    loser.technologies[CODE_OF_LAWS.id] = TechnologyState(CODE_OF_LAWS)
    loser.technologies[CARTOGRAPHY.id] = TechnologyState(CARTOGRAPHY)
    loser.science = 12
    technology_war_verdict(game)
    assert SubmitTechnologyWar((CARTOGRAPHY.id, CODE_OF_LAWS.id)) in game.legal_actions(0)
    game.apply(0, SubmitTechnologyWar((CARTOGRAPHY.id, CODE_OF_LAWS.id)))
    assert all(key in game.players[0].technologies
               for key in (CODE_OF_LAWS.id, CARTOGRAPHY.id))
    assert game.last_war_result["science_transferred"] == 0
    assert loser.science >= 12


def test_technology_war_higher_special_removes_loser_card_without_replacing():
    game = ready_game("war_over_technology")
    game.players[0].technologies["warriors"].workers = 8
    game.players[0].technologies[JUSTICE_SYSTEM.id] = TechnologyState(JUSTICE_SYSTEM)
    source = next(key for key, instance in game.cards.items()
                  if instance.card.id == CODE_OF_LAWS.id)
    game.players[1].technologies[CODE_OF_LAWS.id] = TechnologyState(
        CODE_OF_LAWS, source_card_instance=source)
    game.players[1].science = 9
    technology_war_verdict(game)
    assert game.phase == "technology_war"
    choice = SubmitTechnologyWar((CODE_OF_LAWS.id,))
    assert choice in game.legal_actions(0)
    science_before = game.players[1].science
    game.apply(0, choice)
    assert game.players[0].technologies[JUSTICE_SYSTEM.id].card.id == JUSTICE_SYSTEM.id
    assert CODE_OF_LAWS.id not in game.players[1].technologies
    assert source in game.public_board.discarded_civil
    assert game.last_war_result["stolen_technologies"] == []
    assert game.last_war_result["destroyed_technologies"] == [CODE_OF_LAWS.id]
    assert game.last_war_result["science_transferred"] == 1
    assert game.players[1].science == science_before - 1


def test_technology_war_same_level_also_removes_loser_card():
    game = ready_game("war_over_technology")
    game.players[0].technologies["warriors"].workers = 7
    game.players[0].technologies[CODE_OF_LAWS.id] = TechnologyState(CODE_OF_LAWS)
    game.players[1].technologies[CODE_OF_LAWS.id] = TechnologyState(CODE_OF_LAWS)
    technology_war_verdict(game)
    choice = SubmitTechnologyWar((CODE_OF_LAWS.id,))
    assert choice in game.legal_actions(0)
    game.apply(0, choice)
    assert CODE_OF_LAWS.id in game.players[0].technologies
    assert CODE_OF_LAWS.id not in game.players[1].technologies
    assert game.last_war_result["destroyed_technologies"] == [CODE_OF_LAWS.id]


def test_technology_war_removing_same_blue_technology_only_costs_loser_boxes():
    game = ready_game("war_over_technology")
    game.players[0].technologies["warriors"].workers = 8
    game.players[0].technologies[JUSTICE_SYSTEM.id] = TechnologyState(JUSTICE_SYSTEM)
    loser = game.players[1]
    loser.technologies[JUSTICE_SYSTEM.id] = TechnologyState(JUSTICE_SYSTEM)
    technology_war_verdict(game)
    loser.blue_bank = 0
    loser.technologies["agriculture"].blue_tokens = 3
    winner_blue = game.players[0].blue_bank
    game.apply(0, SubmitTechnologyWar((JUSTICE_SYSTEM.id,)))
    response = SubmitTechnologyWar(
        (JUSTICE_SYSTEM.id,), BlueTokenLoss(0, (("agriculture", 3),)))
    assert response in game.legal_actions(1)
    game.apply(1, response)
    assert game.players[0].blue_bank == winner_blue
    assert loser.technologies["agriculture"].blue_tokens == 0
    assert JUSTICE_SYSTEM.id in game.players[0].technologies
    assert JUSTICE_SYSTEM.id not in loser.technologies
    assert game.last_war_result["destroyed_technologies"] == [JUSTICE_SYSTEM.id]


def test_technology_war_loser_chooses_blue_token_return():
    game = ready_game("war_over_technology")
    game.players[0].technologies["warriors"].workers = 9
    loser = game.players[1]
    loser.technologies[JUSTICE_SYSTEM.id] = TechnologyState(JUSTICE_SYSTEM)
    loser.blue_bank = 0
    loser.technologies["agriculture"].blue_tokens = 3
    loser.science = 5
    technology_war_verdict(game)
    loser.blue_bank = 0
    loser.technologies["agriculture"].blue_tokens = 3
    science_before = (game.players[0].science, loser.science)
    claim = SubmitTechnologyWar((JUSTICE_SYSTEM.id,))
    game.apply(0, claim)
    assert game.phase == "technology_war" and game.current_player == 1
    assert JUSTICE_SYSTEM.id in loser.technologies
    response = SubmitTechnologyWar(
        (JUSTICE_SYSTEM.id,), BlueTokenLoss(0, (("agriculture", 3),)))
    assert response in game.legal_actions(1)
    assert action_from_data(action_to_data(response)) == response
    game.apply(1, response)
    assert loser.technologies["agriculture"].blue_tokens == 0
    assert JUSTICE_SYSTEM.id not in loser.technologies
    assert game.players[0].blue_bank >= 3
    assert game.last_war_result["science_transferred"] == 1
    assert (game.players[0].science, loser.science) == (
        science_before[0] + 1, science_before[1] - 1)
    assert game.current_player == 0 and game.phase == "political_action"


def test_technology_war_winner_replaces_lower_special_technology():
    game = ready_game("war_over_technology")
    game.players[0].technologies["warriors"].workers = 9
    winner = game.players[0]
    loser = game.players[1]
    winner.technologies[CODE_OF_LAWS.id] = TechnologyState(CODE_OF_LAWS)
    loser.technologies[JUSTICE_SYSTEM.id] = TechnologyState(JUSTICE_SYSTEM)
    technology_war_verdict(game)
    assert SubmitTechnologyWar((JUSTICE_SYSTEM.id,)) in game.legal_actions(0)
    blue_before = winner.blue_bank
    game.apply(0, SubmitTechnologyWar((JUSTICE_SYSTEM.id,)))
    assert CODE_OF_LAWS.id not in winner.technologies
    assert JUSTICE_SYSTEM.id in winner.technologies
    assert winner.blue_bank == blue_before + 3
    assert JUSTICE_SYSTEM.id not in loser.technologies


def test_technology_war_defender_win_chooses_then_returns_to_attacker_turn():
    game = ready_game("war_over_technology")
    game.players[0].technologies[CODE_OF_LAWS.id] = TechnologyState(CODE_OF_LAWS)
    game.players[1].technologies["warriors"].workers = 10
    technology_war_verdict(game)
    assert game.last_war_result["winner_id"] == 1
    assert game.current_player == 1 and game.phase == "technology_war"
    choice = SubmitTechnologyWar((CODE_OF_LAWS.id,))
    assert choice in game.legal_actions(1)
    game.apply(1, choice)
    assert CODE_OF_LAWS.id in game.players[1].technologies
    assert CODE_OF_LAWS.id not in game.players[0].technologies
    assert game.current_player == 0 and game.phase == "political_action"


def test_hybrid_war_reduces_both_happiness_until_verdict_and_steals_difference():
    game = ready_game("hybrid_war")
    for player in game.players:
        player.technologies[BREAD_AND_CIRCUSES.id] = TechnologyState(BREAD_AND_CIRCUSES, 1)
        player.yellow_bank = 16
    game.players[1].culture = 6
    assert [player.base_happiness for player in game.players] == [2, 2]
    war = next(action for action in game.legal_actions(0)
               if isinstance(action, DeclareWar))
    game.apply(0, war)
    assert [player.base_happiness for player in game.players] == [0, 0]
    assert [player.discontent_workers for player in game.players] == [1, 1]
    assert game.observation(1)["pending_wars"][0]["happiness_penalty"] == 2
    end_turn(game)
    assert [player.hybrid_war_happiness_penalty for player in game.players] == [2, 2]
    end_turn(game)
    assert game.last_war_result["winner_id"] == 0
    assert game.last_war_result["transfer_amount"] == 2
    assert [player.hybrid_war_happiness_penalty for player in game.players] == [0, 0]
    assert [player.base_happiness for player in game.players] == [2, 2]
    assert game.players[1].culture == 4


def test_hybrid_war_tie_restores_happiness_without_culture_transfer():
    game = ready_game("hybrid_war")
    game.players[1].technologies["warriors"].workers = 3
    game.players[1].culture = 8
    war = next(action for action in game.legal_actions(0)
               if isinstance(action, DeclareWar))
    game.apply(0, war)
    end_turn(game)
    end_turn(game)
    assert game.last_war_result["winner_id"] is None
    assert "transfer_amount" not in game.last_war_result
    assert game.players[1].culture == 8
    assert [player.hybrid_war_happiness_penalty for player in game.players] == [0, 0]


def test_hybrid_war_penalty_applies_before_happiness_cap():
    game = ready_game("hybrid_war")
    for player in game.players:
        player.technologies[BREAD_AND_CIRCUSES.id] = TechnologyState(BREAD_AND_CIRCUSES, 5)
    assert [player.base_happiness for player in game.players] == [8, 8]
    war = next(action for action in game.legal_actions(0)
               if isinstance(action, DeclareWar))
    game.apply(0, war)
    assert [player.base_happiness for player in game.players] == [8, 8]


def test_hybrid_war_declaration_undo_restores_both_happiness_states():
    match = TTAMatch(ready_game("hybrid_war"), [HumanAgent(), HumanAgent()])
    before = deepcopy(match.game.__dict__)
    war = next(action for action in match.game.legal_actions(0)
               if isinstance(action, DeclareWar))
    match.submit_human_action(0, war)
    assert [player.hybrid_war_happiness_penalty
            for player in match.game.players] == [2, 2]
    match.undo(0)
    assert match.game.__dict__ == before
