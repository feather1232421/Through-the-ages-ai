from phase_helpers import finish_turn, enter_action_phase
"""Leader effects: construction resources, removal rewards, and fixed strength."""

from copy import deepcopy
from random import Random

import pytest

from tta.cards.civil.age_a_mix import LEADER_POOL, WONDER_POOL, select_age_a
from tta.cards.civil.age_iii_mix import WONDER_POOL as AGE_III_WONDERS
from tta.cards.civil.age_iii_mix import LEADER_POOL as AGE_III_LEADERS
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.military.age_ii import AGE_II_MILITARY_INVENTORY
from tta.cards.civil.age_i_technologies import ALCHEMY, BREAD_AND_CIRCUSES, DRAMA, IRON, IRRIGATION, MASONRY, PRINTING_PRESS, THEOLOGY
from tta.cards.civil.age_i_technologies import KNIGHTS
from tta.cards.civil.age_ii_technologies import CANNON, COAL, OPERA, RIFLEMEN, SCIENTIFIC_METHOD, SELECTIVE_BREEDING, TEAM_SPORTS
from tta.cards.civil.age_iii_technologies import AIR_FORCES, COMPUTERS, ENGINEERING, MECHANIZED_AGRICULTURE, MOVIES, MULTIMEDIA, OIL, PROFESSIONAL_SPORTS
from tta.cards.civil.age_i_mix import LEADER_POOL as AGE_I_LEADERS, select_age_i
from tta.cards.civil.age_ii_mix import LEADER_POOL as AGE_II_LEADERS, select_age_ii
from tta.cards.civil.display import civil_card_display, implementation_status
from tta.cards.models import CardInstance, CivilCard, CivilKind, TechnologyKind
from tta.engine.actions import (
    Build, BuildMilitaryUnit, RecruitWithBarbarossa, BuildWonder, ChangeGovernment, ChooseChurchillBenefit, DevelopTechnology, EndTurn, PlayBuildActionCard,
    PlayLeader, ReturnBlueTokens, ChooseSaladinBonus, PlayUpgradeActionCard, PlayWonderActionCard, SkipPoliticalAction, HoldOlympics, SkipOlympics, PeekFlemingHand, SkipFlemingPeek, DeclareAggression, DeclareWar, TakeCard, Upgrade, UseCatherineAbility,
    action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.engine.player_board import BlueTokenLoss, BoardRuleError, PlayerBoard, TechnologyState, TokenPayment

# Test safety budget for advancing to natural leader expiry, not a rule limit.
MAX_LEADER_EXPIRY_TURNS = 200


def test_churchill_choice_is_free_once_and_military_science_is_restricted():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.appoint_leader("churchill-test", "winston_churchill")
    player.available_civil_actions = 0
    player.choose_churchill_benefit("military")
    assert player.temporary_military_science == 3
    assert player.temporary_military_resources == 3
    assert player.available_civil_actions == 0
    with pytest.raises(BoardRuleError):
        player.choose_churchill_benefit("culture")
    player.science = KNIGHTS.research_cost - 3
    assert not player.can_afford_research(ALCHEMY, ALCHEMY.research_cost)
    assert player.can_afford_research(KNIGHTS, KNIGHTS.research_cost)
    player.available_civil_actions = 1
    player.research_technology(KNIGHTS)
    assert player.temporary_military_science == max(0, 3 - KNIGHTS.research_cost)
    assert player.science == 0
    player.start_leader_turn()
    assert not player.churchill_used_this_turn
    player.choose_churchill_benefit("culture")
    assert player.culture == 3
    assert player.temporary_military_science == max(0, 3 - KNIGHTS.research_cost)


def test_churchill_legal_choice_spends_military_ore_and_clears_unused_bonuses():
    game = TTAGame(2, seed=267)
    game.phase = "civil_action"
    player = game.players[0]
    player.available_civil_actions = player.base_civil_actions
    player.available_military_actions = player.base_military_actions
    player.appoint_leader("churchill-test", "winston_churchill")
    player.science = KNIGHTS.research_cost - 3
    game.cards["churchill-knights"] = CardInstance(
        "churchill-knights", CivilCard(KNIGHTS.id, KNIGHTS.name_en, CivilKind.TECHNOLOGY,
                                       age=KNIGHTS.age, technology_kind=KNIGHTS.kind))
    player.civil_hand.append("churchill-knights")
    choices = {ChooseChurchillBenefit("culture"), ChooseChurchillBenefit("military")}
    assert choices <= set(game.legal_actions(0))
    assert DevelopTechnology(KNIGHTS.id) not in game.legal_actions(0)
    assert action_from_data(action_to_data(ChooseChurchillBenefit("military"))) == ChooseChurchillBenefit("military")
    game.apply(0, ChooseChurchillBenefit("military"))
    assert not choices.intersection(game.legal_actions(0))
    assert DevelopTechnology(KNIGHTS.id) in game.legal_actions(0)
    game.apply(0, DevelopTechnology(KNIGHTS.id))
    assert player.science == 0
    assert player.temporary_military_science == 0
    build = next(action for action in game.legal_actions(0)
                 if isinstance(action, BuildMilitaryUnit) and action.technology_id == "warriors")
    game.apply(0, build)
    assert player.temporary_military_resources == 1
    assert player.temporary_military_science == 0
    finish_turn(game, 0)
    assert player.temporary_military_resources == 0
    assert player.temporary_military_science == 0



def test_gandhi_culture_bonus_and_military_rules():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    before = player.base_culture_production
    player.appoint_leader("gandhi-test", "mahatma_gandhi")
    assert player.base_culture_production == before + 2
    player.lose_leader()
    assert player.base_culture_production == before

    card = next(card for card in AGE_III_LEADERS if card.id == "mahatma_gandhi")
    assert implementation_status(card) == "implemented"
    rules = civil_card_display(card).rules_zh
    assert "侵略" in rules and "战争" in rules and "3" in rules
    assert "待军事系统接入" not in rules


def test_bill_gates_adds_ore_for_each_lab_worker_by_card_level():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[ALCHEMY.id] = TechnologyState(ALCHEMY, workers=1)
    player.technologies[SCIENTIFIC_METHOD.id] = TechnologyState(SCIENTIFIC_METHOD, workers=2)
    player.technologies[COMPUTERS.id] = TechnologyState(COMPUTERS, workers=1)
    baseline = player.base_ore_production
    player.appoint_leader("gates-test", "bill_gates")
    assert player.bill_gates_lab_ore_production == 8  # A=0; I +1; II +2 each; III +3.
    assert player.base_ore_production == baseline + 8
    player.technologies[COMPUTERS.id].workers = 0
    assert player.bill_gates_lab_ore_production == 5
    player.lose_leader()
    assert player.bill_gates_lab_ore_production == 0
    assert player.base_ore_production == baseline


def test_bill_gates_scores_only_his_extra_lab_ore_on_removal_or_game_end():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[SCIENTIFIC_METHOD.id] = TechnologyState(SCIENTIFIC_METHOD, workers=2)
    player.technologies[COAL.id] = TechnologyState(COAL, workers=3)
    player.appoint_leader("gates-test", "bill_gates")
    assert player.base_ore_production > 4  # Ordinary mine production is not scored.
    player.lose_leader()
    assert player.culture == 4
    player.lose_leader()
    assert player.culture == 4

    game = TTAGame(2, seed=266)
    game.phase = "civil_action"
    game.final_turns_remaining = 1
    ending = game.players[0]
    ending.available_civil_actions = ending.base_civil_actions
    ending.technologies[SCIENTIFIC_METHOD.id] = TechnologyState(SCIENTIFIC_METHOD, workers=2)
    ending.appoint_leader("gates-end-test", "bill_gates")
    game._complete_ordinary_turn(0)
    assert game.phase == "game_over"
    assert ending.culture == 4
    assert ending.leader_card_id == "bill_gates"


def test_sid_meier_changes_each_lab_worker_and_internet_completion_score():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    for card in (ALCHEMY, SCIENTIFIC_METHOD, COMPUTERS):
        player.technologies[card.id] = TechnologyState(card, workers=1)
    assert player.base_science_production == 11
    assert player.base_culture_production == 0
    player.appoint_leader("sid-test", "sid_meier")
    assert player.base_science_production == 7  # Philosophy 0, Alchemy 1, Method 2, Computers 4.
    assert player.base_culture_production == 6  # 0 + 1 + 2 + 3 per lab worker.
    player.wonder_card_ids["internet-test"] = "internet"
    player.complete_wonder("internet-test")
    assert player.culture == 13  # Adjusted lab science 7 + lab culture 6.
    player.technologies[COMPUTERS.id].workers = 0
    assert player.base_science_production == 3
    assert player.base_culture_production == 3
    player.lose_leader()
    assert player.base_science_production == 6
    assert player.base_culture_production == 0
    assert player.culture == 13  # Wonder's immediate score is not retroactively changed.


def test_curie_uses_highest_occupied_mine_and_lab_once():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[IRON.id] = TechnologyState(IRON, workers=2)
    player.technologies[ALCHEMY.id] = TechnologyState(ALCHEMY, workers=2)
    player.technologies[OIL.id] = TechnologyState(OIL)  # Empty III mine does not count.
    player.technologies[COMPUTERS.id] = TechnologyState(COMPUTERS)  # Nor an empty lab.
    science, strength, culture = (
        player.base_science_production, player.base_strength, player.base_culture_production)
    player.appoint_leader("curie-test", "marie_curie_sklodowska")
    assert player.base_science_production == science + 1
    assert player.base_strength == strength + 1
    assert player.base_culture_production == culture + 1

    player.technologies[COAL.id] = TechnologyState(COAL, workers=2)
    assert player.base_science_production == science + 2
    assert player.base_strength == strength + 1
    assert player.base_culture_production == culture + 2
    player.technologies[COMPUTERS.id].workers = 1
    assert player.base_science_production == science + 2 + 1 * COMPUTERS.science_production
    assert player.base_strength == strength + 3
    assert player.base_culture_production == culture + 3
    player.technologies[COMPUTERS.id].workers = 0
    player.technologies[COAL.id].workers = 0
    player.lose_leader()
    assert player.base_science_production == science
    assert player.base_strength == strength
    assert player.base_culture_production == culture


def test_curie_lab_strength_counts_as_urban_output_for_internet():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[SCIENTIFIC_METHOD.id] = TechnologyState(SCIENTIFIC_METHOD, workers=2)
    player.appoint_leader("curie-test", "marie_curie_sklodowska")
    assert player.base_strength == 3  # Initial warrior plus one lab-age bonus of two.
    assert player.base_culture_production == 2
    player.wonder_card_ids["internet-test"] = "internet"
    player.complete_wonder("internet-test")
    assert player.culture == 1 + 2 * SCIENTIFIC_METHOD.science_production + 2


def test_einstein_uses_highest_occupied_lab_or_library_once_and_scores_research():
    from tta.cards.civil.age_i_technologies import MONARCHY

    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.science = 100
    player.technologies[ALCHEMY.id] = TechnologyState(ALCHEMY, workers=2)
    player.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, workers=1)
    player.technologies[MULTIMEDIA.id] = TechnologyState(MULTIMEDIA)  # Empty III card does not count.
    before_science_rate = player.base_science_production
    player.appoint_leader("einstein-test", "albert_einstein")
    assert player.base_science_production == before_science_rate + 1
    player.technologies[MULTIMEDIA.id].workers = 1
    assert player.base_science_production == before_science_rate + MULTIMEDIA.science_production + 3
    player.technologies[MULTIMEDIA.id].workers = 0
    player.research_technology(IRRIGATION)
    assert player.culture == 3
    with pytest.raises(BoardRuleError):
        player.research_technology(IRRIGATION)
    assert player.culture == 3
    player.change_government(MONARCHY, revolution=False)
    assert player.culture == 6
    player.lose_leader()
    assert player.base_science_production == before_science_rate
    player.research_technology(IRON)
    assert player.culture == 6


def test_chaplin_doubles_only_one_highest_theater_worker_and_scores_wonders():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[DRAMA.id] = TechnologyState(DRAMA, workers=2)
    player.technologies[OPERA.id] = TechnologyState(OPERA, workers=2)
    player.technologies[MOVIES.id] = TechnologyState(MOVIES)
    printed_culture = 2 * DRAMA.culture_production + 2 * OPERA.culture_production
    player.appoint_leader("chaplin-test", "charlie_chaplin")
    assert player.base_happiness == 2 + 2 * DRAMA.happiness + 2 * OPERA.happiness
    assert player.chaplin_theater_culture_production == OPERA.culture_production
    assert player.base_culture_production == printed_culture + OPERA.culture_production
    player.wonder_card_ids["hollywood-test"] = "hollywood"
    player.complete_wonder("hollywood-test")
    assert player.culture == 2 * (printed_culture + OPERA.culture_production)
    culture_after_hollywood = player.culture
    player.wonder_card_ids["internet-test"] = "internet"
    player.complete_wonder("internet-test")
    assert player.culture == culture_after_hollywood + 1 + printed_culture + OPERA.culture_production
    player.technologies[MOVIES.id].workers = 1
    assert player.chaplin_theater_culture_production == MOVIES.culture_production
    player.technologies[MOVIES.id].workers = 0
    player.technologies[OPERA.id].workers = 0
    assert player.chaplin_theater_culture_production == DRAMA.culture_production
    player.lose_leader()
    assert player.chaplin_theater_culture_production == 0


def test_st_peters_basilica_adds_one_to_chaplin_card_not_per_smile():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.appoint_leader("chaplin-test", "charlie_chaplin")
    assert player.base_happiness == 2
    player.wonder_card_ids["basilica-test"] = "st_peters_basilica"
    player.complete_wonder("basilica-test")
    assert player._effective_source_happiness(player._happiness_sources()[1]) == 3
    assert player.base_happiness == 4  # Chaplin 2+1, plus Basilica's own 1.
    player.lose_leader()
    assert player.base_happiness == 1


def test_dietrich_bonuses_follow_workers_on_highest_occupied_theater():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[OPERA.id] = TechnologyState(OPERA, workers=3)
    player.appoint_leader("dietrich-test", "marlene_dietrich")
    assert player.base_culture_production == 3 * (OPERA.culture_production + 1)
    assert player.base_happiness == 3 * (OPERA.happiness + 1)

    player.technologies[MOVIES.id] = TechnologyState(MOVIES)
    assert player.base_culture_production == 12  # Empty Movies does not displace Opera.
    assert player.base_happiness == 6
    player.technologies[OPERA.id].workers -= 1
    player.technologies[MOVIES.id].workers += 1
    assert player.base_culture_production == 2 * OPERA.culture_production + MOVIES.culture_production + 1
    assert player.base_happiness == 2 * OPERA.happiness + MOVIES.happiness + 1

    player.wonder_card_ids["basilica-test"] = "st_peters_basilica"
    player.complete_wonder("basilica-test")
    assert player.base_happiness == 2 * (OPERA.happiness + 1) + (MOVIES.happiness + 2) + 1
    player.lose_leader()
    assert player.base_culture_production == 2 * OPERA.culture_production + MOVIES.culture_production + 2
    assert player.base_happiness == 2 * (OPERA.happiness + 1) + (MOVIES.happiness + 1) + 1


def test_dietrich_theater_culture_counts_for_hollywood_and_internet():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[OPERA.id] = TechnologyState(OPERA, workers=2)
    player.technologies[MOVIES.id] = TechnologyState(MOVIES, workers=1)
    player.appoint_leader("dietrich-test", "marlene_dietrich")
    theater_culture = 2 * OPERA.culture_production + MOVIES.culture_production + 1
    player.wonder_card_ids["hollywood-test"] = "hollywood"
    player.complete_wonder("hollywood-test")
    assert player.culture == 2 * theater_culture
    player.wonder_card_ids["internet-test"] = "internet"
    player.complete_wonder("internet-test")
    assert player.culture == 3 * theater_culture + 1  # Starting philosophy produces one science.

    card = next(card for card in AGE_III_LEADERS if card.id == "marlene_dietrich")
    assert implementation_status(card) == "implemented"
    rules = civil_card_display(card).rules_zh
    assert "阵型" in rules and "殖民时也适用" in rules


def test_jobs_happiness_uses_only_one_worker_on_highest_occupied_lab():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[ALCHEMY.id] = TechnologyState(ALCHEMY, workers=3)
    player.technologies[COMPUTERS.id] = TechnologyState(COMPUTERS)
    player.appoint_leader("jobs-test", "steve_jobs")
    assert player.base_happiness == 1  # Three Alchemy workers do not triple it.
    player.technologies[COMPUTERS.id].workers = 1
    assert player.base_happiness == 3
    player.technologies[COMPUTERS.id].workers = 0
    assert player.base_happiness == 1
    player.lose_leader()
    assert player.base_happiness == 0


