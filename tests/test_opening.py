from phase_helpers import finish_turn, enter_action_phase
import copy
import json
import unittest

from tta.cards.civil.opening import BASE_OPENING_DEMO
from tta.cards.models import CivilKind
from tta.engine.game import EndTurn, IllegalAction, TakeCard, TTAGame
from tta.engine.public_board import PublicBoard


class OpeningTests(unittest.TestCase):
    def game(self, count=2, starter=0):
        return TTAGame(count, BASE_OPENING_DEMO, seed=7, starting_player=starter)

    def place_kind(self, game, kind):
        # Put all cards in deterministic kind order for targeted rule fixtures.
        ids = list(game.cards)
        ids.sort(key=lambda key: game.cards[key].card.kind != kind)
        game.public_board.civil_row = ids[:13]
        game.public_board.civil_deck = ids[13:]

    def test_player_count_and_slot_validation(self):
        for count in (1, 5, True, 2.0):
            with self.assertRaises(ValueError):
                self.game(count)
        self.assertEqual([PublicBoard.row_cost(i) for i in range(13)],
                         [1] * 5 + [2] * 4 + [3] * 4)

    def test_take_leaves_gap_and_does_not_refill(self):
        game = self.game()
        before = list(game.public_board.civil_row)
        game.apply(0, TakeCard(0))
        self.assertIsNone(game.public_board.civil_row[0])
        self.assertEqual(game.public_board.civil_row[1:], before[1:])
        finish_turn(game, 0)
        self.assertIsNone(game.public_board.civil_row[0])
        self.assertEqual(game.current_player, 1)

    def test_invalid_actions_are_atomic(self):
        for player, action in ((1, TakeCard(0)), (0, TakeCard(5)),
                               (0, TakeCard(-1)), (0, TakeCard(True)),
                               (0, TakeCard(0.0)), (True, EndTurn())):
            game = self.game()
            before = copy.deepcopy(game.__dict__)
            with self.assertRaises(IllegalAction):
                game.apply(player, action)
            self.assertEqual(game.__dict__, before)

    def test_one_leader_per_age(self):
        game = self.game(4)
        for player in range(3):
            finish_turn(game, player)
        self.place_kind(game, CivilKind.LEADER)
        game.apply(3, TakeCard(0))
        self.assertNotIn(TakeCard(1), game.legal_actions(3))
        self.assertEqual(game.players[3].leader_ages_taken, {0})

    def test_wonder_goes_to_board_and_blocks_second(self):
        game = self.game()
        finish_turn(game, 0)
        self.place_kind(game, CivilKind.WONDER)
        key = game.public_board.civil_row[0]
        game.apply(1, TakeCard(0))
        self.assertEqual(game.players[1].unfinished_wonder, key)
        self.assertEqual(game.players[1].civil_hand, [])
        self.assertNotIn(TakeCard(1), game.legal_actions(1))

    def test_opening_production_all_counts_and_starters(self):
        for count in (2, 3, 4):
            for starter in range(count):
                game = self.game(count, starter)
                for order in range(count):
                    self.assertEqual(game.current_player, (starter + order) % count)
                    self.assertEqual(game.turn_owner_id, game.current_player)
                    finish_turn(game, game.current_player)
                self.assertEqual(game.phase, "civil_action")
                self.assertEqual(game.current_age, 1)
                self.assertEqual(game.current_player, starter)
                self.assertEqual(game.observation(starter)["turn_owner_id"], starter)
                self.assertEqual(len(game.public_board.civil_row), 13)
                self.assertTrue(all(key is not None for key in game.public_board.civil_row))
                self.assertEqual(set(game.public_board.future_civil_decks), {2, 3})
                self.assertTrue(game.legal_actions(starter))
                for player in game.players:
                    self.assertEqual((player.food, player.ore, player.science), (2, 2, 1))
                    self.assertEqual(player.blue_bank, 12)
                    self.assertEqual((player.available_civil_actions,
                                      player.available_military_actions), (4, 2))
                    self.assertEqual(player.military_hand, [])
                    self.assertEqual(player.blue_bank + sum(
                        t.blue_tokens for t in player.technologies.values()), 16)

    def test_observation_hides_order_and_military_cards(self):
        game = self.game()
        hidden = game.military_decks[1].pop(0)
        game.players[1].military_hand.append(hidden)
        before = game.observation(0)
        self.assertIsNone(before["players"][1]["military_hand"])
        self.assertEqual(before["players"][1]["military_hand_count"], 1)
        self.assertNotIn(hidden, json.dumps(before))
        game.public_board.civil_deck.reverse()
        self.assertEqual(before, game.observation(0))
        before["players"][0]["technologies"]["bronze"]["workers"] = 99
        self.assertEqual(game.players[0].technologies["bronze"].workers, 2)

    def test_event_piles_expose_only_counts_by_age(self):
        game = self.game(3)
        current = game.observation(0)
        self.assertEqual(current["current_event_count"], 5)
        self.assertEqual(current["current_events_by_age"], [{"age": 0, "count": 5}])
        self.assertEqual(current["future_event_count"], 0)
        self.assertEqual(current["future_events_by_age"], [])
        self.assertNotIn(game.public_board.current_events[0], json.dumps(current))

    def test_repeatable_opening_and_public_civil_hand(self):
        first, second = self.game(), self.game()
        for game in (first, second):
            self.place_kind(game, CivilKind.ACTION)
            game.apply(0, TakeCard(0))
            finish_turn(game, 0)
            finish_turn(game, 1)
        self.assertEqual(first.observation(0), second.observation(0))
        self.assertEqual(first.observation(0)["players"][0]["civil_hand"],
                         first.observation(1)["players"][0]["civil_hand"])


if __name__ == "__main__":
    unittest.main()
