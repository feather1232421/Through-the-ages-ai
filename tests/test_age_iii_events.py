"""Age III final-event scoring and end-game reveal."""

from tta.cards.military.age_iii import AGE_III_MILITARY_INVENTORY
from tta.cards.models import CivilKind
from tta.cards.civil.age_i_technologies import (
    CODE_OF_LAWS, IRON, PRINTING_PRESS, SWORDSMEN,
)
from tta.cards.civil.age_iii_technologies import COMPUTERS
from tta.engine.actions import EndTurn, PrepareEvent, SkipPoliticalAction
from tta.engine.game import TTAGame
from tta.engine.player_board import TechnologyState


def event_card(card_id):
    return next(card for card, _ in AGE_III_MILITARY_INVENTORY
                if card.id == card_id)


def game_ready_to_reveal(card_id, player_count=3):
    game = TTAGame(
        player_count,
        age_iii_military_cards=(event_card(card_id),) * 32,
        seed=31, _preordered=True,
    )
    for _ in range(player_count):
        game.apply(game.current_player, EndTurn())
    for _ in range(player_count):
        actor = game.current_player
        game.apply(actor, SkipPoliticalAction())
        game.apply(actor, EndTurn())
    game.current_age = 3
    game.players[0].military_hand.append(game.military_decks[3].pop(0))
    game.public_board.current_events.insert(0, game.military_decks[3].pop(0))
    return game


def reveal(game):
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, PrepareEvent))
    game.apply(0, action)
    assert game.phase == "civil_action"


def culture_gains_after_reveal(game):
    before = [player.culture for player in game.players]
    reveal(game)
    gains = [player.culture - score for player, score in zip(game.players, before)]
    gains[0] -= 3  # Placing an Age III event grants its revealer 3 culture.
    return gains


def add_technology(game, player_id, card, workers=0):
    game.players[player_id].technologies[card.id] = TechnologyState(card, workers)


def test_impact_of_population_counts_satisfied_workers_over_ten():
    game = game_ready_to_reveal("impact_of_population", 2)
    game.players[1].worker_pool = 5
    assert culture_gains_after_reveal(game) == [0, 2]


def test_impact_of_competition_counts_unit_and_arena_levels():
    from tta.cards.civil.age_i_technologies import BREAD_AND_CIRCUSES

    game = game_ready_to_reveal("impact_of_competition", 2)
    add_technology(game, 1, SWORDSMEN, 2)
    add_technology(game, 1, BREAD_AND_CIRCUSES, 1)
    assert culture_gains_after_reveal(game) == [0, 3]


def test_impact_of_agriculture_adds_bonus_above_consumption():
    game = game_ready_to_reveal("impact_of_agriculture", 2)
    assert culture_gains_after_reveal(game) == [6, 6]


def test_impact_of_progress_counts_government_and_special_technology_levels():
    game = game_ready_to_reveal("impact_of_progress", 2)
    add_technology(game, 1, CODE_OF_LAWS)
    assert culture_gains_after_reveal(game) == [0, 2]


def test_impact_of_industry_counts_mine_output_only():
    game = game_ready_to_reveal("impact_of_industry", 2)
    add_technology(game, 1, IRON, 1)
    assert culture_gains_after_reveal(game) == [2, 4]


def test_impact_of_industry_excludes_suez_colony_ore():
    game = game_ready_to_reveal("impact_of_industry", 2)
    player = game.players[1]
    player.completed_wonders.append("suez-test")
    player.wonder_card_ids["suez-test"] = "suez_canal"
    player.colonies.extend(("colony-1", "colony-2"))
    assert player.base_ore_production == 4
    assert culture_gains_after_reveal(game) == [2, 2]


def test_impact_of_technology_counts_developed_age_iii_technology():
    game = game_ready_to_reveal("impact_of_technology", 2)
    add_technology(game, 1, COMPUTERS)
    assert culture_gains_after_reveal(game) == [0, 4]


def test_impact_of_architecture_counts_urban_worker_levels():
    game = game_ready_to_reveal("impact_of_architecture", 2)
    add_technology(game, 1, PRINTING_PRESS, 2)
    assert culture_gains_after_reveal(game) == [0, 2]


