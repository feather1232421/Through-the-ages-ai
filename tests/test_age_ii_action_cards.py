from phase_helpers import finish_turn, enter_action_phase
"""Age II action cards use the same atomic engine actions as earlier ages."""

import pytest

from tta.cards.civil.action_cards import IMPLEMENTED_ACTION_CARD_IDS
from tta.cards.civil.age_ii_mix import BASE_DECK
from tta.cards.civil.age_i_technologies import IRRIGATION, THEOLOGY
from tta.cards.models import CivilKind
from tta.engine.actions import (
    Build,
    BuildMilitaryUnit,
    EndTurn,
    PlayActionCard,
    PlayBuildActionCard,
    PlayPopulationActionCard,
    PlayReserveActionCard,
    PlayTechnologyActionCard,
    PlayUpgradeActionCard,
    PlayWonderActionCard,
)
from tta.engine.game import TTAGame
from tta.engine.player_board import TechnologyState


def game_with_civil_phase(player_count=2, seed=301):
    game = TTAGame(player_count, seed=seed)
    while game.phase == "opening":
        finish_turn(game, game.current_player)
    return game


def put_in_hand(game, card_id, player_id=0):
    instance_id = next(
        key for key, instance in game.cards.items()
        if instance.card.id == card_id
    )
    for collection in (
        game.public_board.civil_row,
        game.public_board.civil_deck,
        *game.public_board.future_civil_decks.values(),
    ):
        if instance_id in collection:
            collection.remove(instance_id)
    game.players[player_id].civil_hand.append(instance_id)
    return instance_id


AGE_II_ACTION_IDS = {
    card.id for card in BASE_DECK if card.kind == CivilKind.ACTION
}


def test_every_age_ii_action_card_has_rules_and_chinese_display():
    assert len(AGE_II_ACTION_IDS) == 10
    assert AGE_II_ACTION_IDS <= IMPLEMENTED_ACTION_CARD_IDS
    game = game_with_civil_phase()
    for card_id in AGE_II_ACTION_IDS:
        put_in_hand(game, card_id)
    faces = {
        card["card_id"]: card
        for card in game.observation(0)["players"][0]["civil_hand"]
    }
    for card_id in AGE_II_ACTION_IDS:
        assert faces[card_id]["implementation_status"] == "implemented"
        assert faces[card_id]["name_zh"] != faces[card_id]["name_en"]
        assert faces[card_id]["rules_zh"]


@pytest.mark.parametrize("card_id,action_type,expected_cost", [
    ("rich_land_ii", PlayBuildActionCard, 0),
    ("urban_growth_ii", PlayBuildActionCard, 0),
])
def test_age_ii_development_cards_build_once_without_negative_cost(
        card_id, action_type, expected_cost):
    game = game_with_civil_phase()
    player = game.players[0]
    put_in_hand(game, card_id)
    target_id = "agriculture" if card_id == "rich_land_ii" else "philosophy"
    before_white = player.available_civil_actions
    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, action_type)
        and action.card_id == card_id
        and action.technology_id == target_id
    )
    assert action.resource_cost == expected_cost
    game.apply(0, action)
    assert player.available_civil_actions == before_white - 1
    assert player.technologies[target_id].workers == (3 if target_id == "agriculture" else 2)


def test_efficient_upgrade_only_upgrades_farm_mine_or_urban():
    game = game_with_civil_phase()
    player = game.players[0]
    put_in_hand(game, "efficient_upgrade_ii")
    player.technologies[IRRIGATION.id] = TechnologyState(IRRIGATION)
    player.technologies[THEOLOGY.id] = TechnologyState(THEOLOGY)
    player.technologies["religion"].workers = 1
    actions = [
        action for action in game.legal_actions(0)
        if getattr(action, "card_id", None) == "efficient_upgrade_ii"
    ]
    assert actions
    assert all(isinstance(action, PlayUpgradeActionCard) for action in actions)
    assert not any(action.source_id == "warriors" for action in actions)
    upgrade = next(
        action for action in actions
        if (action.source_id, action.target_id) == ("religion", "theology")
    )
    assert upgrade.resource_cost == 0
    before_white = player.available_civil_actions
    game.apply(0, upgrade)
    assert player.available_civil_actions == before_white - 1
    assert player.technologies["religion"].workers == 0
    assert player.technologies["theology"].workers == 1


def test_frugality_ii_pays_population_first_then_gains_three_food():
    game = game_with_civil_phase()
    player = game.players[0]
    put_in_hand(game, "frugality_ii")
    before_food = player.food
    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayPopulationActionCard)
        and action.card_id == "frugality_ii"
    )
    assert action.food_cost == 2
    game.apply(0, action)
    assert player.food == before_food - 2 + 3
    assert player.worker_pool == 2


def test_reserves_ii_gives_three_food_or_resources():
    game = game_with_civil_phase()
    player = game.players[0]
    put_in_hand(game, "reserves_ii")
    actions = [
        action for action in game.legal_actions(0)
        if isinstance(action, PlayReserveActionCard)
        and action.card_id == "reserves_ii"
    ]
    assert {action.gain_kind for action in actions} == {"food", "resources"}
    assert {action.amount for action in actions} == {3}
    before_ore = player.ore
    game.apply(0, next(action for action in actions
                       if action.gain_kind == "resources"))
    assert player.ore == before_ore + 3


