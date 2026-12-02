from phase_helpers import finish_turn, enter_action_phase
"""Wonder stage construction, blue markers, completion, and expiry."""

from dataclasses import replace
from copy import deepcopy
from random import Random

import pytest

from tta.cards.civil.age_a_mix import LEADER_POOL as AGE_A_LEADERS, WONDER_POOL as AGE_A_WONDERS, select_age_a
from tta.cards.civil.age_i_mix import LEADER_POOL as AGE_I_LEADERS, WONDER_POOL as AGE_I_WONDERS
from tta.cards.civil.age_ii_mix import WONDER_POOL as AGE_II_WONDERS
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.military.age_iii import AGE_III_MILITARY_INVENTORY
from tta.cards.civil.age_iii_mix import WONDER_POOL as AGE_III_WONDERS
from tta.cards.civil.age_i_technologies import MASONRY
from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
from tta.cards.models import CardInstance, CivilKind, MilitaryKind, TechnologyKind
from tta.engine.actions import (
    Build, BuildWonder, ChangeGovernment, ColonizeWithSuez, SkipSuezColonization,
    RevealUnitedNationsEvent, SkipUnitedNationsEvent, Destroy, Upgrade,
    DevelopTechnology, EndTurn, IncreasePopulation, PlayBuildActionCard, PlayTechnologyActionCard,
    PlayWonderActionCard, PrepareEvent, TakeCard,
    PlayLeader,
    UseWonderAbility,
    ExchangeWonderTokens,
    action_from_data, action_to_data,
)
from tta.engine.game import TTAGame
from tta.engine.player_board import BlueTokenLoss, BoardRuleError, PlayerBoard, TechnologyState, TokenGain


AGE_A_COSTS = {
    "library_of_alexandria": (1, 4, 1),
    "pyramids": (3, 2, 1),
    "colossus": (3, 3),
    "hanging_gardens": (2, 2, 2),
    "colosseum": (2, 1, 3),
    "roman_roads": (2, 1, 1, 1),
    "stonehenge": (1, 2, 2, 1),
    "acropolis": (2, 3),
}

AGE_I_COSTS = {
    "universitas_carolina": (3, 3, 3),
    "great_wall": (2, 2, 3, 2),
    "taj_mahal": (2, 4, 2),
    "st_peters_basilica": (1, 6, 1),
    "machu_picchu": (2, 3, 4),
    "himeji_castle": (4, 5),
    "forbidden_city": (1, 3, 3, 1),
    "silk_road": (2, 1, 1, 1, 2),
}

# Test safety budgets, not game-rule limits.
MAX_STAGE_WAIT_ROUNDS = 20
MAX_WONDER_CONSTRUCTION_STEPS = 100
MAX_REPLACEMENT_DISCOUNT_SETUP_ROUNDS = 40


def blue_token_total(game: TTAGame, player_id: int) -> int:
    player = game.players[player_id]
    return (
        player.blue_bank
        + sum(state.blue_tokens for state in player.technologies.values())
        + player.unfinished_wonder_progress
        + sum(player.wonder_blue_tokens.values())
    )


def assert_wonder_finished(player: PlayerBoard) -> None:
    """Check completion after an engine call mutates the aliased player board."""
    assert player.unfinished_wonder is None


def pyramids_game(seed: int = 101) -> TTAGame:
    selected = select_age_a(2, Random(seed)).cards
    pyramids = next(card for card in AGE_A_WONDERS if card.id == "pyramids")
    opening = (pyramids, *(card for card in selected if card is not pyramids))
    game = TTAGame(2, opening, seed=seed, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    return game


def library_game(seed: int = 107) -> TTAGame:
    selected = select_age_a(2, Random(seed)).cards
    library = next(card for card in AGE_A_WONDERS
                   if card.id == "library_of_alexandria")
    opening = (library, *(card for card in selected if card is not library))
    game = TTAGame(2, opening, seed=seed, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    return game


def colossus_game(seed: int = 109) -> TTAGame:
    selected = select_age_a(2, Random(seed)).cards
    colossus = next(card for card in AGE_A_WONDERS if card.id == "colossus")
    opening = (colossus, *(card for card in selected if card is not colossus))
    game = TTAGame(2, opening, seed=seed, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    return game


def gardens_game(seed: int = 111) -> TTAGame:
    selected = select_age_a(2, Random(seed)).cards
    gardens = next(card for card in AGE_A_WONDERS
                   if card.id == "hanging_gardens")
    opening = (gardens, *(card for card in selected if card is not gardens))
    game = TTAGame(2, opening, seed=seed, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    return game


def colosseum_game(seed: int = 115) -> TTAGame:
    selected = select_age_a(2, Random(seed)).cards
    colosseum = next(card for card in AGE_A_WONDERS
                     if card.id == "colosseum")
    opening = (colosseum, *(card for card in selected if card is not colosseum))
    game = TTAGame(2, opening, seed=seed, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    return game


def build_next_stages(game: TTAGame, stages: int = 1) -> None:
    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, BuildWonder) and action.stages == stages
    )
    game.apply(0, action)


def stonehenge_game(seed: int = 117) -> TTAGame:
    selected = select_age_a(2, Random(seed)).cards
    stonehenge = next(card for card in AGE_A_WONDERS if card.id == "stonehenge")
    opening = (stonehenge, *(card for card in selected if card is not stonehenge))
    game = TTAGame(2, opening, seed=seed, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    return game


def roman_roads_game() -> TTAGame:
    selected = select_age_a(2, Random(119)).cards
    roads = next(card for card in AGE_A_WONDERS if card.id == "roman_roads")
    game = TTAGame(2, (roads, *(card for card in selected if card is not roads)),
                   seed=119, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    return game


def acropolis_game() -> TTAGame:
    selected = select_age_a(2, Random(121)).cards
    acropolis = next(card for card in AGE_A_WONDERS if card.id == "acropolis")
    game = TTAGame(2, (acropolis, *(card for card in selected if card is not acropolis)),
                   seed=121, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    old_tokens = player.technologies["bronze"].blue_tokens
    player.technologies["bronze"].blue_tokens = 5
    player.blue_bank -= 5 - old_tokens
    build_next_stages(game)
    assert player.urban_building_limit == 2
    build_next_stages(game)
    return game


def test_acropolis_effects_peaceful_discount_and_breakthrough():
    for breakthrough in (False, True):
        game = acropolis_game()
        player = game.players[0]
        assert player.base_culture_production == 1
        assert player.base_strength == 2  # Warrior plus Acropolis.
        assert player.urban_building_limit == 3
        view = game.observation(0)["players"][0]
        assert view["government_details"]["urban_building_limit"] == 3
        face = view["completed_wonders"][0]
        assert face["effect_badges"] == [
            {"kind": "culture", "value": 1},
            {"kind": "strength", "value": 1},
        ]
        player.technologies["philosophy"].workers = 3
        player.technologies["religion"].workers = 1
        assert player.urban_building_count == 4
        for card_id in ("monarchy", "breakthrough"):
            player.civil_hand.append(next(
                key for key, instance in game.cards.items()
                if instance.card.id == card_id))
        monarchy = CIVIL_TECHNOLOGIES_BY_ID["monarchy"]
        discounted = monarchy.research_cost - 4
        player.science = discounted - 1
        assert ChangeGovernment("monarchy") not in game.legal_actions(0)
        assert not any(isinstance(action, PlayTechnologyActionCard)
                       and action.technology_id == "monarchy"
                       for action in game.legal_actions(0))
        player.science = discounted
        assert game.observation(0)["players"][0]["effective_research_costs"]["monarchy"] == discounted
        if breakthrough:
            action = next(action for action in game.legal_actions(0)
                          if isinstance(action, PlayTechnologyActionCard)
                          and action.technology_id == "monarchy")
            assert action.science_cost == discounted
            game.apply(0, action)
            assert player.science == action.science_gain
        else:
            game.apply(0, ChangeGovernment("monarchy"))
            assert player.science == 0
        assert player.urban_building_limit == 4
        culture_rate_before_loss = player.base_culture_production
        player.destroy_completed_wonder(player.completed_wonders[0])
        assert player.urban_building_limit == 3
        assert player.base_culture_production == culture_rate_before_loss - 1 + 2
        assert player.base_strength == 1


def test_acropolis_discount_floor_and_revolution_is_not_discounted():
    game = acropolis_game()
    player = game.players[0]
    player.technologies["philosophy"].workers = 20
    monarchy = CIVIL_TECHNOLOGIES_BY_ID["monarchy"]
    assert player.effective_research_cost(monarchy) == 0
    player.available_civil_actions = player.base_civil_actions
    player.science = monarchy.revolution_cost - 1
    with pytest.raises(BoardRuleError, match="not enough science"):
        player.change_government(monarchy, revolution=True)
    player.science = monarchy.revolution_cost
    player.change_government(monarchy, revolution=True)
    assert player.science == 0


def test_acropolis_loss_blocks_only_new_buildings_not_upgrade_or_destroy():
    game = acropolis_game()
    player = game.players[0]
    player.technologies["philosophy"].workers = 2
    player.worker_pool = 3
    player.technologies["bronze"].blue_tokens = 10
    player.blue_bank -= 10
    player.technologies["alchemy"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["alchemy"])
    player.civil_hand.append(next(key for key, instance in game.cards.items()
                                  if instance.card.id == "urban_growth_i"))
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, Build) and action.technology_id == "philosophy")
    game.apply(0, action)
    assert player.technologies["philosophy"].workers == 3
    player.destroy_completed_wonder(player.completed_wonders[0])
    assert player.technologies["philosophy"].workers == 3
    player.available_civil_actions = 4

    def assert_no_new_lab():
        assert not any(isinstance(action, (Build, PlayBuildActionCard))
                       and action.technology_id in {"philosophy", "alchemy"}
                       for action in game.legal_actions(0))
        payment = player.payment_plans(TechnologyKind.MINE, 3)[0]
        with pytest.raises(BoardRuleError, match="urban building limit"):
            player.build("philosophy", payment)

    assert_no_new_lab()
    upgrade = next(action for action in game.legal_actions(0)
                   if isinstance(action, Upgrade)
                   and action.source_id == "philosophy" and action.target_id == "alchemy")
    game.apply(0, upgrade)
    assert player.urban_building_count == 3
    game.apply(0, Destroy("alchemy"))
    assert player.urban_building_count == 2
    assert_no_new_lab()
    game.apply(0, Destroy("philosophy"))
    assert any(isinstance(action, Build) and action.technology_id == "philosophy"
               for action in game.legal_actions(0))


def complete_roman_roads(game: TTAGame) -> None:
    player = game.players[0]
    old_tokens = player.technologies["bronze"].blue_tokens
    player.technologies["bronze"].blue_tokens = 5
    player.blue_bank -= 5 - old_tokens
    for _ in range(4):
        build_next_stages(game)


def test_roman_roads_completion_adds_bank_tokens_without_actions():
    game = roman_roads_game()
    player = game.players[0]
    yellow_before = player.yellow_bank
    blue_total_before = blue_token_total(game, 0)
    complete_roman_roads(game)
    assert player.yellow_bank == yellow_before + 1
    assert blue_token_total(game, 0) == blue_total_before + 1
    assert player.base_civil_actions == 4
    assert player.base_military_actions == 2
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["civil_actions"] == face["military_actions"] == 0
    assert face["effect_badges"] == [
        {"kind": "yellow_tokens", "value": 1},
        {"kind": "blue_tokens", "value": 1},
    ]
    assert face["implementation_status"] == "implemented"


def test_roman_roads_production_and_observation_follow_current_age():
    for age, ore_bonus, science_bonus, culture_bonus in (
        (0, 0, 0, 0), (1, 1, 0, 0), (2, 0, 1, 0),
        (3, 0, 0, 2), (4, 0, 0, 2),
    ):
        game = roman_roads_game()
        complete_roman_roads(game)
        player = game.players[0]
        game.current_age = age
        view = game.observation(0)["players"][0]
        assert view["ore_production"] == player.base_ore_production + ore_bonus
        assert view["science_production"] == player.base_science_production + science_bonus
        assert view["culture_production"] == player.base_culture_production + culture_bonus
        ore_before, science_before, culture_before = player.ore, player.science, player.culture
        finish_turn(game, 0)
        assert player.ore == ore_before + player.base_ore_production + ore_bonus
        assert player.science == science_before + player.base_science_production + science_bonus
        assert player.culture == culture_before + player.base_culture_production + culture_bonus


def test_roman_roads_bonus_is_skipped_on_uprising_and_when_absent():
    game = roman_roads_game()
    complete_roman_roads(game)
    player = game.players[0]
    game.current_age = 3
    player.yellow_bank = 0
    player.worker_pool = 0
    assert player.faces_uprising
    before = (player.ore, player.science, player.culture)
    finish_turn(game, 0)
    assert (player.ore, player.science, player.culture) == before
    player.destroy_completed_wonder(player.completed_wonders[0])
    assert player.wonder_age_production(1, "ore") == 0
    assert player.wonder_age_production(2, "science_production") == 0
    assert player.wonder_age_production(3, "culture_production") == 0


def test_roman_roads_bank_gains_and_production_replay():
    game = roman_roads_game()
    player = game.players[0]
    for _ in range(4):
        for _ in range(MAX_STAGE_WAIT_ROUNDS):
            if any(isinstance(action, BuildWonder)
                   for action in game.legal_actions(0)):
                break
            finish_turn(game, 0)
            finish_turn(game, 1)
        assert any(isinstance(action, BuildWonder) for action in game.legal_actions(0)), (
            f"Roman Roads stage unavailable after {MAX_STAGE_WAIT_ROUNDS} waiting rounds"
        )
        build_next_stages(game)
    finish_turn(game, 0)
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.players[0].yellow_bank == player.yellow_bank
    assert blue_token_total(replay, 0) == blue_token_total(game, 0)


def test_roman_roads_loss_returns_bank_tokens_without_touching_workers():
    game = roman_roads_game()
    complete_roman_roads(game)
    player = game.players[0]
    yellow_before, blue_before = player.yellow_bank, player.blue_bank
    workers_before = {key: state.workers for key, state in player.technologies.items()}
    worker_pool_before = player.worker_pool
    stores_before = (player.food, player.ore)
    player.destroy_completed_wonder(player.completed_wonders[0])
    assert player.yellow_bank == yellow_before - 1
    assert player.blue_bank == blue_before - 1
    assert {key: state.workers for key, state in player.technologies.items()} == workers_before
    assert player.worker_pool == worker_pool_before
    assert (player.food, player.ore) == stores_before
    assert player.wonder_age_production(1, "ore") == 0


def test_roman_roads_empty_banks_require_explicit_storage_choice_atomically():
    for source_id, kind in (("coal", TechnologyKind.MINE),
                            ("irrigation", TechnologyKind.FARM)):
        game = roman_roads_game()
        complete_roman_roads(game)
        player = game.players[0]
        player.technologies[source_id] = TechnologyState(
            CIVIL_TECHNOLOGIES_BY_ID[source_id], blue_tokens=1)
        player.blue_bank -= 1
        player.technologies["bronze"].blue_tokens += player.blue_bank
        player.blue_bank = 0
        player.yellow_bank = 0
        wonder = player.completed_wonders[0]
        before = deepcopy(player)
        with pytest.raises(BoardRuleError, match="requires a blue-token return choice"):
            player.destroy_completed_wonder(wonder)
        assert player == before
        for invalid in (BlueTokenLoss(1), BlueTokenLoss(0, (("philosophy", 1),)),
                        BlueTokenLoss(0, ((source_id, 2),)), BlueTokenLoss(0)):
            with pytest.raises(BoardRuleError, match="invalid blue-token return choice"):
                player.destroy_completed_wonder(wonder, blue_loss=invalid)
            assert player == before
        loss = BlueTokenLoss(0, ((source_id, 1),))
        assert loss in player.blue_token_loss_plans(1)
        food_before, ore_before = player.food, player.ore
        total_before = blue_token_total(game, 0)
        player.destroy_completed_wonder(wonder, blue_loss=loss)
        assert player.yellow_bank == 0
        assert player.worker_pool == before.worker_pool
        assert {key: state.workers for key, state in player.technologies.items()} == {
            key: state.workers for key, state in before.technologies.items()}
        assert player.blue_bank == 0  # Returned to the box, not to blue bank.
        assert blue_token_total(game, 0) == total_before - 1
        assert player.food == food_before - (2 if kind == TechnologyKind.FARM else 0)
        assert player.ore == ore_before - (3 if kind == TechnologyKind.MINE else 0)


def test_destroy_completed_wonder_rejects_unfinished_unowned_and_repeated_calls():
    game = roman_roads_game()
    player = game.players[0]
    unfinished = player.unfinished_wonder
    for invalid in (unfinished, "not-owned"):
        before = deepcopy(player)
        with pytest.raises(BoardRuleError, match="not completed"):
            player.destroy_completed_wonder(invalid)
        assert player == before
    complete_roman_roads(game)
    wonder = player.completed_wonders[0]
    player.destroy_completed_wonder(wonder)
    assert player.completed_wonders == [wonder]
    before = deepcopy(player)
    with pytest.raises(BoardRuleError, match="already destroyed"):
        player.destroy_completed_wonder(wonder)
    assert player == before
    with pytest.raises(BoardRuleError, match="already completed"):
        player.complete_wonder(wonder)
    assert player == before


@pytest.mark.parametrize("spent", [False, True])
def test_destruction_returns_spent_action_tokens_first(spent):
    for card_id, factory, attribute in (
        ("pyramids", pyramids_game, "available_civil_actions"),
        ("colosseum", colosseum_game, "available_military_actions"),
    ):
        game = factory()
        player = game.players[0]
        wonder = player.unfinished_wonder
        player.unfinished_wonder = None
        player.complete_wonder(wonder)
        if card_id == "colosseum":
            player.temporary_military_actions = 2
        full = (player.base_civil_actions if card_id == "pyramids" else
                player.base_military_actions + player.temporary_military_actions)
        before = full - (2 if spent else 0)
        setattr(player, attribute, before)
        player.destroy_completed_wonder(wonder)
        assert getattr(player, attribute) == (before if spent else before - 1)
        assert player.base_culture_production == 2


def test_blue_token_loss_plans_use_bank_first_and_enumerate_shortfalls():
    player = roman_roads_game().players[0]
    player.blue_bank = 1
    player.technologies["agriculture"].blue_tokens = 1
    player.technologies["bronze"].blue_tokens = 2
    assert player.blue_token_loss_plans(1) == (BlueTokenLoss(1),)
    assert set(player.blue_token_loss_plans(2)) == {
        BlueTokenLoss(1, (("agriculture", 1),)),
        BlueTokenLoss(1, (("bronze", 1),)),
    }
    assert set(player.blue_token_loss_plans(3)) == {
        BlueTokenLoss(1, (("agriculture", 1), ("bronze", 1))),
        BlueTokenLoss(1, (("bronze", 2),)),
    }
    assert player.blue_token_loss_plans(5) == ()
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.apply_blue_token_loss(1, BlueTokenLoss(0, (("bronze", 1),)))
    assert player == before


def test_stonehenge_stage_rewards_completion_loss_and_replay():
    game = stonehenge_game()
    player = game.players[0]
    wonder = player.unfinished_wonder
    assert wonder is not None
    for printed_cost in (1, 2, 2, 1):
        for _ in range(MAX_STAGE_WAIT_ROUNDS):
            if any(isinstance(action, BuildWonder)
                   for action in game.legal_actions(0)):
                break
            finish_turn(game, 0)
            finish_turn(game, 1)
        science_before = player.science
        assert any(isinstance(action, BuildWonder) for action in game.legal_actions(0)), (
            f"Stonehenge stage unavailable after {MAX_STAGE_WAIT_ROUNDS} waiting rounds"
        )
        build_next_stages(game)
        assert player.science == science_before + printed_cost
        if player.unfinished_wonder is not None:
            assert player.base_culture_production == 0
            assert player.base_happiness == 0
    assert player.completed_wonders == [wonder]
    assert player.base_culture_production == 1
    assert player.base_happiness == 1
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == [
        {"kind": "culture", "value": 1},
        {"kind": "happiness", "value": 1},
    ]
    assert face["implementation_status"] == "implemented"
    assert "印刷费用" in face["rules_zh"]
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    science_before_loss = player.science
    player.destroy_completed_wonder(wonder)
    assert player.base_culture_production == 2
    assert player.base_happiness == 0
    assert player.science == science_before_loss


def test_stonehenge_masonry_rewards_all_completed_stages():
    game = stonehenge_game()
    player = game.players[0]
    player.technologies[MASONRY.id] = TechnologyState(MASONRY)
    player.technologies["bronze"].blue_tokens = 6
    player.blue_bank -= 6
    science_before = player.science
    build_next_stages(game, 2)
    assert player.science == science_before + 3
    assert player.unfinished_wonder_progress == 2
    build_next_stages(game, 2)
    assert player.science == science_before + 6
    assert player.base_culture_production == 1


def test_stonehenge_engineering_genius_uses_printed_not_discounted_cost():
    game = stonehenge_game()
    player = game.players[0]
    player.technologies[MASONRY.id] = TechnologyState(MASONRY)
    for card_id, expected_gain in (
        ("engineering_genius", 1), ("engineering_genius_i", 2),
    ):
        instance_id = next(
            key for key, instance in game.cards.items()
            if instance.card.id == card_id
            and key not in game.public_board.discarded_civil
        )
        player.civil_hand.append(instance_id)
        action = next(
            action for action in game.legal_actions(0)
            if isinstance(action, PlayWonderActionCard)
            and action.card_id == card_id
        )
        assert action.resource_cost == 0
        science_before = player.science
        progress_before = player.unfinished_wonder_progress
        game.apply(0, action)
        assert player.science == science_before + expected_gain
        assert player.unfinished_wonder_progress == progress_before + 1


def test_verified_age_a_and_i_wonder_stage_costs():
    assert {card.id: card.wonder_costs for card in AGE_A_WONDERS} == AGE_A_COSTS
    assert {card.id: card.wonder_costs for card in AGE_I_WONDERS} == AGE_I_COSTS


def test_red_cross_has_five_food_stages():
    card = next(card for card in AGE_III_WONDERS
                if card.id == "international_red_cross")
    assert card.wonder_cost_kind == "food"
    assert card.wonder_costs == (3, 3, 3, 3, 3)


def test_food_wonder_stage_spends_farm_food_not_mine_ore():
    game = pyramids_game()
    player = game.players[0]
    wonder_id = player.unfinished_wonder
    assert wonder_id is not None
    original = game.cards[wonder_id]
    food_wonder = replace(
        original.card, wonder_costs=(2,), wonder_cost_kind="food",
    )
    game.cards[wonder_id] = CardInstance(wonder_id, food_wonder)
    player.technologies["agriculture"].blue_tokens = 2
    player.blue_bank -= 2
    ore_before = player.ore

    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, BuildWonder))
    assert action.resource_cost == 2
    face = game.observation(0)["players"][0]["unfinished_wonder"]
    assert face["wonder_cost_kind"] == "food"
    game.apply(0, action)

    assert player.food == 0
    assert player.ore == ore_before
    assert_wonder_finished(player)
    assert game.cards[wonder_id].card.wonder_cost_kind == "food"


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_other_player_can_help_red_cross_once_per_turn_without_construction_bonus(player_count):
    game = TTAGame(player_count, seed=1)
    while game.phase == "opening":
        finish_turn(game, game.current_player)
    card_instance_id = next(
        key for key, instance in game.cards.items()
        if instance.card.id == "international_red_cross"
    )
    for collection in (
        game.public_board.civil_row,
        game.public_board.civil_deck,
        *game.public_board.future_civil_decks.values(),
    ):
        if card_instance_id in collection:
            collection.remove(card_instance_id)
    helper, owner = game.players[:2]
    owner.unfinished_wonder = card_instance_id
    owner.wonder_card_ids[card_instance_id] = "international_red_cross"
    helper.technologies[MASONRY.id] = TechnologyState(MASONRY)
    helper.technologies["agriculture"].blue_tokens = 3
    helper.blue_bank -= 3
    owner_blue_before = owner.blue_bank
    helper_white_before = helper.available_civil_actions
    helper_culture_before, owner_culture_before = helper.culture, owner.culture

    actions = [action for action in game.legal_actions(0)
               if isinstance(action, BuildWonder)
               and action.target_player_id == 1]
    assert len(actions) == 1
    action = actions[0]
    assert (action.stages, action.resource_cost) == (1, 3)
    assert action_from_data(action_to_data(action)) == action
    game.apply(0, action)

    assert owner.unfinished_wonder_progress == 1
    assert owner.blue_bank == owner_blue_before - 1
    assert helper.food == 0
    assert helper.available_civil_actions == helper_white_before - 1
    assert helper.assisted_red_cross_this_turn
    assert helper.culture == helper_culture_before + 6
    assert owner.culture == owner_culture_before
    from tta.engine.game import IllegalAction
    before = deepcopy(game.players)
    with pytest.raises(IllegalAction):
        game.apply(0, action)
    assert game.players == before  # Rejected repeat cannot award another 6 points.
    assert not any(
        isinstance(candidate, BuildWonder)
        and candidate.target_player_id == 1
        for candidate in game.legal_actions(0)
    )

    finish_turn(game, 0)
    assert not helper.assisted_red_cross_this_turn
    finish_turn(game, 1)
    for player_id in range(2, player_count):
        finish_turn(game, player_id)
    existing_food_tokens = helper.technologies["agriculture"].blue_tokens
    helper.technologies["agriculture"].blue_tokens = 3
    helper.blue_bank -= 3 - existing_food_tokens
    territories = [key for key, card in game.military_draw_cards.items()
                   if card.kind == MilitaryKind.TERRITORY]
    owner.colonies.append(territories[0])
    helper.colonies.append(territories[1])
    owner.unfinished_wonder_progress = 4
    owner.blue_bank = 12
    final_action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, BuildWonder) and action.target_player_id == 1
    )
    game.apply(0, final_action)
    assert helper.culture == helper_culture_before + 12
    assert owner.culture == owner_culture_before + 2
    assert_wonder_finished(owner)
    assert card_instance_id in owner.completed_wonders
    assert owner.blue_bank == 16
    assert card_instance_id not in helper.completed_wonders


