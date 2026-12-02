"""Age A leaders that act during politics or change public military cards."""

from random import Random

import pytest

from phase_helpers import finish_turn
from tta.agents import HumanAgent
from tta.cards.civil.age_a_mix import LEADER_POOL, select_age_a
from tta.cards.models import MilitaryKind
from tta.engine.actions import (EndTurn, PlayLeader, PrepareEvent,
                                RemoveAlexander, SkipPoliticalAction, TakeCard,
                                action_from_data, action_to_data)
from tta.engine.game import IllegalAction, TTAGame
from tta.match import TTAMatch


def leader_game(leader_id: str) -> TTAGame:
    selected = select_age_a(2, Random(719)).cards
    leader = next(card for card in LEADER_POOL if card.id == leader_id)
    opening = (leader, *(card for card in selected if card.id != leader_id))
    game = TTAGame(2, opening, seed=719, _preordered=True)
    game.apply(0, TakeCard(0))
    finish_turn(game, 0)
    finish_turn(game, 1)
    game.apply(0, PlayLeader(leader_id))
    finish_turn(game, 0)
    game.apply(1, EndTurn())
    assert game.phase == "political_action" and game.current_player == 0
    return game


def take_military(game: TTAGame, kind: MilitaryKind) -> str:
    key = next(key for key in game.military_decks[1]
               if game.military_draw_cards[key].kind == kind)
    game.military_decks[1].remove(key)
    game.players[0].military_hand.append(key)
    return key


def reveal_simple_age_a_event(game: TTAGame) -> None:
    key = next(key for key, card in game.military_cards.items()
               if card.id == "development_of_agriculture")
    game.public_board.current_events = [key]


def test_alexander_political_action_is_atomic_undoable_and_replays():
    match = TTAMatch(leader_game("alexander"), [HumanAgent(), HumanAgent()])
    game = match.game
    player = game.players[0]
    before_bank = player.yellow_bank
    action = RemoveAlexander()
    assert action in game.legal_actions(0)
    assert action_from_data(action_to_data(action)) == action
    match.submit_human_action(0, action)
    assert game.phase == "civil_action"
    assert player.leader is None and player.yellow_bank == before_bank + 1
    assert match.can_undo(0)
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)

    match.undo(0)
    assert match.game.players[0].leader_card_id == "alexander"
    assert match.game.players[0].yellow_bank == before_bank
    assert match.game.phase == "political_action"
    match.submit_human_action(0, SkipPoliticalAction())
    with pytest.raises(IllegalAction):
        match.game.apply(0, action)


def test_caesar_gets_second_political_action_and_skip_ends_it():
    game = leader_game("julius_caesar")
    event = take_military(game, MilitaryKind.EVENT)
    reveal_simple_age_a_event(game)
    assert PrepareEvent(event) in game.legal_actions(0)
    game.apply(0, PrepareEvent(event))
    assert game.political_actions_used == 1
    assert game.phase == "political_action"
    assert SkipPoliticalAction() in game.legal_actions(0)
    game.apply(0, SkipPoliticalAction())
    assert game.phase == "civil_action"
    assert game.political_actions_used == 2


def test_caesar_can_prepare_two_events_but_not_a_third():
    game = leader_game("julius_caesar")
    events = []
    for card_id in ("new_deposits", "good_harvest"):
        key = next(key for key in game.military_decks[1]
                   if game.military_draw_cards[key].id == card_id)
        game.military_decks[1].remove(key)
        game.players[0].military_hand.append(key)
        events.append(key)
    reveal_simple_age_a_event(game)
    game.apply(0, PrepareEvent(events[0]))
    assert game.phase == "political_action"
    game.apply(0, PrepareEvent(events[1]))
    assert game.political_actions_used == 2
    assert game.phase == "civil_action"
    assert not any(isinstance(action, PrepareEvent) for action in game.legal_actions(0))


def test_confucius_can_prepare_non_event_and_it_reveals_original_face():
    game = leader_game("confucius")
    bonus = take_military(game, MilitaryKind.BONUS)
    reveal_simple_age_a_event(game)
    before = game.players[0].science
    assert PrepareEvent(bonus) in game.legal_actions(0)
    game.apply(0, PrepareEvent(bonus))
    assert game.players[0].science == before + 1
    assert bonus in game.public_board.current_events

    event = take_military(game, MilitaryKind.EVENT)
    game.phase = "political_action"
    game.political_actions_used = 0
    science_before = [player.science for player in game.players]
    game.apply(0, PrepareEvent(event))
    assert [player.science - amount for player, amount in zip(game.players, science_before)] == [2, 1]
    latest = game.observation(0)["latest_revealed_event"]
    assert latest["instance_id"] == bonus
    assert latest["kind"] == MilitaryKind.BONUS.value
    assert game.observation(0)["action_log"][-2]["label"].endswith(
        latest["name_zh"] or latest["name_en"])


def test_sun_tzu_legacy_bonus_stays_on_tactic_after_leader_leaves():
    game = leader_game("sun_tzu")
    tactic = next(key for key, card in game.military_draw_cards.items()
                  if card.kind == MilitaryKind.TACTIC)
    game.current_tactics[0] = tactic
    before = game.military_strength(0)
    game._mark_sun_tzu_legacy(0)
    game.players[0].lose_leader()
    assert game.military_strength(0) == before
    assert game.observation(0)["players"][0]["current_tactic_instance_id"] == tactic
    game.current_tactics[1] = tactic
    assert game.military_strength(1) == game.players[1].base_strength + 1 + (
        game.military_strength(0) - game.players[0].base_strength - 1)
