"""First group of Age I events through the normal political reveal."""

import pytest

from tta.cards.military.age_a import AGE_A_EVENTS
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.civil.age_ii_technologies import COAL
from tta.cards.civil.age_i_technologies import IRON, IRRIGATION
from tta.engine.actions import (
    DiscardMilitaryCard, EndTurn, PrepareEvent, SkipPoliticalAction,
    SubmitEventChoice, action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.engine.player_board import TechnologyState
from tta.cards.models import TechnologyKind


def event_card(card_id):
    return next(card for card, _ in AGE_I_MILITARY_INVENTORY
                if card.id == card_id)


def game_ready_to_reveal(card_id, player_count=2, starting_player=0):
    game = TTAGame(
        player_count,
        age_i_military_cards=(event_card(card_id),) * 32,
        starting_player=starting_player,
        seed=19,
        _preordered=True,
    )
    for _ in range(player_count):
        game.apply(game.current_player, EndTurn())
    for _ in range(player_count):
        actor = game.current_player
        game.apply(actor, SkipPoliticalAction())
        game.apply(actor, EndTurn())
    assert game.current_player == starting_player
    assert game.phase == "political_action"
    assert game.players[starting_player].military_hand

    revealed = game.military_decks[1].pop(0)
    game.public_board.current_events.insert(0, revealed)
    return game


def reveal(game):
    actor = game.current_player
    action = next(action for action in game.legal_actions(actor)
                  if isinstance(action, PrepareEvent))
    game.apply(actor, action)
    assert game.phase == "civil_action"
    assert game.public_board.past_events[-1] in game.military_draw_cards
    return actor


@pytest.mark.parametrize("card_id,field,rate_field", [
    ("scientific_breakthrough", "science", "science_production"),
    ("cultural_influence", "culture", "culture_production"),
])
def test_production_rating_events_use_full_current_rating(card_id, field, rate_field):
    game = game_ready_to_reveal(card_id, 3)
    before = [getattr(player, field) for player in game.players]
    rates = [game._production_strength_values(player)[rate_field]
             for player in game.players]
    actor = reveal(game)
    assert [getattr(player, field) for player in game.players] == [
        value + rate + (int(index == actor) if field == "culture" else 0)
        for index, (value, rate) in enumerate(zip(before, rates))
    ]


@pytest.mark.parametrize("science,expected", [
    (0, 0), (4, 4), (5, 4), (6, 5), (9, 6),
])
def test_dark_ages_loses_half_of_surplus_rounded_up(science, expected):
    game = game_ready_to_reveal("dark_ages")
    game.players[1].science = science
    reveal(game)
    assert game.players[1].science == expected


def test_rats_remove_only_stored_food_and_return_boxes_to_bank():
    game = game_ready_to_reveal("rats", 3)
    before = [
        (player.food, player.ore, player.blue_bank,
         sum(state.blue_tokens for state in player.technologies.values()
             if state.card.kind == TechnologyKind.FARM))
        for player in game.players
    ]
    reveal(game)
    for player, (food, ore, bank, food_boxes) in zip(game.players, before):
        assert food >= 0
        assert player.food == 0
        assert player.ore == ore
        assert player.blue_bank == bank + food_boxes
        assert all(state.blue_tokens == 0
                   for state in player.technologies.values()
                   if state.card.kind == TechnologyKind.FARM)


@pytest.mark.parametrize("player_count,starting_player", [(2, 1), (3, 1), (4, 2)])
def test_crusades_rank_ties_from_revealer_and_cap_culture_loss(
    player_count, starting_player,
):
    game = game_ready_to_reveal("crusades", player_count, starting_player)
    for player in game.players:
        player.culture = 2
    rank = game.military_strength_ranking(current_player=starting_player)
    assert rank[0] == starting_player
    strongest, weakest = rank[0], rank[-1]
    reveal(game)
    assert game.players[strongest].culture == 7  # +1 for preparing the Age I card, +4 event
    assert game.players[weakest].culture == 0
    assert all(player.culture == 2 for player in game.players
               if player.player_id not in {strongest, weakest})


def test_crusades_uses_nostradamus_only_for_weakest_comparison():
    game = game_ready_to_reveal("crusades")
    game.players[0].technologies["warriors"].workers = 3
    game.players[1].leader = "active-nostradamus"
    game.players[1].leader_card_id = "nostradamus"
    game.players[0].culture = 6
    game.players[1].culture = 6
    assert game.event_strength_ranking(0) == (0, 1)
    assert game.event_strength_ranking(0, weakest_context=True) == (1, 0)
    reveal(game)
    # Player 0 is both the strongest and the weakest for the card's two comparisons.
    assert [player.culture for player in game.players] == [7, 6]


def test_real_event_promotion_reveals_age_i_effect_and_replays():
    age_a = tuple(next(card for card in AGE_A_EVENTS if card.id == card_id)
                  for card_id in (
                      "development_of_science", "development_of_agriculture",
                      "development_of_crafts", "development_of_settlement",
                  ))
    game = TTAGame(
        2, age_a_events=age_a,
        age_i_military_cards=(event_card("scientific_breakthrough"),) * 32,
        seed=24, _preordered=True,
    )
    for _ in range(2):
        game.apply(game.current_player, EndTurn())

    while len(game.public_board.past_events) < 4:
        actor = game.current_player
        if game.phase == "political_action":
            prepare = next(
                (action for action in game.legal_actions(actor)
                 if isinstance(action, PrepareEvent)), None
            )
            game.apply(actor, prepare if prepare else SkipPoliticalAction())
        elif game.phase == "civil_action":
            game.apply(actor, EndTurn())
        elif game.phase == "military_discard":
            discard = next(action for action in game.legal_actions(actor)
                           if isinstance(action, DiscardMilitaryCard))
            game.apply(actor, discard)
        else:
            raise AssertionError(game.phase)

    assert game.public_board.current_events
    assert game._event_card(game.public_board.current_events[0]).id == "scientific_breakthrough"
    while game.phase != "political_action":
        actor = game.current_player
        if game.phase == "civil_action":
            game.apply(actor, EndTurn())
        elif game.phase == "military_discard":
            game.apply(actor, game.legal_actions(actor)[0])
        else:
            raise AssertionError(game.phase)
    actor = game.current_player
    before = [player.science for player in game.players]
    rates = [game._production_strength_values(player)["science_production"]
             for player in game.players]
    game.apply(actor, next(action for action in game.legal_actions(actor)
                           if isinstance(action, PrepareEvent)))
    assert [player.science for player in game.players] == [
        value + rate for value, rate in zip(before, rates)
    ]
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


def prepare_rank_event(game):
    actor = game.current_player
    action = next(action for action in game.legal_actions(actor)
                  if isinstance(action, PrepareEvent))
    game.apply(actor, action)
    return actor


def event_choice(game, player_id, choice, *, technology_id=None,
                 food_amount=None):
    return next(
        action for action in game.legal_actions(player_id)
        if isinstance(action, SubmitEventChoice)
        and action.choice == choice
        and action.technology_id == technology_id
        and action.food_amount == food_amount
    )


def test_barbarians_only_hurts_culture_leader_among_weakest():
    game = game_ready_to_reveal("barbarians", 3)
    game.players[1].culture = 10
    before = [(p.worker_pool, p.yellow_bank) for p in game.players]
    prepare_rank_event(game)
    assert game.phase == "civil_action"
    assert game.players[1].worker_pool == before[1][0] - 1
    assert game.players[1].yellow_bank == before[1][1] + 1
    assert [(p.worker_pool, p.yellow_bank) for p in (game.players[0], game.players[2])] == [
        before[0], before[2],
    ]

    safe = game_ready_to_reveal("barbarians", 3)
    safe.players[0].culture = 10
    before = [(p.worker_pool, p.yellow_bank) for p in safe.players]
    prepare_rank_event(safe)
    assert [(p.worker_pool, p.yellow_bank) for p in safe.players] == before


def test_reign_of_terror_asks_which_worker_when_pool_is_empty():
    game = game_ready_to_reveal("reign_of_terror")
    victim = game.players[1]
    victim.worker_pool = 0
    before = (victim.technologies["warriors"].workers, victim.yellow_bank)
    prepare_rank_event(game)
    assert game.phase == "event_choice"
    assert game.decision_player_ids() == (1,)
    assert game.legal_actions(0) == ()
    action = event_choice(game, 1, "lose_population", technology_id="warriors")
    assert action_from_data(action_to_data(action)) == action
    game.apply(1, action)
    assert game.phase == "civil_action"
    assert victim.technologies["warriors"].workers == before[0] - 1
    assert victim.yellow_bank == before[1] + 1
    assert victim.worker_pool == 0


def test_uncertain_borders_transfers_one_yellow_bank_token():
    game = game_ready_to_reveal("uncertain_borders")
    before = [p.yellow_bank for p in game.players]
    prepare_rank_event(game)
    assert [p.yellow_bank for p in game.players] == [before[0] + 1, before[1] - 1]


@pytest.mark.parametrize("player_count", (2, 3, 4))
def test_foray_uses_strongest_one_or_two_and_seals_goods_choices(player_count):
    game = game_ready_to_reveal("foray", player_count)
    before = [(p.food, p.ore) for p in game.players]
    actor = prepare_rank_event(game)
    assert game.phase == "event_choice"
    count = 1 if player_count == 2 else 2
    expected = game.event_strength_ranking(actor)[:count]
    assert set(game.decision_player_ids()) == set(expected)
    first = expected[0]
    action = event_choice(game, first, "gain_goods", food_amount=1)
    assert action_from_data(action_to_data(action)) == action
    game.apply(first, action)
    if count == 2:
        assert [(p.food, p.ore) for p in game.players] == before
        second = expected[1]
        assert game.observation(second)["pending_event"]["submitted_player_ids"] == [first]
        assert "choices" not in game.observation(second)["pending_event"]
        game.apply(second, event_choice(game, second, "gain_goods", food_amount=3))
    assert game.phase == "civil_action"
    assert game.players[first].food == before[first][0] + 1
    assert game.players[first].ore == before[first][1] + 2
    if count == 2:
        assert game.players[second].food == before[second][0] + 3
        assert game.players[second].ore == before[second][1]


def test_raiders_lets_each_weak_civilization_choose_the_food_resource_split():
    game = game_ready_to_reveal("raiders", 3)
    actor = prepare_rank_event(game)
    expected = game.event_strength_ranking(actor, weakest_context=True)[-2:]
    before = [(p.food, p.ore) for p in game.players]
    assert set(game.decision_player_ids()) == set(expected)
    game.apply(expected[0], event_choice(game, expected[0], "lose_goods",
                                          food_amount=1))
    assert [(p.food, p.ore) for p in game.players] == before
    game.apply(expected[1], event_choice(game, expected[1], "lose_goods",
                                          food_amount=0))
    assert game.phase == "civil_action"
    assert (game.players[expected[0]].food, game.players[expected[0]].ore) == (
        before[expected[0]][0] - 1, before[expected[0]][1] - 1)
    assert (game.players[expected[1]].food, game.players[expected[1]].ore) == (
        before[expected[1]][0], before[expected[1]][1] - 2)


def test_border_conflict_waits_for_weakest_to_choose_building():
    game = game_ready_to_reveal("border_conflict")
    weakest = game.players[1]
    before = (weakest.technologies["agriculture"].workers, weakest.worker_pool,
              game.players[0].ore)
    prepare_rank_event(game)
    assert game.phase == "event_choice"
    assert game.decision_player_ids() == (1,)
    action = event_choice(game, 1, "destroy", technology_id="agriculture")
    game.apply(1, action)
    assert game.phase == "civil_action"
    assert weakest.technologies["agriculture"].workers == before[0] - 1
    assert weakest.worker_pool == before[1] + 1
    assert game.players[0].ore == before[2] + 3


@pytest.mark.parametrize("player_count", (2, 3, 4))
def test_call_to_arms_loses_available_whites_and_draws_for_each_lost(
    player_count,
):
    game = game_ready_to_reveal("call_to_arms", player_count)
    actor = game.current_player
    ranking = game.event_strength_ranking(actor, weakest_context=True)
    target_count = 1 if player_count == 2 else 2
    targets = ranking[-target_count:]
    game.players[ranking[-1]].available_civil_actions = 1
    before = [(p.available_civil_actions, len(p.military_hand)) for p in game.players]
    prepare_rank_event(game)
    assert game.phase == "civil_action"
    for player_id, player in enumerate(game.players):
        expected_loss = (min(before[player_id][0], 1 + int(player_id == ranking[-1]))
                         if player_id in targets else 0)
        assert player.available_civil_actions == before[player_id][0] - expected_loss
        assert len(player.military_hand) == before[player_id][1] + expected_loss - int(player_id == actor)


def test_invalid_rank_event_choice_does_not_change_state():
    game = game_ready_to_reveal("foray")
    prepare_rank_event(game)
    before = game.observation(0)
    with pytest.raises(IllegalAction):
        game.apply(0, SubmitEventChoice("foray", "gain_goods", food_amount=9,
                                        resource_amount=-6))
    assert game.observation(0) == before


def test_natural_foray_choices_replay_after_event_promotion():
    age_a = tuple(next(card for card in AGE_A_EVENTS if card.id == card_id)
                  for card_id in (
                      "development_of_science", "development_of_agriculture",
                      "development_of_crafts", "development_of_settlement",
                  ))
    game = TTAGame(
        2, age_a_events=age_a,
        age_i_military_cards=(event_card("foray"),) * 32,
        seed=25, _preordered=True,
    )
    for _ in range(2):
        game.apply(game.current_player, EndTurn())
    while len(game.public_board.past_events) < 4:
        actor = game.current_player
        if game.phase == "political_action":
            action = next((action for action in game.legal_actions(actor)
                           if isinstance(action, PrepareEvent)),
                          SkipPoliticalAction())
            game.apply(actor, action)
        elif game.phase == "civil_action":
            game.apply(actor, EndTurn())
        elif game.phase == "military_discard":
            game.apply(actor, game.legal_actions(actor)[0])
        else:
            raise AssertionError(game.phase)
    while game.phase != "political_action":
        actor = game.current_player
        if game.phase == "civil_action":
            game.apply(actor, EndTurn())
        elif game.phase == "military_discard":
            game.apply(actor, game.legal_actions(actor)[0])
        else:
            raise AssertionError(game.phase)
    actor = prepare_rank_event(game)
    assert game.phase == "event_choice"
    target = game.decision_player_ids()[0]
    game.apply(target, event_choice(game, target, "gain_goods", food_amount=1))
    assert game.phase == "civil_action"
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(actor) == game.observation(actor)


def test_raiders_can_overpay_only_when_blue_bank_stays_empty():
    game = game_ready_to_reveal("raiders")
    player = game.players[1]
    player.technologies["coal"] = TechnologyState(COAL, blue_tokens=1)
    player.technologies["bronze"].blue_tokens = 0
    player.technologies["agriculture"].blue_tokens = 0
    player.blue_bank = 0
    cost, payment = game._event_loss_payment(player, TechnologyKind.MINE, 1)
    assert cost == 2
    player.apply_payment(TechnologyKind.MINE, cost, payment)
    assert player.ore == 1
    assert player.blue_bank == 0
    assert player.technologies["bronze"].blue_tokens == 1


def test_raiders_loses_only_available_goods_when_below_two():
    game = game_ready_to_reveal("raiders")
    victim = game.players[1]
    victim.lose_all(TechnologyKind.FARM)
    victim.lose_all(TechnologyKind.MINE)
    game._gain_event_goods(victim, TechnologyKind.MINE, 1)
    assert (victim.food, victim.ore) == (0, 1)
    prepare_rank_event(game)
    options = game.legal_actions(1)
    assert len(options) == 1
    assert (options[0].food_amount, options[0].resource_amount) == (0, 1)
    game.apply(1, options[0])
    assert (victim.food, victim.ore) == (0, 0)


def test_border_conflict_still_rewards_strongest_if_weakest_has_no_building():
    game = game_ready_to_reveal("border_conflict")
    victim = game.players[1]
    for state in victim.technologies.values():
        if state.card.kind in {
            TechnologyKind.FARM, TechnologyKind.MINE, TechnologyKind.LAB,
            TechnologyKind.LIBRARY, TechnologyKind.THEATER,
            TechnologyKind.TEMPLE, TechnologyKind.ARENA,
        }:
            state.workers = 0
    before = game.players[0].ore
    prepare_rank_event(game)
    assert game.phase == "civil_action"
    assert game.players[0].ore == before + 3


def test_uncertain_borders_cannot_take_nonexistent_yellow_bank_token():
    game = game_ready_to_reveal("uncertain_borders")
    game.players[1].yellow_bank = 0
    before = game.players[0].yellow_bank
    prepare_rank_event(game)
    assert game.players[0].yellow_bank == before
    assert game.players[1].yellow_bank == 0


def test_pestilence_returns_idle_workers_immediately_and_seals_building_loss():
    game = game_ready_to_reveal("pestilence", 3)
    immediate = game.players[0]
    victim = game.players[1]
    immediate_before = (immediate.worker_pool, immediate.yellow_bank)
    victim.worker_pool = 0
    victim.technologies["agriculture"].workers = 1
    victim_before = (victim.technologies["agriculture"].workers,
                     victim.worker_pool, victim.yellow_bank)
    prepare_rank_event(game)
    assert game.phase == "event_choice"
    assert game.decision_player_ids() == (1,)
    assert (immediate.worker_pool, immediate.yellow_bank) == (
        immediate_before[0] - 1, immediate_before[1] + 1)
    action = event_choice(game, 1, "destroy", technology_id="agriculture")
    game.apply(1, action)
    assert game.phase == "civil_action"
    assert victim.technologies["agriculture"].workers == victim_before[0] - 1
    assert victim.worker_pool == victim_before[1]
    assert victim.yellow_bank == victim_before[2] + 1


def test_pestilence_can_remove_a_military_technology_worker():
    game = game_ready_to_reveal("pestilence")
    victim = game.players[1]
    victim.worker_pool = 0
    victim.technologies["warriors"].workers = 1
    yellow_before = victim.yellow_bank
    prepare_rank_event(game)
    action = event_choice(game, 1, "destroy", technology_id="warriors")
    game.apply(1, action)
    assert victim.technologies["warriors"].workers == 0
    assert victim.worker_pool == 0
    assert victim.yellow_bank == yellow_before + 1


def test_pestilence_returns_idle_population_without_a_pending_choice():
    game = game_ready_to_reveal("pestilence", 3)
    before = [(p.worker_pool, p.yellow_bank) for p in game.players]
    prepare_rank_event(game)
    assert game.phase == "civil_action"
    assert [(p.worker_pool, p.yellow_bank) for p in game.players] == [
        (pool - 1, bank + 1) for pool, bank in before
    ]


def test_immigration_gives_population_to_all_happiness_leaders():
    game = game_ready_to_reveal("immigration", 3)
    for player_id in (0, 1):
        game.players[player_id].technologies["religion"].workers = 1
    before = [(p.worker_pool, p.yellow_bank) for p in game.players]
    assert [p.base_happiness for p in game.players] == [1, 1, 0]
    prepare_rank_event(game)
    assert game.phase == "civil_action"
    assert [(p.worker_pool, p.yellow_bank) for p in game.players] == [
        (before[0][0] + 1, before[0][1] - 1),
        (before[1][0] + 1, before[1][1] - 1),
        before[2],
    ]


def test_rebellion_deducts_two_civil_actions_per_discontent_worker():
    game = game_ready_to_reveal("rebellion", 2)
    for player in game.players:
        player.yellow_bank = 10
        player.available_civil_actions = player.base_civil_actions
    game.players[1].worker_pool = 0
    discontent = [player.discontent_workers for player in game.players]
    before = [player.available_civil_actions for player in game.players]
    reveal(game)
    assert [player.available_civil_actions for player in game.players] == [
        max(0, actions - 2 * count)
        for player, actions, count in zip(game.players, before, discontent)
    ]
    assert discontent[1] > game.players[1].worker_pool


def test_rebellion_cannot_remove_more_than_the_civil_action_limit():
    game = game_ready_to_reveal("rebellion")
    for player in game.players:
        player.yellow_bank = 10
        player.available_civil_actions = player.base_civil_actions
    assert game.players[0].base_civil_actions == 4
    assert game.players[0].discontent_workers == 3
    reveal(game)
    assert game.players[0].available_civil_actions == 0


def test_rebellion_only_uses_remaining_civil_actions_after_an_earlier_loss():
    game = game_ready_to_reveal("rebellion")
    player = game.players[0]
    player.yellow_bank = 10
    player.available_civil_actions = 1
    assert player.discontent_workers == 3
    reveal(game)
    assert player.available_civil_actions == 0


def test_knowledge_of_the_ancients_doubles_age_a_wonder_rewards():
    game = game_ready_to_reveal("knowledge_of_the_ancients", 2)
    age_a_wonder = next(
        instance_id for instance_id, instance in game.cards.items()
        if instance.card.kind.value == "wonder" and instance.card.age == 0
    )
    later_wonder = next(
        instance_id for instance_id, instance in game.cards.items()
        if instance.card.kind.value == "wonder" and instance.card.age > 0
    )
    player = game.players[0]
    player.completed_wonders = [age_a_wonder, later_wonder]
    player.unfinished_wonder = age_a_wonder
    science_before, ore_before = player.science, player.ore
    reveal(game)
    assert player.science == science_before + 3
    assert player.ore == ore_before + 2


@pytest.mark.parametrize("card_id,kind,field,other_field", [
    ("new_deposits", TechnologyKind.MINE, "ore", "food"),
    ("good_harvest", TechnologyKind.FARM, "food", "ore"),
])
def test_immediate_production_uses_workers_even_in_uprising_and_skips_turn_costs(
    card_id, kind, field, other_field,
):
    game = game_ready_to_reveal(card_id, 3)
    victim = game.players[1]
    victim.yellow_bank = 0
    victim.worker_pool = 0
    assert victim.faces_uprising
    assert victim.corruption > 0
    assert victim.food_consumption > 0
    before = [(getattr(p, field), getattr(p, other_field),
               p.culture, p.available_civil_actions, p.available_military_actions)
              for p in game.players]
    expected_gain = 2  # Two workers on the starting farm/mine.
    reveal(game)
    for index, player in enumerate(game.players):
        assert getattr(player, field) == before[index][0] + expected_gain
        assert getattr(player, other_field) == before[index][1]
        assert player.culture == before[index][2] + int(index == 0)
        assert player.available_civil_actions == before[index][3]
        assert player.available_military_actions == before[index][4]
    assert game.phase == "civil_action"


@pytest.mark.parametrize("card_id,kind,technology,starting_id", [
    ("new_deposits", TechnologyKind.MINE, IRON, "bronze"),
    ("good_harvest", TechnologyKind.FARM, IRRIGATION, "agriculture"),
])
def test_immediate_production_uses_real_blue_bank_and_highest_age_first(
    card_id, kind, technology, starting_id,
):
    game = game_ready_to_reveal(card_id)
    player = game.players[0]
    player.technologies[technology.id] = TechnologyState(technology, workers=1)
    player.blue_bank = 1
    old_tokens = player.technologies[starting_id].blue_tokens
    before = player.ore if kind == TechnologyKind.MINE else player.food
    reveal(game)
    assert player.technologies[technology.id].blue_tokens == 1
    assert player.technologies[starting_id].blue_tokens == old_tokens
    assert player.blue_bank == 0
    assert (player.ore if kind == TechnologyKind.MINE else player.food) == before + 2


def test_new_deposits_includes_flat_leader_ore_production():
    game = game_ready_to_reveal("new_deposits")
    player = game.players[1]
    player.leader = "active-isabella"
    player.leader_card_id = "isabella_of_castile"
    before = (player.ore, player.blue_bank)
    reveal(game)
    assert player.ore == before[0] + 3
    assert player.blue_bank == before[1] - 3
