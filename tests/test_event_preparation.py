"""Political event preparation, hidden information and promotion."""

from copy import deepcopy
import json

import pytest

from tta.agents import HumanAgent
from tta.cards.military.age_a import AGE_A_EVENTS
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.military.age_ii import AGE_II_MILITARY_INVENTORY
from tta.cards.military.age_iii import AGE_III_MILITARY_INVENTORY
from tta.cards.civil.age_i_mix import LEADER_POOL as AGE_I_LEADERS
from tta.cards.models import CardInstance, MilitaryKind
from tta.engine.actions import (
    EndTurn, PrepareEvent, SkipPoliticalAction, TakeCard, action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.match import TTAMatch, UndoUnavailable


def event_cards(inventory, count):
    return tuple(card for card, _ in inventory
                 if card.kind in (MilitaryKind.EVENT, MilitaryKind.TERRITORY))[:count]


def choice_free_age_a_events():
    selected = [
        next(card for card in AGE_A_EVENTS if card.id == card_id)
        for card_id in (
            "development_of_settlement", "development_of_agriculture",
            "development_of_science", "development_of_crafts",
        )
    ]
    return tuple(selected + [card for card in AGE_A_EVENTS if card not in selected])


def first_drawn_events():
    event = event_cards(AGE_I_MILITARY_INVENTORY, 1)[0]
    territory = next(card for card, _ in AGE_I_MILITARY_INVENTORY
                     if card.kind == MilitaryKind.TERRITORY)
    tactic = next(card for card, _ in AGE_I_MILITARY_INVENTORY
                  if card.kind == MilitaryKind.TACTIC)
    game = TTAGame(2, age_a_events=choice_free_age_a_events(),
                   age_i_military_cards=(event, territory, tactic),
                   seed=12, _preordered=True)
    game.apply(0, EndTurn())
    game.apply(1, EndTurn())
    game.apply(0, SkipPoliticalAction())
    game.apply(0, EndTurn())
    game.apply(1, SkipPoliticalAction())
    game.apply(1, EndTurn())
    return game


def test_eleanor_placing_event_draws_two_hidden_military_cards():
    event = event_cards(AGE_I_MILITARY_INVENTORY, 1)[0]
    tactic = next(card for card, _ in AGE_I_MILITARY_INVENTORY
                  if card.kind == MilitaryKind.TACTIC)
    game = TTAGame(
        2, age_a_events=choice_free_age_a_events(),
        age_i_military_cards=(event, event, tactic, tactic, tactic, tactic),
        seed=14, _preordered=True,
    )
    game.apply(0, EndTurn())
    game.apply(1, EndTurn())
    game.apply(0, SkipPoliticalAction())
    game.apply(0, EndTurn())
    game.apply(1, SkipPoliticalAction())
    game.apply(1, EndTurn())
    eleanor = next(card for card in AGE_I_LEADERS
                   if card.id == "eleanor_of_aquitaine")
    game.cards["test-eleanor"] = CardInstance("test-eleanor", eleanor)
    game.players[0].leader = "test-eleanor"
    game.players[0].leader_card_id = eleanor.id
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, PrepareEvent))
    hand_before = tuple(game.players[0].military_hand)
    deck_before = tuple(game.military_decks[1])
    game.apply(0, action)
    assert game.players[0].military_hand == [
        *(key for key in hand_before if key != action.instance_id),
        *deck_before[:2],
    ]
    assert game.military_decks[1] == []
    assert game.action_history[-1]["eleanor_draw_count"] == 2
    assert "埃莉诺摸2张军事牌" in game.observation(None)["action_log"][-1]["label"]
    other_view = game.observation(1)
    assert other_view["players"][0]["military_hand"] is None
    assert all(key not in json.dumps(other_view) for key in deck_before[:2])


def game_with_joan_peek():
    game = first_drawn_events()
    joan = next(card for card in AGE_I_LEADERS if card.id == "joan_of_arc")
    game.cards["test-joan"] = CardInstance("test-joan", joan)
    game.players[0].leader = "test-joan"
    game.players[0].leader_card_id = "joan_of_arc"
    game._start_political_phase()
    return game


def test_joan_peek_is_private_and_persists_after_skipping_politics():
    game = game_with_joan_peek()
    top = game.public_board.current_events[0]
    view = game.observation(0)
    assert view["joan_peek_card"]["instance_id"] == top
    epoch = view["joan_peek_epoch"]
    assert epoch is not None
    assert game.observation(1)["joan_peek_card"] is None
    assert game.observation(None)["joan_peek_card"] is None
    game.apply(0, SkipPoliticalAction())
    assert game.observation(0)["joan_peek_card"]["instance_id"] == top
    game.apply(0, EndTurn())
    assert game.observation(0)["joan_peek_card"] is None
    game.apply(1, SkipPoliticalAction())
    game.apply(1, EndTurn())
    assert game.observation(0)["joan_peek_epoch"] == epoch + 1
    assert game.observation(0)["joan_peek_card"]["instance_id"] == top