def test_red_cross_assistance_round_trips_through_jsonl():
    opening = list(select_age_a(2, Random(42)).cards)
    red_cross = next(card for card in AGE_III_WONDERS
                     if card.id == "international_red_cross")
    opening[0] = replace(red_cross, age=0)
    game = TTAGame(2, tuple(opening), seed=42, _preordered=True)
    finish_turn(game, 0)
    game.apply(1, TakeCard(0))
    finish_turn(game, 1)
    for _ in range(2):
        finish_turn(game, 0)
        finish_turn(game, 1)

    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, BuildWonder)
                  and action.target_player_id == 1)
    game.apply(0, action)
    assert game.players[0].culture == 6
    assert game.players[1].culture == 0
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_red_cross_owner_multi_stage_rewards_food_and_no_engineering_genius(player_count):
    from tta.engine.game import IllegalAction

    game = TTAGame(player_count, seed=1)
    while game.phase == "opening":
        finish_turn(game, game.current_player)
    player = game.players[0]
    card = next(c for c in AGE_III_WONDERS if c.id == "international_red_cross")
    game.cards["red-cross-test"] = CardInstance("red-cross-test", card)
    player.unfinished_wonder = "red-cross-test"
    player.wonder_card_ids["red-cross-test"] = card.id
    player.technologies["engineering"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["engineering"])
    genius_key = next(key for key, instance in game.cards.items() if instance.card.id == "engineering_genius_iii")
    player.civil_hand.append(genius_key)
    for state in player.technologies.values():
        player.blue_bank += state.blue_tokens
        state.blue_tokens = 0
    player.blue_bank -= 15
    player.technologies["agriculture"].blue_tokens = 15
    total = blue_token_total(game, 0)
    culture, white = player.culture, player.available_civil_actions
    assert not any(isinstance(a, PlayWonderActionCard) for a in game.legal_actions(0))
    assert {a.stages for a in game.legal_actions(0) if isinstance(a, BuildWonder)} == {1, 2, 3, 4}
    face = game.observation(0)["players"][0]["unfinished_wonder"]
    assert face["wonder_cost_kind"] == "food"
    assert face["implementation_status"] == "implemented"
    assert "殖民地" in face["rules_zh"]
    build_next_stages(game, stages=4)
    assert player.culture == culture + 24
    assert player.food == 3 and player.ore == 0
    assert player.unfinished_wonder_progress == 4
    assert player.available_civil_actions == white - 1
    assert blue_token_total(game, 0) == total
    final = next(a for a in game.legal_actions(0) if isinstance(a, BuildWonder))
    before = deepcopy(game.players)
    with pytest.raises(IllegalAction):
        game.apply(0, replace(final, stages=2))
    assert game.players == before
    game.apply(0, final)
    assert player.culture == culture + 30
    assert player.food == 0
    assert_wonder_finished(player)
    assert player.available_civil_actions == white - 2
    assert blue_token_total(game, 0) == total
    assert all(other.culture == 0 for other in game.players[1:])


def test_pyramids_stages_use_blue_tokens_then_return_them_on_completion():
    game = pyramids_game()
    player = game.players[0]
    pyramids = player.unfinished_wonder
    assert pyramids is not None
    assert game.observation(0)["players"][0]["unfinished_wonder"][
        "wonder_costs"
    ] == [3, 2, 1]
    assert player.base_civil_actions == 4
    assert game.observation(0)["players"][0]["unfinished_wonder"][
        "implementation_status"] == "implemented"

    # Produce enough ore for the first stage.
    finish_turn(game, 0)
    finish_turn(game, 1)
    before_white = player.available_civil_actions
    build_next_stages(game)
    assert player.unfinished_wonder_progress == 1
    assert player.available_civil_actions == before_white - 1
    assert blue_token_total(game, 0) == 16

    finish_turn(game, 0)
    finish_turn(game, 1)
    build_next_stages(game)
    assert player.unfinished_wonder_progress == 2
    assert blue_token_total(game, 0) == 16

    finish_turn(game, 0)
    finish_turn(game, 1)
    before_last_stage_white = player.available_civil_actions
    build_next_stages(game)
    assert_wonder_finished(player)
    assert player.unfinished_wonder_progress == 0
    assert player.completed_wonders == [pyramids]
    assert player.base_civil_actions == 5
    assert player.available_civil_actions == before_last_stage_white
    assert game.observation(0)["players"][0]["civil_actions"] == 5
    assert game.observation(0)["players"][0]["completed_wonders"][0][
        "civil_actions"] == 1
    assert (player.blue_bank
            + sum(state.blue_tokens
                  for state in player.technologies.values())) == 16

    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()

    game._resolve_end_of_age(1)
    assert player.completed_wonders == [pyramids]
    assert pyramids not in game.public_board.discarded_civil

    player.destroy_completed_wonder(pyramids)
    assert player.base_civil_actions == 4
    assert player.available_civil_actions == min(before_last_stage_white, 4)
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert player.completed_wonders == [pyramids]
    assert player.destroyed_wonders == {pyramids}
    assert face["destroyed"] is True
    assert face["age"] == 0
    assert face["kind"] == "wonder"
    assert face["card_id"] == "pyramids"
    assert face["civil_actions"] == 0
    assert face["wonder_costs"] == []
    assert face["effect_badges"] == [{"kind": "culture", "value": 2}]
    assert "废墟" in face["rules_zh"]
    assert pyramids not in game.public_board.discarded_civil