def test_impact_of_government_counts_permanent_actions():
    game = game_ready_to_reveal("impact_of_government", 2)
    add_technology(game, 1, CODE_OF_LAWS)
    assert culture_gains_after_reveal(game) == [10, 12]


def test_impact_of_variety_counts_kinds_once():
    game = game_ready_to_reveal("impact_of_variety", 2)
    add_technology(game, 1, SWORDSMEN, 1)
    add_technology(game, 1, PRINTING_PRESS, 1)
    add_technology(game, 1, CODE_OF_LAWS)
    assert culture_gains_after_reveal(game) == [4, 8]


def test_impact_of_balance_uses_lowest_gross_production():
    game = game_ready_to_reveal("impact_of_balance", 2)
    add_technology(game, 1, PRINTING_PRESS, 1)
    assert culture_gains_after_reveal(game) == [0, 2]


def test_impact_of_harmony_uses_smallest_worker_group():
    game = game_ready_to_reveal("impact_of_harmony", 2)
    add_technology(game, 1, PRINTING_PRESS, 2)
    add_technology(game, 1, SWORDSMEN, 2)
    assert culture_gains_after_reveal(game) == [4, 12]


def test_impact_of_strength_scores_military_rank():
    game = game_ready_to_reveal("impact_of_strength", 2)
    add_technology(game, 1, SWORDSMEN, 2)
    assert culture_gains_after_reveal(game) == [0, 10]


def test_impact_of_culture_scores_culture_production_rank():
    game = game_ready_to_reveal("impact_of_culture", 2)
    add_technology(game, 1, PRINTING_PRESS, 1)
    assert culture_gains_after_reveal(game) == [0, 10]


def test_impact_of_colonies_is_deferred_until_colonization_exists():
    game = game_ready_to_reveal("impact_of_colonies", 2)
    assert culture_gains_after_reveal(game) == [0, 0]
    assert game._event_card(game.public_board.past_events[-1]).id == "impact_of_colonies"


def test_impact_of_wonders_scores_completed_wonders_by_age():
    game = game_ready_to_reveal("impact_of_wonders", 2)
    for age in (0, 1):
        key = next(key for key, instance in game.cards.items()
                   if instance.card.kind == CivilKind.WONDER
                   and instance.card.age == age)
        game.players[1].completed_wonders.append(key)
    before = game.players[1].culture
    reveal(game)
    assert game.players[1].culture == before + 9


def test_impact_of_science_uses_revealer_for_ties():
    game = game_ready_to_reveal("impact_of_science", 3)
    before = [player.culture for player in game.players]
    reveal(game)
    assert [player.culture - score for player, score in zip(game.players, before)] == [
        3 + 14, 7, 0,
    ]


def test_impact_of_happiness_deducts_discontent_without_negative_culture():
    game = game_ready_to_reveal("impact_of_happiness", 2)
    victim = game.players[1]
    victim.yellow_bank = 10
    victim.culture = 1
    assert victim.discontent_workers == 3
    reveal(game)
    assert victim.culture == 0


def test_game_end_reveals_current_and_future_age_iii_events():
    game = game_ready_to_reveal("impact_of_government", 2)
    game.public_board.future_events.append(game.military_decks[3].pop(0))
    game.final_turns_remaining = 1
    before = [player.culture for player in game.players]
    game._complete_ordinary_turn(0)
    assert game.phase == "game_over"
    assert len(game.final_event_results) == 2
    assert all(result["instance_id"] in game.public_board.past_events
               for result in game.final_event_results)
    assert all(player.culture > amount
               for player, amount in zip(game.players, before))
    assert game.observation(0)["final_standings"] == game.final_standings()


def test_final_standings_share_victory_on_equal_culture():
    game = game_ready_to_reveal("impact_of_government", 4)
    for player, score in zip(game.players, (42, 35, 42, 30)):
        player.culture = score
    assert game.final_standings() == []
    game.phase = "game_over"
    expected = [
        {"player_id": 0, "culture": 42, "rank": 1},
        {"player_id": 2, "culture": 42, "rank": 1},
        {"player_id": 1, "culture": 35, "rank": 3},
        {"player_id": 3, "culture": 30, "rank": 4},
    ]
    assert game.final_standings() == expected
    for viewer_id in range(4):
        assert game.observation(viewer_id)["final_standings"] == expected
