from phase_helpers import finish_turn, enter_action_phase
"""Leader appointment and the first directly playable action-card effects."""

from random import Random

import pytest

from tta.cards.civil.age_a_mix import (
    LEADER_POOL as AGE_A_LEADERS, WONDER_POOL as AGE_A_WONDERS, select_age_a,
)
from tta.cards.civil.age_i_technologies import (
    IRON,
    IRRIGATION,
    MASONRY,
    MONARCHY,
    THEOLOGY,
)
from tta.cards.civil.age_ii_technologies import COAL
from tta.cards.models import CivilKind, TechnologyKind
from tta.engine.actions import (
    BuildMilitaryUnit,
    DisbandMilitaryUnit,
    BuildWonder,
    UpgradeMilitaryUnit,
    EndTurn,
    IncreasePopulation,
    PlayActionCard,
    PlayBuildActionCard,
    PlayLeader,
    PlayPopulationActionCard,
    PlayReserveActionCard,
    PlayStoredGoodsActionCard,
    PlayTechnologyActionCard,
    PlayUpgradeActionCard,
    PlayWonderActionCard,
    TakeCard,
    action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.engine.player_board import TechnologyState

# Test safety budgets for waiting on natural card-row progression.
MAX_HAND_COLOR_WAIT_ROUNDS = 20
MAX_TECHNOLOGY_WAIT_ROUNDS = 10
MAX_LEADER_SETUP_ROUNDS = 40


def enter_first_civil_phase(game: TTAGame) -> None:
    while game.phase == "opening":
        finish_turn(game, game.current_player)


def silk_road_game(*, progress=1, completed=False):
    from tta.cards.civil.age_i_mix import WONDER_POOL
    from tta.cards.models import CardInstance

    game = TTAGame(2, seed=123)
    enter_first_civil_phase(game)
    player = game.players[0]
    card = next(c for c in WONDER_POOL if c.id == "silk_road")
    game.cards["test-silk-road"] = CardInstance("test-silk-road", card)
    player.wonder_card_ids["test-silk-road"] = card.id
    if completed:
        player.completed_wonders.append("test-silk-road")
    else:
        player.unfinished_wonder = "test-silk-road"
        player.unfinished_wonder_progress = progress
        player.blue_bank -= progress
    return game


@pytest.mark.parametrize("card_id, science, culture, resources, reds", [
    ("cultural_heritage", 2, 5, 0, 0),
    ("cultural_heritage_i", 3, 3, 0, 0),
    ("patriotism", 0, 0, 2, 2),
    ("patriotism_i", 0, 0, 3, 2),
    ("revolutionary_idea_ii", 5, 0, 0, 0),
    ("revolutionary_idea_iii", 7, 0, 0, 0),
    ("endowment_for_the_arts", 0, 1, 0, 0),
    ("wave_of_nationalism_ii", 0, 0, 1, 0),
    ("military_build_up", 0, 0, 1, 0),
])
def test_silk_road_first_immediate_action_rewards(card_id, science, culture, resources, reds):
    game = silk_road_game()
    player = game.players[0]
    put_in_hand(game, 0, card_id)
    before = player.science, player.culture, player.available_military_actions
    game.apply(0, PlayActionCard(card_id))
    assert (player.science - before[0], player.culture - before[1],
            player.temporary_military_resources, player.temporary_military_actions,
            player.available_military_actions - before[2]) == (science, culture, resources, reds, reds)
    assert player.action_card_bonus == 0
    assert player.action_card_bonus_used_this_turn


@pytest.mark.parametrize("card_id, action_type", [
    ("stockpile", PlayStoredGoodsActionCard),
    ("reserves", PlayReserveActionCard),
    ("frugality", PlayPopulationActionCard),
    ("rich_land", PlayBuildActionCard),
    ("urban_growth", PlayBuildActionCard),
    ("breakthrough", PlayTechnologyActionCard),
    ("efficient_upgrade_ii", PlayUpgradeActionCard),
    ("engineering_genius", PlayWonderActionCard),
])
def test_silk_road_combination_actions_share_legal_and_payment_bonus(card_id, action_type):
    from copy import deepcopy

    game = silk_road_game()
    player = game.players[0]
    put_in_hand(game, 0, card_id)
    player.science = 30
    player.worker_pool = 3
    player.technologies["agriculture"].blue_tokens = 5
    player.technologies["bronze"].blue_tokens = 5
    player.blue_bank = 5
    if action_type is PlayTechnologyActionCard:
        put_in_hand(game, 0, "irrigation")
    if action_type is PlayUpgradeActionCard:
        player.technologies["irrigation"] = TechnologyState(IRRIGATION)
    baseline = deepcopy(game)
    baseline.players[0].action_card_bonus_used_this_turn = True
    enhanced = next(a for a in game.legal_actions(0) if isinstance(a, action_type))
    ordinary = next(a for a in baseline.legal_actions(0) if isinstance(a, action_type))
    before = player.food, player.ore, player.science
    baseline_before = baseline.players[0].food, baseline.players[0].ore, baseline.players[0].science
    game.apply(0, enhanced)
    baseline.apply(0, ordinary)
    normal = baseline.players[0]
    if action_type in {PlayBuildActionCard, PlayUpgradeActionCard, PlayWonderActionCard}:
        assert enhanced.resource_cost == max(0, ordinary.resource_cost - 1)
        assert player.ore - before[1] == normal.ore - baseline_before[1] + (ordinary.resource_cost > 0)
    elif action_type is PlayStoredGoodsActionCard:
        assert (player.food - before[0], player.ore - before[1]) == (2, 2)
    elif action_type in {PlayPopulationActionCard, PlayReserveActionCard}:
        assert player.food - before[0] == normal.food - baseline_before[0] + 1
    else:
        assert enhanced.science_gain == ordinary.science_gain + 1
        assert player.science - before[2] == normal.science - baseline_before[2] + 1
    assert player.action_card_bonus == 0


def test_silk_road_stage_activation_first_card_reset_and_destroy():
    game = silk_road_game(progress=0)
    player = game.players[0]
    assert player.action_card_bonus == 0
    put_in_hand(game, 0, "engineering_genius")
    build = next(a for a in game.legal_actions(0) if isinstance(a, PlayWonderActionCard))
    assert build.resource_cost == 0
    game.apply(0, build)
    assert player.unfinished_wonder_progress == 1
    assert player.action_card_bonus == 1  # Earlier cards do not consume the newly active bonus.
    assert not player.action_card_bonus_used_this_turn
    put_in_hand(game, 0, "patriotism")
    game.apply(0, PlayActionCard("patriotism"))
    assert player.temporary_military_resources == 2
    assert player.temporary_military_actions == 2
    assert player.action_card_bonus_used_this_turn
    finish_turn(game, 0)
    assert not player.action_card_bonus_used_this_turn
    assert player.action_card_bonus == 1
    completed = silk_road_game(completed=True)
    owner = completed.players[0]
    assert owner.base_science_production == 2
    assert owner.base_culture_production == 2
    face = completed.observation(0)["players"][0]["completed_wonders"][0]
    assert face["effect_badges"] == [{"kind": "culture", "value": 2}, {"kind": "science", "value": 1}]
    owner.destroy_completed_wonder("test-silk-road")
    assert owner.action_card_bonus == 0
    assert owner.base_science_production == 1
    assert owner.base_culture_production == 2


@pytest.mark.parametrize("player_count", [2, 3, 4])
@pytest.mark.parametrize("card_id, per_opponent", [
    ("endowment_for_the_arts", {2: 6, 3: 3, 4: 2}),
    ("wave_of_nationalism_ii", {2: 6, 3: 3, 4: 2}),
    ("military_build_up", {2: 8, 3: 5, 4: 3}),
])
def test_silk_road_comparison_bonus_after_total(player_count, card_id, per_opponent):
    game = TTAGame(player_count, seed=123)
    enter_first_civil_phase(game)
    player = game.players[0]
    player.completed_wonders.append("silk-road")
    player.wonder_card_ids["silk-road"] = "silk_road"
    put_in_hand(game, 0, card_id)
    for other in game.players[1:]:
        other.culture = 10
        other.technologies["warriors"].workers = 2
    game.apply(0, PlayActionCard(card_id))
    expected = (player_count - 1) * per_opponent[player_count] + 1
    assert (player.culture if card_id == "endowment_for_the_arts"
            else player.temporary_military_resources) == expected


@pytest.mark.parametrize("card_id, action_type", [
    ("cultural_heritage", PlayActionCard),
    ("stockpile", PlayStoredGoodsActionCard),
    ("reserves", PlayReserveActionCard),
    ("frugality", PlayPopulationActionCard),
    ("rich_land", PlayBuildActionCard),
    ("breakthrough", PlayTechnologyActionCard),
    ("efficient_upgrade_ii", PlayUpgradeActionCard),
    ("engineering_genius", PlayWonderActionCard),
])
def test_harvard_all_action_card_families_use_one_new_card_permission(card_id, action_type):
    from copy import deepcopy
    from tta.cards.civil.age_ii_mix import WONDER_POOL
    from tta.cards.models import CardInstance

    game = silk_road_game(progress=0)
    player = game.players[0]
    key = put_in_hand(game, 0, card_id)
    player.action_cards_taken_this_turn.add(key)
    player.science = 30
    player.worker_pool = 3
    player.technologies["agriculture"].blue_tokens = 5
    player.technologies["bronze"].blue_tokens = 5
    player.blue_bank = 5
    if action_type is PlayTechnologyActionCard:
        put_in_hand(game, 0, "irrigation")
    if action_type is PlayUpgradeActionCard:
        player.technologies["irrigation"] = TechnologyState(IRRIGATION)
    assert not any(isinstance(a, action_type) for a in game.legal_actions(0))
    harvard = next(c for c in WONDER_POOL if c.id == "harvard_college")
    game.cards["harvard"] = CardInstance("harvard", harvard)
    player.wonder_card_ids["harvard"] = harvard.id
    player.complete_wonder("harvard")
    action = next(a for a in game.legal_actions(0) if isinstance(a, action_type))
    before = player.available_civil_actions
    game.apply(0, action)
    assert player.available_civil_actions == before - 1
    assert key not in player.civil_hand
    assert "harvard_college" in player.wonder_abilities_used_this_turn
    second = put_in_hand(game, 0, "patriotism")
    player.action_cards_taken_this_turn.add(second)
    state = deepcopy(player)
    with pytest.raises(IllegalAction):
        game.apply(0, PlayActionCard("patriotism"))
    assert player == state
    finish_turn(game, 0)
    assert "harvard_college" not in player.wonder_abilities_used_this_turn


def test_harvard_normal_payment_and_silk_road_bonus_are_independent():
    from copy import deepcopy

    game = silk_road_game(progress=1)
    player = game.players[0]
    player.wonder_card_ids["harvard"] = "harvard_college"
    player.complete_wonder("harvard")
    key = put_in_hand(game, 0, "patriotism")
    player.action_cards_taken_this_turn.add(key)
    player.available_civil_actions = 0
    before = deepcopy(player)
    with pytest.raises(IllegalAction):
        game.apply(0, PlayActionCard("patriotism"))
    assert player == before
    player.available_civil_actions = 1
    game.apply(0, PlayActionCard("patriotism"))
    assert player.available_civil_actions == 0
    assert player.temporary_military_resources == player.temporary_military_actions == 2
    assert player.action_card_bonus_used_this_turn
    assert "harvard_college" in player.wonder_abilities_used_this_turn


def test_harvard_prefers_old_identical_copy_without_spending_permission_and_undo():
    from tta.agents import HumanAgent
    from tta.match import TTAMatch
    from tta.cards.models import CardInstance
    from tta.cards.civil.age_ii_mix import WONDER_POOL

    game = silk_road_game(progress=0)
    player = game.players[0]
    game.cards["harvard"] = CardInstance("harvard", next(c for c in WONDER_POOL if c.id == "harvard_college"))
    player.wonder_card_ids["harvard"] = "harvard_college"
    player.complete_wonder("harvard")
    old = put_in_hand(game, 0, "patriotism")
    new = "new-patriotism"
    game.cards[new] = CardInstance(new, game.cards[old].card)
    player.civil_hand.insert(0, new)  # New card first must not waste Harvard.
    player.action_cards_taken_this_turn.add(new)
    game.apply(0, PlayActionCard("patriotism"))
    assert old not in player.civil_hand and new in player.civil_hand
    assert not player.wonder_abilities_used_this_turn
    match = TTAMatch(game, [HumanAgent(), HumanAgent()])
    match.submit_human_action(0, PlayActionCard("patriotism"))
    assert "harvard_college" in match.game.players[0].wonder_abilities_used_this_turn
    match.undo(0)
    assert "harvard_college" not in match.game.players[0].wonder_abilities_used_this_turn
    assert new in match.game.players[0].civil_hand


def test_silk_road_invalid_action_does_not_consume_and_second_card_unboosted():
    from copy import deepcopy

    game = silk_road_game()
    player = game.players[0]
    before = deepcopy(player)
    with pytest.raises(IllegalAction):
        game.apply(0, PlayActionCard("patriotism"))
    assert player == before
    put_in_hand(game, 0, "patriotism")
    put_in_hand(game, 0, "cultural_heritage")
    game.apply(0, PlayActionCard("patriotism"))
    science, culture = player.science, player.culture
    game.apply(0, PlayActionCard("cultural_heritage"))
    assert (player.science - science, player.culture - culture) == (1, 4)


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


def put_instance_in_hand(game: TTAGame, player_id: int, instance_id: str) -> None:
    for collection in (
        game.public_board.civil_row,
        game.public_board.civil_deck,
        *game.public_board.future_civil_decks.values(),
    ):
        if instance_id in collection:
            collection.remove(instance_id)
    game.players[player_id].civil_hand.append(instance_id)


def moses_game() -> TTAGame:
    selected = select_age_a(2, Random(123)).cards
    moses = next(card for card in AGE_A_LEADERS if card.id == "moses")
    game = TTAGame(2, (moses, *(card for card in selected if card is not moses)),
                   seed=123, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    return game


def ashoka_game(player_count: int = 2) -> TTAGame:
    selected = select_age_a(player_count, Random(157)).cards
    leader = next(card for card in AGE_A_LEADERS if card.id == "ashoka")
    game = TTAGame(player_count, (leader, *(card for card in selected if card is not leader)),
                   seed=157, _preordered=True)
    game.apply(0, TakeCard(0))
    for player_id in range(player_count):
        finish_turn(game, player_id)
    game.apply(0, PlayLeader("ashoka"))
    return game


@pytest.mark.parametrize("cards, expected_colors, food_bonus, ore_bonus", [
    ((), set(), 0, 0),
    (("irrigation", "iron"), {"brown"}, 0, 0),
    (("theology", "printing_press"), {"gray"}, 0, 0),
    (("swordsmen", "knights"), {"red"}, 0, 0),
    (("code_of_laws", "masonry"), {"blue"}, 0, 0),
    (("irrigation", "cultural_heritage"), {"brown", "yellow"}, 0, 1),
    (("monarchy", "swordsmen", "masonry"), {"orange", "red", "blue"}, 1, 1),
    (("irrigation", "theology", "cultural_heritage", "monarchy"), {"brown", "gray", "yellow", "orange"}, 1, 1),
])
def test_ashoka_counts_hand_colors_and_produces_at_thresholds(cards, expected_colors, food_bonus, ore_bonus):
    game = ashoka_game()
    player = game.players[0]
    for card_id in cards:
        put_in_hand(game, 0, card_id)
    assert game.civil_hand_colors(0) == expected_colors
    view = game.observation(0)["players"][0]
    assert view["civil_hand_colors"] == sorted(expected_colors)
    assert view["food_production"] == player.base_food_production + food_bonus
    assert view["ore_production"] == player.base_ore_production + ore_bonus
    assert view["leader"]["implementation_status"] == "implemented"
    before_food, before_ore = player.food, player.ore
    total_blue = player.blue_bank + sum(t.blue_tokens for t in player.technologies.values())
    finish_turn(game, 0)
    assert player.food == before_food + player.base_food_production + food_bonus
    assert player.ore == before_ore + player.base_ore_production + ore_bonus
    assert player.blue_bank + sum(t.blue_tokens for t in player.technologies.values()) == total_blue


@pytest.mark.parametrize("kind, color", [
    (TechnologyKind.FARM, "brown"), (TechnologyKind.MINE, "brown"),
    (TechnologyKind.LAB, "gray"), (TechnologyKind.TEMPLE, "gray"),
    (TechnologyKind.LIBRARY, "gray"), (TechnologyKind.THEATER, "gray"),
    (TechnologyKind.ARENA, "gray"), (TechnologyKind.INFANTRY, "red"),
    (TechnologyKind.CAVALRY, "red"), (TechnologyKind.ARTILLERY, "red"),
    (TechnologyKind.AIR_FORCE, "red"), (TechnologyKind.GOVERNMENT, "orange"),
    (TechnologyKind.CIVIL_SPECIAL, "blue"), (TechnologyKind.MILITARY_SPECIAL, "blue"),
    (TechnologyKind.CONSTRUCTION_SPECIAL, "blue"), (TechnologyKind.COLONIZATION_SPECIAL, "blue"),
])
def test_rules_color_groups_all_technology_subtypes(kind, color):
    from tta.cards.models import CivilCard, civil_card_color
    assert civil_card_color(CivilCard("test", "Test", CivilKind.TECHNOLOGY, technology_kind=kind)) == color


@pytest.mark.parametrize("kind, color", [(CivilKind.LEADER, "green"),
                                       (CivilKind.ACTION, "yellow"), (CivilKind.WONDER, "purple")])
def test_rules_colors_of_non_technology_cards(kind, color):
    from tta.cards.models import CivilCard, civil_card_color
    assert civil_card_color(CivilCard("test", "Test", kind)) == color


def test_ashoka_bonus_changes_when_card_leaves_hand_and_ignores_public_cards():
    from tta.engine.actions import DevelopTechnology
    game = ashoka_game()
    player = game.players[0]
    for card_id in ("irrigation", "theology", "cultural_heritage"):
        put_in_hand(game, 0, card_id)
    view = game.observation(0)["players"][0]
    assert view["food_production"] == player.base_food_production + 1
    player.science = IRRIGATION.research_cost
    game.apply(0, DevelopTechnology("irrigation"))
    assert game.civil_hand_colors(0) == {"gray", "yellow"}
    view = game.observation(0)["players"][0]
    assert view["food_production"] == player.base_food_production
    assert view["ore_production"] == player.base_ore_production + 1
    assert "green" not in game.civil_hand_colors(0)  # In-office leader is not a hand card.
    give_completed_wonder(game, next(instance.card.id for instance in game.cards.values()
                                   if instance.card.kind == CivilKind.WONDER and instance.card.age == 0))
    assert "purple" not in game.civil_hand_colors(0)


def test_card_and_played_technology_views_share_authoritative_color():
    from tta.engine.actions import DevelopTechnology
    game = ashoka_game()
    player = game.players[0]
    put_in_hand(game, 0, "irrigation")
    view = game.observation(0)["players"][0]
    assert view["civil_hand"][0]["color"] == "brown"
    assert view["leader"]["color"] == "green"
    assert view["technologies"]["agriculture"]["color"] == "brown"
    assert view["technologies"]["warriors"]["color"] == "red"
    assert view["technologies"]["philosophy"]["color"] == "gray"
    player.science = IRRIGATION.research_cost
    game.apply(0, DevelopTechnology("irrigation"))
    technology = game.observation(0)["players"][0]["technologies"]["irrigation"]
    assert technology["color"] == technology["card_face"]["color"] == "brown"


def test_ashoka_food_bonus_is_produced_before_consumption():
    game = ashoka_game()
    player = game.players[0]
    for card_id in ("irrigation", "theology", "cultural_heritage"):
        put_in_hand(game, 0, card_id)
    farm = player.technologies["agriculture"]
    player.blue_bank += farm.blue_tokens
    farm.blue_tokens = 0
    farm.workers = 0
    player.yellow_bank = 16
    player.worker_pool = 2
    player.culture = 5
    assert not player.faces_uprising
    assert player.food_consumption == 1
    finish_turn(game, 0)
    assert player.food == 0  # Bonus food fed the population.
    assert player.culture == 5  # No shortage penalty.


@pytest.mark.parametrize("condition", ["uprising", "replacement", "expiry"])
def test_ashoka_production_is_disabled_when_ineligible(condition):
    game = ashoka_game()
    player = game.players[0]
    for card_id in ("irrigation", "theology", "cultural_heritage"):
        put_in_hand(game, 0, card_id)
    if condition == "uprising":
        player.yellow_bank = 0
        player.worker_pool = 0
        food, ore = player.food, player.ore
        finish_turn(game, 0)
        assert (player.food, player.ore) == (food, ore)
    else:
        if condition == "replacement":
            new_leader = next(instance.card.id for instance in game.cards.values()
                              if instance.card.kind == CivilKind.LEADER and instance.card.age == 1)
            put_in_hand(game, 0, new_leader)
            game.apply(0, PlayLeader(new_leader))
        else:
            game._resolve_end_of_age(1)
        view = game.observation(0)["players"][0]
        assert view["food_production"] == player.base_food_production
        assert view["ore_production"] == player.base_ore_production


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_ashoka_natural_hand_production_replays_for_supported_player_counts(player_count):
    game = ashoka_game(player_count)
    player = game.players[0]
    for _ in range(MAX_HAND_COLOR_WAIT_ROUNDS):
        take = next((action for action in game.legal_actions(0)
                     if isinstance(action, TakeCard)
                     and game.cards[game.public_board.civil_row[action.slot]].card.kind in {CivilKind.ACTION, CivilKind.TECHNOLOGY}), None)
        if take:
            game.apply(0, take)
        if len(game.civil_hand_colors(0)) >= 2:
            break
        for player_id in range(player_count):
            finish_turn(game, player_id)
    assert len(game.civil_hand_colors(0)) >= 2, (
        f"Ashoka did not obtain two hand colors within {MAX_HAND_COLOR_WAIT_ROUNDS} rounds"
    )
    ore = player.ore
    corruption = player.corruption
    finish_turn(game, 0)
    assert player.ore == max(0, ore - corruption) + player.base_ore_production + 1
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


def hammurabi_game(player_count: int = 2) -> TTAGame:
    selected = select_age_a(player_count, Random(151)).cards
    leader = next(card for card in AGE_A_LEADERS if card.id == "hammurabi")
    game = TTAGame(player_count, (leader, *(card for card in selected if card is not leader)),
                   seed=151, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    for player_id in range(1, player_count):
        finish_turn(game, player_id)
    game.apply(0, PlayLeader("hammurabi"))
    return game


@pytest.mark.parametrize("scenario", [
    "population", "build", "upgrade", "destroy", "research", "government",
    "wonder", "action", "combo_build", "combo_research", "combo_wonder",
    "stored", "reserve", "combo_population",
])
def test_hammurabi_conversion_uses_existing_atomic_civil_actions(scenario):
    from tta.engine.actions import Build, Upgrade, Destroy, DevelopTechnology, ChangeGovernment
    game = hammurabi_game()
    player = game.players[0]
    player.science = 30
    player.worker_pool = 2
    player.technologies["bronze"].blue_tokens = 8
    player.technologies["agriculture"].blue_tokens = 4
    player.blue_bank = 4
    if scenario in {"upgrade", "combo_build"}:
        player.technologies[IRON.id] = TechnologyState(IRON)
    if scenario in {"research", "combo_research"}:
        put_in_hand(game, 0, "irrigation")
    if scenario == "government":
        put_in_hand(game, 0, "monarchy")
    if scenario in {"wonder", "combo_wonder"}:
        wonder = next(key for key, instance in game.cards.items()
                      if instance.card.kind == CivilKind.WONDER and instance.card.age == 0)
        put_instance_in_hand(game, 0, wonder)
        player.civil_hand.remove(wonder)
        player.unfinished_wonder = wonder
    card_ids = {"action": "cultural_heritage", "combo_build": "rich_land",
                "combo_research": "breakthrough", "combo_wonder": "engineering_genius",
                "stored": "stockpile", "reserve": "reserves", "combo_population": "frugality"}
    if scenario in card_ids:
        put_in_hand(game, 0, card_ids[scenario])
    action_types = {"population": IncreasePopulation, "build": Build, "upgrade": Upgrade,
                    "destroy": Destroy, "research": DevelopTechnology,
                    "government": ChangeGovernment, "wonder": BuildWonder,
                    "action": PlayActionCard, "combo_build": PlayBuildActionCard,
                    "combo_research": PlayTechnologyActionCard, "combo_wonder": PlayWonderActionCard,
                    "stored": PlayStoredGoodsActionCard, "reserve": PlayReserveActionCard,
                    "combo_population": PlayPopulationActionCard}
    player.available_civil_actions = 0
    red_before = player.available_military_actions
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, action_types[scenario])
                  and not getattr(action, "revolution", False))
    game.apply(0, action)
    assert player.available_military_actions == red_before - 1 + (1 if scenario == "government" else 0)
    assert player.hammurabi_used_this_turn is True
    assert not player.hammurabi_conversion_available
    view = game.observation(0)["players"][0]
    assert view["hammurabi_used_this_turn"] is True
    assert view["hammurabi_conversion_available"] is False
    if scenario != "government":
        assert player.available_civil_actions == 0
        assert all(isinstance(action, (EndTurn, BuildMilitaryUnit, UpgradeMilitaryUnit, DisbandMilitaryUnit))
                   for action in game.legal_actions(0))


@pytest.mark.parametrize("white, cost, allowed, conversion", [
    (2, 1, True, False), (1, 1, True, False), (1, 2, True, True),
    (0, 1, True, True), (0, 2, False, False), (1, 3, False, False),
])
def test_hammurabi_white_first_one_point_shortfall_only(white, cost, allowed, conversion):
    from copy import deepcopy
    from tta.engine.player_board import BoardRuleError
    player = hammurabi_game().players[0]
    player.available_civil_actions = white
    before = deepcopy(player)
    assert player.can_pay_civil_actions(cost) == allowed
    if not allowed:
        with pytest.raises(BoardRuleError):
            player.spend_civil_actions(cost)
        assert player == before
    else:
        player.spend_civil_actions(cost)
        assert player.available_civil_actions == white - cost + int(conversion)
        assert player.available_military_actions == before.available_military_actions - int(conversion)
        assert player.hammurabi_used_this_turn == conversion
        assert (player.base_civil_actions, player.civil_hand_limit) == (4, 4)


def test_hammurabi_taking_multi_white_card_and_invalid_take():
    game = hammurabi_game()
    player = game.players[0]
    instance_id = put_in_row(game, "irrigation")
    game.public_board.civil_row[0] = None
    game.public_board.civil_row[5] = instance_id
    player.available_civil_actions = 0
    before = game.observation(0)
    with pytest.raises(IllegalAction):
        game.apply(0, TakeCard(5))
    assert game.observation(0) == before
    player.available_civil_actions = 1
    red = player.available_military_actions
    game.apply(0, TakeCard(5))
    assert player.available_civil_actions == 0
    assert player.available_military_actions == red - 1
    assert player.hammurabi_used_this_turn


@pytest.mark.parametrize("blocked", ["no_red", "used", "expiry", "replacement"])
def test_hammurabi_cannot_convert_without_all_conditions(blocked):
    game = hammurabi_game()
    player = game.players[0]
    if blocked == "no_red":
        player.available_military_actions = 0
    elif blocked == "used":
        player.hammurabi_used_this_turn = True
    elif blocked == "expiry":
        game._resolve_end_of_age(1)
    else:
        new_leader = next(instance.card.id for instance in game.cards.values()
                          if instance.card.kind == CivilKind.LEADER and instance.card.age == 1)
        put_in_hand(game, 0, new_leader)
        game.apply(0, PlayLeader(new_leader))
    player.available_civil_actions = 0
    assert not player.can_pay_civil_actions()
    assert not player.hammurabi_conversion_available


def test_hammurabi_replacement_can_pay_red_then_refunds_one_real_white():
    game = hammurabi_game()
    player = game.players[0]
    new_leader = next(instance.card.id for instance in game.cards.values()
                      if instance.card.kind == CivilKind.LEADER and instance.card.age == 1)
    put_in_hand(game, 0, new_leader)
    player.available_civil_actions = 0
    red = player.available_military_actions
    game.apply(0, PlayLeader(new_leader))
    assert player.available_civil_actions == 1
    assert player.available_military_actions == red - 1
    assert player.hammurabi_used_this_turn
    assert not player.hammurabi_conversion_available


def test_hammurabi_replacement_offers_white_or_red_payment():
    from copy import deepcopy

    game = hammurabi_game()
    player = game.players[0]
    new_leader = next(instance.card.id for instance in game.cards.values()
                      if instance.card.kind == CivilKind.LEADER and instance.card.age == 1)
    put_in_hand(game, 0, new_leader)
    white = player.available_civil_actions
    red = player.available_military_actions
    assert white > 0 and red > 0
    assert PlayLeader(new_leader) in game.legal_actions(0)
    assert PlayLeader(new_leader, use_hammurabi=True) in game.legal_actions(0)

    normal = deepcopy(game)
    normal.apply(0, PlayLeader(new_leader))
    assert normal.players[0].available_civil_actions == white
    assert normal.players[0].available_military_actions == red

    game.apply(0, PlayLeader(new_leader, use_hammurabi=True))
    assert player.available_civil_actions == min(player.base_civil_actions, white + 1)
    assert player.available_military_actions == red - 1
    assert game.action_history[-1]["use_hammurabi"] is True


def test_hammurabi_revolution_uses_real_whites_then_can_convert_afterwards():
    from tta.engine.actions import ChangeGovernment
    game = hammurabi_game()
    player = game.players[0]
    put_in_hand(game, 0, "monarchy")
    player.science = MONARCHY.revolution_cost
    player.available_civil_actions = player.base_civil_actions - 1
    assert ChangeGovernment("monarchy", revolution=True) not in game.legal_actions(0)
    player.available_civil_actions = player.base_civil_actions
    red = player.available_military_actions
    game.apply(0, ChangeGovernment("monarchy", revolution=True))
    assert player.available_civil_actions == 0
    assert player.available_military_actions == red + 1  # New government's red total.
    assert not player.hammurabi_used_this_turn
    action = next(action for action in game.legal_actions(0) if isinstance(action, IncreasePopulation))
    game.apply(0, action)
    assert player.hammurabi_used_this_turn


def test_hammurabi_used_state_resets_next_turn_and_replays():
    from tta.engine.actions import Destroy
    game = hammurabi_game()
    player = game.players[0]
    for technology_id in ("agriculture", "agriculture", "bronze"):
        game.apply(0, Destroy(technology_id))
    assert player.available_civil_actions == 0
    assert not player.hammurabi_used_this_turn
    game.apply(0, Destroy("bronze"))
    assert player.hammurabi_used_this_turn
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    finish_turn(game, 0)
    assert player.hammurabi_used_this_turn
    assert player.available_civil_actions == player.base_civil_actions
    assert player.available_military_actions == player.base_military_actions
    assert game.observation(1)["players"][0]["hammurabi_used_this_turn"] is True
    finish_turn(game, 1)
    assert not player.hammurabi_used_this_turn
    assert player.hammurabi_conversion_available
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_hammurabi_conversion_for_supported_player_counts(player_count):
    from tta.engine.actions import Destroy
    game = hammurabi_game(player_count)
    player = game.players[0]
    player.available_civil_actions = 0
    red = player.available_military_actions
    game.apply(0, Destroy("bronze"))
    assert player.available_military_actions == red - 1
    assert player.hammurabi_used_this_turn


def test_hammurabi_invalid_payment_does_not_consume_conversion():
    from copy import deepcopy
    from tta.engine.player_board import BoardRuleError, TokenPayment
    player = hammurabi_game().players[0]
    player.available_civil_actions = 0
    before = deepcopy(player)
    with pytest.raises(BoardRuleError):
        player.increase_population(TokenPayment(()))
    assert player == before
    for cost in (-1, True, 1.5):
        assert not player.can_pay_civil_actions(cost)
        with pytest.raises(BoardRuleError):
            player.spend_civil_actions(cost)
        assert player == before


def caesar_game() -> TTAGame:
    selected = select_age_a(2, Random(149)).cards
    leader = next(card for card in AGE_A_LEADERS if card.id == "julius_caesar")
    game = TTAGame(2, (leader, *(card for card in selected if card is not leader)),
                   seed=149, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    return game


def test_caesar_appointment_grants_strength_and_immediately_usable_red_point():
    game = caesar_game()
    player = game.players[0]
    strength, red = player.base_strength, player.available_military_actions
    assert player.base_military_actions == 2
    game.apply(0, PlayLeader("julius_caesar"))
    assert player.base_strength == strength + 1
    assert player.base_military_actions == 3
    assert player.available_military_actions == red + 1
    assert player.military_hand_limit == 3
    view = game.observation(0)["players"][0]
    assert view["strength"] == strength + 1
    assert view["leader"]["military_actions"] == 1
    assert view["leader"]["effect_badges"] == [{"kind": "strength", "value": 1}]
    assert view["leader"]["implementation_status"] == "implemented"
    assert "最多两次政治行动" in view["leader"]["rules_zh"]
    player.available_civil_actions = 0
    assert any(isinstance(action, DisbandMilitaryUnit) for action in game.legal_actions(0))


@pytest.mark.parametrize("removal", ["replacement", "expiry"])
@pytest.mark.parametrize("spent", [0, 1, 3])
def test_caesar_leaving_returns_spent_red_first_preserves_temporary_actions(removal, spent):
    game = caesar_game()
    player = game.players[0]
    game.apply(0, PlayLeader("julius_caesar"))
    player.temporary_military_actions = 2
    player.available_military_actions = 5 - spent
    if removal == "replacement":
        new_leader = next(instance.card.id for instance in game.cards.values()
                          if instance.card.kind == CivilKind.LEADER and instance.card.age == 1)
        put_in_hand(game, 0, new_leader)
        white = player.available_civil_actions
        game.apply(0, PlayLeader(new_leader))
        assert player.available_civil_actions == white
    else:
        game._resolve_end_of_age(1)
    assert player.base_strength == 1
    assert player.base_military_actions == 2
    assert player.temporary_military_actions == 2
    assert player.available_military_actions == min(5 - spent, 4)


def test_caesar_turn_reset_and_jsonl_replay():
    game = caesar_game()
    player = game.players[0]
    game.apply(0, PlayLeader("julius_caesar"))
    game.apply(0, next(action for action in game.legal_actions(0)
                       if isinstance(action, DisbandMilitaryUnit)))
    assert player.base_strength == 1  # Caesar, even with no units.
    finish_turn(game, 0)
    finish_turn(game, 1)
    assert player.available_military_actions == 3
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


def aristotle_game() -> TTAGame:
    selected = select_age_a(2, Random(139)).cards
    leader = next(card for card in AGE_A_LEADERS if card.id == "aristotle")
    game = TTAGame(2, (leader, *(card for card in selected if card is not leader)),
                   seed=139, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    game.apply(0, PlayLeader("aristotle"))
    return game


def put_in_row(game: TTAGame, card_id: str) -> str:
    instance_id = put_in_hand(game, 0, card_id)
    game.players[0].civil_hand.remove(instance_id)
    game.public_board.civil_row[0] = instance_id
    return instance_id


@pytest.mark.parametrize("card_id", ["irrigation", "iron", "theology", "swordsmen", "monarchy", "code_of_laws"])
def test_aristotle_rewards_each_technology_kind_after_successful_take(card_id):
    game = aristotle_game()
    player = game.players[0]
    instance_id = put_in_row(game, card_id)
    before, rate_before = player.science, player.base_science_production
    white_before = player.available_civil_actions
    game.apply(0, TakeCard(0))
    assert player.science == before + 1
    assert player.base_science_production == rate_before
    assert instance_id in player.civil_hand
    assert player.available_civil_actions == white_before - 1
    assert game.observation(0)["players"][0]["leader"]["implementation_status"] == "implemented"


@pytest.mark.parametrize("kind", [CivilKind.ACTION, CivilKind.LEADER, CivilKind.WONDER])
def test_aristotle_does_not_reward_non_technology_cards(kind):
    game = aristotle_game()
    player = game.players[0]
    card_id = next(instance.card.id for instance in game.cards.values()
                   if instance.card.kind == kind and (kind != CivilKind.LEADER or instance.card.age == 1))
    put_in_row(game, card_id)
    science_before = player.science
    game.apply(0, TakeCard(0))
    assert player.science == science_before


def test_aristotle_failed_take_and_research_do_not_grant_science():
    from tta.engine.actions import DevelopTechnology
    game = aristotle_game()
    player = game.players[0]
    put_in_row(game, "irrigation")
    player.available_civil_actions = 0
    before = game.observation(0)
    with pytest.raises(IllegalAction):
        game.apply(0, TakeCard(0))
    assert game.observation(0) == before
    player.available_civil_actions = 3
    game.apply(0, TakeCard(0))
    player.science = 10
    game.apply(0, DevelopTechnology("irrigation"))
    assert player.science == 10 - IRRIGATION.research_cost


@pytest.mark.parametrize("removal", ["replacement", "expiry"])
def test_aristotle_reward_stops_when_no_longer_in_office(removal):
    game = aristotle_game()
    player = game.players[0]
    if removal == "replacement":
        new_leader = next(instance.card.id for instance in game.cards.values()
                          if instance.card.kind == CivilKind.LEADER and instance.card.age == 1)
        put_in_hand(game, 0, new_leader)
        game.apply(0, PlayLeader(new_leader))
    else:
        game._resolve_end_of_age(1)
    put_in_row(game, "irrigation")
    science_before = player.science
    game.apply(0, TakeCard(0))
    assert player.science == science_before


def test_aristotle_row_reward_round_trips_through_jsonl():
    game = aristotle_game()
    for _ in range(MAX_TECHNOLOGY_WAIT_ROUNDS):
        if any(isinstance(action, TakeCard)
               and game.cards[game.public_board.civil_row[action.slot]].card.kind == CivilKind.TECHNOLOGY
               for action in game.legal_actions(0)):
            break
        finish_turn(game, 0)
        finish_turn(game, 1)
    science_before = game.players[0].science
    assert any(isinstance(action, TakeCard)
               and game.cards[game.public_board.civil_row[action.slot]].card.kind == CivilKind.TECHNOLOGY
               for action in game.legal_actions(0)), (
        f"No technology available to Aristotle within {MAX_TECHNOLOGY_WAIT_ROUNDS} rounds"
    )
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, TakeCard)
                  and game.cards[game.public_board.civil_row[action.slot]].card.kind == CivilKind.TECHNOLOGY)
    game.apply(0, action)
    assert game.players[0].science == science_before + 1
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


def alexander_game() -> TTAGame:
    selected = select_age_a(2, Random(137)).cards
    alexander = next(card for card in AGE_A_LEADERS if card.id == "alexander")
    game = TTAGame(2, (alexander, *(card for card in selected if card is not alexander)),
                   seed=137, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    return game


def test_alexander_counts_all_military_workers_not_urban_strength_or_empty_cards():
    from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
    game = alexander_game()
    player = game.players[0]
    for card_id, workers in (("swordsmen", 2), ("tanks", 3), ("rockets", 1),
                             ("air_forces", 2), ("modern_infantry", 0),
                             ("professional_sports", 4)):
        player.technologies[card_id] = TechnologyState(
            CIVIL_TECHNOLOGIES_BY_ID[card_id], workers=workers)
    strength_before = player.base_strength
    assert player.military_unit_count == 9  # Includes the starting warrior.
    game.apply(0, PlayLeader("alexander"))
    assert player.base_strength == strength_before + 9
    view = game.observation(0)["players"][0]
    assert view["strength"] == strength_before + 9
    assert view["leader"]["implementation_status"] == "implemented"
    assert "黄色人口银行" in view["leader"]["rules_zh"]
    player.technologies["warriors"].workers = 0
    player.technologies["swordsmen"].workers = 0
    player.technologies["tanks"].workers = 0
    player.technologies["rockets"].workers = 0
    player.technologies["air_forces"].workers = 0
    assert player.military_unit_count == 0
    assert player.base_strength == 4 * CIVIL_TECHNOLOGIES_BY_ID["professional_sports"].strength


def test_alexander_strength_updates_on_recruit_upgrade_disband_and_replays():
    from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
    game = alexander_game()
    player = game.players[0]
    game.apply(0, PlayLeader("alexander"))
    assert player.base_strength == 2
    player.worker_pool = 1
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, BuildMilitaryUnit) and action.technology_id == "warriors")
    game.apply(0, action)
    assert player.base_strength == 4
    player.technologies["swordsmen"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["swordsmen"])
    player.technologies["bronze"].blue_tokens = 4
    player.available_military_actions = 2
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, UpgradeMilitaryUnit) and action.target_id == "swordsmen")
    game.apply(0, action)
    assert player.military_unit_count == 2
    assert player.base_strength == 5
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, DisbandMilitaryUnit) and action.technology_id == "swordsmen")
    game.apply(0, action)
    assert player.base_strength == 2
    # Separate unmodified fixture for deterministic JSONL reconstruction.
    replay_game = alexander_game()
    replay_game.apply(0, PlayLeader("alexander"))
    replay_game.apply(0, next(action for action in replay_game.legal_actions(0)
                             if isinstance(action, DisbandMilitaryUnit)))
    replay = TTAGame.from_jsonl(replay_game.to_jsonl())
    assert replay.observation(0) == replay_game.observation(0)
    assert replay.to_jsonl() == replay_game.to_jsonl()