def test_himeji_castle_completion_production_badges_and_destruction():
    game = TTAGame(2, seed=211)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    card = next(c for c in AGE_I_WONDERS if c.id == "himeji_castle")
    instance_id = "test-himeji-castle"
    game.cards[instance_id] = CardInstance(instance_id, card)
    player.wonder_card_ids[instance_id] = card.id
    player.unfinished_wonder = instance_id
    base_strength, base_culture = player.base_strength, player.base_culture_production
    player.technologies["bronze"].blue_tokens = 9
    player.blue_bank -= 9
    tokens = blue_token_total(game, 0)
    for stage in range(2):
        build_next_stages(game)
        assert player.base_strength == base_strength + (2 if stage == 1 else 0)
        assert player.base_culture_production == base_culture + (2 if stage == 1 else 0)
        assert blue_token_total(game, 0) == tokens
    assert_wonder_finished(player)
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == [
        {"kind": "culture", "value": 2}, {"kind": "strength", "value": 2},
    ]
    assert face["implementation_status"] == "implemented"
    assert "一个自己的军事单位" in face["rules_zh"]
    assert "可选择" in face["rules_zh"]
    assert "牺牲所选单位" in face["rules_zh"]
    assert "返回人口银行" in face["rules_zh"]
    assert "待军事结算接入" not in face["rules_zh"]
    culture = player.culture
    finish_turn(game, 0)
    assert player.culture == culture + base_culture + 2
    player.destroy_completed_wonder(instance_id)
    assert player.base_strength == base_strength
    assert player.base_culture_production == base_culture + 2
    assert instance_id in player.completed_wonders
    ruined = game.observation(0)["players"][0]["completed_wonders"][0]
    assert ruined["effect_badges"] == [{"kind": "culture", "value": 2}]
    assert "战争" not in ruined["rules_zh"]


def test_universitas_carolina_completion_production_badges_and_destruction():
    game = TTAGame(2, seed=211)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    card = next(c for c in AGE_I_WONDERS if c.id == "universitas_carolina")
    instance_id = "test-universitas-carolina"
    game.cards[instance_id] = CardInstance(instance_id, card)
    player.wonder_card_ids[instance_id] = card.id
    player.unfinished_wonder = instance_id
    base_science, base_culture = player.base_science_production, player.base_culture_production
    player.technologies["bronze"].blue_tokens = 9
    player.blue_bank -= 9
    for stage in range(3):
        build_next_stages(game)
        assert player.base_science_production == base_science + (2 if stage == 2 else 0)
        assert player.base_culture_production == base_culture + (1 if stage == 2 else 0)
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == [
        {"kind": "culture", "value": 1}, {"kind": "science", "value": 2},
    ]
    assert face["implementation_status"] == "implemented"
    science, culture = player.science, player.culture
    finish_turn(game, 0)
    assert (player.science, player.culture) == (science + base_science + 2, culture + base_culture + 1)
    player.destroy_completed_wonder(instance_id)
    assert player.base_science_production == base_science
    assert player.base_culture_production == base_culture + 2
    assert instance_id in player.completed_wonders


@pytest.mark.parametrize("wonder_id, expected_science, expected_culture", [
    ("himeji_castle", 1, 2),
    ("silk_road", 2, 2),
    ("universitas_carolina", 3, 1), ("great_wall", 1, 1),
    ("st_peters_basilica", 1, 2),
    ("forbidden_city", 1, 0),
    ("machu_picchu", 1, 0),
])
def test_age_i_production_wonder_natural_construction_replays(wonder_id, expected_science, expected_culture):
    from tta.cards.civil.age_i_mix import select_age_i

    selected = select_age_i(2, Random(213)).cards
    target_wonder = next(c for c in AGE_I_WONDERS if c.id == wonder_id)
    support_id = ("engineering_genius_i" if wonder_id == "st_peters_basilica"
                  else "patriotism_i" if wonder_id == "silk_road" else None)
    support_cards = tuple(c for c in selected if c.id == support_id)
    game = TTAGame(2, age_i_cards=(target_wonder, *support_cards,
                                  *(c for c in selected if c is not target_wonder and c not in support_cards)),
                   seed=213, _preordered=True)
    player = game.players[0]
    taken = False
    for _ in range(MAX_WONDER_CONSTRUCTION_STEPS):
        if player.completed_wonders:
            break
        if game.current_player == 0:
            if not taken:
                take = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                             and game.cards[game.public_board.civil_row[a.slot]].card.id
                             == wonder_id), None)
                if take is not None:
                        game.apply(0, take)
                        taken = True
            if support_cards:
                take_support = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                                     and game.cards[game.public_board.civil_row[a.slot]].card.id
                                     == support_id), None)
                if take_support is not None:
                    game.apply(0, take_support)
            if wonder_id == "silk_road" and player.action_card_bonus:
                from tta.engine.actions import PlayActionCard
                first_card = next((a for a in game.legal_actions(0)
                                   if isinstance(a, PlayActionCard)), None)
                if first_card is not None:
                    game.apply(0, first_card)
                    assert player.action_card_bonus_used_this_turn
                    assert player.temporary_military_actions == 2
                    replay = TTAGame.from_jsonl(game.to_jsonl())
                    assert replay.observation(0) == game.observation(0)
                    assert replay.players[0].action_card_bonus_used_this_turn
            # Spend accumulated food to avoid corruption blocking ore savings.
            population = next((a for a in game.legal_actions(0)
                               if isinstance(a, IncreasePopulation)), None)
            if population is not None:
                game.apply(0, population)
            build = next((a for a in game.legal_actions(0) if isinstance(a, BuildWonder)), None)
            if build is None and player.unfinished_wonder_progress == 1:
                build = next((a for a in game.legal_actions(0) if isinstance(a, PlayWonderActionCard)), None)
            if build is not None:
                game.apply(0, build)
        finish_turn(game, game.current_player)
    assert player.completed_wonders, (
        f"{wonder_id} not completed within {MAX_WONDER_CONSTRUCTION_STEPS} steps"
    )
    assert player.base_science_production == expected_science
    assert player.base_culture_production == expected_culture
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


def test_great_wall_counts_only_infantry_and_artillery_stacks_with_alexander_and_destroys():
    game = TTAGame(2, seed=217)
    player = game.players[0]
    wall = next(c for c in AGE_I_WONDERS if c.id == "great_wall")
    instance_id = "test-great-wall"
    game.cards[instance_id] = CardInstance(instance_id, wall)
    player.wonder_card_ids[instance_id] = wall.id
    player.unfinished_wonder = instance_id
    for card_id, workers in (("swordsmen", 2), ("cannon", 3), ("cavalrymen", 4), ("air_forces", 5)):
        player.technologies[card_id] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID[card_id], workers=workers)
    # Includes one initial warrior; an empty higher-level infantry technology adds nothing.
    player.technologies["riflemen"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["riflemen"])
    strength = player.base_strength
    culture, happiness = player.base_culture_production, player.base_happiness
    assert player.count_military_units(TechnologyKind.INFANTRY) == 3
    assert player.count_military_units(TechnologyKind.ARTILLERY) == 3
    assert player.military_unit_count == 15
    player.unfinished_wonder = None
    player.complete_wonder(instance_id)
    assert player.base_strength == strength + 6
    assert (player.base_culture_production, player.base_happiness) == (culture + 1, happiness + 1)
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == [{"kind": "culture", "value": 1}, {"kind": "happiness", "value": 1}]
    assert face["implementation_status"] == "implemented"
    player.available_civil_actions = 1
    player.appoint_leader("test-alexander", "alexander")
    assert player.base_strength == strength + 6 + 15
    player.destroy_completed_wonder(instance_id)
    assert player.base_strength == strength + 15
    assert player.base_happiness == happiness
    assert player.base_culture_production == culture + 2


def test_great_wall_bonus_tracks_recruit_upgrade_and_disband():
    from tta.engine.player_board import PlayerBoard

    player = PlayerBoard.initial(0, turn_order=0)
    player.wonder_card_ids["wall"] = "great_wall"
    player.complete_wonder("wall")
    player.available_military_actions = 3
    player.technologies["swordsmen"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["swordsmen"])
    player.blue_bank -= 10
    player.technologies["bronze"].blue_tokens = 10
    strength = player.base_strength
    player.build_military_unit("warriors", player.payment_plans(TechnologyKind.MINE, 2)[0])
    assert player.base_strength == strength + 2  # Printed strength 1 plus wall 1.
    cost = player.technologies["swordsmen"].card.build_cost - player.technologies["warriors"].card.build_cost
    player.upgrade_military_unit("warriors", "swordsmen", player.payment_plans(TechnologyKind.MINE, cost)[0])
    assert player.base_strength == strength + 3  # Upgrade retains one wall bonus.
    player.disband_military_unit("swordsmen")
    assert player.base_strength == strength


@pytest.mark.parametrize("slot, surcharge, expected", [(0, 0, 0), (5, 0, 0), (9, 0, 1), (0, 2, 1)])
def test_taj_mahal_take_discount_uses_replacement_fact_and_shared_price(slot, surcharge, expected):
    game = TTAGame(2, seed=219)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    taj = next(c for c in AGE_I_WONDERS if c.id == "taj_mahal")
    key = "test-taj"
    game.cards[key] = CardInstance(key, taj)
    game.public_board.civil_row[slot] = key
    player.completed_wonders = [f"existing-{i}" for i in range(surcharge)]
    old = next(c for c in AGE_A_LEADERS if c.id == "moses")
    new = next(c for c in AGE_I_LEADERS if c.id == "joan_of_arc")
    game.cards["old-leader"] = CardInstance("old-leader", old)
    game.cards["new-leader"] = CardInstance("new-leader", new)
    for existing in player.completed_wonders:
        game.cards[existing] = CardInstance(existing, AGE_A_WONDERS[0])
    player.appoint_leader("old-leader", "moses")
    assert not player.leader_replaced_this_turn
    full_cost = game.public_board.row_cost(slot) + surcharge
    assert game._take_card_cost(0, slot) == full_cost
    player.available_civil_actions = 0
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.appoint_leader("new-leader", "joan_of_arc")
    assert player == before
    player.available_civil_actions = 1
    player.appoint_leader("new-leader", "joan_of_arc")
    assert player.leader_replaced_this_turn
    assert game._take_card_cost(0, slot) == expected
    assert game.observation(0)["civil_row_costs"][slot] == expected
    player.available_civil_actions = expected
    assert TakeCard(slot) in game.legal_actions(0)
    game.apply(0, TakeCard(slot))
    assert player.available_civil_actions == 0
    assert player.unfinished_wonder == key
    finish_turn(game, 0)
    assert not player.leader_replaced_this_turn


def test_taj_mahal_completion_blue_supply_and_destruction():
    game = TTAGame(2, seed=221)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    taj = next(c for c in AGE_I_WONDERS if c.id == "taj_mahal")
    key = "test-taj"
    game.cards[key] = CardInstance(key, taj)
    player.wonder_card_ids[key] = taj.id
    player.unfinished_wonder = key
    culture, tokens = player.base_culture_production, blue_token_total(game, 0)
    player.blue_bank += player.technologies["bronze"].blue_tokens - 8
    player.technologies["bronze"].blue_tokens = 8
    for stage in range(3):
        build_next_stages(game)
        assert player.base_culture_production == culture + (3 if stage == 2 else 0)
    assert blue_token_total(game, 0) == tokens + 1
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == [{"kind": "culture", "value": 3}, {"kind": "blue_tokens", "value": 1}]
    bank = player.blue_bank
    player.destroy_completed_wonder(key)
    assert player.blue_bank == bank - 1
    assert blue_token_total(game, 0) == tokens
    assert player.base_culture_production == culture + 2


def test_taj_mahal_natural_replacement_discount_replays():
    from tta.cards.civil.age_a_mix import LEADER_POOL as AGE_A_LEADERS
    from tta.cards.civil.age_i_mix import LEADER_POOL as AGE_I_LEADERS, select_age_i

    old = next(c for c in AGE_A_LEADERS if c.id == "moses")
    new = next(c for c in AGE_I_LEADERS if c.id == "joan_of_arc")
    taj = next(c for c in AGE_I_WONDERS if c.id == "taj_mahal")
    opening = select_age_a(2, Random(223)).cards
    age_i = select_age_i(2, Random(223)).cards
    game = TTAGame(2, (old, *(c for c in opening if c.id != old.id)),
                   age_i_cards=(new, taj, *(c for c in age_i if c.id not in {new.id, taj.id})),
                   seed=223, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    game.apply(0, PlayLeader(old.id))
    player = game.players[0]
    for _ in range(MAX_REPLACEMENT_DISCOUNT_SETUP_ROUNDS):
        take_leader = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                            and game.cards[game.public_board.civil_row[a.slot]].card.id == new.id), None)
        if take_leader is not None:
            game.apply(0, take_leader)
        if PlayLeader(new.id) in game.legal_actions(0):
            game.apply(0, PlayLeader(new.id))
        take_taj = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                        and game.cards[game.public_board.civil_row[a.slot]].card.id == taj.id), None)
        if player.leader_replaced_this_turn and take_taj is not None:
            white = player.available_civil_actions
            expected = max(0, game.public_board.row_cost(take_taj.slot) - 2)
            game.apply(0, take_taj)
            assert player.available_civil_actions == white - expected
            break
        finish_turn(game, 0)
        finish_turn(game, 1)
    assert player.unfinished_wonder is not None, (
        f"Taj Mahal discounted take unavailable after {MAX_REPLACEMENT_DISCOUNT_SETUP_ROUNDS} rounds"
    )
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


@pytest.mark.parametrize("target_card, expected", [("hanging_gardens", 5), ("colossus", 3)])
def test_st_peters_counts_homer_with_wonder_once_and_preserves_homer_through_destruction(target_card, expected):
    from tta.engine.player_board import PlayerBoard

    player = PlayerBoard.initial(0, turn_order=0)
    player.wonder_card_ids.update({"church": "st_peters_basilica", "target": target_card})
    player.complete_wonder("target")
    player.wonder_attached_leaders["target"] = "homer-instance"
    attached_before = dict(player.wonder_attached_leaders)
    player.complete_wonder("church")
    assert player.base_happiness == expected
    assert player.wonder_attached_leaders == attached_before
    player.destroy_completed_wonder("target")
    assert player.base_happiness == 3  # Church 1, Homer 1, one source bonus 1.
    assert player.wonder_attached_leaders == attached_before
    assert "target" in player.completed_wonders
    player.destroy_completed_wonder("church")
    assert player.base_happiness == 1  # Homer survives both destructions.
    assert player.wonder_attached_leaders == attached_before


def test_st_peters_worker_sources_follow_build_upgrade_destroy_and_happiness_cap():
    from tta.engine.player_board import PlayerBoard

    player = PlayerBoard.initial(0, turn_order=0)
    player.wonder_card_ids["church"] = "st_peters_basilica"
    player.complete_wonder("church")
    assert player.base_happiness == 1  # Does not amplify itself.
    player.government = CIVIL_TECHNOLOGIES_BY_ID["monarchy"]  # Allow three temples.
    player.technologies["religion"].workers = 1
    player.technologies["theology"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["theology"], workers=1)
    player.technologies["drama"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["drama"])
    assert player.base_happiness == 6  # 1+2 from two workers, church 1, bonus 2.
    player.blue_bank += player.technologies["bronze"].blue_tokens - 8
    player.technologies["bronze"].blue_tokens = 8
    player.available_civil_actions = 3
    player.upgrade("religion", "theology", player.payment_plans(TechnologyKind.MINE, 2)[0])
    assert player.base_happiness == 7  # Two buildings with 2+1 each, plus church.
    player.build("theology", player.payment_plans(TechnologyKind.MINE, 5)[0])
    assert player.base_happiness == 8  # Raw 10, capped after amplification.
    player.destroy("theology")
    assert player.base_happiness == 7
    player.destroy_completed_wonder("church")
    assert player.base_happiness == 4


