"""Token and population effects of successful attacks and territory wars."""

import pytest
from copy import deepcopy

from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.military.age_ii import AGE_II_MILITARY_INVENTORY
from tta.cards.military.age_iii import AGE_III_MILITARY_INVENTORY
from tta.cards.civil.age_i_technologies import MASONRY, PRINTING_PRESS
from tta.cards.civil.age_ii_technologies import SCIENTIFIC_METHOD
from tta.cards.civil.age_iii_technologies import COMPUTERS
from tta.cards.models import CivilKind
from tta.engine.actions import (
    BuildMilitaryUnit, ConcedeAggression, DeclareAggression, DeclareWar, EndTurn,
    SkipPoliticalAction, SubmitAttackChoice, action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.engine.player_board import TechnologyState


def card(card_id):
    return next(item for item, _ in (
        AGE_I_MILITARY_INVENTORY + AGE_II_MILITARY_INVENTORY
        + AGE_III_MILITARY_INVENTORY
    ) if item.id == card_id)


def ready_game(card_id):
    attack = card(card_id)
    options = {f"age_{('i', 'ii', 'iii')[attack.age - 1]}_military_cards":
               (attack,) * 8}
    game = TTAGame(2, seed=83, _preordered=True, **options)
    for _ in range(2):
        game.apply(game.current_player, EndTurn())
    for _ in range(2):
        actor = game.current_player
        game.apply(actor, SkipPoliticalAction())
        game.apply(actor, EndTurn())
    game.current_age = attack.age
    game.players[0].military_hand.append(game.military_decks[attack.age].pop(0))
    game.players[0].technologies["warriors"].workers = 3
    game.players[0].available_military_actions = 3
    return game


def concede(game):
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, DeclareAggression))
    game.apply(0, action)
    game.apply(1, ConcedeAggression())


def end_turn(game):
    actor = game.current_player
    if game.phase == "political_action":
        game.apply(actor, SkipPoliticalAction())
    game.apply(actor, EndTurn())
    while game.phase == "military_discard":
        game.apply(actor, game.legal_actions(actor)[0])


@pytest.mark.parametrize("card_id,limit", [
    ("plunder", 3), ("plunder_ii", 5), ("plunder_iii", 7),
])
def test_plunder_uses_attacker_selected_food_resource_split(card_id, limit):
    game = ready_game(card_id)
    victim = game.players[1]
    victim.technologies["agriculture"].blue_tokens = 5
    victim.technologies["bronze"].blue_tokens = 7
    before = (victim.food, victim.ore, game.players[0].food, game.players[0].ore)
    concede(game)
    assert game.phase == "attack_choice" and game.current_player == 0
    choice = SubmitAttackChoice("plunder", 1, limit - 1)
    assert choice in game.legal_actions(0)
    assert action_from_data(action_to_data(choice)) == choice
    before_illegal = deepcopy(game.__dict__)
    with pytest.raises(IllegalAction):
        game.apply(0, SubmitAttackChoice("plunder", limit + 1, 0))
    assert game.__dict__ == before_illegal
    game.apply(0, choice)
    assert game.phase == "civil_action"
    assert (victim.food, victim.ore) == (before[0] - 1, before[1] - limit + 1)
    assert (game.players[0].food, game.players[0].ore) == (
        before[2] + 1, before[3] + limit - 1)
    assert game.last_aggression_result["food_lost"] == 1
    assert game.last_aggression_result["resources_lost"] == limit - 1


def test_enslave_removes_idle_population_and_grants_food_resources():
    game = ready_game("enslave")
    victim = game.players[1]
    before = (victim.worker_pool, victim.yellow_bank,
              game.players[0].food, game.players[0].ore)
    concede(game)
    assert game.phase == "civil_action"
    assert (victim.worker_pool, victim.yellow_bank) == (before[0] - 1, before[1] + 1)
    assert (game.players[0].food, game.players[0].ore) == (before[2] + 2, before[3] + 2)
    assert game.last_aggression_result["population_lost"] == 1