@pytest.mark.parametrize("removal", ["replacement", "expiry"])
def test_alexander_strength_bonus_ends_on_replacement_or_expiry(removal):
    game = alexander_game()
    game.apply(0, PlayLeader("alexander"))
    player = game.players[0]
    assert player.base_strength == 2
    if removal == "replacement":
        new_leader = next(instance.card.id for instance in game.cards.values()
                          if instance.card.kind == CivilKind.LEADER and instance.card.age == 1)
        put_in_hand(game, 0, new_leader)
        game.apply(0, PlayLeader(new_leader))
    else:
        game._resolve_end_of_age(1)
    assert player.base_strength == 1


def homer_game() -> TTAGame:
    selected = select_age_a(2, Random(131)).cards
    homer = next(card for card in AGE_A_LEADERS if card.id == "homer")
    pyramids = next(card for card in AGE_A_WONDERS if card.id == "pyramids")
    library = next(card for card in AGE_A_WONDERS if card.id == "library_of_alexandria")
    others = [card for card in selected if card.id not in {homer.id, pyramids.id, library.id}]
    opening = (homer, *others[:3], pyramids, library, *others[3:])
    game = TTAGame(2, opening, seed=131, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    game.apply(0, PlayLeader("homer"))
    return game


def give_completed_wonder(game: TTAGame, card_id: str) -> str:
    player = game.players[0]
    instance_id = next(key for key, instance in game.cards.items() if instance.card.id == card_id)
    player.wonder_card_ids[instance_id] = card_id
    player.complete_wonder(instance_id)
    return instance_id


def test_homer_happiness_and_military_resource_is_shared_consumable_budget():
    game = homer_game()
    player = game.players[0]
    assert player.base_happiness == 1
    assert player.leader_military_resources == 1
    assert game.observation(0)["players"][0]["leader"]["effect_badges"] == [
        {"kind": "happiness", "value": 1}]
    assert game.observation(0)["players"][0]["leader"]["implementation_status"] == "implemented"
    player.worker_pool = 4
    player.blue_bank += player.technologies["bronze"].blue_tokens - 5
    player.technologies["bronze"].blue_tokens = 5
    ore_before = player.ore
    for expected_cost in (1, 2):
        action = next(action for action in game.legal_actions(0)
                      if isinstance(action, BuildMilitaryUnit) and action.technology_id == "warriors")
        game.apply(0, action)
        ore_before -= expected_cost
        assert player.ore == ore_before
        assert player.leader_military_resources == 0
    finish_turn(game, 0)
    assert player.leader_military_resources == 0
    finish_turn(game, 1)
    assert player.leader_military_resources == 1
    from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
    player.technologies["swordsmen"] = TechnologyState(CIVIL_TECHNOLOGIES_BY_ID["swordsmen"])
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, UpgradeMilitaryUnit)
                  and action.source_id == "warriors" and action.target_id == "swordsmen")
    ore_before = player.ore
    game.apply(0, action)
    assert player.ore == ore_before
    assert player.leader_military_resources == 0