def test_st_peters_positive_card_sources_and_negative_government():
    from tta.engine.player_board import PlayerBoard

    player = PlayerBoard.initial(0, turn_order=0)
    player.wonder_card_ids["church"] = "st_peters_basilica"
    player.complete_wonder("church")
    player.government = CIVIL_TECHNOLOGIES_BY_ID["theocracy"]
    assert player.base_happiness == 3  # Government 1+1 and church 1.
    player.available_civil_actions = 1
    player.appoint_leader("homer", "homer")
    assert player.base_happiness == 5  # Leader is a separate positive card.
    player.government = CIVIL_TECHNOLOGIES_BY_ID["communism"]
    assert player.base_happiness == 2  # Negative government is not amplified.
    player.lose_leader()
    assert player.base_happiness == 0


def test_st_peters_amplifies_each_happy_colony_and_updates_after_loss():
    from tta.engine.player_board import PlayerBoard

    player = PlayerBoard.initial(0, turn_order=0)
    player.colonies.extend(("historic-i", "historic-ii", "nonhappy"))
    player.colony_card_ids.update({
        "historic-i": "historic_territory",
        "historic-ii": "historic_territory_ii",
        "nonhappy": "strategic_territory",
    })
    assert player.base_happiness == 3
    player.wonder_card_ids["church"] = "st_peters_basilica"
    player.complete_wonder("church")
    assert player.base_happiness == 6  # 1+1 and 2+1 from colonies; church adds 1.
    player.colonies.remove("historic-i")
    assert player.base_happiness == 4
    player.destroy_completed_wonder("church")
    assert player.base_happiness == 2


@pytest.mark.parametrize("yellow_bank, worker_pool, ignored, discontent, uprising", [
    (18, 0, 0, 0, False),  # No happiness deficit.
    (16, 0, 1, 0, False),  # One ignored worker, no free workers required.
    (12, 0, 2, 0, False),  # Two ignored workers.
    (10, 0, 2, 1, True),   # Third worker still requires coverage.
    (10, 1, 2, 1, False),  # One unhappy free worker covers the remainder.
])
def test_forbidden_city_ignores_two_discontent_workers_without_adding_happiness(
        yellow_bank, worker_pool, ignored, discontent, uprising):
    from tta.engine.player_board import PlayerBoard

    player = PlayerBoard.initial(0, turn_order=0)
    player.yellow_bank = yellow_bank
    player.worker_pool = worker_pool
    player.wonder_card_ids["city"] = "forbidden_city"
    happiness, workers = player.base_happiness, player.worker_pool
    player.complete_wonder("city")
    assert player.base_happiness == happiness
    assert player.worker_pool == workers
    assert player.ignored_discontent_workers == ignored
    assert player.discontent_workers == discontent
    assert player.faces_uprising == uprising
    assert player.base_civil_actions == 5


def test_forbidden_city_unfinished_completion_production_observation_and_destruction():
    game = TTAGame(2, seed=227)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    city = next(c for c in AGE_I_WONDERS if c.id == "forbidden_city")
    key = "test-forbidden-city"
    game.cards[key] = CardInstance(key, city)
    player.wonder_card_ids[key] = city.id
    player.unfinished_wonder = key
    player.yellow_bank = 12
    player.worker_pool = 0
    assert player.base_happiness == 0
    assert player.faces_uprising
    assert player.ignored_discontent_workers == 0
    before_white = player.available_civil_actions
    player.unfinished_wonder = None
    player.complete_wonder(key)
    assert player.available_civil_actions == before_white + 1
    view = game.observation(0)["players"][0]
    assert (view["happiness"], view["required_happiness"], view["discontent_workers"],
            view["ignored_discontent_workers"], view["worker_pool"]) == (0, 2, 0, 2, 0)
    face = view["completed_wonders"][0]
    assert face["civil_actions"] == 1
    assert face["effect_badges"] == []  # No fake happiness badge.
    assert face["implementation_status"] == "implemented"
    science = player.science
    finish_turn(game, 0)
    assert player.science == science + 1  # Production is not skipped.
    player.destroy_completed_wonder(key)
    assert player.base_civil_actions == 4
    assert player.ignored_discontent_workers == 0
    assert player.discontent_workers == 2
    assert player.faces_uprising
    assert player.base_happiness == 0


def test_forbidden_city_three_deficit_leaves_only_one_unhappy_available_worker():
    game = TTAGame(2, seed=229)
    player = game.players[0]
    city = next(c for c in AGE_I_WONDERS if c.id == "forbidden_city")
    game.cards["city"] = CardInstance("city", city)
    player.wonder_card_ids["city"] = city.id
    player.complete_wonder("city")
    player.yellow_bank = 10
    player.worker_pool = 3
    view = game.observation(0)["players"][0]
    assert view["happiness"] == 0
    assert view["ignored_discontent_workers"] == 2
    assert min(view["worker_pool"], view["discontent_workers"]) == 1
    assert view["worker_pool"] - view["discontent_workers"] == 2
    assert not view["faces_uprising"]


@pytest.mark.parametrize("kind, ids", [
    (TechnologyKind.FARM, ("agriculture", "irrigation", "selective_breeding", "mechanized_agriculture")),
    (TechnologyKind.MINE, ("bronze", "iron", "coal", "oil")),
])
def test_machu_picchu_adds_one_token_to_highest_occupied_early_technology(kind, ids):
    from tta.engine.player_board import PlayerBoard

    for workers, expected in [
        ((0, 0, 0, 0), (0, 0, 0, 0)),
        ((1, 0, 0, 0), (2, 0, 0, 0)),
        ((2, 0, 0, 0), (3, 0, 0, 0)),
        ((0, 2, 0, 0), (0, 3, 0, 0)),
        ((1, 1, 1, 1), (1, 2, 1, 1)),
        ((1, 0, 1, 1), (2, 0, 1, 1)),  # Empty I card does not displace occupied A.
        ((0, 0, 1, 1), (0, 0, 1, 1)),  # No early worker, no bonus.
    ]:
        player = PlayerBoard.initial(0, turn_order=0)
        player.wonder_card_ids["machu"] = "machu_picchu"
        player.complete_wonder("machu")
        for card_id, count in zip(ids, workers):
            definition = (player.technologies[card_id].card if card_id in player.technologies
                          else CIVIL_TECHNOLOGIES_BY_ID[card_id])
            player.technologies[card_id] = TechnologyState(definition, workers=count)
        field = "food" if kind == TechnologyKind.FARM else "ore"
        expected_value = sum(count * getattr(player.technologies[card_id].card, field)
                             for card_id, count in zip(ids, expected))
        assert getattr(player, f"base_{field}_production") == expected_value, workers
        bank = player.blue_bank
        assert player.produce_blue_tokens(kind) == sum(expected), workers
        assert tuple(player.technologies[card_id].blue_tokens for card_id in ids) == expected, workers
        assert player.blue_bank == bank - sum(expected)


@pytest.mark.parametrize("workers, expected", [
    ((0, 0, 0, 0), (0, 0, 0, 0)),
    ((1, 0, 0, 0), (2, 0, 0, 0)),
    ((0, 2, 0, 0), (0, 3, 0, 0)),
    ((1, 1, 1, 0), (1, 1, 2, 0)),
    ((1, 1, 1, 1), (1, 1, 1, 2)),
    ((0, 0, 0, 2), (0, 0, 0, 3)),
])
def test_railroad_adds_one_token_to_highest_occupied_mine_any_age(workers, expected):
    from tta.engine.player_board import PlayerBoard

    player = PlayerBoard.initial(0, turn_order=0)
    player.wonder_card_ids["railroad"] = "transcontinental_railroad"
    player.complete_wonder("railroad")
    ids = ("bronze", "iron", "coal", "oil")
    for card_id, count in zip(ids, workers):
        definition = (player.technologies[card_id].card if card_id in player.technologies
                      else CIVIL_TECHNOLOGIES_BY_ID[card_id])
        player.technologies[card_id] = TechnologyState(definition, workers=count)
    assert player.base_ore_production == sum(
        count * player.technologies[card_id].card.ore
        for card_id, count in zip(ids, expected))
    bank = player.blue_bank
    assert player.produce_blue_tokens(TechnologyKind.MINE) == sum(expected)
    assert tuple(player.technologies[c].blue_tokens for c in ids) == expected
    assert player.blue_bank == bank - sum(expected)
    assert player.base_food_production == 2  # No farm bonus.


@pytest.mark.parametrize("bank", [0, 1, 2, 3, 4])
@pytest.mark.parametrize("advanced", [False, True])
def test_railroad_and_machu_bonuses_stack_with_bank_limits(bank, advanced):
    from tta.engine.player_board import PlayerBoard

    player = PlayerBoard.initial(0, turn_order=0)
    for instance_id, card_id in (("railroad", "transcontinental_railroad"), ("machu", "machu_picchu")):
        player.wonder_card_ids[instance_id] = card_id
        player.complete_wonder(instance_id)
    player.technologies["bronze"].workers = 0
    player.technologies["iron"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["iron"], workers=1)
    player.technologies["coal"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["coal"], workers=int(advanced))
    player.blue_bank = bank
    coal_boxes = min(bank, 2) if advanced else 0
    iron_boxes = min(bank - coal_boxes, 2 if advanced else 3)
    assert player.produce_blue_tokens(TechnologyKind.MINE) == coal_boxes + iron_boxes
    assert player.technologies["coal"].blue_tokens == coal_boxes
    assert player.technologies["iron"].blue_tokens == iron_boxes
    assert player.blue_bank == bank - coal_boxes - iron_boxes


@pytest.mark.parametrize("uprising", [False, True])
def test_railroad_stages_strength_and_turn_production(uprising):
    game = TTAGame(2, seed=251)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    card = next(c for c in AGE_II_WONDERS if c.id == "transcontinental_railroad")
    assert card.wonder_costs == (3, 3, 3, 3)
    game.cards["railroad"] = CardInstance("railroad", card)
    player.wonder_card_ids["railroad"] = card.id
    player.unfinished_wonder = "railroad"
    strength = player.base_strength
    player.technologies["bronze"].blue_tokens = 12
    player.blue_bank -= 12
    bank_total = blue_token_total(game, 0)
    for stage in range(4):
        build_next_stages(game)
        assert player.base_strength == strength + (5 if stage == 3 else 0)
        assert player.base_ore_production == (3 if stage == 3 else 2)
        assert blue_token_total(game, 0) == bank_total
    player.technologies["bronze"].workers = 0
    player.technologies["coal"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["coal"], workers=1)
    view = game.observation(0)["players"][0]
    assert view["ore_production"] == 6
    face = view["completed_wonders"][0]
    assert face["effect_badges"] == [{"kind": "strength", "value": 5}]
    assert face["implementation_status"] == "implemented"
    assert "矿山⛏️" in face["rules_zh"]
    assert_wonder_finished(player)
    if uprising:
        player.yellow_bank = 10
        player.worker_pool = 0
    finish_turn(game, 0)
    assert player.technologies["coal"].blue_tokens == (0 if uprising else 2)
    assert player.base_strength == strength + 5


@pytest.mark.parametrize("uprising", [False, True])
def test_eiffel_tower_stages_badges_and_workerless_production(uprising):
    game = TTAGame(2, seed=251)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    card = next(c for c in AGE_II_WONDERS if c.id == "eiffel_tower")
    assert card.wonder_costs == (3, 7, 3)
    game.cards["eiffel"] = CardInstance("eiffel", card)
    player.wonder_card_ids["eiffel"] = card.id
    player.unfinished_wonder = "eiffel"
    culture, happiness = player.base_culture_production, player.base_happiness
    workers = player.worker_pool, tuple(s.workers for s in player.technologies.values())
    player.technologies["bronze"].blue_tokens = 13
    player.blue_bank -= 13
    total = blue_token_total(game, 0)
    for stage in range(3):
        build_next_stages(game)
        assert player.base_culture_production == culture + (4 if stage == 2 else 0)
        assert player.base_happiness == happiness + (1 if stage == 2 else 0)
        assert blue_token_total(game, 0) == total
    assert (player.worker_pool, tuple(s.workers for s in player.technologies.values())) == workers
    assert_wonder_finished(player)
    assert player.unfinished_wonder_progress == 0
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == [{"kind": "culture", "value": 4}, {"kind": "happiness", "value": 1}]
    assert face["implementation_status"] == "implemented"
    if uprising:
        player.yellow_bank = 8
        player.worker_pool = 0
    assert player.faces_uprising == uprising
    before = player.culture
    finish_turn(game, 0)
    assert player.culture - before == (0 if uprising else culture + 4)
    assert player.base_happiness == happiness + 1


def test_kremlin_stage_effects_actions_negative_happiness_and_production():
    game = TTAGame(2, seed=251)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    card = next(c for c in AGE_II_WONDERS if c.id == "kremlin")
    assert card.wonder_costs == (4, 4, 4)
    game.cards["kremlin"] = CardInstance("kremlin", card)
    player.wonder_card_ids["kremlin"] = card.id
    player.unfinished_wonder = "kremlin"
    initial = player.base_civil_actions, player.base_military_actions, player.base_happiness
    reds = player.available_military_actions
    workers = player.worker_pool
    player.technologies["bronze"].blue_tokens = 12
    player.blue_bank -= 12
    total = blue_token_total(game, 0)
    for stage in range(3):
        build_next_stages(game)
        complete = stage == 2
        assert player.base_culture_production == (2 if complete else 0)
        assert player.base_happiness == max(0, initial[2] - int(complete))
        assert player.base_civil_actions == initial[0] + int(complete)
        assert player.base_military_actions == initial[1] + int(complete)
        assert player.available_civil_actions == initial[0] - stage - 1 + int(complete)
        assert player.available_military_actions == reds + int(complete)
        assert blue_token_total(game, 0) == total
    assert player.worker_pool == workers
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["civil_actions"] == face["military_actions"] == 1
    assert face["effect_badges"] == [{"kind": "culture", "value": 2}, {"kind": "happiness", "value": -1}]
    assert face["implementation_status"] == "implemented"
    before = player.culture
    finish_turn(game, 0)
    assert player.culture == before + 2
    assert player.available_civil_actions == 5
    assert player.available_military_actions == 3


def test_kremlin_negative_happiness_is_not_amplified_by_basilica():
    from tta.engine.player_board import PlayerBoard

    player = PlayerBoard.initial(0, turn_order=0)
    player.technologies["religion"].workers = 0
    player.wonder_card_ids["kremlin"] = "kremlin"
    player.complete_wonder("kremlin")
    assert player.base_happiness == 0
    player.wonder_card_ids["church"] = "st_peters_basilica"
    player.complete_wonder("church")
    assert player.base_happiness == 0  # Church +1, Kremlin -1; neither is amplified.
    player.technologies["religion"].workers = 1
    assert player.base_happiness == 2  # Religion supplies 1+1; Kremlin remains -1.
    player.yellow_bank = 8
    player.worker_pool = 0
    assert player.faces_uprising