def test_jobs_research_exchange_is_optional_and_payable():
    from tta.cards.civil.age_i_technologies import MONARCHY

    game = TTAGame(2, seed=290)
    game.phase = "civil_action"
    player = game.players[0]
    player.available_civil_actions = player.base_civil_actions
    player.science = 100
    player.technologies["bronze"].blue_tokens = 2
    player.appoint_leader("jobs-test", "steve_jobs")
    for card in (IRON, IRRIGATION, MONARCHY):
        instance_id = f"jobs-{card.id}"
        game.cards[instance_id] = CardInstance(
            instance_id, CivilCard(card.id, card.name_en, CivilKind.TECHNOLOGY,
                                   age=card.age, technology_kind=card.kind))
        player.civil_hand.append(instance_id)

    assert {DevelopTechnology(IRON.id), DevelopTechnology(IRON.id, use_jobs=True)} <= set(game.legal_actions(0))
    before_ore = player.ore
    game.apply(0, DevelopTechnology(IRON.id, use_jobs=True))
    assert player.ore == before_ore - 1
    assert player.culture == 4
    assert {DevelopTechnology(IRRIGATION.id), DevelopTechnology(IRRIGATION.id, use_jobs=True)} <= set(game.legal_actions(0))
    game.apply(0, DevelopTechnology(IRRIGATION.id))
    assert player.culture == 4  # The next research did not force the exchange.

    player.available_civil_actions = player.base_civil_actions
    assert ChangeGovernment(MONARCHY.id, use_jobs=True) in game.legal_actions(0)
    game.apply(0, ChangeGovernment(MONARCHY.id, use_jobs=True))
    assert player.culture == 8
    assert player.ore == before_ore - 2
    assert game.action_history[-1]["use_jobs"] is True
    assert action_from_data(action_to_data(ChangeGovernment(MONARCHY.id, use_jobs=True))) == ChangeGovernment(MONARCHY.id, use_jobs=True)

    instance_id = "jobs-alchemy"
    game.cards[instance_id] = CardInstance(
        instance_id, CivilCard(ALCHEMY.id, ALCHEMY.name_en, CivilKind.TECHNOLOGY,
                               age=ALCHEMY.age, technology_kind=ALCHEMY.kind))
    player.civil_hand.append(instance_id)
    assert DevelopTechnology(ALCHEMY.id, use_jobs=True) not in game.legal_actions(0)
    assert DevelopTechnology(ALCHEMY.id) in game.legal_actions(0)

    card = next(card for card in AGE_III_LEADERS if card.id == "steve_jobs")
    assert implementation_status(card) == "implemented"
    assert "可选择" in civil_card_display(card).rules_zh


def test_jobs_exchange_works_with_breakthrough_and_invalid_payment_is_atomic():
    from tta.engine.actions import PlayTechnologyActionCard

    game = TTAGame(2, seed=291)
    game.phase = "civil_action"
    player = game.players[0]
    player.available_civil_actions = player.base_civil_actions
    player.science = 100
    player.technologies["bronze"].blue_tokens = 1
    player.appoint_leader("jobs-test", "steve_jobs")
    for instance_id, card in (
        ("jobs-irrigation", CivilCard(IRRIGATION.id, IRRIGATION.name_en,
                                       CivilKind.TECHNOLOGY, age=IRRIGATION.age,
                                       technology_kind=IRRIGATION.kind)),
        ("jobs-breakthrough", CivilCard("breakthrough", "Breakthrough", CivilKind.ACTION, age=1)),
    ):
        game.cards[instance_id] = CardInstance(instance_id, card)
        player.civil_hand.append(instance_id)
    actions = [action for action in game.legal_actions(0)
               if isinstance(action, PlayTechnologyActionCard)
               and action.card_id == "breakthrough" and action.technology_id == IRRIGATION.id]
    assert {action.use_jobs for action in actions} == {False, True}
    chosen = next(action for action in actions if action.use_jobs)
    assert action_from_data(action_to_data(chosen)) == chosen
    game.apply(0, chosen)
    assert player.culture == 4
    assert player.ore == 0

    board = PlayerBoard.initial(0, turn_order=0)
    board.available_civil_actions = board.base_civil_actions
    board.science = 100
    board.appoint_leader("jobs-test", "steve_jobs")
    before = deepcopy(board)
    with pytest.raises(BoardRuleError):
        board.research_technology(IRRIGATION, use_jobs=True)
    assert board == before


def test_mandela_white_point_replacement_and_excess_happiness_cap():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[OPERA.id] = TechnologyState(OPERA, workers=5)
    player.yellow_bank = 16  # Two empty yellow slots require one happiness.
    player.appoint_leader("mandela-test", "nelson_mandela")
    assert player.base_civil_actions == 5
    assert player.available_civil_actions == 4  # Spend one white, gain one new white.
    assert player.base_culture_production == 2 + 5 * OPERA.culture_production
    assert player.base_happiness == 5
    assert player.required_happiness == 1
    player.on_turn_end(among_strongest=False)
    assert player.culture == 4
    player.technologies[OPERA.id].workers = 10
    assert player.base_happiness == 8  # Printed happiness beyond eight is capped.
    player.on_turn_end(among_strongest=False)
    assert player.culture == 11  # Seven excess faces, never nine.
    player.available_civil_actions = player.base_civil_actions
    player.appoint_leader("moses-test", "moses")
    assert player.base_civil_actions == 4
    assert player.available_civil_actions == 4  # Lose bonus white; normal refund applies.
    player.on_turn_end(among_strongest=False)
    assert player.culture == 11
    player.available_civil_actions = player.base_civil_actions
    player.appoint_leader("mandela-again", "nelson_mandela")
    assert player.available_civil_actions == 5  # Gain bonus white plus normal refund.
    player.lose_leader()
    assert player.base_civil_actions == 4
    assert player.available_civil_actions == 4


def test_mandela_row_surcharge_uses_current_discontent_and_card_badges():
    game = TTAGame(2, seed=292)
    game.phase = "civil_action"
    card = next(card for card in AGE_III_LEADERS if card.id == "nelson_mandela")
    instance_id = "mandela-row-test"
    game.cards[instance_id] = CardInstance(instance_id, card)
    game.public_board.civil_row[0] = instance_id
    player = game.players[0]
    player.available_civil_actions = 4
    assert player.discontent_workers == 0
    assert game._take_card_cost(0, 0) == 4
    assert TakeCard(0) in game.legal_actions(0)
    face = game.observation(0)["civil_row"][0]
    assert face["civil_actions"] == 1
    assert {"kind": "culture", "value": 2} in face["effect_badges"]
    assert face["implementation_status"] == "implemented"
    player.available_civil_actions = 3
    assert TakeCard(0) not in game.legal_actions(0)
    player.yellow_bank = 12
    assert player.discontent_workers == 2
    assert game._take_card_cost(0, 0) == 1
    assert TakeCard(0) in game.legal_actions(0)
    player.wonder_card_ids["forbidden-test"] = "forbidden_city"
    player.completed_wonders.append("forbidden-test")
    assert player.discontent_workers == 0  # Ignored workers are not discontent.
    assert game._take_card_cost(0, 0) == 4
    player.completed_wonders.remove("forbidden-test")
    game.apply(0, TakeCard(0))
    assert player.available_civil_actions == 2

    rules = civil_card_display(card).rules_zh
    assert "额外支付3" in rules and "上限8" in rules


def test_coubertin_each_arena_worker_adds_two_culture_and_counts_for_internet():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[BREAD_AND_CIRCUSES.id] = TechnologyState(BREAD_AND_CIRCUSES, workers=2)
    player.technologies[TEAM_SPORTS.id] = TechnologyState(TEAM_SPORTS, workers=1)
    player.technologies[PROFESSIONAL_SPORTS.id] = TechnologyState(PROFESSIONAL_SPORTS)
    before = player.base_culture_production
    player.appoint_leader("coubertin-test", "pierre_de_coubertin")
    assert player.base_culture_production == before + 6
    player.technologies[PROFESSIONAL_SPORTS.id].workers = 2
    assert player.base_culture_production == before + 10  # All arena workers, not only the top card.
    player.technologies[TEAM_SPORTS.id].workers = 0
    assert player.base_culture_production == before + 8

    without_leader = deepcopy(player)
    without_leader.lose_leader()
    player.wonder_card_ids["internet-test"] = "internet"
    without_leader.wonder_card_ids["internet-test"] = "internet"
    player.complete_wonder("internet-test")
    without_leader.complete_wonder("internet-test")
    assert player.culture == without_leader.culture + 8
    player.lose_leader()
    assert player.base_culture_production == before

    card = next(card for card in AGE_III_LEADERS if card.id == "pierre_de_coubertin")
    rules = civil_card_display(card).rules_zh
    assert implementation_status(card) == "implemented"
    assert "🏟️" in rules and "奥林匹克" in rules and "8" in rules


def test_coubertin_olympics_is_optional_before_politics_once_per_game():
    game = TTAGame(2, seed=620)
    while game.phase == "opening":
        game.apply(game.current_player, EndTurn())
    owner = game.current_player
    coubertin = next(card for card in AGE_III_LEADERS if card.id == "pierre_de_coubertin")
    game.cards["coubertin-test"] = CardInstance("coubertin-test", coubertin)
    game.players[owner].appoint_leader("coubertin-test", coubertin.id)
    game._start_pre_political_phase()
    assert set(game.legal_actions(owner)) == {HoldOlympics(), SkipOlympics()}
    assert action_from_data(action_to_data(HoldOlympics())) == HoldOlympics()
    assert action_from_data(action_to_data(SkipOlympics())) == SkipOlympics()
    game.apply(owner, SkipOlympics())
    assert game.phase == "political_action"
    assert game.political_actions_used == 0
    assert not game.olympics_used_this_game
    game.apply(owner, SkipPoliticalAction())
    game.apply(owner, EndTurn())
    other = game.current_player
    game.apply(other, SkipPoliticalAction())
    game.apply(other, EndTurn())
    assert game.current_player == owner and game.phase == "olympics_decision"
    before = game.players[owner].culture
    game.apply(owner, HoldOlympics())
    assert game.players[owner].culture == before + 8
    assert game.phase == "political_action" and game.political_actions_used == 0
    assert game.observation(other)["olympics_active_player_id"] == owner
    assert game.olympics_used_this_game
    game.apply(owner, SkipPoliticalAction())
    game.apply(owner, EndTurn())
    game.apply(other, SkipPoliticalAction())
    game.apply(other, EndTurn())
    assert game.current_player == owner
    assert game.phase == "political_action"
    assert game.olympics_active_player_id is None
    assert HoldOlympics() not in game.legal_actions(owner)


@pytest.mark.parametrize("attack_type,starting_culture,expected_loss", [
    ("aggression", 12, 8), ("war", 5, 5),
])
def test_coubertin_olympics_penalizes_attack_declaration_only_while_active(
        attack_type, starting_culture, expected_loss):
    game = TTAGame(2, seed=621)
    while game.phase == "opening":
        game.apply(game.current_player, EndTurn())
    owner = game.current_player
    attacker = 1 - owner
    coubertin = next(card for card in AGE_III_LEADERS if card.id == "pierre_de_coubertin")
    game.cards["coubertin-attack-test"] = CardInstance("coubertin-attack-test", coubertin)
    game.players[owner].appoint_leader("coubertin-attack-test", coubertin.id)
    game._start_pre_political_phase()
    game.apply(owner, HoldOlympics())
    game.apply(owner, SkipPoliticalAction())
    game.apply(owner, EndTurn())
    assert game.current_player == attacker and game.olympics_active_player_id == owner
    inventory = (AGE_I_MILITARY_INVENTORY if attack_type == "aggression"
                 else AGE_II_MILITARY_INVENTORY)
    card_id = "plunder" if attack_type == "aggression" else "war_over_territory"
    card = next(card for card, _ in inventory if card.id == card_id)
    key = "olympics-attack-test"
    game.military_draw_cards[key] = card
    game.players[attacker].military_hand.append(key)
    game.players[attacker].available_military_actions = 6
    game.players[attacker].culture = starting_culture
    game.players[attacker].technologies["warriors"].workers = 3
    action_class = DeclareAggression if attack_type == "aggression" else DeclareWar
    action = next(a for a in game.legal_actions(attacker)
                  if isinstance(a, action_class) and a.instance_id == key)
    game.apply(attacker, action)
    assert game.players[attacker].culture == starting_culture - expected_loss
    assert game.action_history[-1]["olympics_culture_loss"] == expected_loss
    assert f"奥运会失去{expected_loss}文化" in game.observation(owner)["action_log"][-1]["label"]


def test_coubertin_olympics_choice_can_be_undone_before_information_changes():
    from tta.agents.human import HumanAgent
    from tta.match.session import TTAMatch

    game = TTAGame(2, seed=622)
    while game.phase == "opening":
        game.apply(game.current_player, EndTurn())
    owner = game.current_player
    coubertin = next(card for card in AGE_III_LEADERS if card.id == "pierre_de_coubertin")
    game.cards["coubertin-undo-test"] = CardInstance("coubertin-undo-test", coubertin)
    game.players[owner].appoint_leader("coubertin-undo-test", coubertin.id)
    game._start_pre_political_phase()
    match = TTAMatch(game, [HumanAgent(), HumanAgent()])
    before = match.game.observation(owner)
    match.submit_human_action(owner, HoldOlympics())
    assert match.can_undo(owner)
    match.undo(owner)
    assert match.game.observation(owner) == before
    assert HoldOlympics() in match.game.legal_actions(owner)


def fleming_political_game(player_count: int) -> tuple[TTAGame, int]:
    game = TTAGame(player_count, seed=623)
    while game.phase == "opening":
        game.apply(game.current_player, EndTurn())
    owner = game.current_player
    card = next(card for card in AGE_III_LEADERS if card.id == "ian_fleming")
    game.cards["fleming-test"] = CardInstance("fleming-test", card)
    game.players[owner].appoint_leader("fleming-test", card.id)
    game._start_pre_political_phase()
    return game, owner


def finish_simple_turn(game: TTAGame) -> None:
    seat = game.current_player
    if game.phase == "fleming_peek":
        game.apply(seat, SkipFlemingPeek())
    if game.phase == "political_action":
        game.apply(seat, SkipPoliticalAction())
    game.apply(seat, EndTurn())
    while game.phase == "military_discard":
        game.apply(seat, game.legal_actions(seat)[0])


def test_fleming_private_hand_snapshot_and_nonconsecutive_target_rule():
    game, owner = fleming_political_game(3)
    targets = [seat for seat in range(3) if seat != owner]
    target, alternate = targets
    keys = tuple(game.military_draw_cards)[:2]
    game.players[target].military_hand.extend(keys)
    action = PeekFlemingHand(target)
    assert action_from_data(action_to_data(action)) == action
    assert action in game.legal_actions(owner)
    with pytest.raises(ValueError):
        action_from_data({"type": "peek_fleming_hand", "target_player_id": True})
    with pytest.raises(IllegalAction):
        game.apply(owner, PeekFlemingHand(owner))
    game.apply(owner, action)
    assert game.phase == "political_action" and game.political_actions_used == 0
    snapshot = game.observation(owner)["fleming_last_peek"]
    assert snapshot["target_player_id"] == target
    assert [card["instance_id"] for card in snapshot["cards"]] == list(keys)
    assert game.observation(target)["fleming_last_peek"] is None
    assert game.observation(alternate)["fleming_last_peek"] is None
    assert game.observation(None)["fleming_last_peek"] is None
    assert game.observation(owner)["players"][target]["military_hand"] is None
    game.players[target].military_hand.clear()
    assert game.observation(owner)["fleming_last_peek"] == snapshot

    for _ in range(3):
        finish_simple_turn(game)
    assert game.current_player == owner and game.phase == "fleming_peek"
    assert PeekFlemingHand(target) not in game.legal_actions(owner)
    assert PeekFlemingHand(alternate) in game.legal_actions(owner)
    game.apply(owner, SkipFlemingPeek())
    assert game.observation(owner)["fleming_last_peek"] == snapshot
    for _ in range(3):
        finish_simple_turn(game)
    assert PeekFlemingHand(target) in game.legal_actions(owner)


def test_fleming_two_player_forbidden_turn_is_automatic_and_peek_clears_undo():
    from tta.agents.human import HumanAgent
    from tta.match.session import TTAMatch

    game, owner = fleming_political_game(2)
    target = 1 - owner
    match = TTAMatch(game, [HumanAgent(), HumanAgent()])
    match.submit_human_action(owner, SkipFlemingPeek())
    assert match.can_undo(owner)
    match.undo(owner)
    match.submit_human_action(owner, PeekFlemingHand(target))
    assert not match.can_undo(owner)
    for _ in range(2):
        finish_simple_turn(match.game)
    assert match.game.current_player == owner
    assert match.game.phase == "political_action"
    for _ in range(2):
        finish_simple_turn(match.game)
    assert match.game.phase == "fleming_peek"
    assert PeekFlemingHand(target) in match.game.legal_actions(owner)