def test_homer_resources_stack_with_patriotism_but_do_not_pay_civil_builds():
    game = homer_game()
    player = game.players[0]
    player.temporary_military_resources = 1
    assert player.military_resource_budget == 2
    player.worker_pool = 2
    # No ore: two military-only resources can recruit a warrior but not build a lab.
    player.blue_bank += player.technologies["bronze"].blue_tokens
    player.technologies["bronze"].blue_tokens = 0
    from tta.engine.actions import Build
    assert not any(isinstance(action, Build) and action.technology_id == "philosophy"
                   for action in game.legal_actions(0))
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, BuildMilitaryUnit) and action.technology_id == "warriors")
    game.apply(0, action)
    assert player.ore == 0
    assert player.leader_military_resources == player.temporary_military_resources == 0


def test_homer_replacement_offers_each_completed_wonder_or_normal_refund():
    for attachment in (None, "pyramids", "library_of_alexandria"):
        game = homer_game()
        player = game.players[0]
        homer = player.leader
        wonders = {card_id: give_completed_wonder(game, card_id)
                   for card_id in ("pyramids", "library_of_alexandria")}
        new_leader = next(instance.card.id for instance in game.cards.values()
                          if instance.card.kind == CivilKind.LEADER and instance.card.age == 1)
        put_in_hand(game, 0, new_leader)
        choices = [action for action in game.legal_actions(0)
                   if isinstance(action, PlayLeader) and action.leader_id == new_leader]
        assert {action.homer_wonder_id for action in choices} == {None, *wonders}
        action = PlayLeader(new_leader, attachment)
        assert action_from_data(action_to_data(action)) == action
        white_before = player.available_civil_actions
        game.apply(0, action)
        assert player.leader_military_resources == 0
        assert player.available_civil_actions == white_before - (attachment is not None)
        assert player.base_happiness == (1 if attachment else 0)
        if attachment:
            assert player.wonder_attached_leaders == {wonders[attachment]: homer}
            assert homer not in game.public_board.discarded_civil
            face = next(card for card in game.observation(0)["players"][0]["completed_wonders"]
                        if card["card_id"] == attachment)
            assert {"kind": "happiness", "value": 1} in face["effect_badges"]
            assert "荷马附加" in face["rules_zh"]
            game._resolve_end_of_age(1)
            assert player.base_happiness == 1
            player.destroy_completed_wonder(wonders[attachment])
            assert player.base_happiness == 1
            assert player.wonder_attached_leaders == {wonders[attachment]: homer}
            assert game.observation(0)["players"][0]["homer_legacy_happiness"] == 1
            ruins = next(card for card in game.observation(0)["players"][0]["completed_wonders"]
                         if card["card_id"] == attachment)
            assert ruins["destroyed"] is True
            assert ruins["attached_leader_name"] == "荷马"
            assert ruins["effect_badges"] == [
                {"kind": "culture", "value": 2},
                {"kind": "happiness", "value": 1},
            ]
        else:
            assert homer in game.public_board.discarded_civil


