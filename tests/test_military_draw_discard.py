"""Military draw/discard turn slice, without political card play."""

from copy import deepcopy
import json

import pytest

from tta.agents import HumanAgent, RandomAgent
from tta.cards.civil.opening import BASE_OPENING_DEMO
from tta.cards.civil.age_i_mix import LEADER_POOL as AGE_I_LEADERS
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.models import CardInstance
from tta.engine.actions import (
    DiscardMilitaryCard, EndTurn, PlayActionCard, SkipPoliticalAction,
    TakeCard, action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.match import TTAMatch


@pytest.mark.parametrize("player_count,counts", [
    (2, (48, 52, 47)), (3, (51, 56, 51)), (4, (51, 56, 51)),
])
def test_age_decks_are_real_and_age_a_has_no_draw_deck(player_count, counts):
    game = TTAGame(player_count, seed=19)
    assert game.observation(0)["military_deck_count"] is None
    assert tuple(len(game.military_decks[age]) for age in (1, 2, 3)) == counts
    if player_count == 2:
        assert all(card.kind.value != "treaty"
                   for card in game.military_draw_cards.values())
    assert not any("military_decks" in key for key in game.observation(0))
    for _ in range(player_count):
        game.apply(game.current_player, EndTurn())
    assert game.current_age == 1
    assert game.observation(game.current_player)["military_deck_count"] == counts[0]


def test_patriotism_draws_three_then_discards_before_production_and_replays():
    patriotism = next(card for card in BASE_OPENING_DEMO if card.id == "patriotism")
    opening = (patriotism, *(card for card in BASE_OPENING_DEMO if card is not patriotism))
    game = TTAGame(2, opening, seed=23, _preordered=True)
    game.apply(0, TakeCard(0))
    game.apply(0, EndTurn())
    game.apply(1, EndTurn())
    game.apply(0, SkipPoliticalAction())
    game.apply(0, PlayActionCard("patriotism"))
    assert game.players[0].available_military_actions == 3
    assert game.players[0].military_hand_limit == 2
    game.apply(0, EndTurn())
    assert len(game.players[0].military_hand) == 3
    assert game.players[0].temporary_military_actions == 0
    assert len(game.military_decks[1]) == 45

    other_view = game.observation(1)
    assert other_view["players"][0]["military_hand"] is None
    assert other_view["players"][0]["military_hand_count"] == 3
    assert game.players[0].military_hand[0] not in json.dumps(other_view)
    own_cards = game.observation(0)["players"][0]["military_hand"]
    assert len(own_cards) == 3 and all(card["name_zh"] for card in own_cards)

    game.apply(1, SkipPoliticalAction())
    game.apply(1, EndTurn())
    game.apply(0, SkipPoliticalAction())
    science_before = game.players[0].science
    game.apply(0, EndTurn())
    assert game.phase == "military_discard"
    assert game.players[0].science == science_before
    assert len(game.military_decks[1]) == 43
    legal = game.legal_actions(0)
    assert len(legal) == 3
    assert all(isinstance(action, DiscardMilitaryCard) for action in legal)
    assert action_from_data(action_to_data(legal[0])) == legal[0]
    before = deepcopy(game.__dict__)
    with pytest.raises(IllegalAction):
        game.apply(0, DiscardMilitaryCard("not-in-hand"))
    assert game.__dict__ == before

    discarded = legal[0].instance_id
    game.apply(0, legal[0])
    assert discarded in game.discarded_military
    discarded_card = game.military_draw_cards[discarded]
    assert f"{discarded_card.age}:{discarded_card.id}" not in (
        game.observation(1)["discarded_military_counts"])
    assert game.players[0].science == science_before + game.players[0].base_science_production
    assert len(game.players[0].military_hand) == 4  # Keep 2, then draw 2.
    assert len(game.military_decks[1]) == 41
    assert game.phase == "political_action"
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.observation(1) == game.observation(1)
    assert replay.action_history == game.action_history


def test_eleanor_scores_each_mandatory_end_turn_discard_without_revealing_cards():
    game = TTAGame(2, seed=29)
    game.apply(0, EndTurn())
    game.apply(1, EndTurn())
    eleanor = next(card for card in AGE_I_LEADERS
                   if card.id == "eleanor_of_aquitaine")
    game.cards["test-eleanor"] = CardInstance("test-eleanor", eleanor)
    player = game.players[0]
    player.leader = "test-eleanor"
    player.leader_card_id = eleanor.id
    player.military_hand.extend(game.military_decks[1][:4])
    del game.military_decks[1][:4]
    game.apply(0, SkipPoliticalAction())
    game.apply(0, EndTurn())
    assert game.phase == "military_discard"
    before = player.culture
    for expected_gain in (1, 2):
        discard = game.legal_actions(0)[0]
        game.apply(0, discard)
        assert player.culture == before + expected_gain
        assert game.action_history[-1]["eleanor_culture_gain"] == 1
    assert game.phase == "political_action"
    assert "埃莉诺获得1文化" in game.observation(1)["action_log"][-2]["label"]
    assert game.observation(1)["players"][0]["military_hand"] is None


def test_age_iv_has_no_military_draw_deck():
    game = TTAGame(2, seed=31)
    for _ in range(2):
        game.apply(game.current_player, EndTurn())
    game.current_age = 4
    game.apply(0, SkipPoliticalAction())
    game.apply(0, EndTurn())
    assert game.players[0].military_hand == []
    assert game.observation(0)["military_deck_count"] is None


def test_current_age_discard_refills_deck_and_records_order():
    patriotism = next(card for card in BASE_OPENING_DEMO if card.id == "patriotism")
    opening = (patriotism, *(card for card in BASE_OPENING_DEMO if card is not patriotism))
    small_deck = tuple(card for card, count in AGE_I_MILITARY_INVENTORY
                       for _ in range(count))[:5]
    game = TTAGame(2, opening, age_i_military_cards=small_deck,
                   seed=37, _preordered=True)
    game.apply(0, TakeCard(0))
    game.apply(0, EndTurn())
    game.apply(1, EndTurn())
    game.apply(0, SkipPoliticalAction())
    game.apply(0, PlayActionCard("patriotism"))
    game.apply(0, EndTurn())
    game.apply(1, SkipPoliticalAction())
    game.apply(1, EndTurn())
    assert game.military_decks[1] == []
    game.apply(0, SkipPoliticalAction())
    game.apply(0, EndTurn())
    discarded = game.legal_actions(0)[0].instance_id
    game.apply(0, DiscardMilitaryCard(discarded))
    assert game.random_results["military_refill_0"] == [discarded]
    assert discarded in game.players[0].military_hand
    assert discarded not in game.discarded_military
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


def test_previous_age_military_hand_is_retired_at_age_boundary():
    game = TTAGame(2, seed=41)
    old_card = game.military_decks[1].pop()
    game.players[0].military_hand.append(old_card)
    game._resolve_end_of_age(2)
    assert old_card not in game.players[0].military_hand
    assert old_card in game.retired_military
    assert old_card not in game.discarded_military


def test_discard_uses_human_validation_undo_and_random_legal_choice():
    game = TTAGame(2, seed=43)
    game.apply(0, EndTurn())
    game.apply(1, EndTurn())
    player = game.players[0]
    player.military_hand.extend(game.military_decks[1][:4])
    del game.military_decks[1][:4]
    game.apply(0, SkipPoliticalAction())
    game.apply(0, EndTurn())
    assert game.phase == "military_discard"
    match = TTAMatch(game, [HumanAgent(), RandomAgent(seed=3)])
    before = deepcopy(match.game.observation(0))
    with pytest.raises(IllegalAction):
        match.submit_human_action(0, DiscardMilitaryCard("not-in-hand"))
    assert match.game.observation(0) == before
    match.submit_human_action(0, match.decision_request().legal_actions[0])
    assert match.can_undo(0)
    match.undo(0)
    assert match.game.observation(0) == before

    ai_match = TTAMatch(match.game, [RandomAgent(seed=5), HumanAgent()])
    chosen = ai_match.step()
    assert isinstance(chosen, DiscardMilitaryCard)
    assert len(ai_match.game.players[0].military_hand) == 3


def test_pre_military_schema_two_archive_keeps_no_draw_behavior():
    game = TTAGame(2, seed=47)
    game.apply(0, EndTurn())
    game.apply(1, EndTurn())
    game.apply(0, SkipPoliticalAction())
    game.apply(0, EndTurn())
    rows = [json.loads(line) for line in game.to_jsonl().splitlines()]
    for age in (1, 2, 3):
        rows[0].pop(f"age_{age}_military_order")
    old_archive = "\n".join(json.dumps(row) for row in rows) + "\n"
    replay = TTAGame.from_jsonl(old_archive)
    assert replay.players[0].military_hand == []
    assert replay.observation(0)["military_deck_count"] is None
    assert "age_1_military_order" not in replay.to_jsonl()