def test_fleming_best_occupied_library_and_theater_each_count_once_for_wonders():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, workers=2)
    player.technologies[DRAMA.id] = TechnologyState(DRAMA, workers=3)
    player.technologies[MULTIMEDIA.id] = TechnologyState(MULTIMEDIA)
    player.technologies[MOVIES.id] = TechnologyState(MOVIES)
    before = player.base_culture_production
    player.appoint_leader("fleming-test", "ian_fleming")
    assert player.fleming_library_theater_culture_production == 2
    assert player.base_culture_production == before + 2

    player.technologies[MOVIES.id].workers = 1
    assert player.fleming_library_theater_culture_production == 4
    player.technologies[MULTIMEDIA.id].workers = 1
    assert player.fleming_library_theater_culture_production == 6
    assert player.base_culture_production == before + MOVIES.culture_production + MULTIMEDIA.culture_production + 6

    without_leader = deepcopy(player)
    without_leader.lose_leader()
    for board in (player, without_leader):
        board.wonder_card_ids["hollywood-test"] = "hollywood"
        board.wonder_card_ids["internet-test"] = "internet"
        board.complete_wonder("hollywood-test")
        board.complete_wonder("internet-test")
    assert player.culture == without_leader.culture + 18  # Hollywood 2×6, Internet 1×6.
    player.lose_leader()
    assert player.fleming_library_theater_culture_production == 0

    card = next(card for card in AGE_III_LEADERS if card.id == "ian_fleming")
    rules = civil_card_display(card).rules_zh
    assert implementation_status(card) == "implemented"
    assert "📖" in rules and "🎭" in rules
    assert "不能连续两回合" in rules and "私下记录" in rules



def robespierre_board() -> PlayerBoard:
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.available_military_actions = player.base_military_actions
    player.appoint_leader("robespierre-test", "maximilien_robespierre")
    player.science = 100
    return player


def test_robespierre_revolution_spends_permanent_red_not_white_and_scores_three():
    from tta.cards.civil.age_i_technologies import MONARCHY
    player = robespierre_board()
    assert player.base_military_actions == 3
    assert player.available_military_actions == 3
    player.available_civil_actions = 2  # Spending white earlier does not block this revolution.
    assert player.can_revolt
    player.change_government(MONARCHY, revolution=True)
    assert player.government.id == MONARCHY.id
    assert player.culture == 3
    assert player.available_military_actions == 0
    assert player.available_civil_actions == 3  # Old spent white remains spent; new government adds one.


def test_robespierre_spent_permanent_red_blocks_revolution_even_with_full_white():
    from tta.cards.civil.age_i_technologies import MONARCHY
    player = robespierre_board()
    player.available_civil_actions = player.base_civil_actions
    player.available_military_actions -= 1
    before = deepcopy(player)
    assert not player.can_revolt
    with pytest.raises(BoardRuleError):
        player.change_government(MONARCHY, revolution=True)
    assert player == before
    player.change_government(MONARCHY, revolution=False)
    assert player.culture == 0
    assert player.available_civil_actions == 4  # Spend one old white, gain one from Monarchy.


def test_robespierre_temporary_red_is_excluded_from_requirement_and_payment():
    from tta.cards.civil.age_i_technologies import MONARCHY
    player = robespierre_board()
    player.temporary_military_actions = 2
    player.available_military_actions += 2
    player.temporary_military_actions -= 1  # Use one temporary red first.
    player.available_military_actions -= 1
    assert player.can_revolt
    player.change_government(MONARCHY, revolution=True)
    assert player.available_military_actions == player.temporary_military_actions == 1
    assert player.culture == 3


def test_robespierre_legal_actions_force_red_revolution_at_zero_white():
    from tta.cards.civil.age_i_technologies import MONARCHY
    card = next(card for card in AGE_II_LEADERS if card.id == "maximilien_robespierre")
    age_ii = select_age_ii(2, Random(256)).cards
    game = TTAGame(2, age_ii_cards=(card, *(item for item in age_ii if item.id != card.id)),
                   seed=256, _preordered=True)
    game.phase = "civil_action"
    player = game.players[0]
    player.available_civil_actions = player.base_civil_actions
    player.available_military_actions = player.base_military_actions
    player.appoint_leader(next(key for key, item in game.cards.items() if item.card.id == card.id),
                          card.id)
    player.civil_hand.append(next(key for key, item in game.cards.items()
                                  if item.card.id == MONARCHY.id))
    player.science = 100
    player.available_civil_actions = 0
    revolution = ChangeGovernment(MONARCHY.id, revolution=True)
    assert revolution in game.legal_actions(0)
    assert ChangeGovernment(MONARCHY.id) not in game.legal_actions(0)
    game.apply(0, revolution)
    assert player.culture == 3 and player.available_military_actions == 0
    face = next(item for item in game.observation(0)["civil_card_selection"][2]["leaders"]
                if item["card_id"] == card.id)
    assert face["military_actions"] == 1
    assert implementation_status(card) == "implemented"


def newton_board() -> PlayerBoard:
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.appoint_leader("newton-test", "isaac_newton")
    player.science = 100
    return player


def test_newton_science_uses_highest_occupied_lab_or_library_once():
    from tta.cards.civil.age_ii_technologies import SCIENTIFIC_METHOD
    player = newton_board()
    player.technologies[ALCHEMY.id] = TechnologyState(ALCHEMY, workers=2)
    player.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, workers=1)
    player.technologies[SCIENTIFIC_METHOD.id] = TechnologyState(SCIENTIFIC_METHOD)
    rate = player.base_science_production
    player.technologies[SCIENTIFIC_METHOD.id].workers = 1
    assert player.base_science_production == rate + SCIENTIFIC_METHOD.science_production + 1
    active_rate = player.base_science_production
    player.lose_leader()
    assert player.base_science_production == active_rate - 2


def test_newton_refunds_after_research_but_does_not_make_zero_white_legal():
    from tta.cards.civil.age_i_technologies import CODE_OF_LAWS, IRRIGATION, MONARCHY
    player = newton_board()
    player.available_civil_actions = 0
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.research_technology(IRRIGATION)
    assert player == before
    player.available_civil_actions = 1
    player.research_technology(IRRIGATION)
    assert player.available_civil_actions == 1  # Spend one, then return that spent point.
    player.available_civil_actions = player.base_civil_actions
    player.research_technology(CODE_OF_LAWS)
    assert player.base_civil_actions == 5
    assert player.available_civil_actions == 5  # New limit applies before the refund.
    player.change_government(MONARCHY, revolution=True)
    assert player.available_civil_actions == 1  # Revolution spends all, then returns one.
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.research_technology(IRRIGATION)
    assert player == before


def test_newton_card_rule_is_implemented_and_uses_lab_library_symbols():
    from tta.cards.symbols import SYMBOLS
    card = next(card for card in AGE_II_LEADERS if card.id == "isaac_newton")
    rules = civil_card_display(card).rules_zh
    assert implementation_status(card) == "implemented"
    assert all(SYMBOLS[key] in rules for key in ("lab", "library", "science"))
    assert "返还1个已使用的内政行动点" in rules


def test_shakespeare_happiness_pair_culture_and_opposite_worker_gate():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    for card in (PRINTING_PRESS, DRAMA, MULTIMEDIA):
        player.technologies[card.id] = TechnologyState(card)
    player.appoint_leader("shakespeare-test", "william_shakespeare")
    assert player.base_happiness == 1
    assert player.library_theater_pairs == 0
    assert player.effective_research_cost(DRAMA) == DRAMA.research_cost
    assert player.effective_build_cost(DRAMA) == DRAMA.build_cost
    player.technologies[PRINTING_PRESS.id].workers = 2
    assert player.effective_research_cost(DRAMA) == 0
    assert player.effective_build_cost(DRAMA) == DRAMA.build_cost - 2
    assert player.library_theater_pairs == 0
    player.technologies[DRAMA.id].workers = 1
    printed = (2 * PRINTING_PRESS.culture_production + DRAMA.culture_production)
    assert player.library_theater_pairs == 1
    assert player.base_culture_production == printed + 2
    assert player.effective_research_cost(MULTIMEDIA) == MULTIMEDIA.research_cost - 3
    player.technologies[DRAMA.id].workers = 3
    assert player.library_theater_pairs == 2
    assert player.base_culture_production == (
        2 * PRINTING_PRESS.culture_production + 3 * DRAMA.culture_production + 4)
    player.lose_leader()
    assert player.base_happiness == 3
    assert player.base_culture_production == (
        2 * PRINTING_PRESS.culture_production + 3 * DRAMA.culture_production)
    assert player.effective_research_cost(MULTIMEDIA) == MULTIMEDIA.research_cost


def test_shakespeare_upgrade_uses_difference_of_both_discounted_card_costs():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, workers=1)
    player.technologies[DRAMA.id] = TechnologyState(DRAMA, workers=1)
    player.technologies[MULTIMEDIA.id] = TechnologyState(MULTIMEDIA)
    player.appoint_leader("shakespeare-test", "william_shakespeare")
    assert (player.effective_build_cost(PRINTING_PRESS),
            player.effective_build_cost(MULTIMEDIA),
            player.effective_upgrade_cost(PRINTING_PRESS, MULTIMEDIA)) == (1, 9, 8)
    player.technologies[ENGINEERING.id] = TechnologyState(ENGINEERING)
    assert (player.effective_build_cost(PRINTING_PRESS),
            player.effective_build_cost(MULTIMEDIA),
            player.effective_upgrade_cost(PRINTING_PRESS, MULTIMEDIA)) == (0, 6, 6)
    player.technologies["bronze"].blue_tokens = 6
    player.blue_bank = 10
    player.available_civil_actions = 1
    player.upgrade(PRINTING_PRESS.id, MULTIMEDIA.id,
                   player.payment_plans(TechnologyKind.MINE, 6)[0])
    assert player.technologies[PRINTING_PRESS.id].workers == 0
    assert player.technologies[MULTIMEDIA.id].workers == 1
    assert player.ore == 0


def test_shakespeare_card_face_has_one_happiness_badge():
    card = next(card for card in AGE_II_LEADERS if card.id == "william_shakespeare")
    assert implementation_status(card) == "implemented"
    selected = select_age_ii(2, Random(254)).cards
    game = TTAGame(2, age_ii_cards=(card, *(item for item in selected if item.id != card.id)),
                   seed=254, _preordered=True)
    face = next(item for item in game.observation(0)["civil_card_selection"][2]["leaders"]
                if item["card_id"] == card.id)
    assert face["effect_badges"] == [{"kind": "happiness", "value": 1}]
    assert "每配成一对工人" in face["rules_zh"]


def test_shakespeare_discount_is_reflected_in_legal_research_and_build_actions():
    card = next(card for card in AGE_II_LEADERS if card.id == "william_shakespeare")
    selected = select_age_ii(2, Random(255)).cards
    game = TTAGame(2, age_ii_cards=(card, *(item for item in selected if item.id != card.id)),
                   seed=255, _preordered=True)
    game.phase = "civil_action"
    player = game.players[0]
    player.leader = next(key for key, item in game.cards.items() if item.card.id == card.id)
    player.leader_card_id = card.id
    player.technologies[DRAMA.id] = TechnologyState(DRAMA, workers=1)
    player.science = 0  # Opposite theater worker makes this I library free to research.
    player.civil_hand.append(next(key for key, item in game.cards.items()
                                  if item.card.id == PRINTING_PRESS.id))
    player.available_civil_actions = 1
    assert DevelopTechnology(PRINTING_PRESS.id) in game.legal_actions(0)
    game.apply(0, DevelopTechnology(PRINTING_PRESS.id))
    assert player.science == 0
    player.worker_pool = 1
    player.available_civil_actions = 1
    player.technologies["bronze"].blue_tokens = 1
    player.blue_bank = 15
    build = next(action for action in game.legal_actions(0)
                 if isinstance(action, Build) and action.technology_id == PRINTING_PRESS.id)
    game.apply(0, build)
    assert player.technologies[PRINTING_PRESS.id].workers == 1
    assert player.ore == 0  # Printing Press costs 3, discounted to 1.
    assert player.library_theater_pairs == 1


def test_bach_production_research_discount_and_same_age_theater_conversion():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, workers=1)
    player.technologies[DRAMA.id] = TechnologyState(DRAMA)
    player.technologies[OPERA.id] = TechnologyState(OPERA)
    player.technologies["bronze"].blue_tokens = 1
    player.blue_bank = 15
    before_culture = player.base_culture_production
    player.appoint_leader("bach-test", "johann_sebastian_bach")
    assert player.base_culture_production == before_culture + 2
    assert player.effective_research_cost(DRAMA) == max(0, DRAMA.research_cost - 2)
    assert player.effective_research_cost(OPERA) == OPERA.research_cost - 2
    assert player.effective_upgrade_cost(PRINTING_PRESS, DRAMA) == 1
    with pytest.raises(BoardRuleError):
        player.upgrade(PRINTING_PRESS.id, DRAMA.id,
                       player.payment_plans(TechnologyKind.MINE, 1)[0])
    player.upgrade(PRINTING_PRESS.id, DRAMA.id,
                   player.payment_plans(TechnologyKind.MINE, 1)[0], use_bach=True)
    assert player.technologies[PRINTING_PRESS.id].workers == 0
    assert player.technologies[DRAMA.id].workers == 1
    assert player.base_culture_production == before_culture - PRINTING_PRESS.culture_production + DRAMA.culture_production + 3
    assert player.bach_used_this_turn
    with pytest.raises(BoardRuleError):
        player.upgrade(DRAMA.id, OPERA.id, TokenPayment(()), use_bach=True)
    player.start_leader_turn()
    assert not player.bach_used_this_turn
    with pytest.raises(BoardRuleError):
        player.upgrade(DRAMA.id, OPERA.id, TokenPayment(()), use_bach=True)
    player.lose_leader()
    assert player.effective_research_cost(OPERA) == OPERA.research_cost


def test_bach_special_upgrade_is_legal_once_and_round_trips_as_atomic_action():
    card = next(card for card in AGE_II_LEADERS if card.id == "johann_sebastian_bach")
    selected = select_age_ii(2, Random(257)).cards
    game = TTAGame(2, age_ii_cards=(card, *(item for item in selected if item.id != card.id)),
                   seed=257, _preordered=True)
    game.phase = "civil_action"
    player = game.players[0]
    player.leader = next(key for key, item in game.cards.items() if item.card.id == card.id)
    player.leader_card_id = card.id
    player.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, workers=1)
    player.technologies[DRAMA.id] = TechnologyState(DRAMA, workers=1)
    player.technologies[OPERA.id] = TechnologyState(OPERA)
    player.technologies["bronze"].blue_tokens = 5
    player.blue_bank = 11
    player.available_civil_actions = 2
    special = next(action for action in game.legal_actions(0)
                   if isinstance(action, Upgrade) and action.source_id == PRINTING_PRESS.id
                   and action.target_id == DRAMA.id and action.use_bach)
    assert action_from_data(action_to_data(special)) == special
    assert Upgrade(PRINTING_PRESS.id, DRAMA.id, special.payment) not in game.legal_actions(0)
    assert any(isinstance(action, Upgrade) and action.source_id == DRAMA.id
               and action.target_id == OPERA.id and not action.use_bach
               for action in game.legal_actions(0))
    assert not any(isinstance(action, Upgrade) and action.source_id == DRAMA.id
                   and action.target_id == OPERA.id and action.use_bach
                   for action in game.legal_actions(0))
    game.apply(0, special)
    assert player.bach_used_this_turn
    assert not any(isinstance(action, Upgrade) and action.use_bach
                   for action in game.legal_actions(0))
    face = next(item for item in game.observation(0)["civil_card_selection"][2]["leaders"]
                if item["card_id"] == card.id)
    assert {"kind": "culture", "value": 2} in face["effect_badges"]
    assert implementation_status(card) == "implemented"


def test_bach_conversion_respects_theater_limit():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 3
    player.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, workers=1)
    player.technologies[DRAMA.id] = TechnologyState(DRAMA, workers=2)
    player.appoint_leader("bach-test", "johann_sebastian_bach")
    player.available_civil_actions = 2
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.upgrade(PRINTING_PRESS.id, DRAMA.id, TokenPayment(()), use_bach=True)
    assert player == before
    assert not player.bach_used_this_turn
    with pytest.raises(ValueError):
        action_from_data({**action_to_data(Upgrade(PRINTING_PRESS.id, DRAMA.id, TokenPayment(()))),
                          "use_bach": 1})


def test_catherine_static_effects_and_political_action_face():
    card = next(card for card in AGE_II_LEADERS if card.id == "catherine_the_great")
    selected = select_age_ii(2, Random(258)).cards
    game = TTAGame(2, age_ii_cards=(card, *(item for item in selected if item.id != card.id)),
                   seed=258, _preordered=True)
    face = next(item for item in game.observation(0)["civil_card_selection"][2]["leaders"]
                if item["card_id"] == card.id)
    assert implementation_status(card) == face["implementation_status"] == "implemented"
    assert {"kind": "culture", "value": 2} in face["effect_badges"]
    assert face["military_actions"] == 1
    for phrase in ("每局一次", "政治行动", "军力", "黄色银行", "至少1个", "4人局需2个"):
        assert phrase in face["rules_zh"]

    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.available_military_actions = player.base_military_actions
    culture_before = player.base_culture_production
    red_before = player.base_military_actions
    yellow_before = player.yellow_bank
    player.appoint_leader("catherine-test", card.id)
    assert player.base_culture_production == culture_before + 2
    assert player.base_military_actions == red_before + 1
    assert player.available_military_actions == red_before + 1
    assert player.yellow_bank == yellow_before
    player.lose_leader()
    assert player.base_culture_production == culture_before
    assert player.base_military_actions == red_before
    assert player.available_military_actions == red_before
    assert player.yellow_bank == yellow_before


