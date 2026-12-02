"""Political decision boundary before ordinary action-phase effects."""

from copy import deepcopy
from random import Random

import pytest

from tta.agents import HumanAgent, RandomAgent
from tta.cards.civil.age_a_mix import LEADER_POOL, select_age_a
from tta.engine.actions import (
    EndTurn, SkipPoliticalAction, TakeCard, action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.match import TTAMatch


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_opening_enters_politics_and_only_skip_starts_actions(player_count):
    game = TTAGame(player_count, seed=39)
    while game.phase == "opening":
        game.apply(game.current_player, EndTurn())

    assert game.current_player == game.starting_player
    assert game.phase == "political_action"
    assert not game.action_phase_started
    assert game.legal_actions(game.current_player) == (SkipPoliticalAction(),)
    assert game.legal_actions((game.current_player + 1) % player_count) == ()
    before = deepcopy(game.__dict__)
    for action in (EndTurn(), TakeCard(0)):
        with pytest.raises(IllegalAction):
            game.apply(game.current_player, action)
        assert game.__dict__ == before

    player_id = game.current_player
    before_science = game.players[player_id].science
    game.apply(player_id, SkipPoliticalAction())
    assert game.phase == "civil_action" and game.action_phase_started
    assert game.players[player_id].science == before_science
    assert EndTurn() in game.legal_actions(player_id)
    assert SkipPoliticalAction() not in game.legal_actions(player_id)

    game.apply(player_id, EndTurn())
    assert game.current_player == (player_id + 1) % player_count
    assert game.turn_owner_id == game.current_player
    assert game.phase == "political_action"


def test_skip_action_json_match_undo_and_record_replay():
    assert action_from_data(action_to_data(SkipPoliticalAction())) == SkipPoliticalAction()
    game = TTAGame(2, seed=41)
    for player_id in (0, 1):
        game.apply(player_id, EndTurn())
    match = TTAMatch(game, [HumanAgent(), RandomAgent(seed=4)])
    before = deepcopy(match.game.observation(0))
    assert match.decision_request().legal_actions == (SkipPoliticalAction(),)
    match.submit_human_action(0, SkipPoliticalAction())
    assert match.game.phase == "civil_action" and match.can_undo(0)
    match.undo(0)
    assert match.game.observation(0) == before
    match.submit_human_action(0, SkipPoliticalAction())
    replay = TTAGame.from_jsonl(match.game.to_jsonl())
    assert replay.observation(0) == match.game.observation(0)
    assert replay.action_history == match.game.action_history


def test_action_phase_leader_reward_waits_for_political_skip():
    selected = select_age_a(2, Random(45)).cards
    leader = next(card for card in LEADER_POOL if card.id == "boudica")
    game = TTAGame(2, (leader, *(card for card in selected if card.id != "boudica")),
                   seed=45, _preordered=True)
    while game.phase == "opening":
        game.apply(game.current_player, EndTurn())
    player = game.players[game.current_player]
    boudica = next(key for key, instance in game.cards.items()
                   if instance.card.id == "boudica")
    player.leader = boudica
    player.leader_card_id = "boudica"
    game.players[1].technologies["warriors"].workers = 2
    assert player.temporary_military_resources == 0
    game.apply(game.current_player, SkipPoliticalAction())
    assert player.temporary_military_resources == 2


def test_old_schema_two_record_without_skip_replays():
    game = TTAGame(2, seed=43)
    game.apply(0, EndTurn())
    game.apply(1, EndTurn())
    game.apply(0, SkipPoliticalAction())
    game.apply(0, EndTurn())
    record = game.to_jsonl().splitlines()
    old_record = "\n".join(line for line in record
                           if '"action": "skip_political_action"' not in line) + "\n"
    replay = TTAGame.from_jsonl(old_record)
    assert replay.observation(replay.current_player) == game.observation(game.current_player)
