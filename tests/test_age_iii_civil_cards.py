from phase_helpers import finish_turn, enter_action_phase
"""Age III civil technology and action-card integration."""

import pytest

from tta.cards.civil.action_cards import IMPLEMENTED_ACTION_CARD_IDS
from tta.cards.civil.age_iii_mix import BASE_DECK
from tta.cards.civil.age_iii_technologies import (
    AGE_III_CIVIL_TECHNOLOGIES,
    COMMUNISM,
    CIVIL_SERVICE,
    ENGINEERING,
    FUNDAMENTALISM,
    MECHANIZED_AGRICULTURE,
)
from tta.cards.civil.age_i_technologies import IRRIGATION
from tta.cards.models import CivilKind
from tta.engine.actions import (
    ChangeGovernment,
    DevelopTechnology,
    EndTurn,
    PlayActionCard,
    PlayBuildActionCard,
    PlayReserveActionCard,
    PlayUpgradeActionCard,
    PlayWonderActionCard,
)
from tta.engine.game import TTAGame
from tta.engine.player_board import TechnologyState


def civil_game(player_count=2):
    game = TTAGame(player_count, seed=409)
    while game.phase == "opening":
        finish_turn(game, game.current_player)
    return game


def put_in_hand(game, card_id):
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
    game.players[0].civil_hand.append(instance_id)


def action_for(game, action_type, card_id):
    return next(
        action for action in game.legal_actions(0)
        if isinstance(action, action_type)
        and getattr(action, "card_id", None) == card_id
    )


def test_age_iii_technologies_are_registered_and_observed():
    assert len(AGE_III_CIVIL_TECHNOLOGIES) == 17
    game = civil_game()
    for technology in AGE_III_CIVIL_TECHNOLOGIES:
        put_in_hand(game, technology.id)
    faces = {
        face["card_id"]: face
        for face in game.observation(0)["players"][0]["civil_hand"]
    }
    for technology in AGE_III_CIVIL_TECHNOLOGIES:
        assert faces[technology.id]["implementation_status"] == "implemented"
        assert faces[technology.id]["research_cost"] == technology.research_cost
        assert faces[technology.id]["name_zh"] == technology.name_zh
        assert faces[technology.id]["rules_zh"]


def test_military_technology_card_faces_show_printed_strength():
    game = civil_game()
    put_in_hand(game, "riflemen")
    put_in_hand(game, "modern_infantry")
    faces = {
        face["card_id"]: face
        for face in game.observation(0)["players"][0]["civil_hand"]
    }
    assert faces["riflemen"]["production"]["strength"] == 3
    assert faces["modern_infantry"]["production"]["strength"] == 5


def test_age_iii_printed_technology_values_match_local_card_sheets():
    expected = {
        # research, build, food, ore, science, culture, strength, happiness
        "mechanized_agriculture": (7, 8, 5, 0, 0, 0, 0, 0),
        "oil": (9, 11, 0, 5, 0, 0, 0, 0),
        "computers": (8, 11, 0, 0, 5, 0, 0, 0),
        "professional_sports": (7, 7, 0, 0, 0, 0, 4, 4),
        "multimedia": (9, 11, 0, 0, 3, 3, 0, 0),
        "movies": (10, 11, 0, 0, 0, 4, 0, 1),
        "modern_infantry": (10, 7, 0, 0, 0, 0, 5, 0),
        "tanks": (9, 7, 0, 0, 0, 0, 5, 0),
        "rockets": (8, 7, 0, 0, 0, 0, 5, 0),
        "air_forces": (12, 7, 0, 0, 0, 0, 5, 0),
    }
    actual = {
        card.id: (
            card.research_cost, card.build_cost, card.food, card.ore,
            card.science_production, card.culture_production,
            card.strength, card.happiness,
        )
        for card in AGE_III_CIVIL_TECHNOLOGIES
        if card.id in expected
    }
    assert actual == expected
    assert (COMMUNISM.research_cost, COMMUNISM.revolution_cost,
            COMMUNISM.civil_actions, COMMUNISM.military_actions,
            COMMUNISM.happiness) == (18, 1, 7, 5, -1)
    assert (FUNDAMENTALISM.research_cost, FUNDAMENTALISM.revolution_cost,
            FUNDAMENTALISM.civil_actions, FUNDAMENTALISM.military_actions,
            FUNDAMENTALISM.strength, FUNDAMENTALISM.science_production) == (
                16, 5, 6, 5, 6, -2,
            )