def catherine_political_game(player_count):
    game = TTAGame(player_count, seed=258)
    while game.phase == "opening":
        game.apply(game.current_player, EndTurn())
    owner_id = game.current_player
    card = next(card for card in AGE_II_LEADERS if card.id == "catherine_the_great")
    key = "catherine-political-test"
    game.cards[key] = CardInstance(key, card)
    game.players[owner_id].appoint_leader(key, card.id)
    game.players[owner_id].technologies["warriors"].workers = 3
    for rival in game.players:
        if rival.player_id != owner_id:
            rival.technologies["warriors"].workers = 3
    return game, owner_id


@pytest.mark.parametrize("player_count,weaker_count,gains_yellow", [
    (2, 1, True), (3, 1, True), (3, 2, True),
    (4, 1, False), (4, 2, True),
])
def test_catherine_political_action_uses_actual_losses_and_player_count(
        player_count, weaker_count, gains_yellow):
    game, owner_id = catherine_political_game(player_count)
    rivals = [p for p in game.players if p.player_id != owner_id]
    for rival in rivals[:weaker_count]:
        rival.technologies["warriors"].workers = 1
    action = UseCatherineAbility()
    assert action in game.legal_actions(owner_id)
    assert action_from_data(action_to_data(action)) == action
    before = [p.yellow_bank for p in game.players]
    game.apply(owner_id, action)
    assert game.phase == "civil_action"
    assert game.players[owner_id].yellow_bank == before[owner_id] + int(gains_yellow)
    assert all(rival.yellow_bank == before[rival.player_id] - int(index < weaker_count)
               for index, rival in enumerate(rivals))
    assert game.players[owner_id].catherine_used_this_game
    assert game.observation(owner_id)["players"][owner_id]["catherine_used_this_game"]
    assert action not in game.legal_actions(owner_id)


def test_catherine_empty_yellow_bank_does_not_count_and_action_can_be_undone():
    from tta.agents.human import HumanAgent
    from tta.match.session import TTAMatch

    game, owner_id = catherine_political_game(4)
    rivals = [p for p in game.players if p.player_id != owner_id]
    for rival in rivals:
        rival.technologies["warriors"].workers = 1
    rivals[0].yellow_bank = 0
    rivals[2].technologies["warriors"].workers = 3
    match = TTAMatch(game, [HumanAgent() for _ in game.players])
    before = deepcopy(match.game.observation(owner_id))
    match.submit_human_action(owner_id, UseCatherineAbility())
    assert [rival.yellow_bank for rival in match.game.players if rival.player_id != owner_id] == [0, 17, 18]
    assert match.game.players[owner_id].yellow_bank == before["players"][owner_id]["yellow_bank"]
    assert match.can_undo(owner_id)
    match.undo(owner_id)
    assert match.game.observation(owner_id) == before
    assert UseCatherineAbility() in match.game.legal_actions(owner_id)
    match.submit_human_action(owner_id, UseCatherineAbility())
    state = deepcopy(match.game.__dict__)
    with pytest.raises(IllegalAction):
        match.game.apply(owner_id, UseCatherineAbility())
    assert match.game.__dict__ == state


def test_catherine_political_action_replays_after_natural_appointment():
    leader = next(card for card in AGE_II_LEADERS if card.id == "catherine_the_great")
    selected = select_age_ii(2, Random(258)).cards
    game = TTAGame(2, age_ii_cards=(leader, *(card for card in selected if card.id != leader.id)),
                   seed=258, _preordered=True)
    for _ in range(MAX_LEADER_EXPIRY_TURNS * 4):
        if game.current_player == 0 and game.phase == "political_action":
            if game.players[0].leader_card_id == leader.id:
                break
        if game.current_player == 0 and game.phase == "civil_action":
            take = next((action for action in game.legal_actions(0)
                         if isinstance(action, TakeCard)
                         and game.cards[game.public_board.civil_row[action.slot]].card.id == leader.id), None)
            if take is not None:
                game.apply(0, take)
            play = next((action for action in game.legal_actions(0)
                         if isinstance(action, PlayLeader) and action.leader_id == leader.id), None)
            if play is not None:
                game.apply(0, play)
        actor = game.decision_player_ids()[0]
        if game.phase == "opening":
            action = EndTurn()
        elif game.phase == "political_action":
            action = next(a for a in game.legal_actions(actor)
                          if isinstance(a, SkipPoliticalAction))
        elif game.phase == "civil_action":
            action = EndTurn()
        else:
            action = game.legal_actions(actor)[0]
        game.apply(actor, action)
    else:
        pytest.fail("Catherine was not appointed before the test turn budget")
    assert UseCatherineAbility() in game.legal_actions(0)
    game.apply(0, UseCatherineAbility())
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.action_history == game.action_history


def test_gaudi_counts_other_occupied_urban_types_for_research_and_one_culture_per_type():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, workers=1)
    player.technologies[DRAMA.id] = TechnologyState(DRAMA)
    player.technologies[OPERA.id] = TechnologyState(OPERA)
    player.technologies[ALCHEMY.id] = TechnologyState(ALCHEMY)  # Empty higher lab does not displace A lab.
    before = player.base_culture_production
    player.appoint_leader("gaudi-test", "antoni_gaudi")
    assert player.base_culture_production == before + 2  # Lab and library, once each.
    assert player.effective_research_cost(DRAMA) == DRAMA.research_cost - 2
    assert player.effective_research_cost(ALCHEMY) == ALCHEMY.research_cost - 1  # Own lab excluded.

    player.technologies[ALCHEMY.id].workers = 2
    assert player.base_culture_production == (
        player._worker_yield("culture_production") + 2)  # Two lab techs still one type.
    player.technologies[DRAMA.id].workers = 3
    assert player.base_culture_production == player._worker_yield("culture_production") + 3
    assert player.effective_research_cost(OPERA) == OPERA.research_cost - 2  # Theater excluded.
    player.technologies["religion"].workers = 1
    player.technologies[TEAM_SPORTS.id] = TechnologyState(TEAM_SPORTS, workers=1)
    assert player.effective_research_cost(DRAMA) == 0  # Discount never creates science.
    player.technologies[PRINTING_PRESS.id].workers = 0
    assert player.base_culture_production == player._worker_yield("culture_production") + 4
    player.lose_leader()
    assert player.base_culture_production == player._worker_yield("culture_production")
    assert player.effective_research_cost(DRAMA) == DRAMA.research_cost


def test_gaudi_card_face_explains_occupied_types_and_is_implemented():
    card = next(card for card in AGE_II_LEADERS if card.id == "antoni_gaudi")
    selected = select_age_ii(2, Random(259)).cards
    game = TTAGame(2, age_ii_cards=(card, *(item for item in selected if item.id != card.id)),
                   seed=259, _preordered=True)
    face = next(item for item in game.observation(0)["civil_card_selection"][2]["leaders"]
                if item["card_id"] == card.id)
    assert implementation_status(card) == face["implementation_status"] == "implemented"
    for phrase in ("已有工人", "其他城市建筑类别", "最高级的建筑"):
        assert phrase in face["rules_zh"]

    game.phase = "civil_action"
    player = game.players[0]
    player.leader = next(key for key, item in game.cards.items() if item.card.id == card.id)
    player.leader_card_id = card.id
    player.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, workers=1)
    player.civil_hand.append(next(key for key, item in game.cards.items()
                                  if item.card.id == DRAMA.id))
    player.available_civil_actions = 1
    player.science = 1  # A lab and I library each discount the theater by one.
    assert DevelopTechnology(DRAMA.id) in game.legal_actions(0)
    game.apply(0, DevelopTechnology(DRAMA.id))
    assert player.science == 0
    assert DRAMA.id in player.technologies


def test_darwin_temple_happiness_basilica_order_and_lab_library_culture():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies["religion"].workers = 1
    player.technologies[THEOLOGY.id] = TechnologyState(THEOLOGY, workers=2)
    player.technologies[ALCHEMY.id] = TechnologyState(ALCHEMY, workers=1)
    player.technologies[PRINTING_PRESS.id] = TechnologyState(PRINTING_PRESS, workers=2)
    before_culture = player.base_culture_production
    assert player.base_happiness == 5  # Religion 1; two Theology workers provide 2 each.
    player.appoint_leader("darwin-test", "charles_darwin")
    assert player.base_happiness == 2  # Religion 0; two Theology workers provide 1 each.
    assert player.base_culture_production == before_culture + 4  # A lab + I lab + 2 libraries.

    player.completed_wonders.append("basilica-test")
    player.wonder_card_ids["basilica-test"] = "st_peters_basilica"
    assert player.base_happiness == 6  # Religion: 1+1-1; Theology: 2+1-1 per worker; Basilica: 1.
    player.lose_leader()
    assert player.base_happiness == 8  # Printed sources restored, capped at 8.
    assert player.base_culture_production == before_culture + 2  # Basilica's own culture remains.


def test_darwin_technology_row_discount_has_one_action_floor_and_matching_payment():
    card = next(card for card in AGE_II_LEADERS if card.id == "charles_darwin")
    selected = select_age_ii(2, Random(260)).cards
    game = TTAGame(2, age_ii_cards=(card, *(item for item in selected if item.id != card.id)),
                   seed=260, _preordered=True)
    face = next(item for item in game.observation(0)["civil_card_selection"][2]["leaders"]
                if item["card_id"] == card.id)
    assert implementation_status(card) == face["implementation_status"] == "implemented"
    for phrase in ("寺庙", "实验室", "图书馆", "最低仍花1点"):
        assert phrase in face["rules_zh"]

    game.phase = "civil_action"
    player = game.players[0]
    player.leader = next(key for key, item in game.cards.items() if item.card.id == card.id)
    player.leader_card_id = card.id
    for slot, technology_id in ((0, ALCHEMY.id), (5, THEOLOGY.id), (9, DRAMA.id)):
        game.public_board.civil_row[slot] = next(
            key for key, item in game.cards.items() if item.card.id == technology_id)
    assert [game._take_card_cost(0, slot) for slot in (0, 5, 9)] == [1, 1, 2]
    assert [game.observation(0)["civil_row_costs"][slot] for slot in (0, 5, 9)] == [1, 1, 2]
    player.available_civil_actions = 2
    assert TakeCard(9) in game.legal_actions(0)
    game.apply(0, TakeCard(9))
    assert player.available_civil_actions == 0
    assert any(game.cards[key].card.id == DRAMA.id for key in player.civil_hand)
    player.lose_leader()
    assert [game._take_card_cost(0, slot) for slot in (0, 5)] == [1, 2]


def test_maria_theresa_rewards_only_yellow_bank_to_worker_pool_transfers():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.available_military_actions = player.base_military_actions
    player.appoint_leader("theresa-test", "maria_theresa")
    player.technologies["agriculture"].blue_tokens = 2
    player.blue_bank -= 2
    before = (player.science, player.culture, player.yellow_bank, player.worker_pool)
    player.increase_population(player.payment_plans(TechnologyKind.FARM, 2)[0])
    assert (player.science, player.culture, player.yellow_bank, player.worker_pool) == (
        before[0] + 1, before[1] + 1, before[2] - 1, before[3] + 1)

    player.completed_wonders.append("liner-test")
    player.wonder_card_ids["liner-test"] = "ocean_liner_service"
    player.use_wonder_ability("ocean_liner_service")
    assert (player.science, player.culture) == (before[0] + 2, before[1] + 2)
    assert (player.yellow_bank, player.worker_pool) == (before[2] - 2, before[3] + 2)

    player.technologies[ALCHEMY.id] = TechnologyState(ALCHEMY, workers=1)
    player.destroy(ALCHEMY.id)
    player.disband_military_unit("warriors")
    assert player.worker_pool == before[3] + 4
    assert (player.science, player.culture) == (before[0] + 2, before[1] + 2)
    player.lose_leader()
    player.receive_worker_from_yellow_bank()
    assert (player.science, player.culture) == (before[0] + 2, before[1] + 2)


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_maria_theresa_action_phase_resources_use_existing_rank_rules(player_count):
    game = TTAGame(player_count, seed=261)
    player = game.players[0]
    player.leader = "theresa-test"
    player.leader_card_id = "maria_theresa"
    game.current_player = 0
    game.action_phase_started = False
    for index, board in enumerate(game.players):
        board.technologies["warriors"].workers = 0 if index == 0 else 1
    game._start_action_phase()
    assert player.leader_military_resources == 3
    assert player.military_resource_budget == 3
    game._start_action_phase()
    assert player.leader_military_resources == 3  # Re-entry does not duplicate the grant.
    player.spend_military_resources(2)
    assert player.leader_military_resources == 1

    game.action_phase_started = False
    for index, board in enumerate(game.players):
        board.technologies["warriors"].workers = 1 if index == 0 else 0
    game._start_action_phase()
    assert player.leader_military_resources == 1
    assert game.is_among_weakest_civilizations(0) is False

    game.action_phase_started = False
    for board in game.players:
        board.technologies["warriors"].workers = 1
    game._start_action_phase()
    assert player.leader_military_resources == 1  # Acting player wins a strength tie.


def test_maria_theresa_face_describes_population_and_rank_effects():
    card = next(card for card in AGE_II_LEADERS if card.id == "maria_theresa")
    selected = select_age_ii(2, Random(261)).cards
    game = TTAGame(2, age_ii_cards=(card, *(item for item in selected if item.id != card.id)),
                   seed=261, _preordered=True)
    face = next(item for item in game.observation(0)["civil_card_selection"][2]["leaders"]
                if item["card_id"] == card.id)
    assert implementation_status(card) == face["implementation_status"] == "implemented"
    for phrase in ("每增加或获得人口", "行动阶段开始", "军力最低", "2人局"):
        assert phrase in face["rules_zh"]


def test_watt_farm_mine_research_build_and_upgrade_discounts():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.appoint_leader("watt-test", "james_watt")
    for card, research, build in (
        (IRRIGATION, 3, 4), (IRON, 5, 5),
        (SELECTIVE_BREEDING, 3, 4), (COAL, 5, 6),
        (MECHANIZED_AGRICULTURE, 3, 4), (OIL, 5, 7),
        (ALCHEMY, 4, 6),
    ):
        assert player.effective_research_cost(card) == research
        assert player.effective_build_cost(card) == build
    assert player.effective_upgrade_cost(IRRIGATION, SELECTIVE_BREEDING) == 0
    assert player.effective_upgrade_cost(SELECTIVE_BREEDING, MECHANIZED_AGRICULTURE) == 0
    player.technologies[IRRIGATION.id] = TechnologyState(IRRIGATION, workers=1)
    player.technologies[SELECTIVE_BREEDING.id] = TechnologyState(SELECTIVE_BREEDING)
    player.upgrade(IRRIGATION.id, SELECTIVE_BREEDING.id,
                   player.payment_plans(TechnologyKind.MINE, 0)[0])
    assert player.technologies[SELECTIVE_BREEDING.id].workers == 1
    assert player.technologies[IRRIGATION.id].workers == 0
    player.lose_leader()
    assert player.effective_research_cost(SELECTIVE_BREEDING) == SELECTIVE_BREEDING.research_cost
    assert player.effective_build_cost(SELECTIVE_BREEDING) == SELECTIVE_BREEDING.build_cost


def test_watt_removal_scores_best_single_occupied_production_with_wonders():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.technologies[IRRIGATION.id] = TechnologyState(IRRIGATION, workers=2)
    player.technologies[IRON.id] = TechnologyState(IRON, workers=1)
    player.technologies[COAL.id] = TechnologyState(COAL)
    for instance_id, card_id in (("machu-test", "machu_picchu"),
                                 ("railroad-test", "transcontinental_railroad")):
        player.completed_wonders.append(instance_id)
        player.wonder_card_ids[instance_id] = card_id
    player.completed_wonders.remove("railroad-test")
    assert player.best_single_farm_mine_production() == 4  # Not all two Irrigation workers' output.
    player.completed_wonders.append("railroad-test")
    assert player.best_single_farm_mine_production() == 6  # Iron: 2 × (own + both bonuses).
    player.technologies[COAL.id].workers = 1
    assert player.best_single_farm_mine_production() == 6  # Railroad on Coal; Machu remains on Iron.
    player.technologies[COAL.id].workers = 0
    player.appoint_leader("watt-test", "james_watt")
    player.lose_leader()
    assert player.culture == 6
    player.lose_leader()
    assert player.culture == 6