def test_homer_attachment_rejects_invalid_targets_and_expiry_gives_no_legacy():
    game = homer_game()
    player = game.players[0]
    new = next(instance.card.id for instance in game.cards.values()
               if instance.card.kind == CivilKind.LEADER and instance.card.age == 1)
    put_in_hand(game, 0, new)
    before = game.observation(0)
    with pytest.raises(IllegalAction):
        game.apply(0, PlayLeader(new, "pyramids"))
    assert game.observation(0) == before
    game._resolve_end_of_age(1)
    assert player.base_happiness == 0
    assert player.leader_military_resources == 0
    assert player.wonder_attached_leaders == {}


def test_homer_attachment_and_recurring_resource_round_trip_through_jsonl():
    game = homer_game()
    player = game.players[0]
    take_wonder = next(action for action in game.legal_actions(0)
                       if isinstance(action, TakeCard)
                       and game.cards[game.public_board.civil_row[action.slot]].card.id == "pyramids")
    game.apply(0, take_wonder)
    new_leader = None
    for _ in range(MAX_LEADER_SETUP_ROUNDS):
        assert player.leader_card_id == "homer"
        if new_leader is None:
            take_leader = next((action for action in game.legal_actions(0)
                                if isinstance(action, TakeCard)
                                and game.cards[game.public_board.civil_row[action.slot]].card.kind == CivilKind.LEADER
                                and game.cards[game.public_board.civil_row[action.slot]].card.age == 1), None)
            if take_leader:
                new_leader = game.cards[game.public_board.civil_row[take_leader.slot]].card.id
                game.apply(0, take_leader)
        build_wonder = next((action for action in game.legal_actions(0)
                             if isinstance(action, BuildWonder)), None)
        if build_wonder:
            game.apply(0, build_wonder)
        if player.completed_wonders and new_leader and player.available_civil_actions:
            break
        finish_turn(game, 0)
        assert player.leader_military_resources == 0
        finish_turn(game, 1)
        assert player.leader_military_resources == 1
    assert (player.completed_wonders and new_leader is not None
            and player.available_civil_actions), (
        f"Homer attachment setup incomplete after {MAX_LEADER_SETUP_ROUNDS} rounds"
    )
    game.apply(0, PlayLeader(new_leader, "pyramids"))
    assert player.base_happiness == 1
    assert player.leader_military_resources == 0
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()
    assert replay.players[0].wonder_attached_leaders == player.wonder_attached_leaders


