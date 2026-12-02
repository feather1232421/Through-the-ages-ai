from phase_helpers import finish_turn, enter_action_phase
"""Age II technology data and cross-age engine integration."""

from tta.cards.civil.age_ii_mix import BASE_DECK
from tta.cards.civil.age_ii_technologies import (
    AGE_II_CIVIL_TECHNOLOGIES,
    ARCHITECTURE,
    CANNON,
    CAVALRYMEN,
    COAL,
    CONSTITUTIONAL_MONARCHY,
    JOURNALISM,
    JUSTICE_SYSTEM,
    NAVIGATION,
    OPERA,
    ORGANIZED_RELIGION,
    REPUBLIC,
    RIFLEMEN,
    SCIENTIFIC_METHOD,
    SELECTIVE_BREEDING,
    STRATEGY,
    TEAM_SPORTS,
)
from tta.cards.civil.technology_registry import (
    CIVIL_TECHNOLOGIES_BY_AGE,
    CIVIL_TECHNOLOGIES_BY_ID,
)
from tta.cards.models import CivilKind, TechnologyDefinition, TechnologyKind
from tta.engine.actions import (
    BuildMilitaryUnit,
    ChangeGovernment,
    DevelopTechnology,
    EndTurn,
)
from tta.engine.game import TTAGame
from tta.engine.player_board import BoardRuleError


def enter_first_civil_phase(game: TTAGame) -> None:
    while game.phase == "opening":
        finish_turn(game, game.current_player)


def put_in_hand(game: TTAGame, player_id: int, card_id: str) -> str:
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


def test_age_ii_rural_and_urban_values():
    assert (SELECTIVE_BREEDING.research_cost,
            SELECTIVE_BREEDING.build_cost,
            SELECTIVE_BREEDING.food) == (5, 6, 3)
    assert (COAL.research_cost, COAL.build_cost, COAL.ore) == (7, 8, 3)
    expected = {
        "scientific_method": (6, 8, 3, 0, 0, 0),
        "organized_religion": (4, 7, 0, 1, 0, 3),
        "team_sports": (5, 5, 0, 0, 2, 3),
        "journalism": (6, 8, 2, 2, 0, 0),
        "opera": (7, 8, 0, 3, 0, 1),
    }
    cards = (
        SCIENTIFIC_METHOD,
        ORGANIZED_RELIGION,
        TEAM_SPORTS,
        JOURNALISM,
        OPERA,
    )
    assert {
        card.id: (
            card.research_cost,
            card.build_cost,
            card.science_production,
            card.culture_production,
            card.strength,
            card.happiness,
        )
        for card in cards
    } == expected


def test_age_ii_military_government_and_special_values():
    for card in (RIFLEMEN, CAVALRYMEN, CANNON):
        assert (card.research_cost, card.build_cost, card.strength) == (6, 5, 3)
    assert (
        CONSTITUTIONAL_MONARCHY.research_cost,
        CONSTITUTIONAL_MONARCHY.revolution_cost,
        CONSTITUTIONAL_MONARCHY.civil_actions,
        CONSTITUTIONAL_MONARCHY.military_actions,
        CONSTITUTIONAL_MONARCHY.urban_building_limit,
    ) == (12, 6, 6, 4, 3)
    assert (
        REPUBLIC.research_cost,
        REPUBLIC.revolution_cost,
        REPUBLIC.civil_actions,
        REPUBLIC.military_actions,
        REPUBLIC.urban_building_limit,
    ) == (11, 2, 7, 2, 3)
    assert (STRATEGY.research_cost, STRATEGY.strength,
            STRATEGY.military_actions) == (8, 3, 2)
    assert (JUSTICE_SYSTEM.research_cost, JUSTICE_SYSTEM.civil_actions,
            JUSTICE_SYSTEM.blue_token_bonus) == (7, 1, 3)
    assert (NAVIGATION.research_cost, NAVIGATION.strength,
            NAVIGATION.colonization_bonus) == (6, 2, 3)
    assert (ARCHITECTURE.research_cost,
            ARCHITECTURE.urban_building_cost_reduction,
            ARCHITECTURE.wonder_stages_per_action) == (
                6, (0, 1, 2, 2), 3,
            )


def test_registry_covers_every_age_ii_technology_card_once():
    deck_ids = {
        card.id for card in BASE_DECK if card.kind == CivilKind.TECHNOLOGY
    }
    definition_ids = {card.id for card in AGE_II_CIVIL_TECHNOLOGIES}
    assert deck_ids == definition_ids
    assert CIVIL_TECHNOLOGIES_BY_AGE[2] == AGE_II_CIVIL_TECHNOLOGIES
    assert all(CIVIL_TECHNOLOGIES_BY_ID[card_id].age == 2
               for card_id in deck_ids)


def test_age_ii_technology_is_researchable_through_shared_registry():
    game = TTAGame(2, seed=211)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "coal")
    player.science = 7

    action = DevelopTechnology("coal")
    assert action in game.legal_actions(0)
    game.apply(0, action)

    assert player.science == 0
    assert player.technologies["coal"].card is COAL


