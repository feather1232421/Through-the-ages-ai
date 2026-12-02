"""Verified card counts and treaty exclusion for military deck setup."""

import unittest

from tta.cards.military import inventory_for_players
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.military.age_ii import AGE_II_MILITARY_INVENTORY
from tta.cards.military.age_iii import AGE_III_MILITARY_INVENTORY
from tta.cards.models import MilitaryKind


class MilitaryInventoryTests(unittest.TestCase):
    def test_two_players_remove_all_treaties(self):
        for inventory, full_count, treaty_count in (
            (AGE_I_MILITARY_INVENTORY, 51, 3),
            (AGE_II_MILITARY_INVENTORY, 56, 4),
            (AGE_III_MILITARY_INVENTORY, 51, 4),
        ):
            with self.subTest(age=inventory[0][0].age):
                self.assertEqual(sum(count for _, count in inventory), full_count)
                selected = inventory_for_players(inventory, 2)
                self.assertEqual(sum(count for _, count in selected),
                                 full_count - treaty_count)
                self.assertTrue(all(card.kind != MilitaryKind.TREATY
                                    for card, _ in selected))
                for players in (3, 4):
                    self.assertIs(inventory_for_players(inventory, players), inventory)

    def test_invalid_player_count(self):
        for players in (1, 5, True, 2.0):
            with self.subTest(players=players), self.assertRaises(ValueError):
                inventory_for_players(AGE_I_MILITARY_INVENTORY, players)