def test_moses_discount_enables_population_with_one_food_and_all_cost_tiers():
    game = moses_game()
    player = game.players[0]
    player.blue_bank += player.technologies["agriculture"].blue_tokens - 1
    player.technologies["agriculture"].blue_tokens = 1
    assert not any(isinstance(action, IncreasePopulation) for action in game.legal_actions(0))
    game.apply(0, PlayLeader("moses"))
    assert player.population_cost == 1
    view = game.observation(0)["players"][0]
    assert view["population_cost"] == 1
    assert view["leader"]["implementation_status"] == "implemented"
    assert "少支付1🍚" in view["leader"]["rules_zh"]
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, IncreasePopulation))
    workers_before, yellow_before = player.worker_pool, player.yellow_bank
    game.apply(0, action)
    assert player.food == 0
    assert player.worker_pool == workers_before + 1
    assert player.yellow_bank == yellow_before - 1
    for yellow_bank, discounted in ((20, 1), (18, 1), (16, 2), (12, 3), (8, 4), (4, 6)):
        player.yellow_bank = yellow_bank
        assert player.population_cost == discounted
    player.yellow_bank = 0
    assert player.population_cost is None
    assert not any(isinstance(action, (IncreasePopulation, PlayPopulationActionCard))
                   for action in game.legal_actions(0))