def test_age_iii_farm_can_be_researched_without_lower_age_prerequisite():
    game = civil_game()
    player = game.players[0]
    put_in_hand(game, MECHANIZED_AGRICULTURE.id)
    player.science = MECHANIZED_AGRICULTURE.research_cost
    action = DevelopTechnology(MECHANIZED_AGRICULTURE.id)
    assert action in game.legal_actions(0)
    game.apply(0, action)
    assert player.technologies[MECHANIZED_AGRICULTURE.id].card.food == 5
    assert player.science == 0


def test_civil_service_grants_two_civil_actions_and_three_blue_tokens():
    game = civil_game()
    player = game.players[0]
    put_in_hand(game, CIVIL_SERVICE.id)
    player.science = CIVIL_SERVICE.research_cost
    blue_bank_before = player.blue_bank
    game.apply(0, DevelopTechnology(CIVIL_SERVICE.id))

    assert player.base_civil_actions == 6
    assert player.available_civil_actions == 5
    assert player.blue_bank == blue_bank_before + 3
    face = game.observation(0)["players"][0]["technologies"][CIVIL_SERVICE.id]["card_face"]
    assert face["civil_actions"] == 2
    assert {"kind": "blue_tokens", "value": 3} in face["effect_badges"]


def test_communism_unhappy_face_and_fundamentalism_science_floor():
    game = civil_game()
    player = game.players[0]
    player.technologies["religion"].workers = 1
    put_in_hand(game, COMMUNISM.id)
    player.science = COMMUNISM.research_cost
    game.apply(0, ChangeGovernment(COMMUNISM.id))
    assert (player.base_civil_actions, player.base_military_actions) == (7, 5)
    assert player.base_happiness == 0
    assert player.government.urban_building_limit == 4

    player.science = FUNDAMENTALISM.research_cost
    put_in_hand(game, FUNDAMENTALISM.id)
    game.apply(0, ChangeGovernment(FUNDAMENTALISM.id))
    assert (player.base_civil_actions, player.base_military_actions) == (6, 5)
    assert player.base_strength == 7  # A warrior + printed government strength.
    assert player.base_science_production == 0  # A lab 1 minus 2, floored.


@pytest.mark.parametrize("uprising", [False, True])
def test_communism_flat_ore_bonus_is_stored_produced_and_removed(uprising):
    game = civil_game()
    player = game.players[0]
    base_ore = player.base_ore_production
    put_in_hand(game, COMMUNISM.id)
    player.science = COMMUNISM.research_cost
    game.apply(0, ChangeGovernment(COMMUNISM.id))
    view = game.observation(0)["players"][0]
    assert player.base_ore_production == base_ore + 1
    assert view["ore_production"] == base_ore + 1
    assert {"kind": "ore_production", "value": 1} in view["government_card_face"]["effect_badges"]
    assert "矿石产量 +1" in view["government_card_face"]["rules_zh"]
    if uprising:
        player.yellow_bank = 0
        player.worker_pool = 0
    ore_before = player.ore
    assert player.faces_uprising == uprising
    finish_turn(game, 0)
    assert player.ore == ore_before + (0 if uprising else base_ore + 1)
    finish_turn(game, 1)
    put_in_hand(game, FUNDAMENTALISM.id)
    player.science = FUNDAMENTALISM.research_cost
    game.apply(0, ChangeGovernment(FUNDAMENTALISM.id))
    assert player.base_ore_production == base_ore
    face = game.observation(0)["players"][0]["government_card_face"]
    assert not any(effect["kind"] == "ore_production" for effect in face["effect_badges"])


def test_engineering_replaces_construction_bonus_and_allows_four_stages():
    game = civil_game()
    player = game.players[0]
    player.technologies[ENGINEERING.id] = TechnologyState(ENGINEERING)
    assert player.wonder_stages_per_action == 4
    assert player.effective_build_cost(
        player.technologies["religion"].card,
    ) == 3
    assert player.effective_build_cost(IRRIGATION) == IRRIGATION.build_cost


def test_all_age_iii_action_cards_have_display_and_implemented_status():
    action_ids = {
        card.id for card in BASE_DECK if card.kind == CivilKind.ACTION
    }
    assert len(action_ids) == 8
    assert action_ids <= IMPLEMENTED_ACTION_CARD_IDS
    game = civil_game()
    for card_id in action_ids:
        put_in_hand(game, card_id)
    faces = {
        face["card_id"]: face
        for face in game.observation(0)["players"][0]["civil_hand"]
    }
    for card_id in action_ids:
        assert faces[card_id]["implementation_status"] == "implemented"
        assert faces[card_id]["name_zh"] != faces[card_id]["name_en"]
        assert faces[card_id]["rules_zh"]