def test_joan_placing_event_reveals_old_top_but_cannot_peek_new_top():
    game = game_with_joan_peek()
    top = game.public_board.current_events[0]
    event = next(action for action in game.legal_actions(0)
                 if isinstance(action, PrepareEvent))
    game.apply(0, event)
    assert game.observation(0)["latest_revealed_event"]["instance_id"] == top
    assert game.observation(0)["joan_peek_card"] is None
    assert game.observation(1)["joan_peek_card"] is None


def test_nostradamus_privately_remembers_opponent_event_after_shuffle():
    game = first_drawn_events()
    leader = next(card for card in AGE_I_LEADERS if card.id == "nostradamus")
    game.cards["test-nostradamus"] = CardInstance("test-nostradamus", leader)
    game.players[1].leader = "test-nostradamus"
    game.players[1].leader_card_id = leader.id
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, PrepareEvent))
    assert game.observation(1)["nostradamus_seen_events"] == []
    game.apply(0, action)
    seen = game.observation(1)["nostradamus_seen_events"]
    assert [(entry["card"]["instance_id"], entry["pile"]) for entry in seen] == [
        (action.instance_id, "future")]
    assert game.observation(0)["nostradamus_seen_events"] == []
    assert game.observation(None)["nostradamus_seen_events"] == []
    unseen_card = next(card for card, _ in AGE_I_MILITARY_INVENTORY
                       if card.kind == MilitaryKind.EVENT
                       and card.id != game._event_card(action.instance_id).id)
    game.military_draw_cards["unseen-future-event"] = unseen_card
    game.public_board.future_events.append("unseen-future-event")
    game.public_board.current_events = []
    game._promote_future_events()
    assert game.observation(1)["nostradamus_seen_events"][0]["pile"] == "current"
    assert "unseen-future-event" not in json.dumps(game.observation(1))
    assert "current_events" not in game.observation(1)
    game.players[1].lose_leader()
    assert game.observation(1)["nostradamus_seen_events"][0]["card"]["instance_id"] == action.instance_id


def test_nostradamus_placement_gains_three_culture_without_remembering_own_card():
    game = first_drawn_events()
    leader = next(card for card in AGE_I_LEADERS if card.id == "nostradamus")
    game.cards["test-nostradamus"] = CardInstance("test-nostradamus", leader)
    game.players[0].leader = "test-nostradamus"
    game.players[0].leader_card_id = leader.id
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, PrepareEvent))
    before = game.players[0].culture
    game.apply(0, action)
    assert game.players[0].culture == before + game._event_card(action.instance_id).age + 3
    assert game.observation(0)["nostradamus_seen_events"] == []
    label = game.observation(1)["action_log"][-1]["label"]
    assert label == "放置事件牌；德玛思额外获得3文化"
    assert game._event_card(action.instance_id).name_en not in label


def test_appointing_joan_after_politics_does_not_grant_a_late_peek():
    game = first_drawn_events()
    game.apply(0, SkipPoliticalAction())
    joan = next(card for card in AGE_I_LEADERS if card.id == "joan_of_arc")
    game.cards["test-joan"] = CardInstance("test-joan", joan)
    game.players[0].leader = "test-joan"
    game.players[0].leader_card_id = "joan_of_arc"
    assert game.observation(0)["joan_peek_card"] is None


def test_prepare_event_is_legal_for_event_and_territory_and_private_until_reveal():
    game = first_drawn_events()
    hand = list(game.players[0].military_hand)
    legal = game.legal_actions(0)
    assert legal == (SkipPoliticalAction(), PrepareEvent(hand[0]), PrepareEvent(hand[1]))
    assert game.legal_actions(1) == ()
    assert action_from_data(action_to_data(PrepareEvent(hand[0]))) == PrepareEvent(hand[0])
    before = deepcopy(game.__dict__)
    with pytest.raises(IllegalAction):
        game.apply(0, PrepareEvent(game.players[1].military_hand[0]))
    assert game.__dict__ == before

    culture_before = game.players[0].culture
    science_before = game.players[0].science
    revealed = game.public_board.current_events[0]
    game.apply(0, PrepareEvent(hand[0]))
    assert game.phase == 'civil_action'
    assert game.players[0].culture == culture_before + 1
    assert game.players[0].science == science_before
    assert hand[0] not in game.players[0].military_hand
    assert game.public_board.future_events == [hand[0]]
    assert game.public_board.past_events == [revealed]
    view = game.observation(1)
    assert view['latest_revealed_event']['instance_id'] == revealed
    assert view['past_events'][0]['instance_id'] == revealed
    assert view['future_event_count'] == 1
    assert view['future_events_by_age'] == [{'age': 1, 'count': 1}]
    assert hand[0] not in json.dumps(view)
    assert PrepareEvent(hand[1]) not in game.legal_actions(0)
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