def ocean_liner_game(player_count=2):
    game = TTAGame(player_count, seed=251)
    while game.phase == "opening":
        finish_turn(game, game.current_player)
    player = game.players[0]
    card = next(c for c in AGE_II_WONDERS if c.id == "ocean_liner_service")
    game.cards["ocean-liner"] = CardInstance("ocean-liner", card)
    player.wonder_card_ids["ocean-liner"] = card.id
    player.unfinished_wonder = "ocean-liner"
    player.technologies["bronze"].blue_tokens = 10
    player.blue_bank -= 10
    return game


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_ocean_liner_completion_free_population_once_and_reset(player_count):
    from tta.engine.game import IllegalAction

    game = ocean_liner_game(player_count)
    player = game.players[0]
    action = UseWonderAbility("ocean_liner_service")
    assert game.cards["ocean-liner"].card.wonder_costs == (4, 1, 1, 4)
    total = blue_token_total(game, 0)
    for stage in range(4):
        assert action not in game.legal_actions(0)
        build_next_stages(game)
        assert blue_token_total(game, 0) == total
    assert player.available_civil_actions == 0
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == [{"kind": "yellow_tokens", "value": 1}]
    assert face["implementation_status"] == "implemented"
    player.available_military_actions = 0
    player.technologies["agriculture"].blue_tokens = 0
    assert action in game.legal_actions(0)  # No white/red points or food needed.
    before = player.yellow_bank, player.worker_pool, player.food, player.ore, player.blue_bank
    game.apply(0, action)
    assert (player.yellow_bank, player.worker_pool, player.food, player.ore, player.blue_bank) == (
        before[0] - 1, before[1] + 1, before[2], before[3], before[4])
    assert player.available_civil_actions == player.available_military_actions == 0
    assert game.observation(0)["players"][0]["wonder_abilities_used_this_turn"] == [action.wonder_id]
    state = deepcopy(player)
    with pytest.raises(IllegalAction):
        game.apply(0, action)
    assert player == state
    finish_turn(game, 0)
    assert not player.wonder_abilities_used_this_turn
    assert action not in game.legal_actions(0)  # Cannot use outside own turn.
    while game.current_player != 0:
        finish_turn(game, game.current_player)
    assert action in game.legal_actions(0)


def test_ocean_liner_empty_bank_invalid_identity_and_undo():
    from tta.agents import HumanAgent
    from tta.match import TTAMatch
    from tta.engine.game import IllegalAction

    game = ocean_liner_game()
    for _ in range(4):
        build_next_stages(game)
    player = game.players[0]
    player.yellow_bank = 0
    before = deepcopy(player)
    with pytest.raises(IllegalAction):
        game.apply(0, UseWonderAbility("ocean_liner_service"))
    with pytest.raises(IllegalAction):
        game.apply(0, UseWonderAbility("eiffel_tower"))
    assert player == before
    player.yellow_bank = 1
    action = UseWonderAbility("ocean_liner_service")
    assert action_from_data(action_to_data(action)) == action
    match = TTAMatch(game, [HumanAgent(), HumanAgent()])
    before_view = game.observation(0)
    match.submit_human_action(0, action)
    assert match.game.players[0].yellow_bank == 0
    assert match.can_undo(0)
    match.undo(0)
    assert match.game.observation(0) == before_view
    assert action in match.game.legal_actions(0)


def test_statue_of_liberty_stage_rewards_bank_and_dynamic_government_culture():
    game = TTAGame(2, seed=251)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    card = next(c for c in AGE_II_WONDERS if c.id == "statue_of_liberty")
    assert card.wonder_costs == (7, 5)
    game.cards["statue"] = CardInstance("statue", card)
    player.wonder_card_ids["statue"] = card.id
    player.unfinished_wonder = "statue"
    population = player.yellow_bank, player.worker_pool
    player.technologies["bronze"].blue_tokens = 12
    player.blue_bank -= 12
    blue_total = blue_token_total(game, 0)
    build_next_stages(game)
    assert (player.yellow_bank, player.worker_pool) == population
    assert player.base_culture_production == 0
    build_next_stages(game)
    assert (player.yellow_bank, player.worker_pool) == (population[0] + 3, population[1])
    assert player.yellow_bank > 18  # Bank overflow is allowed, not free usable workers.
    assert blue_token_total(game, 0) == blue_total
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == [{"kind": "yellow_tokens", "value": 3}]
    assert face["implementation_status"] == "implemented"
    assert player.base_culture_production == 0  # A government.
    player.science = 100
    for government_id, expected in [("monarchy", 1), ("republic", 2),
                                     ("democracy", 6), ("theocracy", 2)]:
        government = CIVIL_TECHNOLOGIES_BY_ID[government_id]
        source = next(key for key, instance in game.cards.items() if instance.card.id == government_id)
        player.change_government(government, revolution=False, source_card_instance=source)
        assert player.base_culture_production == expected
        assert game.observation(0)["players"][0]["culture_production"] == expected
        assert player.yellow_bank == population[0] + 3  # No repeated completion reward.
    before = player.culture
    finish_turn(game, 0)
    assert player.culture == before + 2  # Theocracy's 1 plus Age I's 1.


@pytest.mark.parametrize("revolution", [False, True])
@pytest.mark.parametrize("uprising", [False, True])
def test_statue_of_liberty_government_change_and_production(revolution, uprising):
    game = TTAGame(2, seed=251)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    player.wonder_card_ids["statue"] = "statue_of_liberty"
    card = next(c for c in AGE_II_WONDERS if c.id == "statue_of_liberty")
    game.cards["statue"] = CardInstance("statue", card)
    player.complete_wonder("statue")
    player.science = 30
    source = next(key for key, instance in game.cards.items() if instance.card.id == "democracy")
    player.change_government(CIVIL_TECHNOLOGIES_BY_ID["democracy"], revolution=revolution,
                             source_card_instance=source)
    assert player.base_culture_production == 6
    if uprising:
        player.yellow_bank = 8
        player.worker_pool = 0
    assert player.faces_uprising == uprising
    culture = player.culture
    finish_turn(game, 0)
    assert player.culture == culture + (0 if uprising else 6)


def test_suez_canal_stage_construction_without_territory():
    game = TTAGame(2, seed=251)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    card = next(c for c in AGE_II_WONDERS if c.id == "suez_canal")
    assert card.wonder_costs == (4, 3, 2, 2)
    game.cards["suez"] = CardInstance("suez", card)
    player.wonder_card_ids["suez"] = card.id
    player.unfinished_wonder = "suez"
    player.technologies["bronze"].blue_tokens = 11
    player.blue_bank -= 11
    total = blue_token_total(game, 0)
    population = player.yellow_bank, player.worker_pool
    production = player.base_ore_production, player.base_culture_production, player.base_strength
    for _ in range(4):
        build_next_stages(game)
        assert blue_token_total(game, 0) == total
        assert (player.base_ore_production, player.base_culture_production, player.base_strength) == production
    assert_wonder_finished(player)
    assert player.completed_wonders == ["suez"]
    assert (player.yellow_bank, player.worker_pool) == population
    assert not player.can_use_wonder_ability("suez_canal")
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["implementation_status"] == "implemented"
    assert face["effect_badges"] == []  # Printed icon placement has not been confirmed.
    assert "军事手牌中的一张地区牌" in face["rules_zh"]
    assert "每个殖民地" in face["rules_zh"]


@pytest.mark.parametrize("colonize", [False, True])
def test_suez_completion_offers_hand_territory_or_skip(colonize):
    game = TTAGame(2, seed=251)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    wonder = next(c for c in AGE_II_WONDERS if c.id == "suez_canal")
    game.cards["suez"] = CardInstance("suez", wonder)
    player.wonder_card_ids["suez"] = wonder.id
    player.unfinished_wonder = "suez"
    player.technologies["bronze"].blue_tokens = 11
    player.blue_bank -= 11
    territory = next(c for c, _ in AGE_I_MILITARY_INVENTORY
                     if c.id == "historic_territory")
    game.military_draw_cards["suez-territory"] = territory
    player.military_hand.append("suez-territory")
    for _ in range(4):
        build_next_stages(game)
    assert game.phase == "suez_colonization"
    actions = game.legal_actions(0)
    assert ColonizeWithSuez("suez-territory") in actions
    assert SkipSuezColonization() in actions
    assert action_from_data(action_to_data(ColonizeWithSuez("suez-territory"))) == ColonizeWithSuez("suez-territory")
    if colonize:
        game.apply(0, ColonizeWithSuez("suez-territory"))
        assert player.colonies == ["suez-territory"]
        assert "suez-territory" not in player.military_hand
        assert game.last_colonization_result["suez"] is True
        assert game.last_colonization_result["columbus"] is False
        assert player.base_ore_production == 3
    else:
        game.apply(0, SkipSuezColonization())
        assert player.colonies == []
        assert "suez-territory" in player.military_hand
        assert action_from_data(action_to_data(SkipSuezColonization())) == SkipSuezColonization()
    assert game.phase == "civil_action"


def test_harvard_stage_completion_production_and_badges():
    game = TTAGame(2, seed=251)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    card = next(c for c in AGE_II_WONDERS if c.id == "harvard_college")
    assert card.wonder_costs == (3, 3, 5)
    game.cards["harvard"] = CardInstance("harvard", card)
    player.wonder_card_ids["harvard"] = card.id
    player.unfinished_wonder = "harvard"
    player.technologies["bronze"].blue_tokens = 11
    player.blue_bank -= 11
    total = blue_token_total(game, 0)
    for stage in range(3):
        build_next_stages(game)
        assert player.base_culture_production == (1 if stage == 2 else 0)
        assert player.base_science_production == (4 if stage == 2 else 1)
        assert blue_token_total(game, 0) == total
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == [{"kind": "culture", "value": 1}, {"kind": "science", "value": 3}]
    assert face["implementation_status"] == "implemented"
    science, culture = player.science, player.culture
    finish_turn(game, 0)
    assert (player.science, player.culture) == (science + 4, culture + 1)


@pytest.mark.parametrize("engineering", [False, True])
def test_fast_food_chains_one_off_completion_all_building_routes(engineering):
    game = TTAGame(2, seed=251)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    card = next(c for c in AGE_III_WONDERS if c.id == "fast_food_chains")
    assert card.wonder_costs == (4, 4, 4, 4)
    game.cards["fast-food"] = CardInstance("fast-food", card)
    player.wonder_card_ids["fast-food"] = card.id
    player.unfinished_wonder = "fast-food"
    player.blue_bank += player.technologies["agriculture"].blue_tokens
    player.technologies["agriculture"].blue_tokens = 0
    player.blue_bank -= 16 - player.technologies["bronze"].blue_tokens
    player.technologies["bronze"].blue_tokens = 16
    total = blue_token_total(game, 0)
    culture, rate = player.culture, player.base_culture_production
    for _ in range(3):
        build_next_stages(game)
        assert player.culture == culture
        assert player.base_culture_production == rate
        assert blue_token_total(game, 0) == total
    if engineering:
        key = next(key for key, instance in game.cards.items() if instance.card.id == "engineering_genius_iii")
        for collection in (game.public_board.civil_row, game.public_board.civil_deck,
                           *game.public_board.future_civil_decks.values()):
            if key in collection:
                collection.remove(key)
        player.civil_hand.append(key)
        action = next(a for a in game.legal_actions(0) if isinstance(a, PlayWonderActionCard))
        game.apply(0, action)
    else:
        build_next_stages(game)
    assert player.culture == culture + 10  # A-age: four farm/mine workers*2, one lab+one warrior.
    assert player.base_culture_production == rate
    assert blue_token_total(game, 0) == total
    assert_wonder_finished(player)
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == []  # Immediate points are not a culture-production badge.
    assert face["implementation_status"] == "implemented"
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.complete_wonder("fast-food")
    assert player == before
    player.worker_pool += 4
    player.technologies["bronze"].workers += 1
    assert player.culture == culture + 10  # Later workers do not rescore.


def test_fast_food_chains_counts_each_worker_kind_not_empty_cards_or_banks():
    from tta.engine.player_board import PlayerBoard
    from tta.cards.models import URBAN_BUILDING_KINDS, MILITARY_UNIT_TECHNOLOGY_KINDS

    player = PlayerBoard.initial(0, turn_order=0)
    player.technologies.clear()
    expected = 0
    for kind in {TechnologyKind.FARM, TechnologyKind.MINE} | URBAN_BUILDING_KINDS | MILITARY_UNIT_TECHNOLOGY_KINDS:
        card = next(c for c in CIVIL_TECHNOLOGIES_BY_ID.values() if c.kind == kind)
        player.technologies[card.id] = TechnologyState(card, workers=2, blue_tokens=7)
        expected += 4 if kind in {TechnologyKind.FARM, TechnologyKind.MINE} else 2
    # Unoccupied higher-age cards, free workers and bank contents do not score.
    player.technologies["oil"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["oil"])
    player.worker_pool = 20
    player.yellow_bank = 30
    player.wonder_card_ids["fast-food"] = "fast_food_chains"
    player.complete_wonder("fast-food")
    assert player.culture == expected


def test_fast_food_chains_counts_a_to_iii_workers_together():
    from tta.engine.player_board import PlayerBoard

    player = PlayerBoard.initial(0, turn_order=0)
    player.technologies["iron"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["iron"], workers=1)
    player.technologies["coal"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["coal"], workers=2)
    player.technologies["computers"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["computers"], workers=1)
    player.technologies["tanks"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["tanks"], workers=3)
    player.technologies["oil"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["oil"])
    player.wonder_card_ids["fast-food"] = "fast_food_chains"
    player.complete_wonder("fast-food")
    assert player.culture == 20  # A:10, I:2, II:4, III:4; empty Oil:0.


@pytest.mark.parametrize("wonder_id, reward", [
    ("fast_food_chains", 10), ("first_space_flight", 0), ("hollywood", 0),
    ("internet", 1),
    ("manhattan_project", 1),
    ("united_nations", 4),
    ("empire_state_building", 7),
])
def test_age_iii_wonder_natural_completion_points_and_jsonl_replay(wonder_id, reward):
    from tta.cards.civil.age_i_mix import select_age_i
    from tta.cards.civil.age_ii_mix import select_age_ii
    from tta.cards.civil.age_iii_mix import select_age_iii

    target = next(c for c in AGE_III_WONDERS if c.id == wonder_id)
    age_i = (next(c for c in select_age_i(2, Random(251)).cards if c.id == "irrigation"),)
    age_ii = (next(c for c in select_age_ii(2, Random(251)).cards if c.id == "coal"),)
    if wonder_id == "empire_state_building":
        # Allow a full economic age to prepare a high-value mine before III.
        ii_selected = select_age_ii(2, Random(251)).cards
        age_ii = (*age_ii, *(c for c in ii_selected if c.id != "coal"))
    selected = select_age_iii(2, Random(251)).cards
    support_ids = {"engineering_genius_iii"}
    if wonder_id != "fast_food_chains":
        support_ids.add("reserves_iii")
    support = tuple(c for c in selected if c.id in support_ids)
    if wonder_id != "fast_food_chains":
        # Keep the discount and one resource card close enough to take both.
        support = (next(c for c in support if c.id == "engineering_genius_iii"),
                   next(c for c in support if c.id == "reserves_iii"))
    game = TTAGame(2, age_i_cards=age_i, age_ii_cards=age_ii,
                   age_iii_cards=(target, *support, *(c for c in selected if c.id != target.id and c not in support)),
                   seed=251, _preordered=True)
    player = game.players[0]
    taken = False
    for _ in range(MAX_WONDER_CONSTRUCTION_STEPS):
        if player.completed_wonders:
            break
        if game.current_player == 0:
            if wonder_id == "empire_state_building":
                # A 17-ore stage needs high-value mine storage, not a heap of
                # A-age blue tokens that corruption would repeatedly deplete.
                coal = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                             and game.cards[game.public_board.civil_row[a.slot]].card.id == "coal"), None)
                if coal is not None:
                    game.apply(0, coal)
                develop = next((a for a in game.legal_actions(0) if isinstance(a, DevelopTechnology)
                                and a.technology_id == "coal"), None)
                if develop is not None:
                    game.apply(0, develop)
                upgrade = next((a for a in game.legal_actions(0) if isinstance(a, Upgrade)
                                and a.source_id == "bronze" and a.target_id == "coal"), None)
                if upgrade is not None and player.technologies["coal"].workers == 0:
                    game.apply(0, upgrade)
            if not taken:
                take = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                             and game.cards[game.public_board.civil_row[a.slot]].card.id == target.id), None)
                if take is not None:
                    game.apply(0, take)
                    taken = True
            for _ in range(len(support)):
                take_support = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                                     and game.cards[game.public_board.civil_row[a.slot]].card.id in support_ids), None)
                if take_support is None:
                    break
                game.apply(0, take_support)
            population = next((a for a in game.legal_actions(0) if isinstance(a, IncreasePopulation)), None)
            if population is not None:
                game.apply(0, population)
            if wonder_id != "fast_food_chains":
                from tta.engine.actions import PlayReserveActionCard
                supplies = next((a for a in game.legal_actions(0)
                                 if isinstance(a, PlayReserveActionCard) and a.card_id == "reserves_iii"
                                 and a.gain_kind == "resources"), None)
                ready_for_supplies = (player.ore >= 9 if wonder_id == "empire_state_building" else
                                      player.unfinished_wonder_progress == len(target.wonder_costs) - 1
                                      if wonder_id == "first_space_flight"
                                      else player.unfinished_wonder_progress >= 1)
                if supplies is not None and ready_for_supplies:
                    game.apply(0, supplies)
            build = next((a for a in game.legal_actions(0) if isinstance(a, BuildWonder)), None)
            if build is None and (wonder_id in {"fast_food_chains", "united_nations"}
                                  or player.unfinished_wonder_progress == len(target.wonder_costs) - 1):
                build = next((a for a in game.legal_actions(0) if isinstance(a, PlayWonderActionCard)), None)
            if build is not None:
                before = player.culture
                game.apply(0, build)
                assert player.culture == before + (reward if player.completed_wonders else 0)
                if player.completed_wonders:
                    break
        assert EndTurn() in game.legal_actions(game.current_player), (
            wonder_id, player.unfinished_wonder_progress, player.ore, player.food,
            [game.cards[k].card.id for k in player.civil_hand],
            {key: state.workers for key, state in player.technologies.items()},
        )
        finish_turn(game, game.current_player)
    assert player.completed_wonders, f"{wonder_id} not completed within test safety budget"
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


