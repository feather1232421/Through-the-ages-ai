from collections import Counter
from random import Random
import unittest

from tta.cards.civil.age_iii_mix import LEADER_POOL, WONDER_POOL, select_age_iii
from tta.cards.models import CivilKind


class AgeIIIMixTests(unittest.TestCase):
    def test_public_mix_and_total_counts(self):
        expected_totals = {2: 44, 3: 57, 4: 58}
        for player_count, total in expected_totals.items():
            mix = select_age_iii(player_count, Random(2026))
            with self.subTest(player_count=player_count):
                self.assertEqual(len(mix.cards), total)
                self.assertEqual(len(mix.selected_leaders),
                                 6 if player_count == 2 else 7)
                self.assertEqual(len(mix.selected_wonders),
                                 4 if player_count == 2 else 5)

    def test_every_non_mix_card_count(self):
        expected_two = Counter({
            "mechanized_agriculture": 1, "oil": 1, "computers": 2,
            "professional_sports": 1, "multimedia": 2, "movies": 2,
            "modern_infantry": 1, "tanks": 1, "rockets": 1,
            "air_forces": 2, "communism": 1, "fundamentalism": 1,
            "democracy": 1, "military_theory": 1, "civil_service": 1,
            "satellites": 1, "engineering": 1, "efficient_upgrade_iii": 2,
            "endowment_for_the_arts": 1, "engineering_genius_iii": 1,
            "military_build_up": 1, "patriotism_iii": 1, "reserves_iii": 3,
            "revolutionary_idea_iii": 2, "urban_growth_iii": 2,
        })
        three_plus = Counter({
            "mechanized_agriculture": 1, "oil": 1, "professional_sports": 1,
            "modern_infantry": 1, "tanks": 1, "rockets": 1,
            "democracy": 1, "military_theory": 1, "reserves_iii": 1,
            "patriotism_iii": 1, "revolutionary_idea_iii": 1,
        })
        four_only = Counter({"air_forces": 1})
        for player_count in (2, 3, 4):
            mix = select_age_iii(player_count, Random(91))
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
        self.assertTrue(all(card.age == 3 for card in LEADER_POOL + WONDER_POOL))

    def test_rebalanced_player_markers_are_final_versions(self):
        mix = select_age_iii(3, Random(2))
        professional_sports = [card for card in mix.cards
                               if card.id == "professional_sports"]
        military_theory = [card for card in mix.cards if card.id == "military_theory"]
        self.assertEqual(len(professional_sports), 2)
        self.assertTrue(all(card.edition == "expansion_revision"
                            for card in professional_sports))
        self.assertEqual([card.edition for card in military_theory],
                         ["base", "expansion_revision"])

    def test_invalid_player_counts_are_rejected(self):
        for value in (1, 5, 3.0, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                select_age_iii(value, Random(0))


if __name__ == "__main__":
    unittest.main()
