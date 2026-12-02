"""Age II event effects through the normal political reveal."""

import pytest

from tta.cards.civil.age_a_mix import WONDER_POOL as AGE_A_WONDERS
from tta.cards.military.age_ii import AGE_II_MILITARY_INVENTORY
from tta.engine.actions import (
    EndTurn, PrepareEvent, SkipPoliticalAction, SubmitEventChoice,
)
from tta.engine.game import TTAGame
from tta.cards.civil.age_i_technologies import SWORDSMEN
from tta.cards.models import CardInstance, CivilKind
from tta.engine.player_board import TechnologyState


def event_card(card_id):
    return next(card for card, _ in AGE_II_MILITARY_INVENTORY
                if card.id == card_id)


def game_ready_to_reveal(card_id, player_count=3, starting_player=0):
    game = TTAGame(
        player_count,
        age_ii_military_cards=(event_card(card_id),) * 32,
        starting_player=starting_player, seed=19, _preordered=True,
    )
    for _ in range(player_count):
        game.apply(game.current_player, EndTurn())
    for _ in range(player_count):
        actor = game.current_player
        game.apply(actor, SkipPoliticalAction())
        game.apply(actor, EndTurn())
    assert game.current_player == starting_player
    assert game.phase == "political_action"
    game.current_age = 2
    game.players[starting_player].military_hand.append(
        game.military_decks[2].pop(0))
    game.public_board.current_events.insert(0, game.military_decks[2].pop(0))
    return game


def reveal(game):
    begin_reveal(game)
    assert game.phase == "civil_action"


def begin_reveal(game):
    actor = game.current_player
    action = next(action for action in game.legal_actions(actor)
                  if isinstance(action, PrepareEvent))
    game.apply(actor, action)


def test_popularization_uses_current_science_production():
    game = game_ready_to_reveal("popularization_of_science")
    gains = [game._production_strength_values(player)["science_production"]
             for player in game.players]
    before = [player.culture for player in game.players]
    reveal(game)
    assert [player.culture for player in game.players] == [
        value + gain + 2 * int(index == 0)
        for index, (value, gain) in enumerate(zip(before, gains))
    ]


def test_national_pride_uses_culture_after_event_placement_and_revealer_tie():
    game = game_ready_to_reveal("national_pride", starting_player=1)
    for player in game.players:
        player.culture = 5
    reveal(game)
    assert [player.culture for player in game.players] == [5, 12, 5]


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_cold_war_rewards_two_strongest(player_count):
    game = game_ready_to_reveal("cold_war", player_count)
    ranking = game.event_strength_ranking(game.current_player)
    before = [player.science for player in game.players]
    reveal(game)
    count = 1 if player_count == 2 else 2
    assert [player.science for player in game.players] == [
        amount + 6 * int(index in ranking[:count])
        for index, amount in enumerate(before)
    ]


def test_prosperity_gives_food_up_to_eight_happiness():
    game = game_ready_to_reveal("prosperity")
    game.players[0].technologies["religion"].workers = 2
    before = [player.food for player in game.players]
    happiness = [player.base_happiness for player in game.players]
    reveal(game)
    assert [player.food for player in game.players] == [
        amount + min(8, faces) for amount, faces in zip(before, happiness)
    ]


def test_arms_industry_compares_researched_levels_and_grants_stored_ore():
    game = game_ready_to_reveal("arms_industry")
    game.players[1].technologies[SWORDSMEN.id] = TechnologyState(SWORDSMEN, 0)
    before = [player.ore for player in game.players]
    reveal(game)
    assert [player.ore - amount for player, amount in zip(game.players, before)] == [
        4, 6, 4,
    ]


def test_emigration_uses_discontent_snapshot_and_allows_multiple_worker_removals():
    game = game_ready_to_reveal("emigration", 2)
    victim = game.players[1]
    victim.yellow_bank = 10
    victim.worker_pool = 0
    victim.technologies["agriculture"].workers = 2
    assert victim.discontent_workers == 3
    before = victim.yellow_bank
    begin_reveal(game)
    assert game.phase == "event_choice"
    for remaining in (2, 1):
        assert game.decision_player_ids() == (1,)
        action = next(action for action in game.legal_actions(1)
                      if isinstance(action, SubmitEventChoice)
                      and action.technology_id == "agriculture")
        game.apply(1, action)
        assert victim.yellow_bank == before + 3 - remaining
    assert game.phase == "civil_action"
    assert victim.technologies["agriculture"].workers == 0


def test_refugees_uses_the_weakest_players_population_choice():
    game = game_ready_to_reveal("refugees", 2)
    game.players[0].technologies["warriors"].workers = 3
    victim = game.players[1]
    victim.worker_pool = 0
    before = victim.yellow_bank
    begin_reveal(game)
    assert game.decision_player_ids() == (1,)
    action = next(action for action in game.legal_actions(1)
                  if isinstance(action, SubmitEventChoice))
    game.apply(1, action)
    assert game.phase == "civil_action"
    assert victim.yellow_bank == before + 1


