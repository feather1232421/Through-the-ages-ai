"""Decision adapters, match validation and human undo behavior."""

import copy
import json
import unittest
from unittest.mock import patch

from tta.agents import HumanAgent, HumanInputRequired, RandomAgent
from tta.engine.actions import EndTurn, TakeCard
from tta.engine.game import IllegalAction, TTAGame
from tta.match import TTAMatch, UndoUnavailable


class AgentAndMatchTests(unittest.TestCase):
    def test_match_enumerates_legal_actions_once_per_atomic_step(self):
        for human in (False, True):
            with self.subTest(human=human):
                game = TTAGame(2, seed=3)
                agent = HumanAgent() if human else RandomAgent(seed=7)
                match = TTAMatch(game, [agent, RandomAgent(seed=8)])
                with patch.object(game, "legal_actions", wraps=game.legal_actions) as legal:
                    if human:
                        match.submit_human_action(0, EndTurn())
                    else:
                        match.step()
                self.assertEqual(legal.call_count, 1)

    def test_random_agent_always_returns_one_of_the_legal_actions(self):
        game = TTAGame(2, seed=3)
        legal = game.legal_actions(game.current_player)
        action = RandomAgent(seed=7).decide(
            game.observation(game.current_player), legal,
        )
        self.assertIn(action, legal)

    def test_seeded_random_agents_are_reproducible(self):
        game = TTAGame(2, seed=5)
        legal = game.legal_actions(0)
        left = RandomAgent(seed=11)
        right = RandomAgent(seed=11)
        self.assertEqual(
            [left.decide(game.observation(0), legal) for _ in range(10)],
            [right.decide(game.observation(0), legal) for _ in range(10)],
        )

    def test_human_agent_waits_for_a_submitted_action(self):
        game = TTAGame(2, seed=3)
        human = HumanAgent()
        with self.assertRaises(HumanInputRequired):
            human.decide(game.observation(0), game.legal_actions(0))
        human.submit(EndTurn())
        self.assertEqual(
            human.decide(game.observation(0), game.legal_actions(0)),
            EndTurn(),
        )

    def test_invalid_human_action_does_not_change_game_or_undo_history(self):
        game = TTAGame(2, seed=9)
        match = TTAMatch(game, [HumanAgent(), RandomAgent(seed=1)])
        before = copy.deepcopy(match.game.__dict__)
        with self.assertRaises(IllegalAction):
            match.submit_human_action(0, TakeCard(12))
        self.assertEqual(match.game.__dict__, before)
        self.assertFalse(match.can_undo(0))

    def test_human_can_undo_each_successful_atomic_action(self):
        game = TTAGame(4, seed=13)
        match = TTAMatch(game, [HumanAgent() for _ in range(4)])
        for player_id in range(3):
            match.submit_human_action(player_id, EndTurn())
        before_first = copy.deepcopy(match.game.__dict__)

        first = next(action for action in match.game.legal_actions(3)
                     if isinstance(action, TakeCard))
        match.submit_human_action(3, first)
        before_second = copy.deepcopy(match.game.__dict__)
        second = next(action for action in match.game.legal_actions(3)
                      if isinstance(action, TakeCard))
        match.submit_human_action(3, second)

        match.undo(3)
        self.assertEqual(match.game.__dict__, before_second)
        match.undo(3)
        self.assertEqual(match.game.__dict__, before_first)
        self.assertFalse(match.can_undo(3))

    def test_ending_turn_clears_undo_and_cannot_be_undone(self):
        match = TTAMatch(TTAGame(2, seed=17), [HumanAgent(), HumanAgent()])
        take = next(action for action in match.game.legal_actions(0)
                    if isinstance(action, TakeCard))
        match.submit_human_action(0, take)
        self.assertTrue(match.can_undo(0))

        match.submit_human_action(0, EndTurn())
        self.assertEqual(match.game.current_player, 1)
        self.assertFalse(match.can_undo(1))
        with self.assertRaises(UndoUnavailable):
            match.undo(0)

    def test_undo_removes_action_from_jsonl_history(self):
        match = TTAMatch(TTAGame(2, seed=19), [HumanAgent(), HumanAgent()])
        take = next(action for action in match.game.legal_actions(0)
                    if isinstance(action, TakeCard))
        match.submit_human_action(0, take)
        self.assertEqual(len(match.game.action_history), 1)
        match.undo(0)
        self.assertEqual(match.game.action_history, [])
        self.assertNotIn('"type": "action"', match.game.to_jsonl())

    def test_jsonl_replays_human_and_ai_actions_in_order(self):
        match = TTAMatch(TTAGame(2, seed=37), [HumanAgent(), RandomAgent(seed=41)])
        initial = match.game.observation(0)
        match.submit_human_action(0, EndTurn())
        after_human = match.game.observation(0)
        match.step(1)

        record = match.game.to_jsonl()
        replay = TTAGame.from_jsonl(record)
        self.assertEqual([row["player_id"] for row in replay.action_history], [0, 1])
        self.assertEqual(replay.action_history, match.game.action_history)
        self.assertEqual(replay.observation(0), match.game.observation(0))
        self.assertEqual(replay.to_jsonl(), record)

        rows = [json.loads(line) for line in record.splitlines()]
        setup_rows = [row for row in rows if row["type"] != "action"]
        action_rows = [row for row in rows if row["type"] == "action"]
        for count, expected in ((0, initial), (1, after_human)):
            prefix = "\n".join(json.dumps(row, ensure_ascii=False)
                               for row in setup_rows + action_rows[:count]) + "\n"
            self.assertEqual(TTAGame.from_jsonl(prefix).observation(0), expected)


if __name__ == "__main__":
    unittest.main()