@pytest.mark.parametrize("engineering", [False, True])
def test_space_flight_counts_all_technology_levels_once_at_completion(engineering):
    game = TTAGame(2, seed=251)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    card = next(c for c in AGE_III_WONDERS if c.id == "first_space_flight")
    assert card.wonder_costs == (1, 2, 4, 9)
    game.cards["space-flight"] = CardInstance("space-flight", card)
    player.wonder_card_ids["space-flight"] = card.id
    player.unfinished_wonder = "space-flight"
    for tech_id in ("irrigation", "coal", "computers", "theology", "cannon", "code_of_laws"):
        player.technologies[tech_id] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID[tech_id])
    player.science = 100
    government_key = next(key for key, instance in game.cards.items() if instance.card.id == "democracy")
    player.change_government(CIVIL_TECHNOLOGIES_BY_ID["democracy"], revolution=False,
                             source_card_instance=government_key)
    # Developed but unoccupied cards score, while researched hand cards do not.
    hand_key = next(key for key, instance in game.cards.items() if instance.card.id == "oil")
    player.civil_hand.append(hand_key)
    player.blue_bank += player.technologies["agriculture"].blue_tokens
    player.technologies["agriculture"].blue_tokens = 0
    player.blue_bank -= 16 - player.technologies["bronze"].blue_tokens
    player.technologies["bronze"].blue_tokens = 16
    initial_culture, rate = player.culture, player.base_culture_production
    total = blue_token_total(game, 0)
    for _ in range(3):
        build_next_stages(game)
        assert player.culture == initial_culture
    if engineering:
        key = next(key for key, instance in game.cards.items() if instance.card.id == "engineering_genius_iii")
        player.civil_hand.append(key)
        action = next(a for a in game.legal_actions(0) if isinstance(a, PlayWonderActionCard))
        game.apply(0, action)
    else:
        build_next_stages(game)
    assert player.culture == initial_culture + 13  # 1+2+3+1+2+1, government III:3.
    assert player.base_culture_production == rate
    assert blue_token_total(game, 0) == total
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == []
    assert face["implementation_status"] == "implemented"
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.complete_wonder("space-flight")
    assert player == before
    player.technologies["oil"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["oil"], workers=3)
    assert player.culture == initial_culture + 13  # No retroactive rescoring.


@pytest.mark.parametrize("player_count", [2, 3, 4])
@pytest.mark.parametrize("engineering", [False, True])
@pytest.mark.parametrize("wonder_id, costs, reward", [
    ("hollywood", (5, 6, 5), 32), ("internet", (2, 3, 4, 3, 2), 36),
])
def test_urban_production_wonder_completion_only_eligible_buildings(player_count, engineering, wonder_id, costs, reward):
    game = TTAGame(player_count, seed=251)
    while game.phase == "opening":
        finish_turn(game, game.current_player)
    player = game.players[0]
    card = next(c for c in AGE_III_WONDERS if c.id == wonder_id)
    assert card.wonder_costs == costs
    game.cards["urban-wonder-test"] = CardInstance("urban-wonder-test", card)
    player.wonder_card_ids["urban-wonder-test"] = card.id
    player.unfinished_wonder = "urban-wonder-test"
    # All three ages contribute; an empty higher-age library contributes nothing.
    for tech_id, workers in (("drama", 1), ("opera", 2), ("movies", 1),
                             ("printing_press", 2), ("journalism", 1), ("multimedia", 0),
                             ("theology", 2)):
        player.technologies[tech_id] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID[tech_id], workers=workers)
    if wonder_id == "internet":
        # Initial Philosophy contributes 1 science. All five urban kinds count;
        # Tanks' 15 strength, farm/mine workers and an empty Multimedia do not.
        for tech_id, workers in (("computers", 1), ("professional_sports", 2), ("tanks", 3)):
            player.technologies[tech_id] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID[tech_id], workers=workers)
    # Non-target culture sources must not inflate the one-off reward.
    player.government = CIVIL_TECHNOLOGIES_BY_ID["democracy"]
    player.available_civil_actions = player.base_civil_actions
    game.cards["eiffel-test"] = CardInstance(
        "eiffel-test", next(c for c in AGE_II_WONDERS if c.id == "eiffel_tower"))
    player.wonder_card_ids["eiffel-test"] = "eiffel_tower"
    player.complete_wonder("eiffel-test")
    for state in player.technologies.values():
        player.blue_bank += state.blue_tokens
        state.blue_tokens = 0
    player.blue_bank -= 16
    player.technologies["bronze"].blue_tokens = 16
    total = blue_token_total(game, 0)
    culture, rate = player.culture, player.base_culture_production
    for _ in range(len(costs) - 1):
        build_next_stages(game)
        assert player.culture == culture
        assert blue_token_total(game, 0) == total
    if engineering:
        key = next(key for key, instance in game.cards.items() if instance.card.id == "engineering_genius_iii")
        for collection in (game.public_board.civil_row, game.public_board.civil_deck,
                           *game.public_board.future_civil_decks.values()):
            if key in collection:
                collection.remove(key)
        player.civil_hand.append(key)
        game.apply(0, next(a for a in game.legal_actions(0) if isinstance(a, PlayWonderActionCard)))
    else:
        build_next_stages(game)
    # Hollywood:16 culture*2; Internet:18 culture + 10 science + 8 strength.
    assert player.culture == culture + reward
    assert player.base_culture_production == rate
    assert blue_token_total(game, 0) == total
    face = next(face for face in game.observation(0)["players"][0]["completed_wonders"]
                if face["card_id"] == wonder_id)
    assert face["implementation_status"] == "implemented"
    assert face["effect_badges"] == []
    from tta.cards.symbols import SYMBOLS
    symbols = (SYMBOLS["theater"], SYMBOLS["library"]) if wonder_id == "hollywood" else (SYMBOLS["science"], SYMBOLS["culture"], SYMBOLS["strength"])
    assert all(symbol in face["rules_zh"] for symbol in symbols)
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.complete_wonder("urban-wonder-test")
    assert player == before
    player.technologies["multimedia"].workers = 1
    assert player.culture == culture + reward


@pytest.mark.parametrize("player_count", [2, 3, 4])
@pytest.mark.parametrize("engineering", [False, True])
def test_manhattan_completion_scores_total_science_and_keeps_strength(player_count, engineering):
    game = TTAGame(player_count, seed=251)
    while game.phase == "opening":
        finish_turn(game, game.current_player)
    player = game.players[0]
    card = next(c for c in AGE_III_WONDERS if c.id == "manhattan_project")
    assert card.wonder_costs == (4, 6, 4)
    game.cards["manhattan-test"] = CardInstance("manhattan-test", card)
    player.wonder_card_ids["manhattan-test"] = card.id
    player.unfinished_wonder = "manhattan-test"
    for tech_id in ("computers", "printing_press", "journalism", "multimedia"):
        player.technologies[tech_id] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID[tech_id], workers=1)
    # Science from other wonders counts too, unlike Internet's city-only score.
    for wonder_id in ("harvard_college", "library_of_alexandria", "universitas_carolina"):
        source = next(c for c in (*AGE_A_WONDERS, *AGE_I_WONDERS, *AGE_II_WONDERS) if c.id == wonder_id)
        key = wonder_id + "-test"
        game.cards[key] = CardInstance(key, source)
        player.wonder_card_ids[key] = wonder_id
        player.complete_wonder(key)
    player.science = 99  # Stock is not the science production used for scoring.
    assert player.base_science_production == 18  # Buildings:12; wonders:6.
    for state in player.technologies.values():
        player.blue_bank += state.blue_tokens
        state.blue_tokens = 0
    player.blue_bank -= 14
    player.technologies["bronze"].blue_tokens = 14
    culture, strength, rate = player.culture, player.base_strength, player.base_culture_production
    total = blue_token_total(game, 0)
    for _ in range(2):
        build_next_stages(game)
        assert player.culture == culture
        assert player.base_strength == strength
        assert blue_token_total(game, 0) == total
    if engineering:
        key = next(key for key, instance in game.cards.items() if instance.card.id == "engineering_genius_iii")
        for collection in (game.public_board.civil_row, game.public_board.civil_deck,
                           *game.public_board.future_civil_decks.values()):
            if key in collection:
                collection.remove(key)
        player.civil_hand.append(key)
        game.apply(0, next(a for a in game.legal_actions(0) if isinstance(a, PlayWonderActionCard)))
    else:
        build_next_stages(game)
    assert player.culture == culture + 18
    assert player.science == 99
    assert player.base_strength == strength + 13
    assert player.base_culture_production == rate
    assert blue_token_total(game, 0) == total
    face = next(face for face in game.observation(0)["players"][0]["completed_wonders"]
                if face["card_id"] == "manhattan_project")
    assert face["effect_badges"] == [{"kind": "strength", "value": 13}]
    assert face["implementation_status"] == "implemented"
    assert "科技增速💡" in face["rules_zh"]
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.complete_wonder("manhattan-test")
    assert player == before
    player.technologies["computers"].workers += 1
    assert player.culture == culture + 18  # Subsequent production changes do not rescore.


def test_manhattan_zero_science_production_still_provides_strength():
    from tta.engine.player_board import PlayerBoard

    player = PlayerBoard.initial(0, turn_order=0)
    player.technologies["philosophy"].workers = 0
    player.science = 99
    strength = player.base_strength
    player.wonder_card_ids["manhattan-test"] = "manhattan_project"
    player.complete_wonder("manhattan-test")
    assert player.culture == 0
    assert player.base_strength == strength + 13


@pytest.mark.parametrize("engineering", [False, True])
@pytest.mark.parametrize("previous_wonders, special_count, urban_count, expected", [
    (5, 4, 5, 24), (1, 4, 1, 16), (1, 2, 5, 20),
])
def test_united_nations_scores_largest_category_not_sum_or_age(previous_wonders, special_count, urban_count, expected, engineering):
    from tta.cards.models import URBAN_BUILDING_KINDS, SPECIAL_TECHNOLOGY_KINDS

    game = TTAGame(2, seed=251)
    while game.phase == "opening":
        finish_turn(game, game.current_player)
    player = game.players[0]
    card = next(c for c in AGE_III_WONDERS if c.id == "united_nations")
    assert card.wonder_costs == (8, 8)
    game.cards["un-test"] = CardInstance("un-test", card)
    player.wonder_card_ids["un-test"] = card.id
    player.unfinished_wonder = "un-test"
    # Completed A/I wonders still count as one each, including destroyed ones.
    for source in AGE_A_WONDERS[:previous_wonders]:
        key = source.id + "-test"
        game.cards[key] = CardInstance(key, source)
        player.wonder_card_ids[key] = source.id
        player.complete_wonder(key)
    if previous_wonders:
        player.destroyed_wonders.add(AGE_A_WONDERS[0].id + "-test")
    for kind in sorted(SPECIAL_TECHNOLOGY_KINDS)[:special_count]:
        tech = max((c for c in CIVIL_TECHNOLOGIES_BY_ID.values() if c.kind == kind), key=lambda c: c.age)
        player.technologies[tech.id] = TechnologyState(tech)
    for state in player.technologies.values():
        if state.card.kind in URBAN_BUILDING_KINDS:
            state.workers = 0
    for kind in sorted(URBAN_BUILDING_KINDS)[:urban_count]:
        tech = next(c for c in CIVIL_TECHNOLOGIES_BY_ID.values() if c.kind == kind)
        player.technologies[tech.id] = TechnologyState(tech, workers=2)
    # An empty high-age card and many military units cannot increase urban count.
    player.technologies["computers"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["computers"])
    player.technologies["tanks"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["tanks"], workers=10)
    for state in player.technologies.values():
        player.blue_bank += state.blue_tokens
        state.blue_tokens = 0
    player.blue_bank -= 16
    player.technologies["bronze"].blue_tokens = 16
    player.available_civil_actions = player.base_civil_actions
    culture, rate = player.culture, player.base_culture_production
    total = blue_token_total(game, 0)
    build_next_stages(game)
    assert player.culture == culture
    if engineering:
        key = next(key for key, instance in game.cards.items() if instance.card.id == "engineering_genius_iii")
        player.civil_hand.append(key)
        game.apply(0, next(a for a in game.legal_actions(0) if isinstance(a, PlayWonderActionCard)))
    else:
        build_next_stages(game)
    assert player.culture == culture + expected
    assert player.base_culture_production == rate
    assert blue_token_total(game, 0) == total
    face = next(face for face in game.observation(0)["players"][0]["completed_wonders"]
                if face["card_id"] == "united_nations")
    assert face["effect_badges"] == []
    assert face["implementation_status"] == "implemented"
    rules = "".join(face["rules_zh"].split())
    assert "你可以" in rules and "III时代事件牌" in rules
    assert "立即" in rules and "结算" in rules
    assert "牌仍留在你手中" in rules
    assert game.phase == "civil_action"  # No eligible III event in hand.
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.complete_wonder("un-test")
    assert player == before


def united_nations_event_game() -> tuple[TTAGame, str]:
    game = TTAGame(2, seed=251)
    while game.phase == "opening":
        finish_turn(game, game.current_player)
    player = game.players[0]
    wonder = next(card for card in AGE_III_WONDERS if card.id == "united_nations")
    game.cards["un-event-test"] = CardInstance("un-event-test", wonder)
    player.wonder_card_ids["un-event-test"] = wonder.id
    player.unfinished_wonder = "un-event-test"
    player.technologies["bronze"].blue_tokens = 16
    player.blue_bank -= 16
    event_id = next(key for key, card in game.military_draw_cards.items()
                    if card.id == "impact_of_industry")
    game.military_decks[3].remove(event_id)
    player.military_hand.append(event_id)
    build_next_stages(game)
    build_next_stages(game)
    assert game.phase == "united_nations_event"
    return game, event_id