def test_watt_card_face_describes_discounts_and_removal_reward():
    card = next(card for card in AGE_II_LEADERS if card.id == "james_watt")
    selected = select_age_ii(2, Random(262)).cards
    game = TTAGame(2, age_ii_cards=(card, *(item for item in selected if item.id != card.id)),
                   seed=262, _preordered=True)
    face = next(item for item in game.observation(0)["civil_card_selection"][2]["leaders"]
                if item["card_id"] == card.id)
    assert implementation_status(card) == face["implementation_status"] == "implemented"
    for phrase in ("II时代", "III时代", "最高级", "单工人产量", "离场"):
        assert phrase in face["rules_zh"]


def test_nobel_static_bonuses_and_forced_zero_replacement_refund():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.appoint_leader("nobel", "alfred_nobel")
    assert player.base_strength == 3  # Starting warrior plus Nobel's two strength.
    assert player.base_science_production == 3  # Starting philosophy plus Nobel's two science.
    assert player.leader_replacement_refund == 0
    player.available_civil_actions = 2
    player.appoint_leader("successor", "james_watt")
    assert player.available_civil_actions == 1
    assert player.base_strength == 1
    assert player.base_science_production == 1
    assert player.leader_replacement_refund == 1


def test_nobel_prize_is_global_after_replacement_and_counts_all_development():
    nobel = next(card for card in AGE_II_LEADERS if card.id == "alfred_nobel")
    selected = select_age_ii(2, Random(263)).cards
    game = TTAGame(2, age_ii_cards=(nobel, *(card for card in selected if card.id != nobel.id)),
                   seed=263, _preordered=True)
    game.phase = "civil_action"
    game.current_age = 2
    first, second = game.players
    first.leader = next(key for key, instance in game.cards.items()
                        if instance.card.id == "alfred_nobel")
    first.leader_card_id = "alfred_nobel"
    first.available_civil_actions = first.base_civil_actions
    successor = next((key, instance.card.id) for key, instance in game.cards.items()
                     if instance.card.kind.value == "leader" and instance.card.age == 3)
    first.civil_hand.append(successor[0])
    first.science = 100
    first.research_technology(IRRIGATION)  # Before Nobel is replaced.
    assert not game.observation(0)["nobel_prize_established"]
    game.apply(0, PlayLeader(successor[1]))
    assert game.observation(1)["nobel_prize_established"]
    assert first.available_civil_actions == first.base_civil_actions - 2
    first.research_technology(IRON)  # After replacement, still the same turn.
    first_before = first.culture
    game._finish_ordinary_turn(0)
    assert first.culture == first_before + 4 + first.base_culture_production
    assert first.technologies_developed_this_turn == 0
    second.science = 100
    second.available_civil_actions = second.base_civil_actions
    second.research_technology(IRRIGATION)
    second.research_technology(IRON)
    assert second.technologies_developed_this_turn == 2
    before = second.culture
    game._finish_ordinary_turn(1)
    assert second.culture == before + 4 + second.base_culture_production
    assert second.technologies_developed_this_turn == 0
    assert game.nobel_prize_established


def test_nobel_nonreplacement_loss_does_not_establish_prize():
    game = TTAGame(2, seed=264)
    player = game.players[0]
    player.available_civil_actions = player.base_civil_actions
    player.appoint_leader("nobel", "alfred_nobel")
    player.lose_leader()
    assert not game.nobel_prize_established
    assert player.leader_replacement_refund == 1


def test_nobel_card_face_has_two_printed_bonuses():
    nobel = next(card for card in AGE_II_LEADERS if card.id == "alfred_nobel")
    selected = select_age_ii(2, Random(265)).cards
    game = TTAGame(2, age_ii_cards=(nobel, *(card for card in selected if card.id != nobel.id)),
                   seed=265, _preordered=True)
    face = next(card for card in game.observation(0)["civil_card_selection"][2]["leaders"]
                if card["card_id"] == "alfred_nobel")
    assert implementation_status(nobel) == face["implementation_status"] == "implemented"
    assert {badge["kind"]: badge["value"] for badge in face["effect_badges"]} == {
        "strength": 2, "science": 2,
    }


def test_napoleon_bonus_counts_occupied_military_types_once_and_red_point():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.available_military_actions = player.base_military_actions
    player.technologies["warriors"].workers = 0
    for card in (RIFLEMEN, KNIGHTS, CANNON, AIR_FORCES, TEAM_SPORTS):
        player.technologies[card.id] = TechnologyState(card)
    player.technologies[TEAM_SPORTS.id].workers = 2  # An arena is not a unit.
    base_strength = player.base_strength
    base_red = player.base_military_actions
    player.appoint_leader("napoleon-test", "napoleon_bonaparte")
    assert player.base_military_actions == base_red + 1
    assert player.available_military_actions == base_red + 1
    assert player.military_unit_type_count == 0
    assert player.base_strength == base_strength
    player.technologies["warriors"].workers = 3
    player.technologies[RIFLEMEN.id].workers = 2
    assert player.military_unit_type_count == 1
    assert player.base_strength == base_strength + 3 + 2 * RIFLEMEN.strength + 2
    player.technologies[KNIGHTS.id].workers = 1
    player.technologies[CANNON.id].workers = 1
    player.technologies[AIR_FORCES.id].workers = 1
    assert player.military_unit_type_count == 4
    active_strength = player.base_strength
    player.technologies["warriors"].workers = 0
    assert player.military_unit_type_count == 4  # Later infantry still occupies that type.
    assert player.base_strength == active_strength - 3
    player.lose_leader()
    assert player.base_strength == active_strength - 3 - 8
    assert player.base_military_actions == base_red
    assert player.available_military_actions <= base_red


def test_napoleon_card_face_shows_red_point_and_implemented_rule():
    card = next(card for card in AGE_II_LEADERS if card.id == "napoleon_bonaparte")
    assert implementation_status(card) == "implemented"
    assert "每种军事单位" in civil_card_display(card).rules_zh
    age_ii = select_age_ii(2, Random(253)).cards
    game = TTAGame(2, age_ii_cards=(card, *(item for item in age_ii if item.id != card.id)),
                   seed=253, _preordered=True)
    face = next(item for item in game.observation(0)["civil_card_selection"][2]["leaders"]
                if item["card_id"] == card.id)
    assert face["military_actions"] == 1
    assert face["effect_badges"] == []  # Per-type bonus is dynamic, not a fixed printed strength.


def test_saladin_choice_follows_production_and_switches_persistent_bonus():
    leader = next(card for card in AGE_I_LEADERS if card.id == "saladin")
    selected = select_age_i(2, Random(251)).cards
    game = TTAGame(2, age_i_cards=(leader, *(card for card in selected if card.id != leader.id)),
                   seed=251, _preordered=True)
    game.phase = "civil_action"
    player = game.players[0]
    player.leader = next(key for key, card in game.cards.items() if card.card.id == leader.id)
    player.leader_card_id = leader.id
    initial_strength = player.base_strength
    initial_white = player.base_civil_actions
    initial_science = player.science
    finish_turn(game, 0)
    assert game.phase == "saladin_choice" and game.current_player == 0
    assert player.science == initial_science + player.base_science_production
    assert player.saladin_bonus is None
    assert game.legal_actions(0) == (ChooseSaladinBonus("strength"), ChooseSaladinBonus("civil_actions"))
    assert game.legal_actions(1) == ()
    before = deepcopy(game.observation(0))
    with pytest.raises(IllegalAction):
        finish_turn(game, 0)
    assert game.observation(0) == before
    game.apply(0, ChooseSaladinBonus("civil_actions"))
    assert player.base_civil_actions == initial_white + 1
    assert player.available_civil_actions == initial_white + 1
    assert player.base_strength == initial_strength
    assert game.current_player == 1
    finish_turn(game, 1)
    finish_turn(game, 0)
    assert game.phase == "saladin_choice"
    assert player.base_civil_actions == initial_white + 1  # Old choice persists until replaced.
    game.apply(0, ChooseSaladinBonus("strength"))
    assert player.base_civil_actions == initial_white
    assert player.available_civil_actions == initial_white
    assert player.base_strength == initial_strength + 2
    player.lose_leader()
    assert player.saladin_bonus is None
    assert player.base_strength == initial_strength


def test_saladin_natural_choice_jsonl_replay_and_display():
    leader = next(card for card in AGE_I_LEADERS if card.id == "saladin")
    selected = select_age_i(2, Random(252)).cards
    game = TTAGame(2, age_i_cards=(leader, *(card for card in selected if card.id != leader.id)),
                   seed=252, _preordered=True)
    assert implementation_status(leader) == "implemented"
    assert "行动阶段结束" in civil_card_display(leader).rules_zh
    appointed = False
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if game.current_player == 0 and not appointed:
            take = next((action for action in game.legal_actions(0)
                         if isinstance(action, TakeCard)
                         and game.cards[game.public_board.civil_row[action.slot]].card.id == leader.id), None)
            if take is not None:
                game.apply(0, take)
            if PlayLeader(leader.id) in game.legal_actions(0):
                game.apply(0, PlayLeader(leader.id))
                appointed = True
        if appointed and game.current_player == 0 and game.phase == "civil_action":
            finish_turn(game, 0)
            assert game.phase == "saladin_choice"
            assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
            game.apply(0, ChooseSaladinBonus("strength"))
            assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
            return
        finish_turn(game, game.current_player)
    pytest.fail("Saladin was not appointed within test budget")


def test_nostradamus_rules_implemented_without_static_strength_or_event_leak():
    leader = next(card for card in AGE_I_LEADERS if card.id == "nostradamus")
    selected = select_age_i(2, Random(230)).cards
    game = TTAGame(
        2, age_i_cards=(leader, *(card for card in selected if card.id != leader.id)),
        seed=230, _preordered=True,
    )
    printed = next(card for card in game.observation(0)["civil_card_selection"][1]["leaders"]
                   if card["card_id"] == leader.id)
    assert printed["implementation_status"] == "implemented"
    for text in ("放置事件牌", "3", "对手新放置", "牌身份知识", "堆中顺序",
                 "军力最低", "防御侵略", "判定最高军力", "结算战争", "私下记住"):
        assert text in printed["rules_zh"]
    assert "current_events" not in game.observation(0)
    player = game.players[0]
    player.available_civil_actions = 4
    strength, culture = player.base_strength, player.culture
    instance_id = next(key for key, card in game.cards.items() if card.card.id == leader.id)
    player.appoint_leader(instance_id, leader.id)
    assert player.base_strength == strength
    assert player.culture == culture
    assert "current_events" not in game.observation(1)


def gutenberg_board() -> PlayerBoard:
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.appoint_leader("gutenberg-test", "johannes_gutenberg")
    player.available_civil_actions = 0
    return player


def test_gutenberg_research_discounts_science_without_white_and_once_per_turn():
    player = gutenberg_board()
    player.science = ALCHEMY.research_cost - 1
    player.research_technology(ALCHEMY, use_gutenberg=True)
    assert player.science == 0 and player.available_civil_actions == 0
    assert player.culture == 2 and player.gutenberg_used_this_turn
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.research_technology(PRINTING_PRESS, use_gutenberg=True)
    assert player == before
    player.start_leader_turn()
    assert not player.gutenberg_used_this_turn
    player.science = PRINTING_PRESS.research_cost - 1
    player.research_technology(PRINTING_PRESS, use_gutenberg=True)
    assert player.culture == 4


def test_gutenberg_build_and_upgrade_discount_ore_with_zero_white():
    player = gutenberg_board()
    player.worker_pool = 2
    player.technologies["bronze"].blue_tokens = 6
    player.blue_bank = 10
    build_cost = player.effective_build_cost(player.technologies["philosophy"].card) - 1
    payment = player.payment_plans(TechnologyKind.MINE, build_cost)[0]
    player.build("philosophy", payment, use_gutenberg=True)
    assert player.ore == 6 - build_cost
    assert player.available_civil_actions == 0 and player.culture == 2
    player.technologies["alchemy"] = TechnologyState(ALCHEMY)
    player.start_leader_turn()
    upgrade_cost = (player.effective_build_cost(ALCHEMY)
                    - player.effective_build_cost(player.technologies["philosophy"].card) - 1)
    payment = player.payment_plans(TechnologyKind.MINE, upgrade_cost)[0]
    player.upgrade("philosophy", "alchemy", payment, use_gutenberg=True)
    assert player.technologies["philosophy"].workers == 1
    assert player.technologies["alchemy"].workers == 1
    assert player.ore == 6 - build_cost - upgrade_cost
    assert player.available_civil_actions == 0 and player.culture == 4


def test_gutenberg_invalid_kind_and_bad_action_flag_are_atomic():
    player = gutenberg_board()
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.build("agriculture", player.payment_plans(TechnologyKind.MINE, 0)[0],
                     use_gutenberg=True)
    assert player == before
    with pytest.raises(ValueError):
        action_from_data({"type": "take_card", "slot": 0, "use_gutenberg": 1})
    action = TakeCard(0, use_gutenberg=True)
    assert action_from_data(action_to_data(action)) == action


def test_gutenberg_normal_action_preserves_once_per_turn_choice():
    player = gutenberg_board()
    player.available_civil_actions = 1
    player.science = ALCHEMY.research_cost
    player.research_technology(ALCHEMY)
    assert player.available_civil_actions == 0
    assert not player.gutenberg_used_this_turn and player.culture == 0
    player.worker_pool = 1
    player.technologies["bronze"].blue_tokens = 3
    player.blue_bank = 13
    discounted = player.effective_build_cost(player.technologies["philosophy"].card) - 1
    payment = player.payment_plans(TechnologyKind.MINE, discounted)[0]
    player.build("philosophy", payment, use_gutenberg=True)
    assert player.gutenberg_used_this_turn and player.culture == 2


def test_gutenberg_natural_take_choice_and_jsonl_replay():
    leader = next(card for card in AGE_I_LEADERS if card.id == "johannes_gutenberg")
    selected = list(select_age_i(2, Random(240)).cards)
    alchemy = next(card for card in selected if card.id == "alchemy")
    selected.remove(alchemy)
    game = TTAGame(2, age_i_cards=(leader, alchemy, *selected),
                   seed=240, _preordered=True)
    appointed = False
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if game.current_player == 0:
            if not appointed:
                take_leader = next((action for action in game.legal_actions(0)
                                    if isinstance(action, TakeCard)
                                    and game.cards[game.public_board.civil_row[action.slot]].card.id == leader.id), None)
                if take_leader is not None:
                    game.apply(0, take_leader)
                if PlayLeader(leader.id) in game.legal_actions(0):
                    game.apply(0, PlayLeader(leader.id))
                    appointed = True
            if appointed:
                ability = next((action for action in game.legal_actions(0)
                                if isinstance(action, TakeCard) and action.use_gutenberg
                                and game.cards[game.public_board.civil_row[action.slot]].card.id == alchemy.id), None)
                if ability is not None:
                    before_culture = game.players[0].culture
                    before_white = game.players[0].available_civil_actions
                    row_cost = game._take_card_cost(0, ability.slot)
                    game.apply(0, ability)
                    assert game.players[0].culture == before_culture + 2
                    assert game.players[0].available_civil_actions == before_white - max(0, row_cost - 1)
                    assert game.players[0].gutenberg_used_this_turn
                    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
                    return
        finish_turn(game, game.current_player)
    pytest.fail("Gutenberg and an eligible technology were not available within test budget")


def test_gutenberg_legal_actions_cover_multiwhite_take_research_build_and_upgrade():
    leader = next(card for card in AGE_I_LEADERS if card.id == "johannes_gutenberg")
    selected = select_age_i(2, Random(241)).cards
    game = TTAGame(2, age_i_cards=(leader, *(card for card in selected if card.id != leader.id)),
                   seed=241, _preordered=True)
    game.phase = "civil_action"
    player = game.players[0]
    player.leader = next(key for key, card in game.cards.items() if card.card.id == leader.id)
    player.leader_card_id = leader.id
    player.civil_hand.append(next(key for key, card in game.cards.items()
                                  if card.card.id == "alchemy"))
    player.science = ALCHEMY.research_cost - 1
    player.available_civil_actions = 0
    player.technologies["bronze"].blue_tokens = 6
    player.blue_bank = 10
    player.worker_pool = 2
    printing = next(key for key, card in game.cards.items() if card.card.id == "printing_press")
    game.public_board.civil_row[12] = printing
    legal = game.legal_actions(0)
    assert TakeCard(12, use_gutenberg=True) not in legal  # Three-white row price still needs two real whites.
    assert DevelopTechnology("alchemy", use_gutenberg=True) in legal
    assert DevelopTechnology("alchemy") not in legal
    build = next(action for action in legal if isinstance(action, Build)
                 and action.technology_id == "philosophy" and action.use_gutenberg)
    assert not any(isinstance(action, Build) and not action.use_gutenberg for action in legal)
    game.apply(0, build)
    assert player.gutenberg_used_this_turn and player.culture == 2
    assert not any(isinstance(action, DevelopTechnology) and action.use_gutenberg
                   for action in game.legal_actions(0))
    player.start_leader_turn()
    player.technologies["alchemy"] = TechnologyState(ALCHEMY)
    legal = game.legal_actions(0)
    upgrade = next(action for action in legal if isinstance(action, Upgrade)
                   and action.source_id == "philosophy" and action.target_id == "alchemy"
                   and action.use_gutenberg)
    game.apply(0, upgrade)
    assert player.gutenberg_used_this_turn and player.culture == 4
    player.start_leader_turn()
    player.available_civil_actions = 2
    legal = game.legal_actions(0)
    assert TakeCard(12, use_gutenberg=True) in legal
    assert TakeCard(12) not in legal


