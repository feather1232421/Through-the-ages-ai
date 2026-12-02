from phase_helpers import finish_turn, enter_action_phase
"""TTAGame integration tests for the first ordinary civil-action phase."""

import copy
import unittest

from tta.cards.civil.age_i_technologies import IRON
from tta.cards.models import TechnologyKind
from tta.engine.game import (
    Build,
    Destroy,
    DevelopTechnology,
    EndTurn,
    IllegalAction,
    IncreasePopulation,
    TTAGame,
    Upgrade,
)


# Safety budget for this deterministic end-turn-only test, not a rule limit.
MAX_GAME_COMPLETION_TURNS = 100


def enter_first_civil_phase(game: TTAGame) -> None:
    while game.phase == "opening":
        finish_turn(game, game.current_player)


class CivilActionIntegrationTests(unittest.TestCase):
    def test_corruption_uses_ore_then_food_and_ignores_remaining_shortfall(self):
        game = TTAGame(2, seed=7)
        player = game.players[0]
        player.technologies["bronze"].blue_tokens = 2
        player.technologies["agriculture"].blue_tokens = 1
        player.blue_bank = 13
        player.culture = 9

        missing_ore = game._pay_automatic(player, TechnologyKind.MINE, 4)
        self.assertEqual(missing_ore, 2)
        missing_food = game._pay_automatic(player, TechnologyKind.FARM, missing_ore)
        self.assertEqual(missing_food, 1)
        self.assertEqual((player.ore, player.food, player.culture), (0, 0, 9))

    def test_turn_end_corruption_precedes_food_production_and_consumption(self):
        game = TTAGame(2, seed=7)
        game.phase = "civil_action"
        player = game.players[0]
        player.yellow_bank = 16  # One food consumption.
        player.blue_bank = 5  # Four corruption.
        player.technologies["bronze"].blue_tokens = 2
        player.technologies["agriculture"].blue_tokens = 1
        player.worker_pool = 1
        player.culture = 9
        self.assertFalse(player.faces_uprising)
        finish_turn(game, 0)
        # Corruption removes both ore and the remaining food; farms then make
        # two food, one of which is consumed. No culture is lost for corruption.
        self.assertEqual((player.food, player.culture), (1, 9))

    def test_food_consumption_shortfall_costs_four_culture_each_with_zero_floor(self):
        for culture, expected in ((10, 6), (3, 0)):
            with self.subTest(culture=culture):
                game = TTAGame(2, seed=7)
                game.phase = "civil_action"
                player = game.players[0]
                player.yellow_bank = 12  # Two food consumption, one farm production.
                player.technologies["agriculture"].workers = 1
                player.worker_pool = 2  # Prevent uprising despite missing two happiness.
                player.culture = culture
                self.assertFalse(player.faces_uprising)
                finish_turn(game, 0)
                self.assertEqual(player.culture, expected)
                self.assertEqual(player.food, 0)

    def test_natural_population_build_destroy_sequence_and_replay(self):
        game = TTAGame(2, seed=7)
        enter_first_civil_phase(game)
        player = game.players[0]

        population = next(
            action for action in game.legal_actions(0)
            if isinstance(action, IncreasePopulation)
        )
        game.apply(0, population)
        build = next(
            action for action in game.legal_actions(0)
            if isinstance(action, Build) and action.technology_id == "bronze"
        )
        game.apply(0, build)
        game.apply(0, Destroy("philosophy"))
        finish_turn(game, 0)

        self.assertEqual(game.phase, "civil_action")
        self.assertEqual(game.current_player, 1)
        self.assertEqual(
            (player.yellow_bank, player.worker_pool,
             player.technologies["bronze"].workers,
             player.technologies["philosophy"].workers,
             player.food, player.ore, player.available_civil_actions),
            (17, 2, 3, 0, 2, 3, 4),
        )
        replay = TTAGame.from_jsonl(game.to_jsonl())
        self.assertEqual(replay.observation(0), game.observation(0))
        self.assertEqual(replay.to_jsonl(), game.to_jsonl())

    def test_research_upgrade_and_build_researched_technology(self):
        game = TTAGame(2, seed=11)
        enter_first_civil_phase(game)
        player = game.players[0]
        iron_instance = next(
            key for key, instance in game.cards.items()
            if instance.card.id == "iron"
        )
        # Targeted state fixture: drafting itself is already tested separately.
        for collection in (game.public_board.civil_row,
                           game.public_board.civil_deck):
            if iron_instance in collection:
                collection.remove(iron_instance)
        player.civil_hand.append(iron_instance)
        player.science = 5
        player.technologies["bronze"].blue_tokens = 10
        player.blue_bank = 4  # Two food tokens and ten resource tokens are out.

        develop = DevelopTechnology("iron")
        self.assertIn(develop, game.legal_actions(0))
        game.apply(0, develop)
        self.assertEqual(player.technologies["iron"].source_card_instance,
                         iron_instance)
        self.assertNotIn(iron_instance, player.civil_hand)

        upgrade = next(
            action for action in game.legal_actions(0)
            if isinstance(action, Upgrade)
            and (action.source_id, action.target_id) == ("bronze", "iron")
        )
        game.apply(0, upgrade)
        build = next(
            action for action in game.legal_actions(0)
            if isinstance(action, Build) and action.technology_id == "iron"
        )
        game.apply(0, build)
        self.assertEqual(player.technologies["iron"].workers, 2)
        self.assertEqual(player.ore, 2)

    def test_illegal_civil_action_is_atomic(self):
        game = TTAGame(2, seed=3)
        enter_first_civil_phase(game)
        before = copy.deepcopy(game.__dict__)
        impossible = Build(
            "philosophy",
            game.players[0].payment_plans(TechnologyKind.MINE, 2)[0],
        )
        with self.assertRaises(IllegalAction):
            game.apply(0, impossible)
        self.assertEqual(game.__dict__, before)

    def test_ordinary_production_and_row_update(self):
        game = TTAGame(2, seed=19)
        enter_first_civil_phase(game)
        before_deck = len(game.public_board.civil_deck)
        before_discard = len(game.public_board.discarded_civil)
        finish_turn(game, 0)
        player = game.players[0]
        self.assertEqual(game.current_player, 1)
        self.assertEqual(game.phase, "civil_action")
        self.assertEqual(
            (player.science, player.culture, player.food, player.ore,
             player.blue_bank),
            (2, 0, 4, 4, 8),
        )
        self.assertEqual(
            (player.available_civil_actions, player.available_military_actions),
            (4, 2),
        )
        self.assertEqual(len(game.public_board.discarded_civil),
                         before_discard + 3)
        self.assertEqual(len(game.public_board.civil_deck), before_deck - 3)
        self.assertTrue(all(game.public_board.civil_row))

    def test_uprising_skips_production_but_resets_actions(self):
        game = TTAGame(2, seed=23)
        enter_first_civil_phase(game)
        player = game.players[0]
        # Eight empty yellow-bank slots require 3 happiness.  With no happy
        # faces and only two available workers, this is still an uprising.
        player.yellow_bank = 10
        player.worker_pool = 2
        player.available_civil_actions = 0
        before = (player.science, player.food, player.ore, player.blue_bank)
        self.assertTrue(player.faces_uprising)
        finish_turn(game, 0)
        self.assertEqual(
            (player.science, player.food, player.ore, player.blue_bank), before,
        )
        self.assertEqual(player.available_civil_actions, 4)

    def test_food_shortage_loses_four_culture_per_missing_food(self):
        game = TTAGame(2, seed=29)
        enter_first_civil_phase(game)
        player = game.players[0]
        player.yellow_bank = 16
        player.worker_pool = 1
        player.culture = 10
        player.technologies["agriculture"].workers = 0
        player.technologies["agriculture"].blue_tokens = 0
        player.blue_bank = 14  # Two resource tokens remain on Bronze.
        finish_turn(game, 0)
        self.assertEqual(player.food, 0)
        self.assertEqual(player.culture, 6)

    def test_basic_turn_loop_reaches_game_over_and_replays(self):
        game = TTAGame(2, seed=31)
        enter_first_civil_phase(game)
        ordinary_turns = 0
        seen_ages = {game.current_age}
        while game.phase != "game_over":
            finish_turn(game, game.current_player)
            ordinary_turns += 1
            seen_ages.add(game.current_age)
            self.assertLess(ordinary_turns, MAX_GAME_COMPLETION_TURNS,
                            f"Game did not finish within {MAX_GAME_COMPLETION_TURNS} ordinary turns")
        self.assertEqual(seen_ages, {1, 2, 3, 4})
        self.assertEqual(game.phase, "game_over")
        self.assertEqual(game.final_turns_remaining, 0)
        self.assertEqual(game.public_board.civil_deck, [])
        self.assertEqual(game.public_board.future_civil_decks, {})
        self.assertTrue(all(player.yellow_tokens_out_of_game == 6
                            for player in game.players))

        replay = TTAGame.from_jsonl(game.to_jsonl())
        self.assertEqual(replay.observation(0), game.observation(0))
        self.assertEqual(replay.to_jsonl(), game.to_jsonl())


if __name__ == "__main__":
    unittest.main()
