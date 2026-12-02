"""Sealed multiplayer choices for the remaining Age A events."""

import pytest

from tta.cards.military.age_a import AGE_A_EVENTS
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.models import MilitaryKind
from tta.engine.actions import (
    EndTurn, PrepareEvent, SkipPoliticalAction, SubmitEventChoice,
    action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame


def choice_event_game(event_id, player_count=2, *, candidates=()):
    chosen = next(card for card in AGE_A_EVENTS if card.id == event_id)
    candidate_cards = [next(card for card in AGE_A_EVENTS if card.id == card_id)
                       for card_id in candidates]
    rest = [card for card in AGE_A_EVENTS
            if card.id not in {event_id, *candidates}]
    current_fillers = rest[:player_count + 1]
    age_a = (chosen, *current_fillers, *candidate_cards,
             *rest[player_count + 1:])
    draw_card = next(card for card, _ in AGE_I_MILITARY_INVENTORY
                     if card.kind == MilitaryKind.EVENT)
    game = TTAGame(player_count, age_a_events=age_a,
                   age_i_military_cards=(draw_card,) * 24,
                   seed=63, _preordered=True)
    for _ in range(player_count):
        game.apply(game.current_player, EndTurn())
    for _ in range(player_count):
        player_id = game.current_player
        game.apply(player_id, SkipPoliticalAction())
        game.apply(player_id, EndTurn())
    assert game.phase == "political_action"
    return game


def reveal_choice_event(game):
    event = next(action for action in game.legal_actions(game.current_player)
                 if isinstance(action, PrepareEvent))
    game.apply(game.current_player, event)
    assert game.phase == "event_choice"
    return event


def pick(game, player_id, effect_id, choice, technology_id=None):
    return next(action for action in game.legal_actions(player_id)
                if isinstance(action, SubmitEventChoice)
                and action.effect_id == effect_id and action.choice == choice
                and action.technology_id == technology_id)


def test_markets_collects_sealed_choices_then_reveals_and_resolves_together():
    game = choice_event_game("development_of_markets", 3)
    before = [(p.food, p.ore) for p in game.players]
    reveal_choice_event(game)
    assert game.decision_player_ids() == (0, 1, 2)
    assert game.turn_owner_id == 0
    food = pick(game, 2, "development_of_markets", "food")
    assert action_from_data(action_to_data(food)) == food
    game.apply(2, food)
    game.apply(0, pick(game, 0, "development_of_markets", "resources"))
    assert [(p.food, p.ore) for p in game.players] == before
    assert game.decision_player_ids() == (1,)
    assert game.observation(1)["turn_owner_id"] == 0
    pending = game.observation(1)["pending_event"]
    assert pending["submitted_player_ids"] == [0, 2]
    assert "choices" not in pending
    assert game.observation(0)["last_event_choice_result"] is None
    with pytest.raises(IllegalAction):
        game.apply(2, food)

    game.apply(1, pick(game, 1, "development_of_markets", "food"))
    assert game.phase == "civil_action"
    assert game.turn_owner_id == 0
    assert [(p.food, p.ore) for p in game.players] == [
        (before[0][0], before[0][1] + 2),
        (before[1][0] + 2, before[1][1]),
        (before[2][0] + 2, before[2][1]),
    ]
    result = game.observation(0)["last_event_choice_result"]
    assert [row["choice"] for row in result["choices"]] == [
        "resources", "food", "food",
    ]
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


def test_warfare_and_religion_build_for_free_only_after_everyone_submits():
    for event_id, technology_id in (
        ("development_of_warfare", "warriors"),
        ("development_of_religion", "religion"),
    ):
        game = choice_event_game(event_id)
        for player in game.players:
            player.worker_pool = 1
            player.available_civil_actions = 0
            player.available_military_actions = 0
        before = [p.technologies[technology_id].workers for p in game.players]
        reveal_choice_event(game)
        game.apply(0, pick(game, 0, event_id, "build"))
        assert [p.technologies[technology_id].workers for p in game.players] == before
        game.apply(1, pick(game, 1, event_id, "pass"))
        assert game.players[0].technologies[technology_id].workers == before[0] + 1
        assert game.players[0].worker_pool == 0
        assert game.players[0].available_civil_actions == 0
        assert game.players[0].available_military_actions == 0
        assert game.players[1].technologies[technology_id].workers == before[1]


def test_civilization_can_build_without_white_action_and_discount_ore():
    game = choice_event_game("development_of_civilization")
    game.players[0].worker_pool = 1
    game.players[0].available_civil_actions = 0
    reveal_choice_event(game)
    build = pick(game, 0, "development_of_civilization", "build", "agriculture")
    before = game.players[0].technologies["agriculture"].workers
    game.apply(0, build)
    assert game.players[0].technologies["agriculture"].workers == before
    game.apply(1, pick(game, 1, "development_of_civilization", "pass"))
    assert game.players[0].technologies["agriculture"].workers == before + 1
    assert game.players[0].available_civil_actions == 0


def test_planning_reveals_only_three_unused_candidates_and_allows_same_effect():
    game = choice_event_game("development_of_planning", candidates=(
        "development_of_markets", "development_of_crafts",
        "development_of_warfare",
    ))
    before = [p.ore for p in game.players]
    reveal_choice_event(game)
    view = game.observation(0)
    assert [card["id"] for card in view["pending_event"]["candidates"]] == [
        "development_of_markets", "development_of_crafts",
        "development_of_warfare",
    ]
    game.apply(1, pick(game, 1, "development_of_crafts", "apply"))
    assert [p.ore for p in game.players] == before
    assert game.observation(0)["pending_event"]["submitted_player_ids"] == [1]
    assert "choices" not in game.observation(0)["pending_event"]
    game.apply(0, pick(game, 0, "development_of_crafts", "apply"))
    assert [p.ore for p in game.players] == [value + 2 for value in before]
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(1) == game.observation(1)


def test_civilization_can_increase_population_at_one_less_food():
    game = choice_event_game("development_of_civilization")
    player = game.players[0]
    player.available_civil_actions = 0
    before = (player.food, player.yellow_bank, player.worker_pool)
    reveal_choice_event(game)
    game.apply(0, pick(game, 0, "development_of_civilization",
                       "increase_population"))
    assert (player.food, player.yellow_bank, player.worker_pool) == before
    game.apply(1, pick(game, 1, "development_of_civilization", "pass"))
    assert player.food == before[0] - 1
    assert player.yellow_bank == before[1] - 1
    assert player.worker_pool == before[2] + 1
    assert player.available_civil_actions == 0


def test_civilization_can_research_at_one_less_science_without_white_action():
    game = choice_event_game("development_of_civilization")
    player = game.players[0]
    card_instance = next(
        key for key, state in game.cards.items()
        if state.card.id == "theology"
    )
    player.civil_hand.append(card_instance)
    player.available_civil_actions = 0
    science_before = player.science
    reveal_choice_event(game)
    research = pick(game, 0, "development_of_civilization",
                    "develop_technology", "theology")
    game.apply(0, research)
    assert "theology" not in player.technologies
    game.apply(1, pick(game, 1, "development_of_civilization", "pass"))
    assert "theology" in player.technologies
    assert card_instance not in player.civil_hand
    assert player.science == science_before - 1
    assert player.available_civil_actions == 0


@pytest.mark.parametrize("event_id,candidates", [
    ("development_of_civilization", ()),
    ("development_of_planning", (
        "development_of_civilization", "development_of_science",
        "development_of_crafts",
    )),
])
def test_civilization_revolution_discounts_science_but_spends_all_whites(
    event_id, candidates,
):
    game = choice_event_game(event_id, candidates=candidates)
    player = game.players[1]
    card_instance = next(
        key for key, state in game.cards.items()
        if state.card.id == "monarchy"
    )
    player.civil_hand.append(card_instance)
    player.science = 1  # Monarchy revolution normally costs 2 science.
    before_whites = player.base_civil_actions
    assert player.available_civil_actions == before_whites
    reveal_choice_event(game)
    revolution = pick(
        game, 1, "development_of_civilization",
        "declare_revolution", "monarchy",
    )
    assert action_from_data(action_to_data(revolution)) == revolution
    game.apply(1, revolution)
    assert player.government.id == "despotism"
    game.apply(0, pick(game, 0, "development_of_civilization", "pass"))
    assert player.government.id == "monarchy"
    assert player.science == 0
    assert player.available_civil_actions == 0
    assert card_instance not in player.civil_hand
    assert game.phase == "civil_action"

    game.apply(0, EndTurn())
    assert game.current_player == 1
    assert player.available_civil_actions == 0
    game.apply(1, SkipPoliticalAction())
    assert game.phase == "civil_action"
    assert player.available_civil_actions == 0
    game.apply(1, EndTurn())
    assert player.available_civil_actions == player.base_civil_actions


def test_civilization_peaceful_government_change_uses_discount_and_no_white():
    game = choice_event_game("development_of_civilization")
    player = game.players[1]
    card_instance = next(
        key for key, state in game.cards.items()
        if state.card.id == "monarchy"
    )
    player.civil_hand.append(card_instance)
    player.science = 7  # Monarchy peaceful development normally costs 8.
    player.available_civil_actions = 0
    reveal_choice_event(game)
    assert not any(
        isinstance(action, SubmitEventChoice)
        and action.choice == "declare_revolution"
        and action.technology_id == "monarchy"
        for action in game.legal_actions(1)
    )
    peaceful = pick(
        game, 1, "development_of_civilization",
        "develop_technology", "monarchy",
    )
    game.apply(1, peaceful)
    game.apply(0, pick(game, 0, "development_of_civilization", "pass"))
    assert player.government.id == "monarchy"
    assert player.science == 0
    assert player.available_civil_actions == 1  # New government grants one extra white.