def test_crime_wave_lets_weak_civilizations_choose_stored_blue_tokens():
    game = game_ready_to_reveal("crime_wave", 3)
    game.players[0].technologies["warriors"].workers = 5
    for player in game.players[1:]:
        player.blue_bank = 0
        player.technologies["agriculture"].blue_tokens = 1
        player.culture = 5
    begin_reveal(game)
    assert set(game.decision_player_ids()) == {1, 2}
    for player_id in (1, 2):
        action = next(action for action in game.legal_actions(player_id)
                      if isinstance(action, SubmitEventChoice)
                      and action.technology_id == "agriculture")
        game.apply(player_id, action)
    assert game.phase == "civil_action"
    assert [player.culture for player in game.players[1:]] == [2, 2]
    assert all(player.technologies["agriculture"].blue_tokens == 0
               for player in game.players[1:])


def test_civil_unrest_uses_discontent_count_even_during_uprising():
    game = game_ready_to_reveal("civil_unrest", 2)
    player = game.players[1]
    player.yellow_bank = 10
    player.worker_pool = 0
    player.culture = 20
    before_blue = player.blue_bank
    assert player.discontent_workers == 3
    reveal(game)
    assert player.culture == 8
    assert player.blue_bank == before_blue - 1


def test_international_negotiations_only_offers_resources_the_weakest_has():
    game = game_ready_to_reveal("international_negotiations", 2)
    game.players[0].technologies["warriors"].workers = 5
    weakest = game.players[1]
    weakest.science = 4
    weakest.technologies["agriculture"].blue_tokens = 0
    weakest.technologies["bronze"].blue_tokens = 0
    begin_reveal(game)
    assert game.decision_player_ids() == (0,)
    actions = game.legal_actions(0)
    assert [action.choice for action in actions] == ["steal_science"]
    science_before = game.players[0].science
    game.apply(0, actions[0])
    assert game.phase == "civil_action"
    assert weakest.science == 1
    assert game.players[0].science == science_before + 3


def test_international_negotiations_skips_when_weakest_has_nothing_to_take():
    game = game_ready_to_reveal("international_negotiations", 2)
    game.players[0].technologies["warriors"].workers = 5
    weakest = game.players[1]
    weakest.science = 2
    weakest.technologies["agriculture"].blue_tokens = 0
    weakest.technologies["bronze"].blue_tokens = 0
    reveal(game)
    assert game.pending_event_choices is None
    assert weakest.science == 2


def test_economic_progress_resolves_corruption_before_mine_production():
    game = game_ready_to_reveal("economic_progress", 2)
    player = game.players[1]
    player.blue_bank = 6
    player.yellow_bank = 10
    player.technologies["bronze"].blue_tokens = 2
    player.technologies["agriculture"].blue_tokens = 2
    assert player.corruption == 2
    assert player.food_consumption == 2
    reveal(game)
    assert player.ore == 2
    assert player.food == 2


def test_iconoclasm_removes_leaders_from_earlier_ages():
    game = game_ready_to_reveal("iconoclasm", 2)
    old_leader = next((key, instance.card.id)
                      for key, instance in game.cards.items()
                      if instance.card.kind == CivilKind.LEADER
                      and instance.card.age == 0)
    current_leader = next((key, instance.card.id)
                          for key, instance in game.cards.items()
                          if instance.card.kind == CivilKind.LEADER
                          and instance.card.age == 2)
    game.players[0].leader, game.players[0].leader_card_id = old_leader
    game.players[1].leader, game.players[1].leader_card_id = current_leader
    reveal(game)
    assert game.players[0].leader is None
    assert old_leader[0] in game.public_board.discarded_civil
    assert game.players[1].leader == current_leader[0]


def test_ravages_of_time_lets_each_owner_choose_an_age_a_or_i_wonder():
    game = game_ready_to_reveal("ravages_of_time", 2)
    wonder = next(key for key, instance in game.cards.items()
                  if instance.card.kind == CivilKind.WONDER
                  and instance.card.age == 0)
    owner = game.players[1]
    owner.completed_wonders.append(wonder)
    before = owner.base_culture_production
    begin_reveal(game)
    assert game.decision_player_ids() == (1,)
    action = next(action for action in game.legal_actions(1)
                  if isinstance(action, SubmitEventChoice)
                  and action.instance_id == wonder)
    game.apply(1, action)
    assert game.phase == "civil_action"
    assert wonder in owner.destroyed_wonders
    assert owner.base_culture_production == before + 2


