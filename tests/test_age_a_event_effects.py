"""Choice-free Age A events resolve as part of the public reveal."""

import pytest

from tta.cards.civil.age_i_technologies import IRON, IRRIGATION
from tta.cards.military.age_a import AGE_A_EVENTS
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.models import MilitaryKind
from tta.engine.actions import EndTurn, PrepareEvent, SkipPoliticalAction
from tta.engine.game import TTAGame
from tta.engine.player_board import TechnologyState


def event_game(event_id, player_count=2):
    chosen = next(card for card in AGE_A_EVENTS if card.id == event_id)
    age_a = (chosen, *(card for card in AGE_A_EVENTS if card.id != event_id))
    draw_card = next(card for card, _ in AGE_I_MILITARY_INVENTORY
                     if card.kind == MilitaryKind.EVENT)
    game = TTAGame(
        player_count, age_a_events=age_a,
        age_i_military_cards=(draw_card,) * 24,
        seed=63, _preordered=True,
    )
    for _ in range(player_count):
        game.apply(game.current_player, EndTurn())
    for _ in range(player_count):
        player_id = game.current_player
        game.apply(player_id, SkipPoliticalAction())
        game.apply(player_id, EndTurn())
    assert game.current_player == 0 and game.phase == "political_action"
    assert game.public_board.current_events[0] == f"military-a-{event_id}"
    return game


def reveal(game):
    action = next(action for action in game.legal_actions(game.current_player)
                  if isinstance(action, PrepareEvent))
    game.apply(game.current_player, action)
    assert game.phase == "civil_action"
    return action


@pytest.mark.parametrize("event_id,attribute,amount", [
    ("development_of_agriculture", "food", 2),
    ("development_of_science", "science", 2),
    ("development_of_crafts", "ore", 2),
])
@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_all_players_gain_printed_reward(event_id, attribute, amount, player_count):
    game = event_game(event_id, player_count)
    before = [getattr(player, attribute) for player in game.players]
    reveal(game)
    assert [getattr(player, attribute) for player in game.players] == [
        value + amount for value in before
    ]
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


def test_trade_routes_gives_science_then_food_and_resources():
    game = event_game("development_of_trade_routes", 3)
    before = [(p.science, p.food, p.ore, p.blue_bank) for p in game.players]
    reveal(game)
    for player, (science, food, ore, blue) in zip(game.players, before):
        assert (player.science, player.food, player.ore) == (
            science + 1, food + 1, ore + 1,
        )
        assert player.blue_bank == blue - 2


@pytest.mark.parametrize("event_id,technology", [
    ("development_of_agriculture", IRRIGATION),
    ("development_of_crafts", IRON),
])
def test_event_gain_prefers_fewer_blue_tokens_even_if_plans_are_reordered(
    event_id, technology, monkeypatch,
):
    game = event_game(event_id)
    player = game.players[1]
    player.technologies[technology.id] = TechnologyState(technology)
    blue_before = player.blue_bank
    upgraded_before = player.technologies[technology.id].blue_tokens
    original_plans = player.gain_plans
    plans = original_plans(technology.kind, 2)
    existing = sum(state.blue_tokens for state in player.technologies.values()
                   if state.card.kind == technology.kind)
    assert {sum(count for _, count in plan.final_tokens) - existing
            for plan in plans} == {1, 2}
    monkeypatch.setattr(
        player, "gain_plans",
        lambda kind, amount: tuple(reversed(original_plans(kind, amount))),
    )

    reveal(game)

    assert player.blue_bank == blue_before - 1
    assert player.technologies[technology.id].blue_tokens == upgraded_before + 1


def test_gains_use_available_blue_tokens_and_do_not_overdraw():
    game = event_game("development_of_trade_routes")
    player = game.players[1]
    player.blue_bank = 1
    before = player.science, player.food, player.ore
    reveal(game)
    assert (player.science, player.food, player.ore) == (
        before[0] + 1, before[1] + 1, before[2],
    )
    assert player.blue_bank == 0


def test_settlement_is_free_and_skips_empty_yellow_bank():
    game = event_game("development_of_settlement", 3)
    game.players[2].yellow_bank = 0
    before = [(p.yellow_bank, p.worker_pool, p.food,
               p.available_civil_actions) for p in game.players]
    reveal(game)
    for index, player in enumerate(game.players):
        yellow, pool, food, white = before[index]
        delta = int(yellow > 0)
        assert (player.yellow_bank, player.worker_pool) == (
            yellow - delta, pool + delta,
        )
        assert (player.food, player.available_civil_actions) == (food, white)


def test_politics_draws_three_each_even_above_hand_limit_and_hides_opponents():
    game = event_game("development_of_politics", 4)
    before = [len(p.military_hand) for p in game.players]
    reveal(game)
    assert [len(p.military_hand) for p in game.players] == [
        count + 3 - int(index == 0) for index, count in enumerate(before)
    ]
    assert all(len(p.military_hand) > p.military_hand_limit for p in game.players)
    view = game.observation(0)
    assert view["players"][1]["military_hand"] is None
    assert view["players"][1]["military_hand_count"] == before[1] + 3
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == view


def test_politics_draws_nothing_in_age_iv():
    game = event_game("development_of_politics")
    game.current_age = 4
    before = [len(p.military_hand) for p in game.players]
    reveal(game)
    assert [len(p.military_hand) for p in game.players] == [
        count - int(index == 0) for index, count in enumerate(before)
    ]


def test_choice_age_a_event_waits_for_every_player_before_resolution():
    game = event_game("development_of_warfare")
    before = [p.base_strength for p in game.players]
    action = next(action for action in game.legal_actions(game.current_player)
                  if isinstance(action, PrepareEvent))
    game.apply(game.current_player, action)
    assert [p.base_strength for p in game.players] == before
    assert game.phase == "event_choice"
    assert game.decision_player_ids() == (0, 1)
