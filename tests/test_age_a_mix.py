from collections import Counter
from random import Random
import unittest

from tta.cards.civil.age_a_mix import LEADER_POOL, WONDER_POOL, REVISED_IDS, select_age_a
from tta.cards.civil.opening import ACTION_COPIES
from tta.engine.game import TTAGame


class AgeAMixTests(unittest.TestCase):
    def test_pool_replacements_are_unique(self):
        pool = LEADER_POOL + WONDER_POOL
        self.assertEqual((len(LEADER_POOL), len(WONDER_POOL)), (12, 8))
        self.assertEqual(len({card.id for card in pool}), 20)
        self.assertEqual({c.id for c in pool if c.edition == "expansion_revision"}, REVISED_IDS)

    def test_counts_and_exclusions(self):
        for count, leaders, wonders, total in ((2, 6, 4, 20), (3, 7, 5, 22), (4, 7, 5, 22)):
            for seed in range(20):
                mix = select_age_a(count, Random(seed))
                self.assertEqual((len(mix.selected_leaders), len(mix.selected_wonders), len(mix.cards)),
                                 (leaders, wonders, total))
                selected = set(mix.selected_leaders + mix.selected_wonders)
                self.assertFalse(selected.intersection(mix.excluded))
                self.assertEqual(selected.union(mix.excluded), {c.id for c in LEADER_POOL + WONDER_POOL})
                self.assertEqual(Counter(c.id for c in mix.cards if c.kind == "action"),
                                 Counter(c.id for c in ACTION_COPIES))

    def test_default_game_uses_mix_without_leaking_order(self):
        game = TTAGame(3, seed=42)
        self.assertEqual(len(game.public_board.civil_row), 13)
        self.assertEqual(len(game.public_board.civil_deck), 9)
        view = game.observation(0)
        self.assertEqual(view["selected_leaders"], list(game.age_a_mix.selected_leaders))
        self.assertEqual(view["selected_wonders"], list(game.age_a_mix.selected_wonders))
        self.assertEqual(view, TTAGame(3, seed=42).observation(0))
        game.public_board.civil_deck.reverse()
        self.assertEqual(view, game.observation(0))
        self.assertFalse(set(game.age_a_mix.excluded).intersection(c.card.id for c in game.cards.values()))

    def test_invalid_counts(self):
        for count in (1, 5, True, 2.0):
            with self.assertRaises(ValueError):
                select_age_a(count, Random(0))