def test_card_faces_expose_research_and_revolution_costs_for_ui():
    game = TTAGame(2, seed=217)
    enter_first_civil_phase(game)
    put_in_hand(game, 0, "coal")
    put_in_hand(game, 0, "republic")
    put_in_hand(game, 0, "theocracy")
    put_in_hand(game, 0, "justice_system")
    put_in_hand(game, 0, "architecture")

    faces = {
        card["card_id"]: card
        for card in game.observation(0)["players"][0]["civil_hand"]
    }

    assert (faces["coal"]["research_cost"],
            faces["coal"]["revolution_cost"]) == (7, None)
    assert (faces["republic"]["research_cost"],
            faces["republic"]["revolution_cost"]) == (11, 2)
    assert (faces["republic"]["civil_actions"],
            faces["republic"]["military_actions"]) == (7, 2)
    assert faces["theocracy"]["effect_badges"] == [
        {"kind": "culture", "value": 1},
        {"kind": "happiness", "value": 1},
        {"kind": "strength", "value": 1},
    ]
    assert faces["justice_system"]["effect_badges"] == [
        {"kind": "blue_tokens", "value": 3},
    ]
    assert faces["architecture"]["effect_badges"] == [
        {"kind": "wonder_stages", "value": 3},
        {"kind": "construction_discount", "value": "0/1/2/2"},
    ]


def test_architecture_costs_follow_replay_rules_version():
    import json

    setup = json.loads(TTAGame(2, seed=217).to_jsonl().splitlines()[0])
    for legacy, basic_cost in ((False, 3), (True, 2)):
        if legacy:
            del setup["rules_version"]
        game = TTAGame.from_jsonl(json.dumps(setup))
        assert json.loads(game.to_jsonl().splitlines()[0]) == setup
        enter_first_civil_phase(game)
        put_in_hand(game, 0, "architecture")
        player = game.players[0]
        player.science = ARCHITECTURE.research_cost
        game.apply(0, DevelopTechnology("architecture"))
        religion = player.technologies["religion"].card
        assert player.effective_build_cost(religion) == basic_cost
        assert player.effective_build_cost(ORGANIZED_RELIGION) == 5
        assert player.effective_upgrade_cost(religion, ORGANIZED_RELIGION) == 5 - basic_cost


def test_card_faces_expose_worker_production_from_rule_definitions():
    game = TTAGame(2, seed=219)
    enter_first_civil_phase(game)
    for card_id in ("irrigation", "iron", "theology",
                    "bread_and_circuses", "printing_press", "drama"):
        put_in_hand(game, 0, card_id)
    faces = {
        card["card_id"]: card
        for card in game.observation(0)["players"][0]["civil_hand"]
    }

    assert faces["irrigation"]["production"]["food"] == 2
    assert faces["iron"]["production"]["ore"] == 2
    assert (faces["theology"]["production"]["culture_production"],
            faces["theology"]["production"]["happiness"]) == (1, 2)
    assert (faces["bread_and_circuses"]["production"]["strength"],
            faces["bread_and_circuses"]["production"]["happiness"]) == (1, 2)
    assert (faces["printing_press"]["production"]["culture_production"],
            faces["printing_press"]["production"]["science_production"]) == (1, 1)
    assert (faces["drama"]["production"]["culture_production"],
            faces["drama"]["production"]["happiness"]) == (2, 1)


def test_age_ii_government_and_justice_system_apply_continuous_supply():
    game = TTAGame(2, seed=223)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "justice_system")
    player.science = 7
    bank_before = player.blue_bank

    game.apply(0, DevelopTechnology("justice_system"))

    assert player.base_civil_actions == 5
    assert player.blue_bank == bank_before + 3

    put_in_hand(game, 0, "republic")
    player.science = 11
    player.available_civil_actions = player.base_civil_actions
    game.apply(0, ChangeGovernment("republic"))
    assert player.government is REPUBLIC
    assert player.base_civil_actions == 8
    assert player.base_military_actions == 2


def test_losing_justice_system_requires_explicit_stored_token_choice():
    game = TTAGame(2, seed=225)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "justice_system")
    player.science = 7
    game.apply(0, DevelopTechnology("justice_system"))
    player.technologies["agriculture"].blue_tokens = 2
    player.technologies["bronze"].blue_tokens = 3
    player.blue_bank = 2
    stored_before = (
        player.technologies["agriculture"].blue_tokens,
        player.technologies["bronze"].blue_tokens,
    )
    replacement = TechnologyDefinition(
        "future_civil_special",
        "Future Civil Special",
        "未来内政特殊科技",
        TechnologyKind.CIVIL_SPECIAL,
        age=3,
        research_cost=0,
    )
    player.available_civil_actions = player.base_civil_actions

    science_before = player.science
    actions_before = player.available_civil_actions
    try:
        player.research_technology(replacement)
    except BoardRuleError as error:
        assert str(error) == (
            "losing this technology requires a blue-token return choice"
        )
    else:  # pragma: no cover - makes a silent rules regression explicit.
        raise AssertionError("blue-token loss unexpectedly chose stored goods")

    assert player.blue_bank == 2
    assert player.science == science_before
    assert player.available_civil_actions == actions_before
    assert "justice_system" in player.technologies
    assert "future_civil_special" not in player.technologies
    assert (
        player.technologies["agriculture"].blue_tokens,
        player.technologies["bronze"].blue_tokens,
    ) == stored_before


def test_age_ii_artillery_can_be_researched_and_built_without_lower_level():
    game = TTAGame(2, seed=227)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "cannon")
    player.science = 6
    player.technologies["bronze"].blue_tokens = 5
    player.blue_bank -= 5

    game.apply(0, DevelopTechnology("cannon"))
    build = next(
        action for action in game.legal_actions(0)
        if isinstance(action, BuildMilitaryUnit)
        and action.technology_id == "cannon"
    )
    game.apply(0, build)

    assert player.technologies["cannon"].workers == 1
    assert player.technologies["cannon"].card.kind == TechnologyKind.ARTILLERY
    assert player.base_strength == 4
