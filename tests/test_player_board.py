"""Opening setup and physical-token accounting regression tests."""

import unittest
from dataclasses import FrozenInstanceError, replace

from tta.cards.civil.age_a import BRONZE, STARTING_TECHNOLOGIES
from tta.cards.civil.age_i_technologies import (
    IRON,
    IRRIGATION,
    KNIGHTS,
    SWORDSMEN,
)
from tta.cards.civil.age_ii_technologies import COAL
from tta.cards.models import TechnologyKind
from tta.engine.player_board import (
    BoardRuleError,
    PlayerBoard,
    TechnologyState,
    TokenPayment,
)


class PlayerBoardTests(unittest.TestCase):
    def test_opening_setup(self):
        board = PlayerBoard.initial(0, turn_order=0)
        self.assertEqual(len(STARTING_TECHNOLOGIES), 6)
        self.assertEqual(board.government.id, "despotism")
        self.assertEqual(
            {key: state.workers for key, state in board.technologies.items()},
            {"warriors": 1, "agriculture": 2, "bronze": 2,
             "philosophy": 1, "religion": 0},
        )
        self.assertEqual(board.yellow_bank, 18)
        self.assertEqual(board.worker_pool, 1)
        self.assertEqual(board.yellow_bank + board.worker_pool + sum(
            t.workers for t in board.technologies.values()), 25)
        self.assertEqual(board.blue_bank, 16)
        self.assertTrue(all(t.blue_tokens == 0 for t in board.technologies.values()))
        self.assertEqual((board.food, board.ore, board.science, board.culture), (0, 0, 0, 0))
        self.assertEqual((board.base_food_production, board.base_ore_production,
                          board.base_science_production, board.base_culture_production),
                         (2, 2, 1, 0))
        self.assertEqual((board.base_strength, board.base_happiness), (1, 0))
        self.assertEqual((board.base_civil_actions, board.base_military_actions), (4, 2))
        self.assertEqual((board.civil_hand, board.military_hand), ([], []))

    def test_opening_actions_for_all_supported_player_counts(self):
        for count in (2, 3, 4):
            for order in range(count):
                with self.subTest(count=count, order=order):
                    board = PlayerBoard.initial((order + 1) % count, turn_order=order)
                    self.assertEqual(board.available_civil_actions, order + 1)
                    self.assertEqual(board.available_military_actions, 0)

    def test_invalid_turn_order(self):
        for order in (-1, 4, 1.5, True):
            with self.subTest(order=order), self.assertRaises(ValueError):
                PlayerBoard.initial(0, turn_order=order)

    def test_boards_do_not_share_mutable_state(self):
        first = PlayerBoard.initial(0, turn_order=0)
        second = PlayerBoard.initial(1, turn_order=1)
        first.technologies["agriculture"].workers += 1
        first.civil_hand.append("test-instance")
        self.assertEqual(second.technologies["agriculture"].workers, 2)
        self.assertEqual(second.civil_hand, [])
        with self.assertRaises(FrozenInstanceError):
            first.government.civil_actions = 99

    def test_balances_follow_token_location_and_denomination(self):
        board = PlayerBoard.initial(0, turn_order=0)
        # Synthetic denomination fixture; not an additional canonical card.
        higher_mine = replace(BRONZE, id="test-mine", ore=3)
        board.technologies[higher_mine.id] = TechnologyState(higher_mine, blue_tokens=2)
        board.technologies["bronze"].blue_tokens = 1
        board.technologies["agriculture"].blue_tokens = 2
        board.blue_bank -= 5
        self.assertEqual((board.food, board.ore), (2, 7))
        self.assertEqual(board.blue_bank + sum(
            t.blue_tokens for t in board.technologies.values()), 16)
        self.assertEqual(board.base_ore_production, 2)

    def test_worker_movement_changes_yields_without_cached_values(self):
        board = PlayerBoard.initial(0, turn_order=0)
        board.worker_pool -= 1
        board.technologies["religion"].workers += 1
        self.assertEqual((board.base_culture_production, board.base_happiness), (1, 1))

    def test_happiness_cap_does_not_discard_overflow(self):
        board = PlayerBoard.initial(0, turn_order=0)
        religion = board.technologies["religion"]
        religion.workers = 9
        self.assertEqual(board.base_happiness, 8)

        religion.workers -= 1
        self.assertEqual(board.base_happiness, 8)

        religion.workers -= 1
        self.assertEqual(board.base_happiness, 7)

    def test_population_cost_follows_yellow_bank_sections(self):
        board = PlayerBoard.initial(0, turn_order=0)
        expected = {18: 2, 17: 2, 16: 3, 13: 3, 12: 4,
                    9: 4, 8: 5, 5: 5, 4: 7, 1: 7, 0: None}
        for yellow_bank, cost in expected.items():
            with self.subTest(yellow_bank=yellow_bank):
                board.yellow_bank = yellow_bank
                self.assertEqual(board.population_cost, cost)

    def test_consumption_happiness_and_corruption_thresholds(self):
        board = PlayerBoard.initial(0, turn_order=0)
        yellow_expected = {
            18: (0, 0), 17: (0, 0),
            16: (1, 1), 13: (1, 1),
            12: (2, 2), 10: (2, 3),
            8: (3, 4), 6: (3, 5),
            4: (4, 6), 2: (4, 7), 0: (6, 8),
        }
        for yellow_bank, expected in yellow_expected.items():
            with self.subTest(yellow_bank=yellow_bank):
                board.yellow_bank = yellow_bank
                self.assertEqual(
                    (board.food_consumption, board.required_happiness), expected,
                )
        for blue_bank, corruption in {
            16: 0, 11: 0, 10: 2, 6: 2, 5: 4, 1: 4, 0: 6,
        }.items():
            with self.subTest(blue_bank=blue_bank):
                board.blue_bank = blue_bank
                self.assertEqual(board.corruption, corruption)

    def test_resource_payment_uses_low_value_tokens_before_making_change(self):
        board = PlayerBoard.initial(0, turn_order=0)
        board.technologies[IRON.id] = TechnologyState(IRON, blue_tokens=2)
        board.technologies["bronze"].blue_tokens = 1
        board.blue_bank = 13
        plans = board.payment_plans(TechnologyKind.MINE, 3)
        self.assertEqual(
            plans,
            (TokenPayment((("bronze", 0), ("iron", 1))),),
        )

        # Lower-value tokens can never be consolidated into Iron.
        board.technologies[IRON.id].blue_tokens = 0
        board.technologies["bronze"].blue_tokens = 4
        board.blue_bank = 12
        self.assertNotIn(
            TokenPayment((("bronze", 1), ("iron", 1))),
            board.payment_plans(TechnologyKind.MINE, 1),
        )

    def test_payment_overpays_only_when_blue_bank_cannot_make_exact_change(self):
        board = PlayerBoard.initial(0, turn_order=0)
        board.technologies[COAL.id] = TechnologyState(COAL, blue_tokens=1)
        board.blue_bank = 0
        board.technologies["agriculture"].blue_tokens = 15

        overpaid = TokenPayment((("bronze", 1), ("coal", 0)))
        assert board.payment_plans(TechnologyKind.MINE, 1) == (overpaid,)
        assert board.payment_plans(TechnologyKind.MINE, 0) == (
            TokenPayment((("bronze", 0), ("coal", 1))),
        )
        with self.assertRaises(ValueError):
            board.apply_payment(
                TechnologyKind.MINE, 1,
                TokenPayment((("bronze", 2), ("coal", 0))),
            )
        assert (board.ore, board.blue_bank) == (3, 0)
        board.apply_payment(TechnologyKind.MINE, 1, overpaid)
        assert (board.ore, board.blue_bank) == (1, 0)

        board.technologies["coal"].blue_tokens = 1
        board.technologies["bronze"].blue_tokens = 0
        board.technologies["agriculture"].blue_tokens = 14
        board.blue_bank = 1
        exact = TokenPayment((("bronze", 2), ("coal", 0)))
        assert board.payment_plans(TechnologyKind.MINE, 1) == (exact,)

    def test_food_payment_keeps_irrigation_when_agriculture_can_pay(self):
        board = PlayerBoard.initial(0, turn_order=0)
        board.technologies[IRRIGATION.id] = TechnologyState(
            IRRIGATION, blue_tokens=1,
        )
        board.technologies["agriculture"].blue_tokens = 7
        board.blue_bank = 8
        self.assertEqual(
            board.payment_plans(TechnologyKind.FARM, 2),
            (TokenPayment((("agriculture", 5), ("irrigation", 1))),),
        )

    def test_zero_cost_does_not_allow_free_token_exchange(self):
        board = PlayerBoard.initial(0, turn_order=0)
        board.technologies[IRON.id] = TechnologyState(IRON, blue_tokens=1)
        board.blue_bank = 15
        self.assertEqual(
            board.payment_plans(TechnologyKind.MINE, 0),
            (TokenPayment((("bronze", 0), ("iron", 1))),),
        )

    def test_limited_blue_bank_produces_highest_level_first(self):
        board = PlayerBoard.initial(0, turn_order=0)
        board.technologies[IRON.id] = TechnologyState(IRON, workers=2)
        board.blue_bank = 2
        produced = board.produce_blue_tokens(TechnologyKind.MINE)
        self.assertEqual(produced, 2)
        self.assertEqual(board.technologies["iron"].blue_tokens, 2)
        self.assertEqual(board.technologies["bronze"].blue_tokens, 0)
        self.assertEqual((board.ore, board.blue_bank), (4, 0))

    def test_food_payment_can_make_change_onto_agriculture(self):
        board = PlayerBoard.initial(0, turn_order=0)
        board.technologies[IRRIGATION.id] = TechnologyState(IRRIGATION, blue_tokens=1)
        board.blue_bank = 15
        plans = board.payment_plans(TechnologyKind.FARM, 1)
        self.assertEqual(
            plans,
            (TokenPayment((("agriculture", 1), ("irrigation", 0))),),
        )
        board.apply_payment(TechnologyKind.FARM, 1, plans[0])
        self.assertEqual((board.food, board.blue_bank), (1, 15))

    def test_research_build_upgrade_destroy_worker_technology(self):
        board = PlayerBoard.initial(0, turn_order=0)
        board.available_civil_actions = 4
        board.science = 5
        board.technologies["bronze"].blue_tokens = 10
        board.blue_bank = 6

        board.research_technology(IRON)
        self.assertEqual((board.science, board.available_civil_actions), (0, 3))
        self.assertIn("iron", board.technologies)

        upgrade_payment = board.payment_plans(TechnologyKind.MINE, 3)[0]
        board.upgrade("bronze", "iron", upgrade_payment)
        self.assertEqual(
            (board.technologies["bronze"].workers,
             board.technologies["iron"].workers,
             board.available_civil_actions),
            (1, 1, 2),
        )

        build_payment = board.payment_plans(TechnologyKind.MINE, 5)[0]
        board.build("iron", build_payment)
        self.assertEqual(
            (board.worker_pool, board.technologies["iron"].workers,
             board.available_civil_actions),
            (0, 2, 1),
        )
        board.destroy("iron")
        self.assertEqual(
            (board.worker_pool, board.technologies["iron"].workers,
             board.available_civil_actions),
            (1, 1, 0),
        )

    def test_increase_population_pays_food_and_moves_one_yellow_token(self):
        board = PlayerBoard.initial(0, turn_order=0)
        board.available_civil_actions = 1
        board.technologies["agriculture"].blue_tokens = 2
        board.blue_bank = 14
        payment = board.payment_plans(TechnologyKind.FARM, 2)[0]
        board.increase_population(payment)
        self.assertEqual(
            (board.yellow_bank, board.worker_pool, board.food,
             board.available_civil_actions),
            (17, 2, 0, 0),
        )

    def test_research_build_upgrade_and_disband_military_units(self):
        board = PlayerBoard.initial(0, turn_order=0)
        board.available_civil_actions = 4
        board.available_military_actions = 3
        board.science = 9
        board.technologies["bronze"].blue_tokens = 8
        board.blue_bank = 8

        board.research_technology(SWORDSMEN)
        board.research_technology(KNIGHTS)
        self.assertEqual((board.science, board.available_civil_actions), (0, 2))

        upgrade_payment = board.payment_plans(TechnologyKind.MINE, 1)[0]
        board.upgrade_military_unit("warriors", "swordsmen", upgrade_payment)
        self.assertEqual((board.technologies["warriors"].workers,
                          board.technologies["swordsmen"].workers), (0, 1))
        self.assertEqual(board.base_strength, 2)

        build_payment = board.payment_plans(TechnologyKind.MINE, 3)[0]
        board.build_military_unit("knights", build_payment)
        self.assertEqual((board.worker_pool,
                          board.technologies["knights"].workers), (0, 1))
        self.assertEqual(board.base_strength, 4)

        board.disband_military_unit("swordsmen")
        self.assertEqual((board.worker_pool,
                          board.technologies["swordsmen"].workers,
                          board.available_military_actions), (1, 0, 0))

    def test_invalid_board_action_does_not_mutate_state(self):
        board = PlayerBoard.initial(0, turn_order=0)
        before = (board.yellow_bank, board.worker_pool,
                  board.available_civil_actions, board.food)
        with self.assertRaises(BoardRuleError):
            board.increase_population(TokenPayment((("agriculture", 0),)))
        self.assertEqual(
            (board.yellow_bank, board.worker_pool,
             board.available_civil_actions, board.food),
            before,
        )


if __name__ == "__main__":
    unittest.main()