def test_moses_frugality_pays_discounted_food_before_refund():
    game = moses_game()
    player = game.players[0]
    game.apply(0, PlayLeader("moses"))
    put_in_hand(game, 0, "frugality")
    player.blue_bank += player.technologies["agriculture"].blue_tokens
    player.technologies["agriculture"].blue_tokens = 0
    assert not any(isinstance(action, PlayPopulationActionCard)
                   for action in game.legal_actions(0))
    player.blue_bank -= 1
    player.technologies["agriculture"].blue_tokens = 1
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, PlayPopulationActionCard))
    assert action.food_cost == 1
    white_before, workers_before = player.available_civil_actions, player.worker_pool
    game.apply(0, action)
    assert player.food == 1  # Paid one, then gained one.
    assert player.worker_pool == workers_before + 1
    assert player.available_civil_actions == white_before - 1


@pytest.mark.parametrize("removal", ["replacement", "expiry"])
def test_moses_discount_ends_on_replacement_or_expiry(removal):
    game = moses_game()
    player = game.players[0]
    game.apply(0, PlayLeader("moses"))
    assert player.population_cost == 1
    if removal == "replacement":
        new_leader = next(instance.card.id for instance in game.cards.values()
                          if instance.card.kind == CivilKind.LEADER and instance.card.age == 1)
        put_in_hand(game, 0, new_leader)
        white_before = player.available_civil_actions
        game.apply(0, PlayLeader(new_leader))
        assert player.available_civil_actions == white_before
        assert player.population_cost == 2
        assert player.leader_card_id == new_leader
    else:
        game._resolve_end_of_age(1)
        assert player.leader is None
        assert player.leader_card_id is None
        assert player.population_cost == 3  # Age end also removes two bank tokens.


def test_moses_population_discount_round_trips_through_jsonl():
    game = moses_game()
    game.apply(0, PlayLeader("moses"))
    game.apply(0, next(action for action in game.legal_actions(0)
                       if isinstance(action, IncreasePopulation)))
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.players[0].leader_card_id == "moses"
    assert replay.to_jsonl() == game.to_jsonl()


def test_leader_appointment_spends_one_white_and_replaces_active_leader():
    game = TTAGame(2, seed=71)
    enter_first_civil_phase(game)
    player = game.players[0]
    leaders = [
        key for key, instance in game.cards.items()
        if instance.card.kind == CivilKind.LEADER
    ][:2]
    first_id = game.cards[leaders[0]].card.id
    second_id = game.cards[leaders[1]].card.id
    put_instance_in_hand(game, 0, leaders[0])
    put_instance_in_hand(game, 0, leaders[1])
    before = player.available_civil_actions

    game.apply(0, PlayLeader(first_id))
    assert player.leader == leaders[0]
    assert player.available_civil_actions == before - 1

    game.apply(0, PlayLeader(second_id))
    assert player.leader == leaders[1]
    assert leaders[0] in game.public_board.discarded_civil
    assert player.available_civil_actions == before - 1
    assert game.observation(0)["players"][0]["leader"]["name_zh"]
    assert (game.observation(0)["players"][0]["leader"]
                ["implementation_status"] == "implemented")


def test_naturally_appointed_leader_round_trips_through_jsonl():
    selected = select_age_a(2, Random(72)).cards
    leader = next(card for card in selected if card.kind == CivilKind.LEADER)
    opening = (leader, *(card for card in selected if card is not leader))
    game = TTAGame(2, opening, seed=72, _preordered=True)

    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    game.apply(0, PlayLeader(leader.id))

    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


