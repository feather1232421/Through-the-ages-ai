from phase_helpers import finish_turn, enter_action_phase
from collections import Counter
from random import Random
import unittest

from tta.cards.civil.age_i_mix import select_age_i
from tta.cards.models import CivilCard, CivilKind
from tta.engine.game import EndTurn, TTAGame, TakeCard


class AgeITransitionTests(unittest.TestCase):
    def test_age_i_deck_counts(self):
        expected = {2: 44, 3: 53, 4: 56}
        for count, total in expected.items():
            mix = select_age_i(count, Random(10))
            self.assertEqual(len(mix.cards), total)
            self.assertEqual(len(mix.selected_leaders), 6 if count == 2 else 7)
            self.assertEqual(len(mix.selected_wonders), 4 if count == 2 else 5)
            copies = Counter(card.id for card in mix.cards)
            self.assertEqual(copies["rich_land_i"], 2 if count == 2 else 3)
            self.assertEqual(copies["knights"], 2 if count < 4 else 3)
            self.assertEqual(copies["alchemy"], 2 if count < 4 else 3)
            self.assertEqual(copies["iron"], 2 if count < 4 else 3)

    def test_every_non_mix_age_i_card_count(self):
        expected_two = {
            "monarchy": 1, "theocracy": 1, "swordsmen": 2, "knights": 2,
            "printing_press": 2, "alchemy": 2, "theology": 1,
            "bread_and_circuses": 1, "drama": 1, "iron": 2,
            "irrigation": 2, "code_of_laws": 1, "masonry": 1,
            "warfare": 1, "cartography": 1, "rich_land_i": 2,
            "engineering_genius_i": 1, "patriotism_i": 1,
            "cultural_heritage_i": 1, "frugality_i": 2,
            "breakthrough": 2, "urban_growth_i": 2, "reserves": 2,
        }
        for count in (2, 3, 4):
            mix = select_age_i(count, Random(91))
            actual = Counter(
                card.id for card in mix.cards
                if card.kind not in (CivilKind.LEADER, CivilKind.WONDER)
            )
            expected = Counter(expected_two)
            if count >= 3:
                expected.update({
                    "monarchy": 1, "theology": 1,
                    "bread_and_circuses": 1, "drama": 1,
                    "code_of_laws": 1, "warfare": 1, "rich_land_i": 1,
                })
            if count == 4:
                expected.update({"knights": 1, "alchemy": 1, "iron": 1})
            with self.subTest(player_count=count):
                self.assertEqual(actual, expected)

    def test_age_a_event_setup_is_hidden_and_preserved(self):
        for count in (2, 3, 4):
            game = TTAGame(count, seed=3)
            self.assertEqual(len(game.public_board.current_events), count + 2)
            self.assertEqual(len(game.public_board.unused_age_a_events), 9 - count)
            self.assertEqual(
                set(game.public_board.current_events)
                | set(game.public_board.unused_age_a_events),
                set(game.military_cards),
            )
            view = game.observation(0)
            self.assertEqual(view["current_event_count"], count + 2)
            serialized = str(view)
            self.assertFalse(any(card.id in serialized for card in game.military_cards.values()))

    def test_first_refill_discards_positions_not_extra_cards(self):
        game = TTAGame(2, seed=4)
        # Empty slot 0 by taking it; slot 1 remains occupied. On the first refill,
        # the left three positions are processed and only two physical cards discard.
        game.apply(0, TakeCard(0))
        finish_turn(game, 0)
        finish_turn(game, 1)
        self.assertEqual(len(game.public_board.discarded_civil), 2)
        self.assertEqual(game.phase, "civil_action")
        self.assertTrue(all(key is not None for key in game.public_board.civil_row))

    def test_age_a_cards_fill_first_then_remainder_retires(self):
        game = TTAGame(2, seed=9)
        initial_a_deck = len(game.public_board.civil_deck)
        finish_turn(game, 0)
        finish_turn(game, 1)
        # Three occupied positions discard; three of seven A cards refill, four retire.
        self.assertEqual(initial_a_deck, 7)
        self.assertEqual(len(game.public_board.retired_age_a_civil), 4)
        self.assertTrue(all(game.cards[key].card.age == 0
                            for key in game.public_board.civil_row))
        self.assertEqual(len(game.public_board.civil_deck), 44)

    def test_i_cards_continue_when_a_cards_are_insufficient(self):
        # A 13-card rule fixture forces the refill to continue from Age I.
        opening = tuple(CivilCard(f"fixture_{i}", f"Fixture {i}", CivilKind.ACTION)
                        for i in range(13))
        game = TTAGame(2, opening, seed=12)
        for _ in range(2):
            player = game.current_player
            finish_turn(game, player)
        self.assertEqual(game.phase, "civil_action")
        self.assertTrue(any(game.cards[key].card.age == 1
                            for key in game.public_board.civil_row if key is not None))

    def test_jsonl_replay_uses_recorded_random_results(self):
        game = TTAGame(3, seed=2026, starting_player=1)
        for _ in range(3):
            player = game.current_player
            action = next((a for a in game.legal_actions(player)
                           if isinstance(a, TakeCard)), None)
            if action is not None:
                game.apply(player, action)
            finish_turn(game, player)
        text = game.to_jsonl()
        replay = TTAGame.from_jsonl(text)
        self.assertEqual(replay.observation(0), game.observation(0))
        self.assertEqual(replay.action_history, game.action_history)
        self.assertEqual(replay.random_results, game.random_results)
        self.assertEqual(replay.to_jsonl(), text)


if __name__ == "__main__":
    unittest.main()