def test_zizka_red_point_does_not_turn_farms_into_strength_or_culture_without_tactics():
    player = PlayerBoard.initial(0, turn_order=0)
    player.technologies["agriculture"].workers = 3
    player.available_civil_actions = 4
    player.available_military_actions = player.base_military_actions
    red, strength, culture = (
        player.base_military_actions, player.base_strength, player.base_culture_production,
    )
    player.appoint_leader("zizka-test", "jan_zizka")
    assert player.base_military_actions == red + 1
    assert player.available_military_actions == red + 1
    assert player.base_strength == strength
    assert player.base_culture_production == culture
    player.lose_leader()
    assert player.base_military_actions == red
    assert player.available_military_actions <= red


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_zizka_natural_appointment_red_badge_expiry_and_replay(player_count):
    leader = next(card for card in AGE_I_LEADERS if card.id == "jan_zizka")
    selected = select_age_i(player_count, Random(220)).cards
    game = TTAGame(
        player_count,
        age_i_cards=(leader, *(card for card in selected if card.id != leader.id)),
        seed=220, _preordered=True,
    )
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if game.current_player == 0:
            take = next((action for action in game.legal_actions(0)
                         if isinstance(action, TakeCard)
                         and game.cards[game.public_board.civil_row[action.slot]].card.id == leader.id), None)
            if take is not None:
                game.apply(0, take)
            play = next((action for action in game.legal_actions(0)
                         if isinstance(action, PlayLeader) and action.leader_id == leader.id), None)
            if play is not None:
                game.apply(0, play)
                break
        finish_turn(game, game.current_player)
    player = game.players[0]
    assert player.leader_card_id == leader.id
    assert player.available_military_actions == player.base_military_actions == 3
    face = game.observation(0)["players"][0]["leader"]
    assert face["military_actions"] == 1
    assert face["effect_badges"] == []
    assert face["implementation_status"] == "implemented"
    assert "农场" in face["rules_zh"] and "每套已组成的部队" in face["rules_zh"]
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if player.leader is None:
            break
        finish_turn(game, game.current_player)
    assert player.leader is None, "Jan Žižka did not expire within test budget"
    assert player.base_military_actions == 2
    assert player.available_military_actions <= 2
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


@pytest.mark.parametrize("white_before_replacement, expected", [
    (1, 3), (2, 4), (3, 4), (4, 4),
])
def test_eleanor_replacement_refunds_three_but_never_exceeds_white_limit(white_before_replacement, expected):
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.appoint_leader("eleanor-test", "eleanor_of_aquitaine")
    player.available_civil_actions = white_before_replacement
    assert player.appoint_leader("moses-test", "moses") == "eleanor-test"
    assert player.available_civil_actions == expected
    assert player.leader_replaced_this_turn


def test_eleanor_loss_without_replacement_does_not_refund_and_invalid_replacement_is_atomic():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.appoint_leader("eleanor-test", "eleanor_of_aquitaine")
    player.available_civil_actions = 0
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.appoint_leader("moses-test", "moses")
    assert player == before
    assert player.lose_leader() == "eleanor-test"
    assert player.available_civil_actions == 0


def test_eleanor_face_and_status_include_all_three_abilities():
    leader = next(card for card in AGE_I_LEADERS if card.id == "eleanor_of_aquitaine")
    face = civil_card_display(leader)
    assert implementation_status(leader) == "implemented"
    assert "放置事件牌" in face.rules_zh
    assert "2张军事牌" in face.rules_zh
    assert "每弃置1张军事牌" in face.rules_zh
    assert "返还3个内政行动点" in face.rules_zh
    assert "待军事牌系统" not in face.rules_zh


def test_eleanor_natural_replacement_refund_replays_from_jsonl():
    eleanor = next(card for card in AGE_I_LEADERS if card.id == "eleanor_of_aquitaine")
    napoleon = next(card for card in AGE_II_LEADERS if card.id == "napoleon_bonaparte")
    age_i = select_age_i(2, Random(211)).cards
    age_ii = select_age_ii(2, Random(212)).cards
    game = TTAGame(
        2,
        age_i_cards=(eleanor, *(card for card in age_i if card.id != eleanor.id)),
        age_ii_cards=(napoleon, *(card for card in age_ii if card.id != napoleon.id)),
        seed=211, _preordered=True,
    )
    appointed = False
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if game.current_player == 0:
            for target in (eleanor, napoleon):
                if target is napoleon and not appointed:
                    continue
                take = next((action for action in game.legal_actions(0)
                             if isinstance(action, TakeCard)
                             and game.cards[game.public_board.civil_row[action.slot]].card.id == target.id), None)
                if take is not None:
                    game.apply(0, take)
                play = next((action for action in game.legal_actions(0)
                             if isinstance(action, PlayLeader) and action.leader_id == target.id), None)
                if play is not None:
                    before = game.players[0].available_civil_actions
                    game.apply(0, play)
                    if target is eleanor:
                        appointed = True
                    else:
                        assert game.players[0].available_civil_actions == min(
                            game.players[0].base_civil_actions, before + 2)
                        assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
                        return
        finish_turn(game, game.current_player)
    pytest.fail("Eleanor and the higher-age replacement were not played within test budget")


def test_isabella_ore_blue_tokens_replacement_and_invalid_loss_atomic():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    ore_rate, blue_bank = player.base_ore_production, player.blue_bank
    player.appoint_leader("isabella-test", "isabella_of_castile")
    assert player.base_ore_production == ore_rate + 1
    assert player.blue_bank == blue_bank + 2
    player.lose_leader()
    assert player.blue_bank == blue_bank and player.base_ore_production == ore_rate
    player.appoint_leader("isabella-again", "isabella_of_castile")
    player.blue_bank = 1
    player.technologies["bronze"].blue_tokens = 1
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.appoint_leader("moses-test", "moses")
    assert player == before
    loss = BlueTokenLoss(1, (("bronze", 1),))
    assert loss in player.blue_token_loss_plans(2)
    replacement = PlayLeader("moses", blue_loss=loss)
    assert action_from_data(action_to_data(replacement)) == replacement
    player.appoint_leader("moses-test", "moses", blue_loss=loss)
    assert player.blue_bank == 0
    assert player.technologies["bronze"].blue_tokens == 0
    assert player.base_ore_production == ore_rate


def test_isabella_printed_badges_colonization_and_end_turn_ore():
    card = next(c for c in AGE_I_LEADERS if c.id == "isabella_of_castile")
    selected = select_age_i(2, Random(197)).cards
    game = TTAGame(2, age_i_cards=(card, *(c for c in selected if c.id != card.id)),
                   seed=197, _preordered=True)
    face = game.observation(0)["civil_card_selection"][1]["leaders"]
    face = next(item for item in face if item["card_id"] == card.id)
    assert face["effect_badges"] == [
        {"kind": "ore_production", "value": 1},
        {"kind": "blue_tokens", "value": 2},
    ]
    assert face["implementation_status"] == "implemented"
    assert "1／3／6" in face["rules_zh"]
    game.phase = "civil_action"
    player = game.players[0]
    player.leader = next(key for key, item in game.cards.items() if item.card.id == card.id)
    player.leader_card_id = card.id
    player.blue_bank += 2
    player.technologies["bronze"].workers = 0
    before = player.ore
    finish_turn(game, 0)
    assert player.ore == before + 1


def test_isabella_replacement_lists_blue_return_choices_and_rejects_missing_choice():
    from tta.cards.civil.age_a_mix import select_age_a
    isabella = next(c for c in AGE_I_LEADERS if c.id == "isabella_of_castile")
    moses = next(c for c in LEADER_POOL if c.id == "moses")
    age_a = select_age_a(2, Random(201)).cards
    age_i = select_age_i(2, Random(202)).cards
    game = TTAGame(2, opening_cards=(moses, *(c for c in age_a if c.id != moses.id)),
                   age_i_cards=(isabella, *(c for c in age_i if c.id != isabella.id)),
                   seed=201, _preordered=True)
    game.phase = "civil_action"
    player = game.players[0]
    player.leader = next(key for key, item in game.cards.items()
                         if item.card.id == "isabella_of_castile")
    player.leader_card_id = "isabella_of_castile"
    player.civil_hand.append(next(key for key, item in game.cards.items()
                                  if item.card.id == "moses"))
    player.available_civil_actions = 4
    player.blue_bank = 1
    player.technologies["agriculture"].blue_tokens = 1
    player.technologies["bronze"].blue_tokens = 1
    choices = [action for action in game.legal_actions(0)
               if isinstance(action, PlayLeader) and action.leader_id == "moses"]
    assert {action.blue_loss for action in choices} == {
        BlueTokenLoss(1, (("agriculture", 1),)),
        BlueTokenLoss(1, (("bronze", 1),)),
    }
    before = deepcopy(player)
    with pytest.raises(IllegalAction):
        game.apply(0, PlayLeader("moses"))
    assert player == before
    game.apply(0, choices[0])
    assert player.leader_card_id == "moses" and player.blue_bank == 0
    assert sum(state.blue_tokens for state in player.technologies.values()) == 1


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_isabella_age_expiry_requires_owner_blue_return_choice(player_count):
    game = TTAGame(player_count, seed=198)
    owner_id = player_count - 1
    owner = game.players[owner_id]
    owner.leader = next(key for key, item in game.cards.items()
                        if item.card.id == "isabella_of_castile")
    owner.leader_card_id = "isabella_of_castile"
    owner.blue_bank = 1
    owner.technologies["bronze"].blue_tokens = 1
    game.current_age = 2
    game.phase = "civil_action"
    game.public_board.civil_deck = [next(key for key, item in game.cards.items()
                                     if item.card.age == 2)]
    finish_turn(game, 0)
    assert game.phase == "blue_token_return"
    assert game.current_player == owner_id
    assert game.legal_actions(1 if owner_id != 1 else 0) == ()
    choices = game.legal_actions(owner_id)
    assert choices and all(isinstance(action, ReturnBlueTokens) for action in choices)
    choice = next(action for action in choices
                  if action.blue_loss == BlueTokenLoss(1, (("bronze", 1),)))
    with pytest.raises(IllegalAction):
        game.apply(owner_id, ReturnBlueTokens(BlueTokenLoss(0, (("bronze", 2),))))
    assert owner.leader is not None and owner.technologies["bronze"].blue_tokens == 1
    assert action_from_data(action_to_data(choice)) == choice
    game.apply(owner_id, choice)
    assert owner.leader is None
    assert owner.blue_bank == 0 and owner.technologies["bronze"].blue_tokens == 0
    assert game.pending_blue_token_returns == []
    assert game.current_player == 1 and game.phase == "political_action"
    enter_action_phase(game)


def test_isabella_natural_blue_return_choice_replays_from_jsonl():
    leader = next(c for c in AGE_I_LEADERS if c.id == "isabella_of_castile")
    selected = select_age_i(2, Random(199)).cards
    game = TTAGame(2, age_i_cards=(leader, *(c for c in selected if c.id != leader.id)),
                   seed=199, _preordered=True)
    appointed = False
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if game.phase == "blue_token_return":
            break
        player_id = game.current_player
        if player_id == 0 and not appointed:
            for action in game.legal_actions(0):
                if (isinstance(action, TakeCard)
                        and game.cards[game.public_board.civil_row[action.slot]].card.id == leader.id):
                    game.apply(0, action)
                    break
            if PlayLeader(leader.id) in game.legal_actions(0):
                game.apply(0, PlayLeader(leader.id))
                appointed = True
        finish_turn(game, player_id)
    assert appointed
    assert game.phase == "blue_token_return"
    assert game.players[0].blue_bank < 2
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
    choice = game.legal_actions(0)[0]
    game.apply(0, choice)
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


@pytest.mark.parametrize("religion, theology, government_id, church, expected", [
    (0, 0, "despotism", False, 0), (1, 0, "theocracy", False, 2),
    (1, 2, "theocracy", False, 6), (1, 2, "theocracy", True, 10),
    (0, 0, "communism", True, 0),
])
def test_joan_only_temple_government_effective_smiles_raw_not_capped(religion, theology, government_id, church, expected):
    from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
    from tta.cards.civil.age_i_technologies import THEOLOGY, BREAD_AND_CIRCUSES, DRAMA
    player = PlayerBoard.initial(0, turn_order=0)
    if government_id != "despotism":
        player.government = CIVIL_TECHNOLOGIES_BY_ID[government_id]
    player.technologies["religion"].workers = religion
    player.technologies["theology"] = TechnologyState(THEOLOGY, workers=theology)
    player.technologies["bread_and_circuses"] = TechnologyState(BREAD_AND_CIRCUSES, workers=3)
    player.technologies["drama"] = TechnologyState(DRAMA, workers=1)
    player.wonder_card_ids["garden"] = "hanging_gardens"
    player.complete_wonder("garden")
    player.wonder_attached_leaders["garden"] = "homer-legacy"
    if church:
        player.wonder_card_ids["church"] = "st_peters_basilica"
        player.complete_wonder("church")
    strength, culture, red = player.base_strength, player.base_culture_production, player.base_military_actions
    player.available_civil_actions = 4
    player.appoint_leader("joan-test", "joan_of_arc")
    assert player.base_strength == strength + expected
    assert player.base_culture_production == culture + 1
    assert player.base_military_actions == red + 1
    assert player.base_happiness <= 8
    player.lose_leader()
    assert player.base_strength == strength
    assert player.base_culture_production == culture
    assert player.base_military_actions == red


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_joan_natural_appointment_printed_badges_production_expiry_and_replay(player_count):
    leader = next(c for c in AGE_I_LEADERS if c.id == "joan_of_arc")
    selected = select_age_i(player_count, Random(181)).cards
    game = TTAGame(player_count, age_i_cards=(leader, *(c for c in selected if c is not leader)),
                   seed=181, _preordered=True)
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if game.current_player == 0:
            take = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                         and game.cards[game.public_board.civil_row[a.slot]].card.id == leader.id), None)
            if take is not None:
                game.apply(0, take)
            play = next((a for a in game.legal_actions(0) if isinstance(a, PlayLeader)
                         and a.leader_id == leader.id), None)
            if play is not None:
                game.apply(0, play)
                break
        finish_turn(game, game.current_player)
    player = game.players[0]
    assert player.leader_card_id == leader.id
    assert player.available_military_actions == player.base_military_actions == 3
    face = game.observation(0)["players"][0]["leader"]
    assert face["military_actions"] == 1
    assert face["effect_badges"] == [{"kind": "culture", "value": 1}]
    assert face["implementation_status"] == "implemented"
    assert "查看当前事件牌堆顶部" in face["rules_zh"]
    before_culture = player.culture
    finish_turn(game, 0)
    assert player.culture == before_culture + 1
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if player.leader is None:
            break
        finish_turn(game, game.current_player)
    assert player.leader is None, "Joan did not expire within test budget"
    assert player.base_military_actions == 2
    assert player.available_military_actions <= 2
    assert player.base_culture_production == 0
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


@pytest.mark.parametrize("church, homer, destroyed", [
    (False, False, False), (True, False, False), (False, True, False),
    (True, True, False), (True, True, True), (True, False, True),
])
def test_michelangelo_raw_urban_wonder_happiness_homer_and_church(church, homer, destroyed):
    from tta.cards.civil.age_i_technologies import THEOLOGY, DRAMA, THEOCRACY
    player = PlayerBoard.initial(0, turn_order=0)
    player.technologies["religion"].workers = 2
    player.technologies["theology"] = TechnologyState(THEOLOGY, workers=2)
    player.technologies["drama"] = TechnologyState(DRAMA, workers=1)
    player.government = THEOCRACY  # Its smile must not earn extra Michelangelo culture.
    player.wonder_card_ids["garden"] = "hanging_gardens"
    player.complete_wonder("garden")
    if church:
        player.wonder_card_ids["church"] = "st_peters_basilica"
        player.complete_wonder("church")
    if homer:
        player.wonder_attached_leaders["garden"] = "homer-legacy"
    if destroyed:
        player.destroy_completed_wonder("garden")
    rate = player.base_culture_production
    player.available_civil_actions = 4
    player.appoint_leader("michelangelo-test", "michelangelo")
    urban = 7 + 5 * int(church)
    garden = (0 if destroyed else 2) + int(homer)
    if garden > 0:
        garden += int(church)
    expected = urban + garden + int(church)  # Church's own smile not amplified.
    assert player.base_culture_production == rate + expected
    assert player.base_happiness == 8  # Culture uses raw smiles, not the capped value.
    player.lose_leader()
    assert player.base_culture_production == rate