def test_infiltrate_attacker_chooses_leader_and_scores_its_age():
    game = ready_game("infiltrate")
    victim = game.players[1]
    leader = next(key for key, instance in game.cards.items()
                  if instance.card.kind == CivilKind.LEADER
                  and instance.card.age == 2
                  and instance.card.id != "isabella_of_castile")
    victim.leader = leader
    victim.leader_card_id = game.cards[leader].card.id
    wonder = next(key for key, instance in game.cards.items()
                  if instance.card.kind == CivilKind.WONDER and instance.card.age == 1)
    victim.unfinished_wonder = wonder
    victim.unfinished_wonder_progress = 1
    victim.blue_bank -= 1
    before = game.players[0].culture
    concede(game)
    assert game.phase == "attack_choice" and game.current_player == 0
    choice = SubmitAttackChoice("infiltrate_leader", instance_id=leader)
    assert choice in game.legal_actions(0)
    assert SubmitAttackChoice("infiltrate_wonder", instance_id=wonder) in game.legal_actions(0)
    assert action_from_data(action_to_data(choice)) == choice
    snapshot = deepcopy(game.__dict__)
    with pytest.raises(IllegalAction):
        game.apply(0, SubmitAttackChoice("infiltrate_leader", instance_id=wonder))
    assert game.__dict__ == snapshot
    game.apply(0, choice)
    assert victim.leader is None and victim.unfinished_wonder == wonder
    assert leader in game.public_board.discarded_civil
    assert game.players[0].culture == before + 6
    assert game.last_aggression_result["culture_gained"] == 6
    assert game.phase == "civil_action"


def test_infiltrate_unfinished_wonder_returns_stage_tokens():
    game = ready_game("infiltrate")
    victim = game.players[1]
    wonder = next(key for key, instance in game.cards.items()
                  if instance.card.kind == CivilKind.WONDER and instance.card.age == 1)
    victim.unfinished_wonder = wonder
    victim.unfinished_wonder_progress = 2
    victim.blue_bank -= 2
    before = (victim.blue_bank, game.players[0].culture)
    concede(game)
    game.apply(0, SubmitAttackChoice("infiltrate_wonder", instance_id=wonder))
    assert victim.unfinished_wonder is None and victim.unfinished_wonder_progress == 0
    assert victim.blue_bank == before[0] + 2
    assert wonder in game.public_board.discarded_civil
    assert game.players[0].culture == before[1] + 3


def test_infiltrate_without_target_finishes_without_reward():
    game = ready_game("infiltrate")
    before = game.players[0].culture
    concede(game)
    assert game.phase == "civil_action"
    assert game.pending_attack_choice is None
    assert game.last_aggression_result["culture_gained"] == 0
    assert game.players[0].culture == before


def test_infiltrate_isabella_defender_selects_blue_tokens_to_return():
    game = ready_game("infiltrate")
    victim = game.players[1]
    leader = next(key for key, instance in game.cards.items()
                  if instance.card.id == "isabella_of_castile")
    victim.leader = leader
    victim.leader_card_id = "isabella_of_castile"
    victim.blue_bank = 0
    victim.technologies["agriculture"].blue_tokens = 2
    victim.technologies["bronze"].blue_tokens = 2
    concede(game)
    game.apply(0, SubmitAttackChoice("infiltrate_leader", instance_id=leader))
    assert game.phase == "attack_choice" and game.current_player == 1
    assert victim.leader == leader
    choices = game.legal_actions(1)
    assert len(choices) > 1
    choice = next(action for action in choices
                  if action.blue_loss.from_technologies == (("agriculture", 2),))
    assert action_from_data(action_to_data(choice)) == choice
    game.apply(1, choice)
    assert victim.leader is None
    assert victim.technologies["agriculture"].blue_tokens == 0
    assert victim.technologies["bronze"].blue_tokens == 2
    assert game.last_aggression_result["culture_gained"] == 3
    assert game.phase == "civil_action" and game.current_player == 0


