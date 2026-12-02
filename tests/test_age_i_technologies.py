"""Age I worker-technology values transcribed from the card sheet."""

import unittest

from tta.cards.civil.age_i_technologies import (
    AGE_I_WORKER_TECHNOLOGIES,
    ALCHEMY,
    BREAD_AND_CIRCUSES,
    CARTOGRAPHY,
    CODE_OF_LAWS,
    DRAMA,
    IRON,
    IRRIGATION,
    KNIGHTS,
    MASONRY,
    MONARCHY,
    PRINTING_PRESS,
    SWORDSMEN,
    THEOLOGY,
    THEOCRACY,
    WARFARE,
)
from tta.cards.models import TechnologyKind


class AgeITechnologyTests(unittest.TestCase):
    def test_rural_technologies(self):
        self.assertEqual(
            (IRRIGATION.kind, IRRIGATION.research_cost,
             IRRIGATION.build_cost, IRRIGATION.food),
            (TechnologyKind.FARM, 3, 4, 2),
        )
        self.assertEqual(
            (IRON.kind, IRON.research_cost, IRON.build_cost, IRON.ore),
            (TechnologyKind.MINE, 5, 5, 2),
        )

    def test_urban_buildings(self):
        expected = {
            "printing_press": (3, 3, 1, 1, 0, 0),
            "alchemy": (4, 6, 2, 0, 0, 0),
            "theology": (2, 5, 0, 1, 0, 2),
            "bread_and_circuses": (3, 3, 0, 0, 1, 2),
            "drama": (3, 4, 0, 2, 0, 1),
        }
        cards = (PRINTING_PRESS, ALCHEMY, THEOLOGY,
                 BREAD_AND_CIRCUSES, DRAMA)
        actual = {
            card.id: (
                card.research_cost,
                card.build_cost,
                card.science_production,
                card.culture_production,
                card.strength,
                card.happiness,
            )
            for card in cards
        }
        self.assertEqual(actual, expected)

    def test_all_worker_technology_ids_are_unique(self):
        ids = [technology.id for technology in AGE_I_WORKER_TECHNOLOGIES]
        self.assertEqual(len(ids), len(set(ids)))

    def test_government_values(self):
        self.assertEqual(
            (MONARCHY.research_cost, MONARCHY.revolution_cost,
             MONARCHY.civil_actions, MONARCHY.military_actions,
             MONARCHY.urban_building_limit),
            (8, 2, 5, 3, 3),
        )

    def test_military_unit_technologies(self):
        self.assertEqual(
            (SWORDSMEN.kind, SWORDSMEN.research_cost,
             SWORDSMEN.build_cost, SWORDSMEN.strength),
            (TechnologyKind.INFANTRY, 4, 3, 2),
        )
        self.assertEqual(
            (KNIGHTS.kind, KNIGHTS.research_cost,
             KNIGHTS.build_cost, KNIGHTS.strength),
            (TechnologyKind.CAVALRY, 5, 3, 2),
        )
        self.assertEqual(
            (THEOCRACY.research_cost, THEOCRACY.revolution_cost,
             THEOCRACY.civil_actions, THEOCRACY.military_actions,
             THEOCRACY.urban_building_limit,
             THEOCRACY.culture_production,
             THEOCRACY.strength, THEOCRACY.happiness),
            (6, 1, 4, 3, 3, 1, 1, 1),
        )

    def test_special_technology_values(self):
        self.assertEqual(
            (CODE_OF_LAWS.research_cost, CODE_OF_LAWS.civil_actions),
            (6, 1),
        )
        self.assertEqual(
            (MASONRY.research_cost, MASONRY.urban_building_cost_reduction,
             MASONRY.wonder_stages_per_action),
            (3, (0, 1, 1, 1), 2),
        )
        self.assertEqual(
            (WARFARE.research_cost, WARFARE.strength,
             WARFARE.military_actions),
            (5, 1, 1),
        )
        self.assertEqual(
            (CARTOGRAPHY.research_cost, CARTOGRAPHY.strength,
             CARTOGRAPHY.colonization_bonus),
            (4, 1, 2),
        )


if __name__ == "__main__":
    unittest.main()