def test_michelangelo_church_self_not_enhanced_and_no_negative_culture():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.appoint_leader("michelangelo-test", "michelangelo")
    player.wonder_card_ids["church"] = "st_peters_basilica"
    player.complete_wonder("church")
    assert player.base_happiness == 1
    assert player.base_culture_production == 3  # Printed2 + one own smile.
    player.wonder_attached_leaders["church"] = "homer-legacy"
    assert player.base_happiness == 2
    assert player.base_culture_production == 4  # Still no self amplification.
    player.wonder_card_ids["kremlin"] = "kremlin"
    player.complete_wonder("kremlin")
    assert player.base_culture_production == 6  # Printed2, crying face grants nothing.


def test_michelangelo_wonder_take_cost_reward_invalid_and_departure():
    leader = next(c for c in AGE_I_LEADERS if c.id == "michelangelo")
    game = TTAGame(2, age_i_cards=(leader,), seed=181)
    game.phase = "civil_action"
    player = game.players[0]
    player.leader = next(key for key, c in game.cards.items() if c.card.id == leader.id)
    player.leader_card_id = leader.id
    player.available_civil_actions = 3
    wonder = next(key for key, c in game.cards.items() if c.card.kind.value == "wonder")
    for collection in (game.public_board.civil_row, game.public_board.civil_deck):
        if wonder in collection:
            collection.remove(wonder)
    game.public_board.civil_row[0] = wonder
    player.completed_wonders = ["completed-a", "ruined-a"]
    for key in player.completed_wonders:
        card = next(c for c in WONDER_POOL if c.id == "pyramids")
        game.cards[key] = CardInstance(key, card)
        player.wonder_card_ids[key] = card.id
    player.destroyed_wonders.add("ruined-a")
    assert game.observation(0)["civil_row_costs"][0] == 1
    before_ore = player.ore
    game.apply(0, TakeCard(0))
    assert player.available_civil_actions == 2
    assert player.ore == before_ore + 1
    before = deepcopy(game.observation(0))
    with pytest.raises(IllegalAction):
        game.apply(0, TakeCard(0))
    assert game.observation(0) == before
    player.lose_leader()
    game.public_board.civil_row[0] = wonder
    assert game.observation(0)["civil_row_costs"][0] == 3


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_michelangelo_natural_completed_wonder_take_replay_and_undo(player_count):
    from tta.agents.human import HumanAgent
    from tta.match.session import TTAMatch
    pyramid = next(c for c in WONDER_POOL if c.id == "pyramids")
    leader = next(c for c in AGE_I_LEADERS if c.id == "michelangelo")
    selected = select_age_i(player_count, Random(181)).cards
    age_a = select_age_a(player_count, Random(181)).cards
    game = TTAGame(player_count, (pyramid, *(c for c in age_a if c is not pyramid)), age_i_cards=(leader, *(c for c in selected if c is not leader)),
                   seed=181, _preordered=True)
    game.apply(0, TakeCard(0))
    action = None
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if game.current_player == 0 and game.phase != "opening":
            take_leader = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                                and game.cards[game.public_board.civil_row[a.slot]].card.id == leader.id), None)
            if take_leader is not None:
                game.apply(0, take_leader)
            play = next((a for a in game.legal_actions(0) if isinstance(a, PlayLeader)
                         and a.leader_id == leader.id), None)
            if play is not None:
                game.apply(0, play)
            build = next((a for a in game.legal_actions(0) if isinstance(a, BuildWonder)), None)
            if build is not None:
                game.apply(0, build)
            if game.players[0].completed_wonders and game.players[0].leader_card_id == leader.id:
                action = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                               and game.cards[game.public_board.civil_row[a.slot]].card.kind.value == "wonder"), None)
                if action is not None:
                    break
        finish_turn(game, game.current_player)
    assert action is not None, "Michelangelo wonder take unavailable within turn budget"
    before = deepcopy(game.observation(0))
    player = game.players[0]
    before_ore, before_white = player.ore, player.available_civil_actions
    cost = game.public_board.row_cost(action.slot)
    match = TTAMatch(game, [HumanAgent() for _ in range(player_count)])
    match.submit_human_action(0, action)
    assert player.available_civil_actions == before_white - cost
    assert player.ore == before_ore + 1
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
    match.undo(0)
    assert match.game.observation(0) == before


def leonardo_board():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.appoint_leader("leonardo-test", "leonardo_da_vinci")
    player.science = 100
    return player


@pytest.mark.parametrize("lab_workers, library_workers, higher_workers, bonus", [
    (0, 0, 0, 0), (1, 0, 0, 1), (2, 1, 0, 1), (0, 2, 0, 1), (2, 1, 1, 2),
])
def test_leonardo_science_highest_occupied_building_only(lab_workers, library_workers, higher_workers, bonus):
    from tta.cards.civil.age_i_technologies import ALCHEMY, PRINTING_PRESS
    from tta.cards.civil.age_ii_technologies import SCIENTIFIC_METHOD
    player = leonardo_board()
    player.technologies["alchemy"] = TechnologyState(ALCHEMY, workers=lab_workers)
    player.technologies["printing_press"] = TechnologyState(PRINTING_PRESS, workers=library_workers)
    player.technologies["scientific_method"] = TechnologyState(SCIENTIFIC_METHOD, workers=higher_workers)
    rate = player.base_science_production
    player.lose_leader()
    assert rate == player.base_science_production + bonus


@pytest.mark.parametrize("tech_id", ["irrigation", "iron", "alchemy", "code_of_laws", "swordsmen", "monarchy", "revolution"])
def test_leonardo_research_all_kinds_reward_once_and_invalid_atomic(tech_id):
    from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
    player = leonardo_board()
    player.available_civil_actions = player.base_civil_actions
    technology = CIVIL_TECHNOLOGIES_BY_ID["monarchy" if tech_id == "revolution" else tech_id]
    if technology.kind == TechnologyKind.GOVERNMENT:
        operation = lambda: player.change_government(technology, revolution=tech_id == "revolution")
    else:
        operation = lambda: player.research_technology(technology)
    before_ore, before_bank = player.ore, player.blue_bank
    operation()
    assert player.ore == before_ore + 1
    assert player.blue_bank == before_bank - 1
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        operation()
    assert player == before


def test_leonardo_no_bank_no_free_markers_and_failed_research_no_reward():
    from tta.cards.civil.age_i_technologies import IRRIGATION
    player = leonardo_board()
    player.blue_bank = 0
    player.research_technology(IRRIGATION)
    assert player.ore == player.blue_bank == 0
    player = leonardo_board()
    player.science = 0
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.research_technology(IRRIGATION)
    assert player == before


def test_leonardo_symbols_and_status_use_shared_vocabulary():
    from tta.cards.symbols import SYMBOLS
    card = next(c for c in AGE_I_LEADERS if c.id == "leonardo_da_vinci")
    rules = civil_card_display(card).rules_zh
    assert SYMBOLS["lab"] == "🧪"
    assert SYMBOLS["library"] == "📖"
    assert all(SYMBOLS[key] in rules for key in ("lab", "library", "science", "ore"))
    assert implementation_status(card) == "implemented"


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_leonardo_breakthrough_reward_once_natural_replay_and_undo(player_count):
    from tta.engine.actions import PlayTechnologyActionCard
    from tta.agents.human import HumanAgent
    from tta.match.session import TTAMatch
    selected = select_age_i(player_count, Random(181)).cards
    leader = next(c for c in AGE_I_LEADERS if c.id == "leonardo_da_vinci")
    targets = (leader, next(c for c in selected if c.id == "irrigation"),
               next(c for c in selected if c.id == "breakthrough"))
    game = TTAGame(player_count, age_i_cards=(*targets, *(c for c in selected if c not in targets)),
                   seed=181, _preordered=True)
    action = None
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if game.current_player == 0:
            for card in targets:
                take = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                             and game.cards[game.public_board.civil_row[a.slot]].card.id == card.id), None)
                if take is not None:
                    game.apply(0, take)
            play = next((a for a in game.legal_actions(0) if isinstance(a, PlayLeader)
                         and a.leader_id == leader.id), None)
            if play is not None:
                game.apply(0, play)
            if game.players[0].leader_card_id == leader.id:
                action = next((a for a in game.legal_actions(0) if isinstance(a, PlayTechnologyActionCard)
                               and a.card_id == "breakthrough" and a.technology_id == "irrigation"), None)
                if action is not None:
                    break
        finish_turn(game, game.current_player)
    assert action is not None, "Leonardo breakthrough unavailable within turn budget"
    player = game.players[0]
    before_ore, before_science = player.ore, player.science
    before = deepcopy(game.observation(0))
    match = TTAMatch(game, [HumanAgent() for _ in range(player_count)])
    match.submit_human_action(0, action)
    assert player.ore == before_ore + 1
    assert player.science == before_science - action.science_cost + action.science_gain
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
    match.undo(0)
    assert match.game.observation(0) == before


def test_columbus_description_matches_implemented_colonization():
    card = next(c for c in AGE_I_LEADERS if c.id == "christopher_columbus")
    rules = civil_card_display(card).rules_zh
    assert "政治行动" in rules
    assert "从游戏中移除" in rules
    assert "军事手牌中的一个地区" in rules
    assert "不需要牺牲任何军事单位" in rules
    assert "立即获得该地区及其奖励" in rules
    assert implementation_status(card) == "implemented"


def test_james_cook_is_implemented_without_static_colonization_bonus():
    card = next(card for card in AGE_II_LEADERS if card.id == "james_cook")
    rules = civil_card_display(card).rules_zh
    for phrase in ("最多弃置2张非奖励卡军事牌", "每弃置1张", "当前拥有1个殖民地", "每多1个再增加1"):
        assert phrase in rules
    assert implementation_status(card) == "implemented"

    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    before_culture = player.base_culture_production
    before_colonization = player.colonization_bonus
    player.appoint_leader("cook-test", card.id)
    assert player.base_culture_production == before_culture
    assert player.colonization_bonus == before_colonization


# Barbarossa: one red action for population plus one new unit, unlimited uses.


def barbarossa_board():
    player = PlayerBoard.initial(0, turn_order=0)
    player.appoint_leader("barbarossa-test", "frederick_barbarossa")
    player.available_military_actions = 2
    player.worker_pool = 0
    player.technologies["agriculture"].blue_tokens = 2
    player.technologies["bronze"].blue_tokens = 2
    player.blue_bank = 12
    return player


def test_barbarossa_repeated_red_only_direct_new_workers():
    player = barbarossa_board()
    for expected in (1, 2):
        food, ore = player.barbarossa_payment_plans("warriors")[0]
        player.recruit_with_barbarossa("warriors", food, ore)
        assert player.yellow_bank == 18 - expected
        assert player.worker_pool == 0
        assert player.technologies["warriors"].workers == 1 + expected
        assert player.food == player.ore == 2 - expected
        assert player.available_military_actions == 2 - expected
        assert player.available_civil_actions == 0
    assert not player.barbarossa_payment_plans("warriors")


@pytest.mark.parametrize("blocked", ["food", "ore", "red", "bank", "leader", "invalid_food", "invalid_ore"])
def test_barbarossa_failed_combination_is_atomic(blocked):
    player = barbarossa_board()
    food, ore = player.barbarossa_payment_plans("warriors")[0]
    if blocked == "food":
        player.technologies["agriculture"].blue_tokens = 0
    elif blocked == "ore":
        player.technologies["bronze"].blue_tokens = 0
    elif blocked == "red":
        player.available_military_actions = 0
    elif blocked == "bank":
        player.yellow_bank = 0
    elif blocked == "leader":
        player.lose_leader()
    elif blocked == "invalid_food":
        food = TokenPayment(())
    else:
        ore = TokenPayment(())
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.recruit_with_barbarossa("warriors", food, ore)
    assert player == before


def test_barbarossa_temporary_first_floor_and_food_frees_change_tokens():
    from tta.cards.civil.age_ii_technologies import COAL
    player = barbarossa_board()
    player.temporary_military_resources = 3
    player.temporary_military_actions = 1
    food, ore = player.barbarossa_payment_plans("warriors")[0]
    player.recruit_with_barbarossa("warriors", food, ore)
    assert player.ore == 2  # Discounted cost 1 uses temporary resources first.
    assert player.temporary_military_resources == 2
    assert player.temporary_military_actions == 0
    player = barbarossa_board()
    player.blue_bank = 0
    player.technologies["bronze"].blue_tokens = 0
    player.technologies["coal"] = TechnologyState(COAL, blue_tokens=1)
    assert player.payment_plans(TechnologyKind.MINE, 1) == (
        TokenPayment((("bronze", 1), ("coal", 0))),
    )  # Without change from food, paying 1 would overpay 2.
    food, ore = player.barbarossa_payment_plans("warriors")[0]
    player.recruit_with_barbarossa("warriors", food, ore)
    assert player.food == 1
    assert player.ore == 2
    assert player.blue_bank == 0


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_barbarossa_natural_legal_actions_api_costs_and_replay(player_count):
    leader = next(c for c in AGE_I_LEADERS if c.id == "frederick_barbarossa")
    selected = select_age_i(player_count, Random(181)).cards
    game = TTAGame(player_count, age_i_cards=(leader, *(c for c in selected if c is not leader)),
                   seed=181, _preordered=True)
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if game.current_player == 0:
            take = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                         and game.cards[game.public_board.civil_row[a.slot]].card.id == leader.id), None)
            if take is not None:
                game.apply(0, take)
            play = next((a for a in game.legal_actions(0) if isinstance(a, PlayLeader)
                         and a.leader_id == leader.id), None)
            if play is not None:
                game.apply(0, play)
                break
        finish_turn(game, game.current_player)
    player = game.players[0]
    assert player.leader_card_id == leader.id
    before_pool = player.worker_pool
    before_bank = player.yellow_bank
    before_units = player.technologies["warriors"].workers
    actions = [a for a in game.legal_actions(0) if isinstance(a, RecruitWithBarbarossa)]
    assert actions
    cost = game.observation(0)["players"][0]["leader_ability_costs"]["warriors"]
    assert cost == {"food": 1, "ore": 1}
    assert game.observation(0)["players"][0]["leader"]["implementation_status"] == "implemented"
    from tta.agents.human import HumanAgent
    from tta.match.session import TTAMatch
    match = TTAMatch(game, [HumanAgent() for _ in range(player_count)])
    before = deepcopy(game.observation(0))
    match.submit_human_action(0, actions[0])
    assert (player.worker_pool, player.yellow_bank, player.technologies["warriors"].workers) == (
        before_pool, before_bank - 1, before_units + 1)
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()
    match.undo(0)
    assert match.game.observation(0) == before
    match.submit_human_action(0, actions[0])
    assert match.game.observation(0) == game.observation(0)


# Genghis Khan: turn-end strength ranking, not culture production.


@pytest.mark.parametrize("strengths, eligible", [
    ((1, 1), True), ((1, 2), False),
    ((1, 2, 1), True), ((1, 2, 2), False),
    ((1, 2, 1, 1), True), ((1, 2, 3, 0), False),
])
def test_genghis_turn_end_ranking_and_ties(strengths, eligible):
    game = TTAGame(len(strengths), seed=181)
    game.phase = "civil_action"
    game.current_age = 1
    player = game.players[0]
    player.leader = "genghis-test"
    player.leader_card_id = "genghis_khan"
    for board, strength in zip(game.players, strengths):
        board.technologies["warriors"].workers = strength
    assert game.is_among_strongest_civilizations(0) == eligible
    assert player.base_culture_production == 0
    before = player.culture
    finish_turn(game, 0)
    assert player.culture == before + (3 if eligible else 0)
    finish_turn(game, 1)
    assert player.culture == before + (3 if eligible else 0)  # Only own turn.


def test_genghis_uprising_reward_and_departure():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.appoint_leader("genghis-test", "genghis_khan")
    assert player.culture == 0  # No reward for appointment.
    game = TTAGame(2, seed=181)
    game.players[0] = player
    game.phase = "civil_action"
    game.current_age = 1
    player.yellow_bank = 0
    player.worker_pool = 0
    assert player.faces_uprising
    science = player.science
    finish_turn(game, 0)
    assert player.science == science
    assert player.culture == 3
    player.lose_leader()
    player.on_turn_end(among_strongest=True)
    assert player.culture == 3
    player.appoint_leader("genghis-test", "genghis_khan")
    player.appoint_leader("napoleon-test", "napoleon")
    player.on_turn_end(among_strongest=True)
    assert player.culture == 3


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_genghis_natural_appointment_rewards_and_replays(player_count):
    leader = next(card for card in AGE_I_LEADERS if card.id == "genghis_khan")
    selected = select_age_i(player_count, Random(181)).cards
    game = TTAGame(player_count, age_i_cards=(leader, *(c for c in selected if c is not leader)),
                   seed=181, _preordered=True)
    appointed = False
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if game.current_player == 0:
            take = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                         and game.cards[game.public_board.civil_row[a.slot]].card.id == leader.id), None)
            if take is not None:
                game.apply(0, take)
            play = next((a for a in game.legal_actions(0) if isinstance(a, PlayLeader)
                         and a.leader_id == leader.id), None)
            if play is not None:
                game.apply(0, play)
                appointed = True
                break
        finish_turn(game, game.current_player)
    assert appointed, "Genghis Khan not appointed within test turn budget"
    player = game.players[0]
    before = player.culture
    assert player.base_culture_production == 0
    face = game.observation(0)["players"][0]["leader"]
    assert face["implementation_status"] == "implemented"
    assert "自动选择军力最高" in face["rules_zh"]
    finish_turn(game, 0)
    assert player.culture == before + 3  # Equal initial strength: own turn wins tie.
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