def test_plunder_with_no_stored_goods_resolves_without_empty_choice():
    game = ready_game("plunder")
    game.players[1].technologies["agriculture"].blue_tokens = 0
    game.players[1].technologies["bronze"].blue_tokens = 0
    concede(game)
    assert game.phase == "civil_action"
    assert game.pending_attack_choice is None
    assert game.last_aggression_result["food_lost"] == 0


def test_enslave_defender_chooses_worker_when_no_idle_population():
    game = ready_game("enslave")
    victim = game.players[1]
    victim.worker_pool = 0
    before = victim.technologies["warriors"].workers
    concede(game)
    assert game.phase == "attack_choice" and game.current_player == 1
    choice = SubmitAttackChoice("lose_population", technology_id="warriors")
    assert choice in game.legal_actions(1)
    game.apply(1, choice)
    assert victim.technologies["warriors"].workers == before - 1
    assert game.phase == "civil_action" and game.current_player == 0


def test_occupy_takes_each_good_science_and_culture_separately():
    game = ready_game("occupy")
    victim = game.players[1]
    victim.technologies["agriculture"].blue_tokens = 4
    victim.technologies["bronze"].blue_tokens = 4
    victim.science = 2
    victim.culture = 5
    before = (victim.food, victim.ore, game.players[0].food,
              game.players[0].ore, game.players[0].science,
              game.players[0].culture)
    concede(game)
    assert game.phase == "civil_action"
    assert (victim.food, victim.ore, victim.science, victim.culture) == (
        before[0] - 3, before[1] - 3, 0, 2)
    assert (game.players[0].food, game.players[0].ore,
            game.players[0].science, game.players[0].culture) == (
        before[2] + 3, before[3] + 3, before[4] + 2, before[5] + 3)
    assert game.last_aggression_result["science_transferred"] == 2
    assert game.last_aggression_result["culture_transferred"] == 3


def test_territory_war_moves_yellow_bank_tokens_after_delayed_verdict():
    game = ready_game("war_over_territory")
    game.players[0].technologies["warriors"].workers = 7
    loser = game.players[1]
    winner = game.players[0]
    before = (winner.yellow_bank, loser.yellow_bank)
    war = next(action for action in game.legal_actions(0)
               if isinstance(action, DeclareWar))
    game.apply(0, war)
    assert (winner.yellow_bank, loser.yellow_bank) == before
    end_turn(game)
    end_turn(game)
    assert game.last_war_result["strength_difference"] == 6
    assert game.last_war_result["yellow_tokens_transferred"] == 2
    assert (winner.yellow_bank, loser.yellow_bank) == (before[0] + 2, before[1] - 2)


def test_territory_war_cannot_take_more_yellow_tokens_than_loser_has():
    game = ready_game("war_over_territory")
    game.players[0].technologies["warriors"].workers = 7
    game.players[1].yellow_bank = 1
    war = next(action for action in game.legal_actions(0)
               if isinstance(action, DeclareWar))
    game.apply(0, war)
    end_turn(game)
    end_turn(game)
    assert game.last_war_result["yellow_tokens_transferred"] == 1
    assert game.players[1].yellow_bank == 0


def test_age_i_raid_destroys_one_eligible_urban_building():
    game = ready_game("raid")
    victim = game.players[1]
    victim.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, 1)
    victim.technologies[MASONRY.id] = TechnologyState(MASONRY, 0)
    assert victim.effective_build_cost(PRINTING_PRESS) == 2
    before_pool = victim.worker_pool
    before_ore = game.players[0].ore
    concede(game)
    assert game.phase == "attack_choice"
    choice = SubmitAttackChoice("raid_target", technology_id=PRINTING_PRESS.id)
    assert choice in game.legal_actions(0)
    game.apply(0, choice)
    assert victim.technologies[PRINTING_PRESS.id].workers == 0
    assert victim.worker_pool == before_pool + 1
    assert game.players[0].ore == before_ore + 2  # Printed cost 3, rounded up.
    assert game.last_aggression_result["destroyed_buildings"] == [PRINTING_PRESS.id]
    assert game.phase == "civil_action"