def test_united_nations_reveal_scores_all_and_keeps_card_in_hand():
    game, event_id = united_nations_event_game()
    assert RevealUnitedNationsEvent(event_id) in game.legal_actions(0)
    assert SkipUnitedNationsEvent() in game.legal_actions(0)
    assert action_from_data(action_to_data(RevealUnitedNationsEvent(event_id))) == RevealUnitedNationsEvent(event_id)
    before = [player.culture for player in game.players]
    piles = (game.public_board.current_events.copy(), game.public_board.future_events.copy(),
             game.public_board.past_events.copy())
    game.apply(0, RevealUnitedNationsEvent(event_id))
    assert game.phase == "civil_action"
    assert [player.culture - score for player, score in zip(game.players, before)] == [2, 2]
    assert event_id in game.players[0].military_hand
    assert piles == (game.public_board.current_events, game.public_board.future_events,
                     game.public_board.past_events)
    result = game.observation(1)["united_nations_reveals"][0]
    assert result["owner_id"] == 0
    assert result["card"]["id"] == "impact_of_industry"
    assert result["culture_changes"] == [2, 2]
    assert game.observation(1)["players"][0]["military_hand"] is None
    game.phase = "political_action"  # A later turn can still place this same card.
    assert any(isinstance(action, PrepareEvent) and action.instance_id == event_id
               for action in game.legal_actions(0))


def test_united_nations_skip_is_undoable_but_reveal_is_boundary():
    from tta.agents import HumanAgent
    from tta.match import TTAMatch

    game, event_id = united_nations_event_game()
    match = TTAMatch(game, [HumanAgent(), HumanAgent()])
    match.submit_human_action(0, SkipUnitedNationsEvent())
    assert match.can_undo(0)
    match.undo(0)
    assert match.game.phase == "united_nations_event"
    match.submit_human_action(0, RevealUnitedNationsEvent(event_id))
    assert not match.can_undo(0)


def test_united_nations_only_offers_age_iii_events():
    game, event_id = united_nations_event_game()
    for card_id in ("barbarians", "shock_troops"):
        instance_id = next(key for key, card in game.military_draw_cards.items()
                           if card.id == card_id)
        game.players[0].military_hand.append(instance_id)
    assert game.legal_actions(0) == (
        SkipUnitedNationsEvent(), RevealUnitedNationsEvent(event_id))


@pytest.mark.parametrize("player_count", [2, 3, 4])
@pytest.mark.parametrize("engineering", [False, True])
def test_empire_state_building_strict_comparison_and_player_count_rewards(player_count, engineering, subtests):
    from tta.engine.game import IllegalAction

    for profile, winning_count in (("all", 5), ("tie", 0), ("mixed", 2), ("roads", 1)):
        with subtests.test(profile=profile):
            game = TTAGame(player_count, seed=251)
            while game.phase == "opening":
                finish_turn(game, game.current_player)
            game.current_age = 3
            player = game.players[0]
            card = next(c for c in AGE_III_WONDERS if c.id == "empire_state_building")
            assert card.wonder_costs == (17,)
            game.cards["empire-test"] = CardInstance("empire-test", card)
            player.wonder_card_ids["empire-test"] = card.id
            player.unfinished_wonder = "empire-test"
            player.technologies["coal"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["coal"])
            if profile in {"all", "mixed"}:
                player.technologies["agriculture"].workers += 1
                player.technologies["bronze"].workers += 1
                player.technologies["philosophy"].workers += 1
            if profile == "all":
                player.technologies["warriors"].workers += 1
                player.technologies["religion"].workers = 1
            if profile == "mixed":
                # Beating some players is insufficient; compare the last one too.
                game.players[-1].technologies["philosophy"].workers = 3
            if profile == "roads":
                source = next(c for c in AGE_A_WONDERS if c.id == "roman_roads")
                game.cards["roads-test"] = CardInstance("roads-test", source)
                player.wonder_card_ids["roads-test"] = source.id
                player.complete_wonder("roads-test")
            for state in player.technologies.values():
                player.blue_bank += state.blue_tokens
                state.blue_tokens = 0
            player.blue_bank -= 6
            player.technologies["coal"].blue_tokens = 6  # 18 ore, not 18 blue tokens.
            player.science = 999
            player.culture = 123
            culture, rate = player.culture, player.base_culture_production
            total = blue_token_total(game, 0)
            before = deepcopy(game.players)
            normal = next(a for a in game.legal_actions(0) if isinstance(a, BuildWonder))
            assert normal.stages == 1 and normal.resource_cost == 17
            with pytest.raises(IllegalAction):
                game.apply(0, replace(normal, stages=2))
            assert game.players == before
            if engineering:
                key = next(key for key, instance in game.cards.items() if instance.card.id == "engineering_genius_iii")
                player.civil_hand.append(key)
                action = next(a for a in game.legal_actions(0) if isinstance(a, PlayWonderActionCard))
            else:
                action = normal
            game.apply(0, action)
            assert player.culture == culture + winning_count * {2: 7, 3: 8, 4: 9}[player_count]
            assert player.base_culture_production == rate
            assert blue_token_total(game, 0) == total
            assert_wonder_finished(player)
            face = next(face for face in game.observation(0)["players"][0]["completed_wonders"]
                        if face["card_id"] == "empire_state_building")
            assert face["implementation_status"] == "implemented"
            assert face["effect_badges"] == []
            assert "严格高于所有对手" in face["rules_zh"]
            before = deepcopy(game.players)
            with pytest.raises(IllegalAction):
                game.apply(0, action)
            assert game.players == before


def test_empire_comparison_values_include_iii_roman_roads_culture_bonus():
    game = TTAGame(2, seed=251)
    player = game.players[0]
    player.wonder_card_ids["roads-test"] = "roman_roads"
    source = next(c for c in AGE_A_WONDERS if c.id == "roman_roads")
    game.cards["roads-test"] = CardInstance("roads-test", source)
    player.complete_wonder("roads-test")
    game.current_age = 3
    values = game._production_strength_values(player)
    assert values["food_production"] == 2
    assert values["ore_production"] == 2
    assert values["science_production"] == 1
    assert values["culture_production"] == 2
    view = game.observation(0)["players"][0]
    assert all(view[attribute] == value for attribute, value in values.items())


def test_space_flight_uses_replaced_special_and_current_government_only():
    from tta.engine.player_board import PlayerBoard

    player = PlayerBoard.initial(0, turn_order=0)
    player.available_civil_actions = player.base_civil_actions
    player.science = 100
    player.research_technology(CIVIL_TECHNOLOGIES_BY_ID["code_of_laws"])
    player.research_technology(CIVIL_TECHNOLOGIES_BY_ID["justice_system"])
    assert "code_of_laws" not in player.technologies
    player.change_government(CIVIL_TECHNOLOGIES_BY_ID["monarchy"], revolution=False)
    player.change_government(CIVIL_TECHNOLOGIES_BY_ID["democracy"], revolution=False)
    player.wonder_card_ids["space-flight"] = "first_space_flight"
    player.complete_wonder("space-flight")
    assert player.culture == 5  # Current special II + current government III; A basics:0.


def louvre_game(player_count=2):
    game = TTAGame(player_count, seed=251)
    while game.phase == "opening":
        finish_turn(game, game.current_player)
    player = game.players[0]
    card = next(c for c in AGE_II_WONDERS if c.id == "louvre_museum")
    assert card.wonder_costs == (4, 5, 4)
    game.cards["louvre"] = CardInstance("louvre", card)
    player.wonder_card_ids["louvre"] = card.id
    player.unfinished_wonder = "louvre"
    player.blue_bank -= 13 - player.technologies["bronze"].blue_tokens
    player.technologies["bronze"].blue_tokens = 13
    return game


@pytest.mark.parametrize("player_count", [2, 3, 4])
@pytest.mark.parametrize("tokens", [1, 2, 3])
def test_louvre_keeps_stage_tokens_free_exchange_and_culture(player_count, tokens):
    game = louvre_game(player_count)
    player = game.players[0]
    total = blue_token_total(game, 0)
    for stage in range(3):
        assert not any(isinstance(a, ExchangeWonderTokens) for a in game.legal_actions(0))
        build_next_stages(game)
        assert blue_token_total(game, 0) == total
        assert player.base_culture_production == (5 if stage == 2 else 0)
    assert player.wonder_blue_tokens == {"louvre": 3}
    assert player.unfinished_wonder_progress == 0
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["retained_wonder_tokens"] == 3
    assert face["effect_badges"] == [{"kind": "culture", "value": 2}]
    player.available_civil_actions = player.available_military_actions = 0
    actions = [a for a in game.legal_actions(0) if isinstance(a, ExchangeWonderTokens)]
    assert {a.tokens for a in actions} == {1, 2, 3}
    action = next(a for a in actions if a.tokens == tokens)
    assert action_from_data(action_to_data(action)) == action
    ore, food = player.ore, player.food
    game.apply(0, action)
    assert (player.ore, player.food) == (ore + 2 * tokens, food)
    assert player.available_civil_actions == player.available_military_actions == 0
    assert player.wonder_blue_tokens["louvre"] == 3 - tokens
    assert player.base_culture_production == 5 - tokens
    assert blue_token_total(game, 0) == total
    if tokens < 3:
        remaining = next(a for a in game.legal_actions(0) if isinstance(a, ExchangeWonderTokens)
                         and a.tokens == 3 - tokens)
        game.apply(0, remaining)  # No per-turn use restriction.
        assert player.ore == ore + 6
        assert player.base_culture_production == 2
        assert blue_token_total(game, 0) == total
    assert not any(isinstance(a, ExchangeWonderTokens) for a in game.legal_actions(0))


def test_louvre_retained_culture_production_and_exchange_undo():
    from tta.agents import HumanAgent
    from tta.match import TTAMatch
    from tta.engine.game import IllegalAction

    game = louvre_game()
    for _ in range(3):
        build_next_stages(game)
    player = game.players[0]
    culture = player.culture
    finish_turn(game, 0)
    assert player.culture == culture + 5
    assert player.wonder_blue_tokens["louvre"] == 3  # May keep forever.
    finish_turn(game, 1)
    action = next(a for a in game.legal_actions(0) if isinstance(a, ExchangeWonderTokens) and a.tokens == 2)
    before = deepcopy(player)
    for bad in [replace(action, tokens=0), replace(action, tokens=4), replace(action, tokens=True),
                replace(action, wonder_id="eiffel_tower"), replace(action, resource_gain=TokenGain(()))]:
        with pytest.raises(IllegalAction):
            game.apply(0, bad)
        assert player == before
    match = TTAMatch(game, [HumanAgent(), HumanAgent()])
    before_view = game.observation(0)
    match.submit_human_action(0, action)
    assert match.game.players[0].base_culture_production == 3
    match.undo(0)
    assert match.game.observation(0) == before_view
    assert action in match.game.legal_actions(0)


def test_louvre_returned_token_available_for_advanced_mine_gain():
    game = louvre_game()
    for _ in range(3):
        build_next_stages(game)
    player = game.players[0]
    player.blue_bank = 0
    player.technologies["iron"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["iron"])
    total = blue_token_total(game, 0)
    action = next(a for a in game.legal_actions(0) if isinstance(a, ExchangeWonderTokens) and a.tokens == 1)
    game.apply(0, action)
    assert player.ore == 2
    assert player.technologies["iron"].blue_tokens == 1
    assert player.blue_bank == 0
    assert blue_token_total(game, 0) == total


@pytest.mark.parametrize("wonder_id", ["transcontinental_railroad", "eiffel_tower", "kremlin", "ocean_liner_service", "statue_of_liberty", "suez_canal", "harvard_college", "louvre_museum"])
def test_age_ii_wonder_natural_construction_and_production_replay(wonder_id):
    from tta.cards.civil.age_i_mix import select_age_i
    from tta.cards.civil.age_ii_mix import select_age_ii

    railroad = next(c for c in AGE_II_WONDERS if c.id == wonder_id)
    age_i = (next(c for c in select_age_i(2, Random(251)).cards if c.id == "irrigation"),)
    age_ii = select_age_ii(2, Random(251)).cards
    support = tuple(c for c in age_ii if wonder_id in {"eiffel_tower", "statue_of_liberty", "harvard_college", "louvre_museum"}
                    and c.id == "engineering_genius_ii")
    game = TTAGame(2, age_i_cards=age_i,
                   age_ii_cards=(railroad, *support, *(c for c in age_ii if c.id != railroad.id and c not in support)),
                   seed=251, _preordered=True)
    player = game.players[0]
    taken = False
    for _ in range(MAX_WONDER_CONSTRUCTION_STEPS):
        if wonder_id in [player.wonder_card_ids[w] for w in player.completed_wonders]:
            break
        if game.current_player == 0:
            if not taken:
                take = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                             and game.cards[game.public_board.civil_row[a.slot]].card.id == railroad.id), None)
                if take is not None:
                    game.apply(0, take)
                    taken = True
            population = next((a for a in game.legal_actions(0) if isinstance(a, IncreasePopulation)), None)
            if population is not None:
                game.apply(0, population)
            if support:
                take_support = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                                     and game.cards[game.public_board.civil_row[a.slot]].card.id == "engineering_genius_ii"), None)
                if take_support is not None:
                    game.apply(0, take_support)
            build = next((a for a in game.legal_actions(0) if isinstance(a, BuildWonder)), None)
            if build is None:
                build = next((a for a in game.legal_actions(0) if isinstance(a, PlayWonderActionCard)), None)
            if build is not None:
                game.apply(0, build)
        finish_turn(game, game.current_player)
    assert player.completed_wonders, f"{wonder_id} not completed within test safety budget"
    assert player.base_strength == (6 if wonder_id == "transcontinental_railroad" else 1)
    assert player.base_ore_production == (3 if wonder_id == "transcontinental_railroad" else 2)
    assert player.base_culture_production == {"eiffel_tower": 4, "kremlin": 2, "harvard_college": 1, "louvre_museum": 5}.get(wonder_id, 0)
    if wonder_id == "louvre_museum":
        while game.current_player != 0:
            finish_turn(game, game.current_player)
        exchange = next(a for a in game.legal_actions(0) if isinstance(a, ExchangeWonderTokens) and a.tokens == 2)
        game.apply(0, exchange)
        assert player.wonder_blue_tokens[player.completed_wonders[0]] == 1
        assert player.base_culture_production == 3
    if wonder_id == "ocean_liner_service":
        while game.current_player != 0:
            finish_turn(game, game.current_player)
        game.apply(0, UseWonderAbility(wonder_id))
    if wonder_id == "harvard_college":
        from tta.cards.civil.action_cards import IMMEDIATE_ACTION_CARD_IDS
        from tta.engine.actions import PlayActionCard
        used = False
        for _ in range(MAX_STAGE_WAIT_ROUNDS):
            if game.current_player == 0:
                take = next((a for a in game.legal_actions(0) if isinstance(a, TakeCard)
                             and game.cards[game.public_board.civil_row[a.slot]].card.id in IMMEDIATE_ACTION_CARD_IDS
                             and game._take_card_cost(0, a.slot) < player.available_civil_actions), None)
                if take is not None:
                    card_id = game.cards[game.public_board.civil_row[take.slot]].card.id
                    game.apply(0, take)
                    game.apply(0, PlayActionCard(card_id))
                    used = True
                    break
            finish_turn(game, game.current_player)
        assert used, "Harvard fresh action not played within test safety budget"
        assert "harvard_college" in player.wonder_abilities_used_this_turn
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