@pytest.mark.parametrize('kind', [MilitaryKind.EVENT, MilitaryKind.TERRITORY])
def test_both_event_kinds_prepare_without_printed_effect(kind):
    game = first_drawn_events()
    instance_id = next(key for key in game.players[0].military_hand
                       if game.military_draw_cards[key].kind == kind)
    before = (game.players[0].food, game.players[0].ore, game.players[0].science)
    game.apply(0, PrepareEvent(instance_id))
    assert (game.players[0].food, game.players[0].ore, game.players[0].science) == before
    assert game.public_board.future_events == [instance_id]


def test_last_current_event_promotes_future_and_records_shuffle_for_replay():
    deck = event_cards(AGE_I_MILITARY_INVENTORY, 8)
    game = TTAGame(2, age_a_events=choice_free_age_a_events(),
                   age_i_military_cards=deck, seed=31, _preordered=True)
    game.apply(0, EndTurn())
    game.apply(1, EndTurn())
    game.apply(0, SkipPoliticalAction())
    game.apply(0, EndTurn())
    game.apply(1, SkipPoliticalAction())
    game.apply(1, EndTurn())
    assert game.observation(None)["current_event_origin_snapshot"] == [
        {"source": "opening", "player_id": None, "age": 0, "count": 4}]
    prepared = []
    for _ in range(4):
        player_id = game.current_player
        selected = next(action for action in game.legal_actions(player_id)
                        if isinstance(action, PrepareEvent))
        prepared.append(selected.instance_id)
        game.apply(player_id, selected)
        if len(prepared) < 4:
            sources = game.observation(None)["future_event_origins_by_age"]
            assert sum(item["count"] for item in sources) == len(prepared)
            assert all(item["source"] == "player" and item["age"] == 1
                       for item in sources)
            game.apply(player_id, EndTurn())
    assert game.public_board.future_events == []
    assert len(game.public_board.past_events) == 4
    assert set(game.public_board.current_events) == set(prepared)
    public_view = game.observation(None)
    assert public_view["current_event_origin_snapshot"] == [
        {"source": "player", "player_id": 0, "age": 1, "count": 2},
        {"source": "player", "player_id": 1, "age": 1, "count": 2},
    ]
    assert public_view["current_event_revealed_since_shuffle"] == 0
    assert public_view["future_event_origins_by_age"] == []
    assert game.random_results['event_promotion_0'] == game.public_board.current_events
    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.action_history == game.action_history
    game.public_board.past_events.append(game.public_board.current_events.pop(0))
    later_view = game.observation(None)
    assert later_view["current_event_origin_snapshot"] == public_view["current_event_origin_snapshot"]
    assert later_view["current_event_revealed_since_shuffle"] == 1


def test_event_promotion_keeps_lower_age_above_higher_age():
    game = TTAGame(2, age_i_military_cards=event_cards(AGE_I_MILITARY_INVENTORY, 1),
                   age_ii_military_cards=event_cards(AGE_II_MILITARY_INVENTORY, 1),
                   age_iii_military_cards=event_cards(AGE_III_MILITARY_INVENTORY, 1),
                   seed=17)
    mixed = [game.military_decks[3][0], game.military_decks[1][0],
             game.military_decks[2][0]]
    game.public_board.current_events = []
    game.public_board.future_events = mixed
    game._promote_future_events()
    assert [game._event_card(key).age for key in game.public_board.current_events] == [1, 2, 3]
    assert game.public_board.future_events == []


def test_event_reveal_blocks_undo_but_later_civil_actions_can_be_undone():
    match = TTAMatch(first_drawn_events(), [HumanAgent(), HumanAgent()])
    event = next(action for action in match.decision_request().legal_actions
                 if isinstance(action, PrepareEvent))
    revealed = match.game.public_board.current_events[0]
    match.submit_human_action(0, event)
    assert match.game.public_board.past_events[-1] == revealed
    assert not match.can_undo(0)
    with pytest.raises(UndoUnavailable):
        match.undo(0)

    after_reveal = deepcopy(match.game.__dict__)
    take = next(action for action in match.decision_request().legal_actions
                if isinstance(action, TakeCard))
    match.submit_human_action(0, take)
    assert match.can_undo(0)
    match.undo(0)
    assert match.game.__dict__ == after_reveal
    assert not match.can_undo(0)