def test_ravages_of_time_destroys_roman_roads_and_returns_its_tokens():
    game = game_ready_to_reveal("ravages_of_time", 2)
    roads = next(card for card in AGE_A_WONDERS if card.id == "roman_roads")
    game.cards["test-roads"] = CardInstance("test-roads", roads)
    owner = game.players[1]
    owner.wonder_card_ids["test-roads"] = roads.id
    owner.complete_wonder("test-roads")
    assert owner.wonder_age_production(2, "science_production") == 1
    owner.technologies["bronze"].blue_tokens += owner.blue_bank
    owner.blue_bank = 0
    yellow_before = owner.yellow_bank
    blue_before = owner.technologies["bronze"].blue_tokens
    culture_rate_before = owner.base_culture_production

    begin_reveal(game)
    assert game.decision_player_ids() == (1,)
    action = next(action for action in game.legal_actions(1)
                  if isinstance(action, SubmitEventChoice)
                  and action.instance_id == "test-roads"
                  and action.blue_loss is not None
                  and action.blue_loss.from_technologies == (("bronze", 1),))
    game.apply(1, action)

    assert game.phase == "civil_action"
    assert "test-roads" in owner.completed_wonders
    assert "test-roads" in owner.destroyed_wonders
    assert owner.yellow_bank == yellow_before - 1
    assert owner.blue_bank == 0
    assert owner.technologies["bronze"].blue_tokens == blue_before - 1
    assert owner.wonder_age_production(2, "science_production") == 0
    assert owner.base_culture_production == culture_rate_before + 2


def test_politics_of_strength_draws_five_and_discards_three_hidden_cards():
    game = game_ready_to_reveal("politics_of_strength", 2)
    game.players[0].technologies["warriors"].workers = 5
    weakest = game.players[1]
    for _ in range(3):
        weakest.military_hand.append(game.military_decks[1].pop(0))
    strongest_hand = len(game.players[0].military_hand)
    weakest_hand = len(weakest.military_hand)
    begin_reveal(game)
    assert len(game.players[0].military_hand) == strongest_hand + 4
    assert game.decision_player_ids() == (1,)
    for _ in range(3):
        action = next(action for action in game.legal_actions(1)
                      if isinstance(action, SubmitEventChoice))
        game.apply(1, action)
        assert "instance_id" not in game.observation(0)[
            "last_event_choice_result"]["choices"][0]
    assert game.phase == "civil_action"
    assert len(weakest.military_hand) == weakest_hand - 3
    assert len(game.hidden_military_discards) >= 3


def test_politics_of_strength_scores_culture_in_final_age():
    game = game_ready_to_reveal("politics_of_strength", 2)
    game.current_age = 4
    game.players[0].technologies["warriors"].workers = 5
    game.players[1].culture = 4
    reveal(game)
    assert game.players[0].culture >= 5
    assert game.players[1].culture == 1


def test_terrorism_lets_lowest_culture_player_destroy_each_opponents_urban_worker():
    game = game_ready_to_reveal("terrorism", 3)
    game.players[0].culture = 10
    game.players[1].culture = 0
    game.players[2].culture = 10
    for player_id in (0, 2):
        game.players[player_id].technologies["religion"].workers = 1
    begin_reveal(game)
    assert game.decision_player_ids() == (1,)
    for target_id in (2, 0):
        action = next(action for action in game.legal_actions(1)
                      if isinstance(action, SubmitEventChoice)
                      and action.target_player_id == target_id
                      and action.technology_id == "religion")
        game.apply(1, action)
        assert game.players[target_id].technologies["religion"].workers == 0
    assert game.phase == "civil_action"


def test_freedom_of_movement_allows_sealed_pass_and_worker_transfer():
    game = game_ready_to_reveal("freedom_of_movement", 2)
    before = (
        game.players[0].technologies["agriculture"].workers,
        game.players[0].technologies["warriors"].workers,
    )
    begin_reveal(game)
    assert set(game.decision_player_ids()) == {0, 1}
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, SubmitEventChoice)
                  and action.choice == "move_worker"
                  and action.source_technology_id == "agriculture"
                  and action.technology_id == "warriors")
    game.apply(0, action)
    assert game.phase == "event_choice"
    game.apply(1, SubmitEventChoice("freedom_of_movement", "pass"))
    assert game.phase == "civil_action"
    assert game.players[0].technologies["agriculture"].workers == before[0] - 1
    assert game.players[0].technologies["warriors"].workers == before[1] + 1


def test_international_agreement_takes_cards_without_white_points_and_skips_next_politics():
    game = game_ready_to_reveal("international_agreement", 2)
    game.players[0].technologies["warriors"].workers = 5
    player = game.players[0]
    white_before = player.available_civil_actions
    begin_reveal(game)
    assert game.decision_player_ids() == (0,)
    choice = next(action for action in game.legal_actions(0)
                  if isinstance(action, SubmitEventChoice)
                  and action.choice == "take_card")
    card_id = game.public_board.civil_row[choice.slot]
    game.apply(0, choice)
    assert player.available_civil_actions == white_before
    assert card_id not in game.public_board.civil_row
    assert 0 in game.skip_next_political_action
    if game.phase == "event_choice":
        game.apply(0, SubmitEventChoice("international_agreement", "pass"))
    assert game.phase == "civil_action"
    assert len(game.public_board.civil_row) == 13
    game.action_phase_started = False
    game._start_political_phase()
    assert game.phase == "civil_action"
    assert 0 not in game.skip_next_political_action