# Hippocrates: stored tokens survive the leader and release one per age.


def test_hippocrates_start_only_cap_and_departure():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.appoint_leader("hippocrates-1", "hippocrates")
    assert player.future_yellow_tokens == 0  # Appointment is not a turn start.
    for expected in (1, 2, 3, 3):
        player.start_leader_turn()
        assert player.future_yellow_tokens == expected
        assert (player.yellow_bank, player.worker_pool) == (18, 1)
    player.appoint_leader("joan-1", "joan_of_arc")
    player.start_leader_turn()
    assert player.future_yellow_tokens == 3
    player.lose_leader()
    assert player.future_yellow_tokens == 3


@pytest.mark.parametrize("bank", [0, 1, 2, 5])
def test_hippocrates_age_loss_before_release_and_persists_without_leader(bank):
    game = TTAGame(2, seed=181)
    player = game.players[0]
    player.yellow_bank = bank
    player.future_yellow_tokens = 3
    worker_pool = player.worker_pool
    workers = {key: state.workers for key, state in player.technologies.items()}
    for ending_age in (1, 2, 3):
        before = player.yellow_bank
        removed = player.yellow_tokens_out_of_game
        game._resolve_end_of_age(ending_age)
        assert player.yellow_bank == max(0, before - 2) + 1
        assert player.yellow_tokens_out_of_game == removed + min(2, before)
        assert player.future_yellow_tokens == 3 - ending_age
        assert player.worker_pool == worker_pool
        assert {key: state.workers for key, state in player.technologies.items()} == workers
    game._resolve_end_of_age(3)
    assert player.future_yellow_tokens == 0  # No phantom refill without a reserve.
    assert player.yellow_bank == 0


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_hippocrates_natural_turn_expiry_release_and_replay(player_count):
    selected = select_age_a(player_count, Random(181)).cards
    leader = next(card for card in LEADER_POOL if card.id == "hippocrates")
    game = TTAGame(player_count, (leader, *(c for c in selected if c is not leader)),
                   seed=181, _preordered=True)
    game.apply(0, TakeCard(0))
    for player_id in range(player_count):
        finish_turn(game, player_id)
    player = game.players[0]
    game.apply(0, PlayLeader("hippocrates"))
    assert player.future_yellow_tokens == 0
    card = game.observation(0)["players"][0]["leader"]
    assert card["implementation_status"] == "implemented"
    assert "黄色银行" in card["rules_zh"]
    before = deepcopy(game.observation(0))
    with pytest.raises(IllegalAction):
        game.apply(0, PlayLeader("hippocrates"))
    assert game.observation(0) == before
    for expected in (1, 2, 3, 3):
        stored_before = player.future_yellow_tokens
        finish_turn(game, game.current_player)
        assert player.future_yellow_tokens == stored_before  # Not refreshed at turn end.
        while game.current_player != 0:
            finish_turn(game, game.current_player)
        assert player.future_yellow_tokens == expected
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if game.current_age == 4:
            break
        finish_turn(game, game.current_player)
    assert game.current_age == 4, "Hippocrates fixture did not reach age IV"
    assert player.leader is None
    assert player.future_yellow_tokens == 0
    assert player.yellow_tokens_out_of_game == 6
    assert player.yellow_bank == 15  # 18 - 6 lost + 3 stored tokens.
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


# Cleopatra: restricted construction resources.


def cleopatra_game(player_count=2):
    selected = select_age_a(player_count, Random(181)).cards
    leader = next(card for card in LEADER_POOL if card.id == "cleopatra")
    game = TTAGame(player_count, (leader, *(card for card in selected if card is not leader)),
                   seed=181, _preordered=True)
    game.apply(0, TakeCard(0))
    for player_id in range(player_count):
        finish_turn(game, player_id)
    game.apply(0, PlayLeader("cleopatra"))
    return game


def give_card(game, card_id, *, wonder=False):
    key = next((key for key, instance in game.cards.items() if instance.card.id == card_id), None)
    if key is None:
        card = next(c for c in (*WONDER_POOL, *AGE_III_WONDERS) if c.id == card_id)
        key = f"test-{card_id}"
        game.cards[key] = CardInstance(key, card)
        game.players[0].wonder_card_ids[key] = card_id
    for collection in (game.public_board.civil_row, game.public_board.civil_deck,
                       *game.public_board.future_civil_decks.values()):
        if key in collection:
            collection.remove(key)
    player = game.players[0]
    if wonder:
        player.unfinished_wonder = key
        player.unfinished_wonder_progress = 0
    else:
        player.civil_hand.append(key)
    return key


def fund(player, amount=8):
    player.blue_bank += player.technologies["bronze"].blue_tokens - amount
    player.technologies["bronze"].blue_tokens = amount


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_appointment_city_build_forces_temporary_first_and_replays(player_count):
    game = cleopatra_game(player_count)
    player = game.players[0]
    assert player.leader_construction_resources == 1
    assert game.observation(0)["players"][0]["leader_construction_resources"] == 1
    ore = player.ore
    actions = [a for a in game.legal_actions(0) if isinstance(a, Build) and a.technology_id == "philosophy"]
    assert actions  # Initial 2 ore suffice for the 3-cost laboratory.
    game.apply(0, actions[0])
    assert player.ore == ore - 2
    assert player.leader_construction_resources == 0
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    for player_id in range(player_count):
        finish_turn(game, player_id)
        if player_id == 0:
            assert player.leader_construction_resources == 0
    assert player.leader_construction_resources == 1
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


def test_undiscounted_payment_is_rejected_without_mutation():
    game = cleopatra_game()
    player = game.players[0]
    fund(player)
    payment = player.payment_plans(TechnologyKind.MINE, 3)[0]
    before = deepcopy(player)
    with pytest.raises(IllegalAction):
        game.apply(0, Build("philosophy", payment))
    assert player == before
    with pytest.raises(BoardRuleError):
        player.build("philosophy", payment)
    assert player == before


@pytest.mark.parametrize("action_card", [False, True])
def test_city_upgrade_combines_action_discount_and_temporary_resources(action_card):
    game = cleopatra_game()
    player = game.players[0]
    fund(player)
    player.technologies["theology"] = TechnologyState(THEOLOGY)
    player.technologies["religion"].workers = 1
    if action_card:
        give_card(game, "urban_growth")
    actions = [a for a in game.legal_actions(0)
               if isinstance(a, PlayUpgradeActionCard if action_card else Upgrade)
               and a.source_id == "religion" and a.target_id == "theology"]
    assert actions
    ore = player.ore
    white = player.available_civil_actions
    game.apply(0, actions[0])
    assert player.ore == ore - (THEOLOGY.build_cost - 3 - 1 - int(action_card))
    assert player.leader_construction_resources == 0
    assert player.available_civil_actions == white - 1


@pytest.mark.parametrize("card_id, expected_ore, remaining", [
    ("urban_growth", 1, 0), ("urban_growth_i", 0, 0),
    ("urban_growth_ii", 0, 1), ("urban_growth_iii", 0, 1),
])
def test_city_action_discount_never_creates_resources(card_id, expected_ore, remaining):
    game = cleopatra_game()
    player = game.players[0]
    fund(player)
    give_card(game, card_id)
    action = next(a for a in game.legal_actions(0) if isinstance(a, PlayBuildActionCard)
                  and a.card_id == card_id and a.technology_id == "philosophy")
    ore = player.ore
    game.apply(0, action)
    assert player.ore == ore - expected_ore
    assert player.leader_construction_resources == remaining


@pytest.mark.parametrize("technology", ["agriculture", "bronze", "warriors"])
def test_farms_mines_and_military_cannot_spend_cleopatra_resources(technology):
    game = cleopatra_game()
    player = game.players[0]
    fund(player)
    action_type = BuildMilitaryUnit if technology == "warriors" else Build
    action = next(a for a in game.legal_actions(0) if isinstance(a, action_type)
                  and a.technology_id == technology)
    ore = player.ore
    game.apply(0, action)
    assert player.ore == ore - 2
    assert player.leader_construction_resources == 1


@pytest.mark.parametrize("engineering, stages", [(False, 1), (False, 2), (True, 1)])
def test_wonder_construction_and_engineering_spend_quota_once(engineering, stages):
    game = cleopatra_game()
    player = game.players[0]
    fund(player)
    give_card(game, "pyramids", wonder=True)
    player.technologies["masonry"] = TechnologyState(MASONRY)
    if engineering:
        give_card(game, "engineering_genius")
    action_type = PlayWonderActionCard if engineering else BuildWonder
    action = next(a for a in game.legal_actions(0) if isinstance(a, action_type)
                  and (engineering or a.stages == stages))
    ore = player.ore
    game.apply(0, action)
    assert player.ore == ore - (sum((3, 2)[:stages]) - 1 - 2 * int(engineering))
    assert player.leader_construction_resources == 0
    assert player.unfinished_wonder_progress == stages


def test_food_wonder_cannot_use_temporary_ore():
    game = cleopatra_game()
    player = game.players[0]
    give_card(game, "international_red_cross", wonder=True)
    player.technologies["agriculture"].blue_tokens = 5
    player.blue_bank -= 5
    action = next(a for a in game.legal_actions(0) if isinstance(a, BuildWonder))
    food = player.food
    game.apply(0, action)
    assert player.food == food - 3
    assert player.leader_construction_resources == 1


def test_quota_refreshes_only_at_action_phase_and_disappears_with_leader():
    game = cleopatra_game()
    player = game.players[0]
    player.leader_construction_resources = 0
    player.start_leader_turn()
    assert player.leader_construction_resources == 0
    game.action_phase_started = False
    game._start_action_phase()
    assert player.leader_construction_resources == 1
    player.leader_construction_resources = 0
    game._start_action_phase()
    assert player.leader_construction_resources == 0
    player.leader_construction_resources = 1
    player.appoint_leader("replacement", "moses")
    assert player.leader_construction_resources == 0
    player.appoint_leader("cleopatra", "cleopatra")
    assert player.leader_construction_resources == 1
    player.lose_leader()
    assert player.leader_construction_resources == 0


def test_expiry_clears_unused_resources():
    game = cleopatra_game()
    game._resolve_end_of_age(1)
    assert game.players[0].leader is None
    assert game.players[0].leader_construction_resources == 0


def test_construction_technology_discount_applies_before_temporary_ore():
    game = cleopatra_game()
    player = game.players[0]
    fund(player)
    player.technologies["theology"] = TechnologyState(THEOLOGY)
    player.technologies["masonry"] = TechnologyState(MASONRY)
    action = next(a for a in game.legal_actions(0) if isinstance(a, Build)
                  and a.technology_id == "theology")
    ore = player.ore
    game.apply(0, action)
    assert player.ore == ore - (player.effective_build_cost(THEOLOGY) - 1)
    assert player.leader_construction_resources == 0


def test_unused_quota_is_cleared_off_turn_and_never_accumulates():
    game = cleopatra_game()
    player = game.players[0]
    finish_turn(game, 0)
    assert player.leader_construction_resources == 0
    finish_turn(game, 1)
    assert player.leader_construction_resources == 1


def test_free_wonder_stage_still_requires_a_blue_marker():
    game = cleopatra_game()
    player = game.players[0]
    give_card(game, "pyramids", wonder=True)
    give_card(game, "engineering_genius")
    player.blue_bank = 0
    assert not any(isinstance(a, PlayWonderActionCard) for a in game.legal_actions(0))
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.build_wonder((3, 2, 1), 1, player.payment_plans(TechnologyKind.MINE, 0)[0],
                            resource_discount=2)
    assert player == before


def test_all_military_temporary_resources_are_mandatory_before_stored_ore():
    game = cleopatra_game()
    player = game.players[0]
    fund(player)
    player.leader_military_resources = 1
    player.temporary_military_resources = 3
    player.worker_pool = 2
    ore = player.ore
    for expected_budget in (2, 0):
        action = next(a for a in game.legal_actions(0) if isinstance(a, BuildMilitaryUnit))
        game.apply(0, action)
        assert player.ore == ore
        assert player.military_resource_budget == expected_budget
    assert player.leader_construction_resources == 1


# Confucius: removal rewards.


def confucius_game(player_count):
    selected = select_age_a(player_count, Random(193)).cards
    leader = next(card for card in LEADER_POOL if card.id == "confucius")
    game = TTAGame(player_count, (leader, *(c for c in selected if c is not leader)),
                   seed=193, _preordered=True)
    game.apply(0, TakeCard(0))
    for player_id in range(player_count):
        finish_turn(game, player_id)
    game.apply(0, PlayLeader("confucius"))
    return game


def test_removal_rewards_outgoing_leader_only_once():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.appoint_leader("confucius-1", "confucius")
    science = player.science
    assert player.lose_leader() == "confucius-1"
    assert player.science == science + 1
    assert player.lose_leader() is None
    assert player.science == science + 1


def test_replacement_rewards_confucius_and_retains_normal_refund():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.appoint_leader("confucius-1", "confucius")
    science, white = player.science, player.available_civil_actions
    assert player.appoint_leader("moses-1", "moses") == "confucius-1"
    assert player.science == science + 1
    assert player.available_civil_actions == white
    player.lose_leader()
    assert player.science == science + 1


def test_failed_replacement_does_not_reward_or_mutate():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 1
    player.appoint_leader("confucius-1", "confucius")
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.appoint_leader("moses-1", "moses")
    assert player == before
    player.available_civil_actions = 1
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.appoint_leader("moses-1", "moses", homer_wonder="invalid")
    assert player == before


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_ordinary_age_expiry_rewards_once_and_replays(player_count):
    game = confucius_game(player_count)
    player = game.players[0]
    assert player.science == 1  # Opening production; appointment does not reward.
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if player.leader is None:
            break
        finish_turn(game, game.current_player)
    assert player.leader is None, (
        f"Confucius did not expire within {MAX_LEADER_EXPIRY_TURNS} turns"
    )
    # No other science effects: one laboratory point per completed own turn,
    # plus exactly one Confucius departure point at the age boundary.
    own_turns = sum(row["player_id"] == 0 and row.get("action") == "end_turn"
                    for row in game.action_history)
    assert player.science == own_turns + 1
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


def test_discarded_hand_leader_does_not_trigger_removal_reward():
    game = confucius_game(2)
    player = game.players[0]
    instance_id = player.leader
    player.leader = None
    player.leader_card_id = None
    player.civil_hand.append(instance_id)
    science = player.science
    game._resolve_end_of_age(1)
    assert instance_id not in player.civil_hand
    assert player.science == science


def test_display_marks_confucius_event_abilities_as_implemented():
    card = next(c for c in LEADER_POOL if c.id == "confucius")
    assert implementation_status(card) == "implemented"
    assert "非事件军事牌" in civil_card_display(card).rules_zh


# Sun Tzu: fixed strength.


def test_fixed_strength_requires_appointment_and_ends_on_replacement():
    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = 4
    player.technologies["warriors"].workers = 0
    assert player.base_strength == 0
    player.appoint_leader("sun-tzu", "sun_tzu")
    assert player.base_strength == 1  # Flat bonus, not a per-unit bonus.
    player.technologies["warriors"].workers = 3
    assert player.base_strength == 4
    # High-age leader identity: this low-level test needs no hand/deck fixture.
    player.appoint_leader("napoleon", "napoleon")
    assert player.base_strength == 3


def test_sun_tzu_appointment_badge_expiry_and_replay():
    selected = select_age_a(2, Random(197)).cards
    leader = next(c for c in LEADER_POOL if c.id == "sun_tzu")
    game = TTAGame(2, (leader, *(c for c in selected if c is not leader)),
                   seed=197, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    strength = player.base_strength
    game.apply(0, PlayLeader("sun_tzu"))
    assert player.base_strength == strength + 1
    face = game.observation(0)["players"][0]["leader"]
    assert face["effect_badges"] == [{"kind": "strength", "value": 1}]
    assert face["implementation_status"] == "implemented"
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
    hand_before = len(player.military_hand)
    deck_before = len(game.military_decks[1])
    normal_draw = min(3, player.available_military_actions)
    finish_turn(game, 0)
    assert len(player.military_hand) - hand_before == normal_draw + 2
    assert deck_before - len(game.military_decks[1]) == normal_draw + 2
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
    for _ in range(MAX_LEADER_EXPIRY_TURNS):
        if player.leader is None:
            break
        finish_turn(game, game.current_player)
    assert player.leader is None, (
        f"Sun Tzu did not expire within {MAX_LEADER_EXPIRY_TURNS} turns"
    )
    assert player.base_strength == strength  # No invented tactics legacy bonus.
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)
