from phase_helpers import finish_turn, enter_action_phase
"""Turn-relative strength ranks and action-phase leader entry effects."""

from copy import deepcopy
from random import Random

import pytest

from tta.cards.civil.age_a_mix import LEADER_POOL, select_age_a
from tta.engine.actions import (
    Build, BuildMilitaryUnit, ChooseBoudicaReward, EndTurn, PlayLeader, TakeCard,
    action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame


def boudica_game(player_count):
    selected = select_age_a(player_count, Random(163)).cards
    leader = next(card for card in LEADER_POOL if card.id == "boudica")
    game = TTAGame(player_count, (leader, *(card for card in selected if card is not leader)),
                   seed=163, _preordered=True)
    game.apply(0, TakeCard(0))
    for player_id in range(player_count):
        finish_turn(game, player_id)
    game.apply(0, PlayLeader("boudica"))
    return game


def set_strengths(game, values):
    for player, value in zip(game.players, values):
        player.technologies["warriors"].workers = value


def next_own_turn(game):
    for player_id in range(len(game.players)):
        finish_turn(game, player_id)


@pytest.mark.parametrize("active, expected", [
    (0, (1, 0, 2, 3)), (1, (1, 2, 0, 3)),
    (2, (1, 2, 0, 3)), (3, (1, 0, 2, 3)),
])
def test_strength_ranking_matches_user_tie_examples(active, expected):
    game = TTAGame(4)
    set_strengths(game, (5, 6, 5, 3))
    game.current_player = active
    assert game.military_strength_ranking() == expected
    assert game.observation(active)["military_strength_ranking"] == list(expected)


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_equal_strength_prefers_active_player_then_cyclic_seats(player_count):
    game = TTAGame(player_count)
    for active in range(player_count):
        game.current_player = active
        expected = tuple((active + offset) % player_count for offset in range(player_count))
        assert game.military_strength_ranking() == expected
        weakest = expected[-(1 if player_count == 2 else 2):]
        assert tuple(i for i in expected if game.is_among_weakest_civilizations(i)) == weakest


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_boudica_weakest_gets_restricted_resources_once_at_action_phase(player_count):
    game = boudica_game(player_count)
    player = game.players[0]
    assert player.temporary_military_resources == 0  # Appointment is not phase entry.
    set_strengths(game, (0, *([1] * (player_count - 1))))
    next_own_turn(game)
    assert player.temporary_military_resources == 2
    assert not game.boudica_pending_choice
    before = deepcopy(player)
    game._start_action_phase()
    assert player == before  # No double grant on repeated entry.
    player.worker_pool = 1
    player.blue_bank += player.technologies["bronze"].blue_tokens
    player.technologies["bronze"].blue_tokens = 0
    assert not any(isinstance(action, Build) for action in game.legal_actions(0))
    build = next(action for action in game.legal_actions(0) if isinstance(action, BuildMilitaryUnit))
    ore = player.ore
    game.apply(0, build)
    assert player.ore == ore
    assert player.temporary_military_resources == 0


@pytest.mark.parametrize("player_count", [2, 3, 4])
@pytest.mark.parametrize("reward", ["food", "resources", "science"])
def test_boudica_stronger_requires_free_three_way_choice(player_count, reward):
    game = boudica_game(player_count)
    player = game.players[0]
    set_strengths(game, (2, *([1] * (player_count - 1))))
    next_own_turn(game)
    assert game.boudica_pending_choice
    assert game.observation(0)["boudica_pending_choice"]
    actions = game.legal_actions(0)
    assert {action.reward for action in actions} == {"food", "resources", "science"}
    assert all(isinstance(action, ChooseBoudicaReward) for action in actions)
    before = game.observation(0)
    with pytest.raises(IllegalAction):
        finish_turn(game, 0)
    assert game.observation(0) == before
    selected = next(action for action in actions if action.reward == reward)
    assert action_from_data(action_to_data(selected)) == selected
    values = player.food, player.ore, player.science
    white, red = player.available_civil_actions, player.available_military_actions
    game.apply(0, selected)
    assert (player.food, player.ore, player.science) == tuple(
        value + int(kind == reward)
        for value, kind in zip(values, ("food", "resources", "science")))
    assert (player.available_civil_actions, player.available_military_actions) == (white, red)
    assert player.temporary_military_resources == 0
    assert not game.boudica_pending_choice
    assert EndTurn() in game.legal_actions(0)
    before = game.observation(0)
    with pytest.raises(IllegalAction):
        game.apply(0, selected)
    assert game.observation(0) == before


def test_boudica_phase_entry_is_separate_from_turn_refresh_and_checks_latest_strength():
    game = boudica_game(2)
    player = game.players[0]
    set_strengths(game, (2, 1))
    game.action_phase_started = False
    game.phase = "political_action"  # Future political-resolution boundary.
    player.start_leader_turn()
    assert not game.boudica_pending_choice
    assert player.temporary_military_resources == 0
    set_strengths(game, (0, 1))  # Strength changes before action phase begins.
    game._start_action_phase()
    assert player.temporary_military_resources == 2
    assert not game.boudica_pending_choice
    finish_turn(game, 0)
    assert player.temporary_military_resources == 0


def test_boudica_expired_leader_does_not_trigger_on_phase_entry():
    game = boudica_game(2)
    game._resolve_end_of_age(1)
    game.action_phase_started = False
    game._start_action_phase()
    assert game.players[0].leader is None
    assert game.players[0].temporary_military_resources == 0
    assert not game.boudica_pending_choice


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_boudica_natural_choice_replay_has_same_state_and_history(player_count):
    game = boudica_game(player_count)
    next_own_turn(game)  # All equal: active player is strongest among ties.
    assert game.boudica_pending_choice
    replay_pending = TTAGame.from_jsonl(game.to_jsonl())
    assert replay_pending.observation(0) == game.observation(0)
    game.apply(0, ChooseBoudicaReward("science"))
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()


def test_boudica_natural_weakest_resource_grant_replays():
    from tta.engine.actions import DisbandMilitaryUnit
    game = boudica_game(2)
    game.apply(0, DisbandMilitaryUnit("warriors"))
    next_own_turn(game)
    assert game.players[0].temporary_military_resources == 2
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()