def test_active_leader_ages_out():
    game = TTAGame(2, seed=74)
    enter_first_civil_phase(game)
    player = game.players[0]
    leader = next(
        key for key, instance in game.cards.items()
        if instance.card.kind == CivilKind.LEADER and instance.card.age == 0
    )
    put_instance_in_hand(game, 0, leader)
    game.apply(0, PlayLeader(game.cards[leader].card.id))

    game._resolve_end_of_age(1)

    assert player.leader is None
    assert leader in game.public_board.discarded_civil

    new_leader = next(key for key, instance in game.cards.items()
                      if instance.card.kind == CivilKind.LEADER and instance.card.age == 1)
    put_instance_in_hand(game, 0, new_leader)
    before_white = player.available_civil_actions
    game.apply(0, PlayLeader(game.cards[new_leader].card.id))
    assert player.available_civil_actions == before_white - 1


def test_leader_replacement_requires_one_available_white_before_refund():
    game = TTAGame(2, seed=71)
    enter_first_civil_phase(game)
    player = game.players[0]
    old_leader = next(key for key, instance in game.cards.items()
                      if instance.card.kind == CivilKind.LEADER and instance.card.age == 0)
    new_leader = next(key for key, instance in game.cards.items()
                      if instance.card.kind == CivilKind.LEADER and instance.card.age == 1)
    put_instance_in_hand(game, 0, old_leader)
    put_instance_in_hand(game, 0, new_leader)
    game.apply(0, PlayLeader(game.cards[old_leader].card.id))
    replacement = PlayLeader(game.cards[new_leader].card.id)
    player.available_civil_actions = 0
    before = game.observation(0)
    assert replacement not in game.legal_actions(0)
    with pytest.raises(IllegalAction):
        game.apply(0, replacement)
    assert game.observation(0) == before
    player.available_civil_actions = 1
    game.apply(0, replacement)
    assert player.available_civil_actions == 1
    assert player.leader == new_leader
    assert old_leader in game.public_board.discarded_civil


def test_natural_leader_replacement_refund_round_trips_through_jsonl():
    selected = select_age_a(2, Random(72)).cards
    old = next(card for card in selected if card.kind == CivilKind.LEADER)
    game = TTAGame(2, (old, *(card for card in selected if card is not old)),
                   seed=72, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    game.apply(0, PlayLeader(old.id))
    for _ in range(MAX_LEADER_SETUP_ROUNDS):
        candidate = next((action for action in game.legal_actions(0)
                          if isinstance(action, TakeCard)
                          and game.cards[game.public_board.civil_row[action.slot]].card.kind == CivilKind.LEADER
                          and game.cards[game.public_board.civil_row[action.slot]].card.age == 1), None)
        if candidate is not None:
            break
        finish_turn(game, 0)
        finish_turn(game, 1)
    assert candidate is not None, (
        f"No age I replacement leader available within {MAX_LEADER_SETUP_ROUNDS} rounds"
    )
    new = game.cards[game.public_board.civil_row[candidate.slot]].card
    game.apply(0, candidate)
    if game.players[0].available_civil_actions == 0:
        finish_turn(game, 0)
        finish_turn(game, 1)
    assert game.players[0].leader is not None
    before_white = game.players[0].available_civil_actions
    game.apply(0, PlayLeader(new.id))
    assert game.players[0].available_civil_actions == before_white
    assert game.players[0].leader_ages_taken == {0, 1}
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


def test_action_card_taken_this_turn_cannot_be_played():
    game = TTAGame(2, seed=73)
    enter_first_civil_phase(game)
    player = game.players[0]
    instance_id = put_in_hand(game, 0, "cultural_heritage")
    player.action_cards_taken_this_turn.add(instance_id)

    assert PlayActionCard("cultural_heritage") not in game.legal_actions(0)
    player.action_cards_taken_this_turn.clear()
    assert PlayActionCard("cultural_heritage") in game.legal_actions(0)


def test_cultural_heritage_versions_apply_documented_points():
    game = TTAGame(2, seed=79)
    enter_first_civil_phase(game)
    player = game.players[0]
    age_a = put_in_hand(game, 0, "cultural_heritage")
    age_i = put_in_hand(game, 0, "cultural_heritage_i")
    before_actions = player.available_civil_actions
    before_science = player.science
    before_culture = player.culture

    game.apply(0, PlayActionCard("cultural_heritage"))
    game.apply(0, PlayActionCard("cultural_heritage_i"))

    assert (player.science, player.culture) == (
        before_science + 3, before_culture + 6,
    )
    assert player.available_civil_actions == before_actions - 2
    assert age_a in game.public_board.discarded_civil
    assert age_i in game.public_board.discarded_civil


def test_naturally_played_action_card_round_trips_through_jsonl():
    selected = select_age_a(2, Random(81)).cards
    heritage = next(card for card in selected
                    if card.id == "cultural_heritage")
    opening = (heritage, *(card for card in selected if card is not heritage))
    game = TTAGame(2, opening, seed=81, _preordered=True)

    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    game.apply(0, PlayActionCard("cultural_heritage"))

    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


def test_patriotism_resources_and_red_action_are_temporary_and_consumed():
    game = TTAGame(2, seed=83)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "patriotism")
    player.technologies["bronze"].blue_tokens = 1
    player.blue_bank -= 1
    before_red = player.available_military_actions

    game.apply(0, PlayActionCard("patriotism"))
    assert player.temporary_military_resources == 1
    assert player.temporary_military_actions == 1
    assert player.available_military_actions == before_red + 1

    build = next(
        action for action in game.legal_actions(0)
        if isinstance(action, BuildMilitaryUnit)
        and action.technology_id == "warriors"
    )
    assert dict(build.payment.final_tokens)["bronze"] == 0
    game.apply(0, build)
    assert player.temporary_military_resources == 0
    assert player.temporary_military_actions == 0
    assert player.available_military_actions == before_red


def test_age_i_patriotism_grants_two_resources_and_turn_end_clears_them():
    game = TTAGame(2, seed=89)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "patriotism_i")

    game.apply(0, PlayActionCard("patriotism_i"))
    assert player.temporary_military_resources == 2
    assert player.temporary_military_actions == 1
    finish_turn(game, 0)
    assert player.temporary_military_resources == 0
    assert player.temporary_military_actions == 0


def test_rich_land_i_upgrade_cost_is_floored_at_zero_and_uses_one_white():
    game = TTAGame(2, seed=91)
    enter_first_civil_phase(game)
    player = game.players[0]
    card_instance = put_in_hand(game, 0, "rich_land_i")
    player.technologies[IRRIGATION.id] = TechnologyState(IRRIGATION)
    before_white = player.available_civil_actions
    before_ore = player.ore

    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayUpgradeActionCard)
        and action.card_id == "rich_land_i"
        and (action.source_id, action.target_id) == (
            "agriculture", "irrigation",
        )
    )
    assert action.resource_cost == 0
    game.apply(0, action)

    assert player.available_civil_actions == before_white - 1
    assert player.ore == before_ore
    assert player.technologies["agriculture"].workers == 1
    assert player.technologies["irrigation"].workers == 1
    assert card_instance in game.public_board.discarded_civil


def test_urban_growth_i_builds_only_urban_and_uses_one_discounted_action():
    game = TTAGame(2, seed=93)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "urban_growth_i")
    before_white = player.available_civil_actions
    before_ore = player.ore
    actions = [
        action for action in game.legal_actions(0)
        if isinstance(action, PlayBuildActionCard)
        and action.card_id == "urban_growth_i"
    ]

    assert not any(action.technology_id == "agriculture" for action in actions)
    build = next(action for action in actions
                 if action.technology_id == "philosophy")
    assert build.resource_cost == 1
    game.apply(0, build)

    assert player.available_civil_actions == before_white - 1
    assert player.ore == before_ore - 1
    assert player.technologies["philosophy"].workers == 2


def test_urban_growth_overdiscount_never_grants_resources():
    game = TTAGame(2, seed=94)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "urban_growth_i")
    player.technologies["religion"].workers = 1
    player.technologies[THEOLOGY.id] = TechnologyState(THEOLOGY)
    player.technologies[MASONRY.id] = TechnologyState(MASONRY)
    before_white = player.available_civil_actions
    before_ore = player.ore

    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayUpgradeActionCard)
        and action.card_id == "urban_growth_i"
        and (action.source_id, action.target_id) == ("religion", "theology")
    )
    # Masonry makes the normal upgrade cost 1; the card discounts 2.
    assert action.resource_cost == 0
    game.apply(0, action)

    assert player.available_civil_actions == before_white - 1
    assert player.ore == before_ore
    assert player.technologies["religion"].workers == 0
    assert player.technologies["theology"].workers == 1


def test_naturally_played_rich_land_build_round_trips_through_jsonl():
    selected = select_age_a(2, Random(95)).cards
    rich_land = next(card for card in selected if card.id == "rich_land")
    opening = (rich_land, *(card for card in selected if card is not rich_land))
    game = TTAGame(2, opening, seed=95, _preordered=True)

    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayBuildActionCard)
        and action.card_id == "rich_land"
        and action.technology_id == "agriculture"
    )
    assert action.resource_cost == 1
    game.apply(0, action)

    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


def test_frugality_increases_population_then_returns_printed_food():
    game = TTAGame(2, seed=96)
    enter_first_civil_phase(game)
    player = game.players[0]
    card_instance = put_in_hand(game, 0, "frugality")
    before_white = player.available_civil_actions
    before_food = player.food

    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayPopulationActionCard)
        and action.card_id == "frugality"
    )
    assert action.food_cost == 2
    game.apply(0, action)

    assert player.available_civil_actions == before_white - 1
    assert player.yellow_bank == 17
    assert player.worker_pool == 2
    assert player.food == before_food - 2 + 1
    assert card_instance in game.public_board.discarded_civil