def test_machu_picchu_bonus_respects_blue_bank_and_high_level_production_priority():
    from tta.engine.player_board import PlayerBoard

    for bank in (0, 1, 3, 4):
        player = PlayerBoard.initial(0, turn_order=0)
        player.wonder_card_ids["machu"] = "machu_picchu"
        player.complete_wonder("machu")
        player.technologies["bronze"].workers = 0
        player.technologies["iron"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["iron"], workers=2)
        player.technologies["coal"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["coal"], workers=1)
        player.blue_bank = bank
        assert player.produce_blue_tokens(TechnologyKind.MINE) == bank
        assert player.technologies["coal"].blue_tokens == min(1, bank)
        assert player.technologies["iron"].blue_tokens == max(0, bank - 1)
        assert player.blue_bank == 0


@pytest.mark.parametrize("uprising", [False, True])
def test_machu_picchu_turn_production_supply_observation_and_destruction(uprising):
    game = TTAGame(2, seed=251)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    card = next(c for c in AGE_I_WONDERS if c.id == "machu_picchu")
    game.cards["machu"] = CardInstance("machu", card)
    player.wonder_card_ids["machu"] = card.id
    player.unfinished_wonder = "machu"
    player.technologies["agriculture"].workers = 0
    player.technologies["bronze"].workers = 0
    player.technologies["irrigation"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["irrigation"], workers=1)
    player.technologies["iron"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["iron"], workers=1)
    assert (player.base_food_production, player.base_ore_production) == (2, 2)
    bank = player.blue_bank
    player.unfinished_wonder = None
    player.complete_wonder("machu")
    assert player.blue_bank == bank + 1
    view = game.observation(0)["players"][0]
    assert (view["food_production"], view["ore_production"]) == (4, 4)
    assert view["completed_wonders"][0]["effect_badges"] == [{"kind": "blue_tokens", "value": 1}]
    assert view["completed_wonders"][0]["implementation_status"] == "implemented"
    if uprising:
        player.yellow_bank = 10
        player.worker_pool = 0
    assert player.faces_uprising == uprising
    finish_turn(game, 0)
    assert player.technologies["irrigation"].blue_tokens == (0 if uprising else 2)
    assert player.technologies["iron"].blue_tokens == (0 if uprising else 2)
    bank = player.blue_bank
    player.destroy_completed_wonder("machu")
    assert player.blue_bank == bank - 1
    assert (player.base_food_production, player.base_ore_production) == (2, 2)


def test_library_of_alexandria_production_and_hand_limits_follow_completed_card():
    game = library_game()
    player = game.players[0]
    library = player.unfinished_wonder
    assert library is not None
    base_science = player.base_science_production
    base_culture = player.base_culture_production
    assert (player.civil_hand_limit, player.military_hand_limit) == (4, 2)
    assert player.base_civil_actions == 4

    player.technologies["bronze"].blue_tokens = 6
    player.blue_bank -= 6
    build_next_stages(game)
    build_next_stages(game)
    assert player.unfinished_wonder_progress == 2
    assert player.base_science_production == base_science
    assert player.base_culture_production == base_culture
    assert (player.civil_hand_limit, player.military_hand_limit) == (4, 2)

    build_next_stages(game)
    assert player.completed_wonders == [library]
    assert player.base_science_production == base_science + 1
    assert player.base_culture_production == base_culture + 1
    assert player.base_civil_actions == 4
    assert (player.civil_hand_limit, player.military_hand_limit) == (5, 3)
    observation = game.observation(0)["players"][0]
    face = observation["completed_wonders"][0]
    assert observation["civil_hand_limit"] == 5
    assert observation["military_hand_limit"] == 3
    assert face["effect_badges"] == [
        {"kind": "culture", "value": 1},
        {"kind": "science", "value": 1},
    ]
    assert face["implementation_status"] == "implemented"

    science_before, culture_before = player.science, player.culture
    finish_turn(game, 0)
    assert player.science == science_before + base_science + 1
    assert player.culture == culture_before + base_culture + 1
    finish_turn(game, 1)

    player.civil_hand = [
        instance_id for instance_id, instance in game.cards.items()
        if instance.card.kind == CivilKind.ACTION
    ][:4]
    assert len(player.civil_hand) == 4
    assert any(
        isinstance(action, TakeCard)
        and game.cards[game.public_board.civil_row[action.slot]].card.kind
        != CivilKind.WONDER
        for action in game.legal_actions(0)
    )

    player.destroy_completed_wonder(library)
    assert player.base_science_production == base_science
    assert player.base_culture_production == base_culture + 2
    assert (player.civil_hand_limit, player.military_hand_limit) == (4, 2)
    assert not any(
        isinstance(action, TakeCard)
        and game.cards[game.public_board.civil_row[action.slot]].card.kind
        != CivilKind.WONDER
        for action in game.legal_actions(0)
    )


def test_colossus_strength_and_colonization_bonus_follow_completed_card():
    game = colossus_game()
    player = game.players[0]
    colossus = player.unfinished_wonder
    assert colossus is not None
    original_strength = player.base_strength
    original_colonization = player.colonization_bonus
    player.technologies["bronze"].blue_tokens = 6
    player.blue_bank -= 6

    build_next_stages(game)
    assert player.unfinished_wonder_progress == 1
    assert player.base_strength == original_strength
    assert player.colonization_bonus == original_colonization

    build_next_stages(game)
    assert player.completed_wonders == [colossus]
    assert player.base_strength == original_strength + 2
    assert player.colonization_bonus == original_colonization + 1
    observation = game.observation(0)["players"][0]
    assert observation["strength"] == original_strength + 2
    assert observation["colonization_bonus"] == original_colonization + 1
    face = observation["completed_wonders"][0]
    assert face["effect_badges"] == [
        {"kind": "strength", "value": 2},
        {"kind": "colonization", "value": 1},
    ]
    assert face["implementation_status"] == "implemented"
    assert "待实现" not in face["rules_zh"]

    player.destroy_completed_wonder(colossus)
    assert player.base_strength == original_strength
    assert player.colonization_bonus == original_colonization


def test_colossus_draws_three_military_cards_at_start_of_ages_ii_and_iii():
    game = colossus_game()
    player = game.players[0]
    player.technologies["bronze"].blue_tokens = 6
    player.blue_bank -= 6
    build_next_stages(game)
    build_next_stages(game)
    age_i_card = game.military_decks[1].pop(0)
    player.military_hand.append(age_i_card)

    for new_age in (2, 3):
        before_new_age = sum(game.military_draw_cards[key].age == new_age
                             for key in player.military_hand)
        deck_before = len(game.military_decks[new_age])
        assert game._advance_age()
        assert game.current_age == new_age
        assert sum(game.military_draw_cards[key].age == new_age
                   for key in player.military_hand) - before_new_age == 3
        assert deck_before - len(game.military_decks[new_age]) == 3
        assert all(game.military_draw_cards[key].age == new_age
                   for key in player.military_hand[-3:])
        assert (age_i_card in player.military_hand) is (new_age == 2)
        assert game.players[1].military_hand == []

    age_iii_cards = [key for key in player.military_hand
                     if game.military_draw_cards[key].age == 3]
    assert not game._advance_age()
    assert game.current_age == 4
    assert player.military_hand == age_iii_cards


@pytest.mark.parametrize("destroy_before_age", [2, 3])
def test_destroyed_colossus_does_not_draw_at_later_age_start(destroy_before_age):
    game = colossus_game()
    player = game.players[0]
    colossus = player.unfinished_wonder
    player.unfinished_wonder = None
    player.complete_wonder(colossus)
    if destroy_before_age == 3:
        assert game._advance_age()
        assert len(player.military_hand) == 3
    player.destroy_completed_wonder(colossus)
    hand_before = tuple(player.military_hand)
    deck_before = len(game.military_decks[destroy_before_age])

    assert game._advance_age()
    assert game.current_age == destroy_before_age
    assert tuple(player.military_hand) == hand_before
    assert len(game.military_decks[destroy_before_age]) == deck_before


def test_hanging_gardens_completion_grants_food_and_continuous_effects():
    game = gardens_game()
    player = game.players[0]
    gardens = player.unfinished_wonder
    assert gardens is not None
    initial_happiness = player.base_happiness
    initial_culture_rate = player.base_culture_production

    for _ in range(2):
        while player.ore < 2 or game.current_player != 0:
            finish_turn(game, game.current_player)
        build_next_stages(game)
    assert player.unfinished_wonder_progress == 2
    assert player.base_happiness == initial_happiness
    assert player.base_culture_production == initial_culture_rate

    while player.ore < 2 or game.current_player != 0:
        finish_turn(game, game.current_player)
    final_actions = [
        action for action in game.legal_actions(0)
        if isinstance(action, BuildWonder) and action.stages == 1
    ]
    assert final_actions
    assert all(action.food_gain is not None for action in final_actions)
    action = final_actions[0]
    assert action_from_data(action_to_data(action)) == action
    food_before = player.food
    game.apply(0, action)

    assert player.completed_wonders == [gardens]
    assert player.food == food_before + 2
    assert player.base_happiness == initial_happiness + 2
    assert player.base_culture_production == initial_culture_rate + 1
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == [
        {"kind": "culture", "value": 1},
        {"kind": "happiness", "value": 2},
    ]
    assert face["implementation_status"] == "implemented"

    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()

    player.destroy_completed_wonder(gardens)
    assert player.food == food_before + 2  # The one-time gain is not revoked.
    assert player.base_happiness == initial_happiness
    assert player.base_culture_production == initial_culture_rate + 2


def test_hanging_gardens_engineering_genius_uses_same_completion_effect():
    game = gardens_game(113)
    player = game.players[0]
    player.technologies["bronze"].blue_tokens = 4
    player.blue_bank -= 4
    build_next_stages(game)
    build_next_stages(game)
    engineering_genius = next(
        instance_id for instance_id, instance in game.cards.items()
        if instance.card.id == "engineering_genius"
    )
    player.civil_hand.append(engineering_genius)
    actions = [
        action for action in game.legal_actions(0)
        if isinstance(action, PlayWonderActionCard)
        and action.card_id == "engineering_genius"
    ]
    assert actions
    assert all(action.food_gain is not None for action in actions)
    action = actions[0]
    assert action_from_data(action_to_data(action)) == action
    food_before = player.food
    game.apply(0, action)
    assert player.food == food_before + 2
    assert player.base_happiness == 2
    assert player.base_culture_production == 1


def test_colosseum_actions_happiness_and_infantry_cavalry_research_discount():
    game = colosseum_game()
    player = game.players[0]
    colosseum = player.unfinished_wonder
    assert colosseum is not None
    player.technologies["bronze"].blue_tokens = 6
    player.blue_bank -= 6
    red_before = player.available_military_actions
    for _ in range(2):
        build_next_stages(game)
    assert player.base_happiness == 0
    assert player.base_military_actions == 2

    build_next_stages(game)
    assert player.completed_wonders == [colosseum]
    assert player.base_happiness == 1
    assert player.base_military_actions == 3
    assert player.available_military_actions == red_before + 1
    face = game.observation(0)["players"][0]["completed_wonders"][0]
    assert face["military_actions"] == 1
    assert face["effect_badges"] == [{"kind": "happiness", "value": 1}]
    assert face["implementation_status"] == "implemented"

    technologies = CIVIL_TECHNOLOGIES_BY_ID
    for tech_id, reduction in (
        ("swordsmen", 1), ("knights", 1),
        ("cavalrymen", 2), ("tanks", 3),
    ):
        technology = technologies[tech_id]
        assert player.effective_research_cost(technology) == (
            technology.research_cost - reduction
        )
    assert player.effective_research_cost(technologies["cannon"]) == (
        technologies["cannon"].research_cost
    )

    swordsmen = technologies["swordsmen"]
    swordsmen_instance = next(
        key for key, instance in game.cards.items()
        if instance.card.id == swordsmen.id
    )
    player.civil_hand.append(swordsmen_instance)
    discounted_cost = player.effective_research_cost(swordsmen)
    player.science = discounted_cost - 1
    assert DevelopTechnology(swordsmen.id) not in game.legal_actions(0)
    player.science = discounted_cost
    assert DevelopTechnology(swordsmen.id) in game.legal_actions(0)
    assert game.observation(0)["players"][0]["effective_research_costs"][
        swordsmen.id] == discounted_cost
    culture_before = player.culture
    game.apply(0, DevelopTechnology(swordsmen.id))
    assert player.science == 0
    assert player.culture == culture_before + 2

    player.available_civil_actions = player.base_civil_actions
    knights = technologies["knights"]
    for card_id in (knights.id, "breakthrough"):
        instance_id = next(
            key for key, instance in game.cards.items()
            if instance.card.id == card_id
        )
        player.civil_hand.append(instance_id)
    discounted_knights = player.effective_research_cost(knights)
    player.science = discounted_knights - 1
    assert not any(
        isinstance(action, PlayTechnologyActionCard)
        and action.technology_id == knights.id
        for action in game.legal_actions(0)
    )
    player.science = discounted_knights
    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayTechnologyActionCard)
        and action.technology_id == knights.id
    )
    assert action.science_cost == discounted_knights
    culture_before = player.culture
    game.apply(0, action)
    assert player.science == action.science_gain
    assert player.culture == culture_before + 2

    player.destroy_completed_wonder(colosseum)
    assert player.base_happiness == 0
    assert player.base_military_actions == 2
    assert player.available_military_actions == red_before
    assert player.effective_research_cost(technologies["cavalrymen"]) == (
        technologies["cavalrymen"].research_cost
    )


def test_masonry_can_build_two_consecutive_stages_for_one_white():
    game = pyramids_game(103)
    player = game.players[0]
    player.technologies[MASONRY.id] = TechnologyState(MASONRY)
    player.technologies["bronze"].blue_tokens = 10
    player.blue_bank = 4
    before_white = player.available_civil_actions

    two_stages = next(
        action for action in game.legal_actions(0)
        if isinstance(action, BuildWonder) and action.stages == 2
    )
    assert two_stages.resource_cost == 5
    game.apply(0, two_stages)

    assert player.unfinished_wonder_progress == 2
    assert player.available_civil_actions == before_white - 1
    assert blue_token_total(game, 0) == 16


def test_resource_payment_can_free_the_blue_marker_for_the_stage():
    game = pyramids_game(105)
    player = game.players[0]
    player.technologies["bronze"].blue_tokens = 3
    player.blue_bank = 0

    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, BuildWonder) and action.stages == 1
    )
    game.apply(0, action)

    assert player.unfinished_wonder_progress == 1
    assert player.technologies["bronze"].blue_tokens == 0
    assert player.blue_bank == 2


def test_unfinished_wonder_expiry_returns_its_blue_markers():
    game = pyramids_game(107)
    player = game.players[0]
    wonder = player.unfinished_wonder
    player.unfinished_wonder_progress = 2
    player.blue_bank -= 2
    before = player.blue_bank

    game._resolve_end_of_age(1)

    assert_wonder_finished(player)
    assert player.unfinished_wonder_progress == 0
    assert player.blue_bank == before + 2
    assert wonder in game.public_board.discarded_civil


@pytest.mark.parametrize("destroyed", [False, True])
def test_completed_wonder_adds_one_to_the_cost_of_taking_the_next_wonder(destroyed):
    game = pyramids_game(109)
    player = game.players[0]
    completed = player.unfinished_wonder
    player.unfinished_wonder = None
    player.completed_wonders.append(completed)
    if destroyed:
        player.destroy_completed_wonder(completed)
    next_wonder = next(
        key for key, instance in game.cards.items()
        if instance.card.kind.value == "wonder" and key != completed
    )
    for collection in (
        game.public_board.civil_row,
        game.public_board.civil_deck,
        *game.public_board.future_civil_decks.values(),
    ):
        if next_wonder in collection:
            collection.remove(next_wonder)
    game.public_board.civil_row[0] = next_wonder

    player.available_civil_actions = 1
    assert TakeCard(0) not in game.legal_actions(0)
    player.available_civil_actions = 2
    assert TakeCard(0) in game.legal_actions(0)
    game.apply(0, TakeCard(0))
    assert player.available_civil_actions == 0
    assert player.unfinished_wonder == next_wonder