def test_breakthrough_ii_researches_then_returns_three_science():
    game = game_with_civil_phase()
    player = game.players[0]
    put_in_hand(game, "breakthrough_ii")
    put_in_hand(game, IRRIGATION.id)
    player.science = IRRIGATION.research_cost
    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayTechnologyActionCard)
        and action.card_id == "breakthrough_ii"
        and action.technology_id == IRRIGATION.id
    )
    game.apply(0, action)
    assert player.science == 3
    assert IRRIGATION.id in player.technologies


def test_engineering_genius_ii_builds_one_wonder_stage_for_four_less():
    game = game_with_civil_phase()
    player = game.players[0]
    put_in_hand(game, "engineering_genius_ii")
    wonder_instance = next(
        key for key, instance in game.cards.items()
        if (instance.card.kind == CivilKind.WONDER
            and instance.card.age == 0
            and instance.card.wonder_costs[0] <= 4)
    )
    for collection in (
        game.public_board.civil_row,
        game.public_board.civil_deck,
        *game.public_board.future_civil_decks.values(),
    ):
        if wonder_instance in collection:
            collection.remove(wonder_instance)
    player.unfinished_wonder = wonder_instance
    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayWonderActionCard)
        and action.card_id == "engineering_genius_ii"
    )
    assert action.resource_cost == 0
    game.apply(0, action)
    assert player.unfinished_wonder_progress == 1


def test_revolutionary_idea_ii_gains_four_science_for_one_white():
    game = game_with_civil_phase()
    player = game.players[0]
    put_in_hand(game, "revolutionary_idea_ii")
    before_science = player.science
    before_white = player.available_civil_actions
    game.apply(0, PlayActionCard("revolutionary_idea_ii"))
    assert player.science == before_science + 4
    assert player.available_civil_actions == before_white - 1


def test_patriotism_ii_grants_three_temporary_resources_and_one_red():
    game = game_with_civil_phase()
    player = game.players[0]
    put_in_hand(game, "patriotism_ii")
    before_red = player.available_military_actions
    game.apply(0, PlayActionCard("patriotism_ii"))
    assert player.temporary_military_resources == 3
    assert player.temporary_military_actions == 1
    assert player.available_military_actions == before_red + 1
    finish_turn(game, 0)
    assert player.temporary_military_resources == 0
    assert player.temporary_military_actions == 0


def test_patriotism_ii_resources_carry_across_multiple_military_actions():
    game = game_with_civil_phase()
    player = game.players[0]
    put_in_hand(game, "patriotism_ii")
    player.worker_pool += 1
    player.yellow_bank -= 1
    game.apply(0, PlayActionCard("patriotism_ii"))

    first = next(
        action for action in game.legal_actions(0)
        if isinstance(action, BuildMilitaryUnit)
        and action.technology_id == "warriors"
    )
    before_ore = player.ore
    game.apply(0, first)
    assert player.ore == before_ore
    assert player.temporary_military_resources == 1

    second = next(
        action for action in game.legal_actions(0)
        if isinstance(action, BuildMilitaryUnit)
        and action.technology_id == "warriors"
    )
    game.apply(0, second)
    assert player.ore == before_ore - 1
    assert player.temporary_military_resources == 0


@pytest.mark.parametrize("player_count,stronger_players,expected", [
    (2, 1, 6),
    (3, 1, 3),
    (3, 2, 6),
    (4, 3, 6),
    (4, 1, 2),
    (4, 0, 0),
])
def test_wave_of_nationalism_ii_counts_stronger_civilizations_at_play_time(
        player_count, stronger_players, expected):
    game = game_with_civil_phase(player_count)
    player = game.players[0]
    put_in_hand(game, "wave_of_nationalism_ii")
    for opponent in game.players[1:1 + stronger_players]:
        opponent.technologies["warriors"].workers += 1
    before_red = player.available_military_actions
    game.apply(0, PlayActionCard("wave_of_nationalism_ii"))
    assert player.temporary_military_resources == expected
    assert player.available_military_actions == before_red
    finish_turn(game, 0)
    assert player.temporary_military_resources == 0


def test_wave_of_nationalism_resources_survive_civil_and_multiple_military_actions():
    game = game_with_civil_phase()
    player = game.players[0]
    put_in_hand(game, "wave_of_nationalism_ii")
    game.players[1].technologies["warriors"].workers += 1
    player.worker_pool += 2
    player.yellow_bank -= 2
    game.apply(0, PlayActionCard("wave_of_nationalism_ii"))

    civil_build = next(
        action for action in game.legal_actions(0)
        if isinstance(action, Build)
        and action.technology_id == "agriculture"
    )
    game.apply(0, civil_build)
    assert player.temporary_military_resources == 6

    before_ore = player.ore
    for remaining in (4, 2):
        build = next(
            action for action in game.legal_actions(0)
            if isinstance(action, BuildMilitaryUnit)
            and action.technology_id == "warriors"
        )
        game.apply(0, build)
        assert player.ore == before_ore
        assert player.temporary_military_resources == remaining
    finish_turn(game, 0)
    assert player.temporary_military_resources == 0