@pytest.mark.parametrize("player_count,expected_gain", [(2, 6), (3, 3), (4, 2)])
def test_endowment_scores_per_more_cultured_civilization(player_count, expected_gain):
    game = civil_game(player_count)
    put_in_hand(game, "endowment_for_the_arts")
    game.players[0].culture = 2
    game.players[1].culture = 3
    for other in game.players[2:]:
        other.culture = 2
    game.apply(0, action_for(game, PlayActionCard, "endowment_for_the_arts"))
    assert game.players[0].culture == 2 + expected_gain


@pytest.mark.parametrize("player_count,expected_gain", [(2, 8), (3, 5), (4, 3)])
def test_military_build_up_per_stronger_civilization(player_count, expected_gain):
    game = civil_game(player_count)
    put_in_hand(game, "military_build_up")
    game.players[1].technologies["warriors"].workers += 1
    game.apply(0, action_for(game, PlayActionCard, "military_build_up"))
    assert game.players[0].temporary_military_resources == expected_gain
    assert game.players[0].temporary_military_actions == 0


def test_age_iii_immediate_and_reserve_card_values():
    game = civil_game()
    player = game.players[0]
    put_in_hand(game, "revolutionary_idea_iii")
    put_in_hand(game, "patriotism_iii")
    put_in_hand(game, "reserves_iii")
    before_science = player.science
    game.apply(0, action_for(game, PlayActionCard, "revolutionary_idea_iii"))
    assert player.science == before_science + 6
    before_red = player.available_military_actions
    game.apply(0, action_for(game, PlayActionCard, "patriotism_iii"))
    assert player.temporary_military_resources == 4
    assert player.available_military_actions == before_red + 1
    reserve = action_for(game, PlayReserveActionCard, "reserves_iii")
    assert reserve.amount == 4
    assert {action.gain_kind for action in game.legal_actions(0)
            if isinstance(action, PlayReserveActionCard)
            and action.card_id == "reserves_iii"} == {"food", "resources"}
    before_ore = player.ore
    game.apply(0, next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayReserveActionCard)
        and action.card_id == "reserves_iii"
        and action.gain_kind == "resources"
    ))
    assert player.ore == before_ore + 4


def test_age_iii_discount_cards_stay_atomic_and_never_refund_resources():
    game = civil_game()
    player = game.players[0]
    put_in_hand(game, "urban_growth_iii")
    build = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayBuildActionCard)
        and action.card_id == "urban_growth_iii"
        and action.technology_id == "philosophy"
    )
    assert build.resource_cost == 0
    before_ore = player.ore
    game.apply(0, build)
    assert player.ore == before_ore

    put_in_hand(game, "efficient_upgrade_iii")
    player.technologies[IRRIGATION.id] = TechnologyState(IRRIGATION)
    upgrades = [
        action for action in game.legal_actions(0)
        if getattr(action, "card_id", None) == "efficient_upgrade_iii"
    ]
    assert upgrades
    assert all(isinstance(action, PlayUpgradeActionCard) for action in upgrades)
    assert all(action.source_id != "warriors" for action in upgrades)


def test_engineering_genius_iii_builds_exactly_one_stage_for_five_less():
    game = civil_game()
    player = game.players[0]
    put_in_hand(game, "engineering_genius_iii")
    player.technologies[ENGINEERING.id] = TechnologyState(ENGINEERING)
    wonder_instance = next(
        key for key, instance in game.cards.items()
        if (instance.card.kind == CivilKind.WONDER
            and instance.card.age == 0
            and instance.card.wonder_costs[0] <= 5)
    )
    for collection in (
        game.public_board.civil_row,
        game.public_board.civil_deck,
        *game.public_board.future_civil_decks.values(),
    ):
        if wonder_instance in collection:
            collection.remove(wonder_instance)
    player.unfinished_wonder = wonder_instance
    actions = [
        action for action in game.legal_actions(0)
        if isinstance(action, PlayWonderActionCard)
        and action.card_id == "engineering_genius_iii"
    ]
    assert actions
    assert all(action.resource_cost == 0 for action in actions)
    game.apply(0, actions[0])
    assert player.unfinished_wonder_progress == 1
