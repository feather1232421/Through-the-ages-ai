from collections import Counter
from random import Random
import unittest

from tta.cards.civil.age_ii_mix import LEADER_POOL, WONDER_POOL, select_age_ii
from tta.cards.models import CivilKind


class AgeIIMixTests(unittest.TestCase):
    def test_public_mix_and_total_counts(self):
        expected_totals = {2: 44, 3: 55, 4: 57}
        for player_count, total in expected_totals.items():
            mix = select_age_ii(player_count, Random(2026))
            with self.subTest(player_count=player_count):
                self.assertEqual(len(mix.cards), total)
                self.assertEqual(len(mix.selected_leaders),
                                 6 if player_count == 2 else 7)
                self.assertEqual(len(mix.selected_wonders),
                                 4 if player_count == 2 else 5)

    def test_every_non_mix_card_count(self):
        expected_two = Counter({
            "selective_breeding": 1, "coal": 1, "scientific_method": 2,
            "organized_religion": 2, "team_sports": 1, "journalism": 2,
            "opera": 2, "riflemen": 1, "cavalrymen": 2, "cannon": 1,
            "republic": 1, "constitutional_monarchy": 1, "strategy": 1,
            "justice_system": 1, "navigation": 1, "architecture": 1,
            "breakthrough_ii": 2, "efficient_upgrade_ii": 2,
            "engineering_genius_ii": 1, "frugality_ii": 1,
            "patriotism_ii": 1, "reserves_ii": 2, "revolutionary_idea_ii": 1,
            "rich_land_ii": 1, "urban_growth_ii": 1,
            "wave_of_nationalism_ii": 1,
        })
        three_plus = Counter({
            "selective_breeding": 1, "coal": 1, "riflemen": 1, "cannon": 1,
            "republic": 1, "constitutional_monarchy": 1, "architecture": 1,
            "frugality_ii": 1, "urban_growth_ii": 1,
        })
        four_only = Counter({"selective_breeding": 1, "cannon": 1})
        for player_count in (2, 3, 4):
            mix = select_age_ii(player_count, Random(91))
            actual = Counter(card.id for card in mix.cards
                             if card.kind not in (CivilKind.LEADER, CivilKind.WONDER))
            expected = expected_two.copy()
            if player_count >= 3:
                expected.update(three_plus)
            if player_count == 4:
                expected.update(four_only)
            with self.subTest(player_count=player_count):
                self.assertEqual(actual, expected)

    def test_candidate_pool_names_are_unique(self):
        self.assertEqual(len(LEADER_POOL), 12)
        self.assertEqual(len(WONDER_POOL), 8)
        ids = [card.id for card in LEADER_POOL + WONDER_POOL]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(card.age == 2 for card in LEADER_POOL + WONDER_POOL))

    def test_invalid_player_counts_are_rejected(self):
        for value in (1, 5, 2.0, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                select_age_ii(value, Random(0))


if __name__ == "__main__":
    unittest.main()
