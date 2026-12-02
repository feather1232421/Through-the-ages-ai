from phase_helpers import finish_turn, enter_action_phase
import unittest

from tta.engine.game import EndTurn, TTAGame


def enter_age_i(game: TTAGame) -> None:
    while game.phase == "opening":
        finish_turn(game, game.current_player)


class AgeTransitionTests(unittest.TestCase):
    def test_setup_records_all_future_decks_and_public_selections(self):
        game = TTAGame(3, seed=8)
        self.assertEqual(set(game.public_board.future_civil_decks), {1, 2, 3})
        view = game.observation(0)
        self.assertEqual(len(view["selected_age_ii_leaders"]), 7)
        self.assertEqual(len(view["selected_age_ii_wonders"]), 5)
        self.assertEqual(len(view["selected_age_iii_leaders"]), 7)
        self.assertEqual(len(view["selected_age_iii_wonders"]), 5)
        self.assertIn("age_ii_civil_order", game._setup_record)
        self.assertIn("age_iii_civil_order", game._setup_record)

    def test_end_of_age_discards_obsolete_placeholders_and_loses_yellow(self):
        game = TTAGame(2, seed=12)
        enter_age_i(game)
        player = game.players[0]
        old_hand = next(key for key, instance in game.cards.items()
                        if instance.card.age == 0 and instance.card.kind.value != "wonder")
        current_hand = next(key for key, instance in game.cards.items()
                            if instance.card.age == 1 and instance.card.kind.value == "action")
        old_wonder = next(key for key, instance in game.cards.items()
                          if instance.card.age == 0 and instance.card.kind.value == "wonder")
        player.civil_hand = [old_hand, current_hand]
        player.unfinished_wonder = old_wonder
        player.yellow_bank = 1
        worker_pool_before = player.worker_pool
        workers_before = {
            technology_id: state.workers
            for technology_id, state in player.technologies.items()
        }

        self.assertTrue(game._advance_age())

        self.assertEqual(game.current_age, 2)
        self.assertEqual(player.civil_hand, [current_hand])
        self.assertIsNone(player.unfinished_wonder)
        self.assertEqual(player.yellow_bank, 0)
        self.assertEqual(player.yellow_tokens_out_of_game, 1)
        self.assertEqual(player.worker_pool, worker_pool_before)
        self.assertEqual(
            {technology_id: state.workers
             for technology_id, state in player.technologies.items()},
            workers_before,
        )
        self.assertIn(old_hand, game.public_board.discarded_civil)
        self.assertIn(old_wonder, game.public_board.discarded_civil)

    def test_nonstarter_age_iii_end_finishes_round_then_full_last_round(self):
        game = TTAGame(4, seed=4, starting_player=0)
        game.phase = "civil_action"
        game.current_age = 3
        game.current_player = 2
        last_card = game.public_board.future_civil_decks.pop(3)[0]
        game.public_board.civil_deck = [last_card]
        compact: list[str] = []

        game._fill_row_across_ages(compact)

        self.assertEqual(game.current_age, 4)
        self.assertEqual(game.final_turns_remaining, 6)
        turns = 0
        while game.phase != "game_over":
            finish_turn(game, game.current_player)
            turns += 1
        self.assertEqual(turns, 6)
        self.assertEqual(game.final_turns_remaining, 0)

    def test_future_deck_order_is_hidden(self):
        game = TTAGame(2, seed=20)
        before = game.observation(0)
        game.public_board.future_civil_decks[3].reverse()
        game.public_board.civil_deck.reverse()
        self.assertEqual(before, game.observation(0))

    def test_selection_keeps_printed_card_when_owned_attached_or_destroyed(self):
        game = TTAGame(2, seed=241)
        before = game.observation(0)["civil_card_selection"]
        player = game.players[0]
        wonder = next(key for key, instance in game.cards.items()
                      if instance.card.kind.value == "wonder" and instance.card.age == 0)
        player.complete_wonder(wonder)
        player.wonder_attached_leaders[wonder] = "homer-legacy"
        player.destroy_completed_wonder(wonder)
        view = game.observation(0)
        self.assertTrue(view["players"][0]["completed_wonders"][0]["destroyed"])
        self.assertEqual(view["civil_card_selection"], before)
        enter_age_i(game)
        view = game.observation(0)
        self.assertEqual(view["civil_deck_count"], len(game.public_board.civil_deck))
        self.assertEqual(view["civil_card_selection"], before)
        replay = TTAGame(2, seed=241)
        enter_age_i(replay)
        self.assertEqual(TTAGame.from_jsonl(replay.to_jsonl()).observation(0), replay.observation(0))


if __name__ == "__main__":
    unittest.main()