def test_age_i_frugality_exposes_each_exact_food_gain_layout():
    game = TTAGame(2, seed=98)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "frugality_i")
    player.technologies[IRRIGATION.id] = TechnologyState(IRRIGATION)

    actions = [
        action for action in game.legal_actions(0)
        if isinstance(action, PlayPopulationActionCard)
        and action.card_id == "frugality_i"
    ]
    gain_layouts = {action.food_gain.final_tokens for action in actions}
    assert gain_layouts == {
        (("agriculture", 0), ("irrigation", 1)),
        (("agriculture", 2), ("irrigation", 0)),
    }

    irrigation_gain = next(
        action for action in actions
        if dict(action.food_gain.final_tokens)["irrigation"] == 1
    )
    game.apply(0, irrigation_gain)
    assert player.food == 2
    assert player.technologies["agriculture"].blue_tokens == 0
    assert player.technologies["irrigation"].blue_tokens == 1


def test_frugality_is_not_legal_without_enough_food_for_population():
    game = TTAGame(2, seed=100)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "frugality")
    player.technologies["agriculture"].blue_tokens = 0

    assert not any(
        isinstance(action, PlayPopulationActionCard)
        for action in game.legal_actions(0)
    )


def test_stockpile_gains_food_then_resources_and_replays():
    selected = select_age_a(2, Random(102)).cards
    stockpile = next(card for card in selected if card.id == "stockpile")
    opening = (stockpile, *(card for card in selected if card is not stockpile))
    game = TTAGame(2, opening, seed=102, _preordered=True)
    game.apply(0, TakeCard(0))
    card_instance = game.players[0].civil_hand[0]
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    before_white = player.available_civil_actions
    before_food = player.food
    before_ore = player.ore

    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayStoredGoodsActionCard)
        and action.card_id == "stockpile"
    )
    game.apply(0, action)

    assert player.available_civil_actions == before_white - 1
    assert player.food == before_food + 1
    assert player.ore == before_ore + 1
    assert card_instance in game.public_board.discarded_civil
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


def test_stockpile_uses_last_blue_token_for_food_before_resources():
    game = TTAGame(2, seed=104)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "stockpile")
    player.blue_bank = 1
    before_food = player.food
    before_ore = player.ore

    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayStoredGoodsActionCard)
    )
    game.apply(0, action)

    assert player.food == before_food + 1
    assert player.ore == before_ore
    assert player.blue_bank == 0


def test_gain_plans_use_the_nearest_lower_value_when_tokens_are_short():
    game = TTAGame(2, seed=106)
    enter_first_civil_phase(game)
    player = game.players[0]
    player.blue_bank = 1

    plans = player.gain_plans(TechnologyKind.FARM, 2)

    assert len(plans) == 1
    assert dict(plans[0].final_tokens)["agriculture"] == 3


def test_reserves_offers_food_or_resources_as_engine_actions():
    game = TTAGame(2, seed=108)
    enter_first_civil_phase(game)
    player = game.players[0]
    card_instance = put_in_hand(game, 0, "reserves")
    before_white = player.available_civil_actions
    before_food = player.food
    before_ore = player.ore

    actions = [
        action for action in game.legal_actions(0)
        if isinstance(action, PlayReserveActionCard)
    ]
    assert {action.gain_kind for action in actions} == {"food", "resources"}
    resource_action = next(
        action for action in actions if action.gain_kind == "resources"
    )
    game.apply(0, resource_action)

    assert player.available_civil_actions == before_white - 1
    assert player.food == before_food
    assert player.ore == before_ore + 2
    assert card_instance in game.public_board.discarded_civil


def test_reserves_automatically_uses_fewest_new_tokens_then_higher_mine():
    game = TTAGame(2, seed=108)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "reserves_iii")
    player.technologies[IRON.id] = TechnologyState(IRON)
    player.technologies[COAL.id] = TechnologyState(COAL)
    bronze = player.technologies["bronze"]
    player.blue_bank += bronze.blue_tokens - 1
    bronze.blue_tokens = 1

    actions = [action for action in game.legal_actions(0)
               if isinstance(action, PlayReserveActionCard)
               and action.card_id == "reserves_iii"]
    assert len(actions) == 2
    resource_action = next(action for action in actions
                           if action.gain_kind == "resources")
    # Both coal + bronze and two iron tokens use two new blue tokens.
    assert dict(resource_action.gain.final_tokens) == {
        "bronze": 2, IRON.id: 0, COAL.id: 1,
    }
    game.apply(0, resource_action)
    assert bronze.blue_tokens == 2
    assert player.technologies[COAL.id].blue_tokens == 1


def test_reserves_never_rearranges_existing_tokens_for_higher_denominations():
    game = TTAGame(2, seed=109)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "reserves")
    player.technologies[IRON.id] = TechnologyState(IRON)
    bronze = player.technologies["bronze"]
    player.blue_bank += bronze.blue_tokens - 1
    bronze.blue_tokens = 1

    resource_actions = [action for action in game.legal_actions(0)
                        if isinstance(action, PlayReserveActionCard)
                        and action.card_id == "reserves"
                        and action.gain_kind == "resources"]
    assert len(resource_actions) == 1
    assert dict(resource_actions[0].gain.final_tokens) == {
        "bronze": 1, IRON.id: 1,
    }


def test_breakthrough_develops_technology_then_returns_two_science():
    game = TTAGame(2, seed=110)
    enter_first_civil_phase(game)
    player = game.players[0]
    action_instance = put_in_hand(game, 0, "breakthrough")
    technology_instance = put_in_hand(game, 0, IRON.id)
    player.science = IRON.research_cost
    before_white = player.available_civil_actions

    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayTechnologyActionCard)
        and action.technology_id == IRON.id
    )
    game.apply(0, action)

    assert player.science == 2
    assert player.available_civil_actions == before_white - 1
    assert player.technologies[IRON.id].source_card_instance == technology_instance
    assert action_instance in game.public_board.discarded_civil


def test_breakthrough_refund_cannot_be_used_to_afford_technology():
    game = TTAGame(2, seed=112)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "breakthrough")
    put_in_hand(game, 0, IRON.id)
    player.science = IRON.research_cost - 1

    assert not any(
        isinstance(action, PlayTechnologyActionCard)
        and action.technology_id == IRON.id
        for action in game.legal_actions(0)
    )


def test_breakthrough_can_make_a_peaceful_government_change():
    game = TTAGame(2, seed=114)
    enter_first_civil_phase(game)
    player = game.players[0]
    put_in_hand(game, 0, "breakthrough")
    put_in_hand(game, 0, MONARCHY.id)
    player.science = MONARCHY.research_cost

    action = next(
        action for action in game.legal_actions(0)
        if isinstance(action, PlayTechnologyActionCard)
        and action.technology_id == MONARCHY.id
    )
    game.apply(0, action)

    assert player.government == MONARCHY
    assert player.science == 2
    assert player.available_civil_actions == 4


def test_engineering_genius_builds_exactly_one_stage_even_with_masonry():
    for seed, card_id, expected_cost in (
        (116, "engineering_genius", 1),
        (118, "engineering_genius_i", 0),
    ):
        selected = select_age_a(2, Random(seed)).cards
        pyramids = next(card for card in AGE_A_WONDERS
                        if card.id == "pyramids")
        opening = (
            pyramids,
            *(card for card in selected if card.id != "pyramids"),
        )
        game = TTAGame(2, opening, seed=seed, _preordered=True)
        enter_first_civil_phase(game)
        player = game.players[0]
        action_instance = put_in_hand(game, 0, card_id)
        player.technologies[MASONRY.id] = TechnologyState(MASONRY)
        wonder_instance = next(
            key for key, instance in game.cards.items()
            if instance.card.id == "pyramids"
        )
        for collection in (
            game.public_board.civil_row,
            game.public_board.civil_deck,
            *game.public_board.future_civil_decks.values(),
        ):
            if wonder_instance in collection:
                collection.remove(wonder_instance)
        player.unfinished_wonder = wonder_instance
        before_white = player.available_civil_actions

        actions = [
            action for action in game.legal_actions(0)
            if isinstance(action, PlayWonderActionCard)
            and action.card_id == card_id
        ]
        assert len(actions) == 1
        assert actions[0].resource_cost == expected_cost
        game.apply(0, actions[0])

        assert player.unfinished_wonder_progress == 1
        assert player.available_civil_actions == before_white - 1
        assert action_instance in game.public_board.discarded_civil


def test_age_ii_engineering_genius_needs_an_unfinished_wonder():
    game = TTAGame(2, seed=120)
    enter_first_civil_phase(game)
    put_in_hand(game, 0, "engineering_genius_ii")

    assert not any(
        getattr(action, "card_id", None) == "engineering_genius_ii"
        for action in game.legal_actions(0)
    )
    card = next(
        card for card in game.observation(0)["players"][0]["civil_hand"]
        if card["card_id"] == "engineering_genius_ii"
    )
    assert card["implementation_status"] == "implemented"