def test_age_ii_raid_limits_second_building_to_age_i_or_older():
    game = ready_game("raid_ii")
    victim = game.players[1]
    victim.technologies[SCIENTIFIC_METHOD.id] = TechnologyState(SCIENTIFIC_METHOD, 2)
    victim.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, 1)
    game.players[0].blue_bank = 15
    concede(game)
    first = SubmitAttackChoice("raid_target", technology_id=SCIENTIFIC_METHOD.id)
    assert first in game.legal_actions(0)
    game.apply(0, first)
    assert game.observation(0)["pending_attack_choice"]["raid_step"] == 2
    assert first not in game.legal_actions(0)
    second = SubmitAttackChoice("raid_target", technology_id=PRINTING_PRESS.id)
    assert second in game.legal_actions(0)
    game.apply(0, second)
    assert game.last_aggression_result["raid_resource_award"] == 6  # (8+3)/2 rounded up.
    assert game.last_aggression_result["resources_gained"] == 6
    assert victim.technologies[SCIENTIFIC_METHOD.id].workers == 1


def test_age_iii_raid_can_destroy_same_old_card_twice():
    game = ready_game("raid_iii")
    victim = game.players[1]
    victim.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, 2)
    game.players[0].blue_bank = 15
    concede(game)
    choice = SubmitAttackChoice("raid_target", technology_id=PRINTING_PRESS.id)
    game.apply(0, choice)
    assert choice in game.legal_actions(0)
    game.apply(0, choice)
    assert victim.technologies[PRINTING_PRESS.id].workers == 0
    assert game.last_aggression_result["raid_resource_award"] == 3
    assert game.last_aggression_result["destroyed_buildings"] == [
        PRINTING_PRESS.id, PRINTING_PRESS.id,
    ]


def test_age_iii_raid_second_target_cannot_be_age_iii_and_stop_ends_choice():
    game = ready_game("raid_iii")
    victim = game.players[1]
    victim.technologies[COMPUTERS.id] = TechnologyState(COMPUTERS, 2)
    concede(game)
    first = SubmitAttackChoice("raid_target", technology_id=COMPUTERS.id)
    game.apply(0, first)
    assert first not in game.legal_actions(0)
    stop = SubmitAttackChoice("raid_stop")
    assert stop in game.legal_actions(0)
    game.apply(0, stop)
    assert game.phase == "civil_action"
    assert victim.technologies[COMPUTERS.id].workers == 1
    assert game.last_aggression_result["raid_resource_award"] == 6


def test_raid_without_eligible_urban_building_finishes_immediately():
    game = ready_game("raid")
    victim = game.players[1]
    victim.technologies["philosophy"].workers = 0
    concede(game)
    assert game.phase == "civil_action"
    assert game.last_aggression_result["destroyed_buildings"] == []
    assert game.last_aggression_result["resources_gained"] == 0


def test_raid_choice_replays_with_building_destruction():
    cards = (card("raid"), card("legion"), card("military_bonus_i"),
             card("barbarians"))
    game = TTAGame(2, age_i_military_cards=cards, seed=31, _preordered=True)
    game.apply(0, EndTurn())
    game.apply(1, EndTurn())
    game.apply(0, SkipPoliticalAction())
    recruit = next(action for action in game.legal_actions(0)
                   if isinstance(action, BuildMilitaryUnit))
    game.apply(0, recruit)
    game.apply(0, EndTurn())
    game.apply(1, SkipPoliticalAction())
    game.apply(1, EndTurn())
    attack = next(action for action in game.legal_actions(0)
                  if isinstance(action, DeclareAggression))
    game.apply(0, attack)
    game.apply(1, ConcedeAggression())
    game.apply(0, SubmitAttackChoice("raid_target", technology_id="philosophy"))
    assert game.players[1].technologies["philosophy"].workers == 0
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
