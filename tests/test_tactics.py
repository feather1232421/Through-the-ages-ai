"""Tactic card lifecycle and shared formation strength integration."""
from copy import deepcopy

import pytest

from tta.agents import HumanAgent
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.military.age_ii import AGE_II_MILITARY_INVENTORY
from tta.cards.civil.age_i_mix import LEADER_POOL as AGE_I_LEADERS
from tta.cards.civil.age_iii_mix import LEADER_POOL as AGE_III_LEADERS
from tta.cards.models import CardInstance
from tta.engine.actions import (
    CopyTactic, EndTurn, PlayLeader, PlayTactic, SkipPoliticalAction,
    action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.engine.tactics import tactical_result
from tta.match import TTAMatch


def tactic(card_id):
    return next(card for card, _ in AGE_I_MILITARY_INVENTORY if card.id == card_id)


def test_zizka_mixed_formation_allocates_each_farm_once_and_counts_armies():
    levels = {"infantry": (0,)}
    assert tactical_result("defensive_army", 2, levels, 4) == (3, 1)
    assert tactical_result("defensive_army", 2, levels, 5) == (6, 2)
    assert tactical_result("defensive_army", 2, levels, 5) == (6, 2)
    assert tactical_result("fortifications", 2, {}, 2) == (3, 1)
    assert tactical_result("defensive_army", 2,
                           {"infantry": (1, 1), "artillery": (1,)}, 3) == (9, 2)
    assert tactical_result("defensive_army", 2,
                           {"infantry": (0,), "air_force": (3,)}, 2) == (6, 1)


def test_genghis_assigns_infantry_to_cavalry_slots_for_best_formation():
    infantry = {"infantry": (0, 0, 0)}
    assert tactical_result("heavy_cavalry", 1, infantry) == (0, 0)
    assert tactical_result("heavy_cavalry", 1, infantry,
                           genghis_infantry=True) == (4, 1)
    assert tactical_result("phalanx", 1, infantry,
                           genghis_infantry=True) == (3, 1)
    assert tactical_result("legion", 1, infantry,
                           genghis_infantry=True) == (2, 1)
    assert tactical_result("hussars", 2,
                           {"infantry": (1, 2), "air_force": (3,)},
                           genghis_infantry=True) == (6, 1)
    assert tactical_result("heavy_cavalry", 1, infantry) == (0, 0)


def test_dietrich_duplicates_one_ground_unit_only_for_tactic_grouping():
    assert tactical_result("hussars", 2, {"cavalry": (2,)}) == (0, 0)
    assert tactical_result("hussars", 2, {"cavalry": (2,)},
                           dietrich_double_unit=True) == (4, 1)
    assert tactical_result("fortifications", 2, {"artillery": (2,)},
                           dietrich_double_unit=True) == (5, 1)
    assert tactical_result("fortifications", 2,
                           {"artillery": (2,), "air_force": (3,)},
                           dietrich_double_unit=True) == (10, 1)
    assert tactical_result("hussars", 2, {"cavalry": (2, 2)},
                           dietrich_double_unit=True) == (4, 1)
    assert tactical_result("medieval_army", 1,
                           {"infantry": (1, 1), "cavalry": (1,)},
                           dietrich_double_unit=True) == (4, 2)
    assert tactical_result("fortifications", 2, {"air_force": (3,)},
                           dietrich_double_unit=True) == (0, 0)


def test_dietrich_strength_counts_real_unit_once_and_formation_ends_with_leader():
    game = game_with_tactics()
    player = game.players[0]
    leader = next(card for card in AGE_III_LEADERS if card.id == "marlene_dietrich")
    game.cards["test-dietrich"] = CardInstance("test-dietrich", leader)
    player.leader = "test-dietrich"
    player.leader_card_id = leader.id
    tactic_card = tactic("fighting_band")
    game.military_draw_cards["test-fighting-band"] = tactic_card
    game.current_tactics[0] = "test-fighting-band"
    player.technologies["warriors"].workers = 1
    assert game._standing_tactical_result(0) == (1, 1)
    assert game.military_strength(0) == player.base_strength + 1
    assert game._colony_force(0, (("warriors", 1),), ()) == player.colonization_bonus + 2
    player.lose_leader()
    assert game._standing_tactical_result(0) == (0, 0)
    assert game._colony_force(0, (("warriors", 1),), ()) == player.colonization_bonus + 1


def test_genghis_tactic_applies_to_standing_strength_and_sent_units_only():
    game = game_with_tactics()
    player = game.players[0]
    leader = next(card for card in AGE_I_LEADERS if card.id == "genghis_khan")
    game.cards["test-genghis"] = CardInstance("test-genghis", leader)
    player.leader = "test-genghis"
    player.leader_card_id = leader.id
    tactic_card = tactic("heavy_cavalry")
    game.military_draw_cards["test-heavy-cavalry"] = tactic_card
    game.current_tactics[0] = "test-heavy-cavalry"
    player.technologies["warriors"].workers = 3
    assert game._standing_tactical_result(0) == (4, 1)
    assert game.military_strength(0) == player.base_strength + 4
    assert game._colony_force(0, (("warriors", 3),), ()) == player.colonization_bonus + 7
    assert game._colony_force(0, (("warriors", 2),), ()) == player.colonization_bonus + 2
    assert player.technologies["warriors"].card.kind.value == "infantry"
    player.lose_leader()
    assert game._standing_tactical_result(0) == (0, 0)
    assert game._colony_force(0, (("warriors", 3),), ()) == player.colonization_bonus + 3


def test_zizka_farms_raise_standing_tactic_and_culture_but_not_colony_force():
    game = game_with_tactics()
    player = game.players[0]
    leader = next(card for card in AGE_I_LEADERS if card.id == "jan_zizka")
    game.cards["test-zizka"] = CardInstance("test-zizka", leader)
    player.leader = "test-zizka"
    player.leader_card_id = "jan_zizka"
    tactic_card = next(card for card, _ in AGE_II_MILITARY_INVENTORY
                       if card.id == "defensive_army")
    game.military_draw_cards["test-defensive-army"] = tactic_card
    game.current_tactics[0] = "test-defensive-army"
    player.technologies["agriculture"].workers = 5
    baseline_culture = player.base_culture_production
    assert game._standing_tactical_result(0) == (6, 2)
    assert game.military_strength(0) == player.base_strength + 6
    assert game._production_strength_values(player)["culture_production"] == baseline_culture + 2
    assert game._colony_force(0, (("warriors", 1),), ()) == 1
    assert game._maximum_colony_bid(0) == 1
    player.lose_leader()
    assert game._standing_tactical_result(0) == (0, 0)
    assert game._production_strength_values(player)["culture_production"] == baseline_culture


def game_with_tactics(count=2):
    deck = (tactic("legion"), tactic("fighting_band"),
            tactic("phalanx"), tactic("heavy_cavalry"),
            tactic("medieval_army"), tactic("legion"),
            tactic("fighting_band"), tactic("phalanx"))
    game = TTAGame(count, age_i_military_cards=deck, seed=29, _preordered=True)
    for _ in range(count):
        game.apply(game.current_player, EndTurn())
    for _ in range(count):
        finish_turn(game)
    assert game.current_player == 0 and game.phase == "political_action"
    return game


def finish_turn(game):
    seat = game.current_player
    if game.phase == "political_action":
        game.apply(seat, SkipPoliticalAction())
    game.apply(seat, EndTurn())
    while game.phase == "military_discard":
        game.apply(seat, game.legal_actions(seat)[0])


def play_action(game, card_id=None):
    return next(a for a in game.legal_actions(game.current_player)
                if isinstance(a, PlayTactic)
                and (card_id is None or game.military_draw_cards[a.instance_id].id == card_id))


def test_play_is_action_phase_only_atomic_and_once_per_turn():
    game = game_with_tactics()
    assert not any(isinstance(a, PlayTactic) for a in game.legal_actions(0))
    with pytest.raises(IllegalAction):
        game.apply(0, PlayTactic(game.players[0].military_hand[0]))
    game.apply(0, SkipPoliticalAction())
    action = play_action(game)
    assert action_from_data(action_to_data(action)) == action
    before = deepcopy(game.__dict__)
    with pytest.raises(IllegalAction):
        game.apply(0, PlayTactic("missing"))
    assert game.__dict__ == before
    red = game.players[0].available_military_actions
    strength = game.players[0].base_strength
    game.apply(0, action)
    assert game.players[0].available_military_actions == red - 1
    assert game.players[0].base_strength == strength
    assert action.instance_id not in game.players[0].military_hand
    assert game.current_tactics[0] == action.instance_id
    assert game.private_tactics[0] == [action.instance_id]
    assert not any(isinstance(a, (PlayTactic, CopyTactic)) for a in game.legal_actions(0))
    assert game.observation(1)["players"][0]["private_tactics"][0]["card"]["instance_id"] == action.instance_id
    assert game.observation(1)["players"][0]["military_hand"] is None


def test_publication_at_next_own_turn_and_copy_costs_two():
    game = game_with_tactics()
    game.apply(0, SkipPoliticalAction())
    played = play_action(game)
    game.apply(0, played)
    finish_turn(game)
    assert played.instance_id not in game.common_tactics
    assert not any(isinstance(a, CopyTactic) for a in game.legal_actions(1))
    finish_turn(game)
    assert game.current_player == 0
    assert game.common_tactics == [played.instance_id]
    game.apply(0, SkipPoliticalAction())
    assert game.tactic_used_this_turn[0] is False
    assert CopyTactic(played.instance_id) not in game.legal_actions(0)
    before = deepcopy(game.__dict__)
    with pytest.raises(IllegalAction):
        game.apply(0, CopyTactic(played.instance_id))
    assert game.__dict__ == before
    finish_turn(game)
    game.apply(1, SkipPoliticalAction())
    copied = next(a for a in game.legal_actions(1) if isinstance(a, CopyTactic))
    assert action_from_data(action_to_data(copied)) == copied
    red = game.players[1].available_military_actions
    game.apply(1, copied)
    assert game.players[1].available_military_actions == red - 2
    assert game.current_tactics[1] == played.instance_id
    assert not any(isinstance(a, (PlayTactic, CopyTactic)) for a in game.legal_actions(1))
    assert TTAGame.from_jsonl(game.to_jsonl()).observation(0) == game.observation(0)


def test_sun_tzu_retains_prior_cards_then_marks_current_and_releases_all():
    game = game_with_tactics()
    player = game.players[0]
    leader = next(key for key, item in game.cards.items() if item.card.id == "sun_tzu")
    player.leader = leader
    player.leader_card_id = "sun_tzu"
    game.apply(0, SkipPoliticalAction())
    first = play_action(game)
    game.apply(0, first)
    finish_turn(game)
    finish_turn(game)
    assert game.private_tactics[0] == [first.instance_id]
    assert game.common_tactics == []
    game.apply(0, SkipPoliticalAction())
    second = play_action(game)
    game.apply(0, second)
    assert game.private_tactics[0] == [first.instance_id, second.instance_id]
    assert game.current_tactics[0] == second.instance_id
    game._mark_sun_tzu_legacy(0)
    player.lose_leader()
    assert game.sun_tzu_legacy_tactics == {second.instance_id}
    assert game.common_tactics == []
    finish_turn(game)
    finish_turn(game)
    assert game.common_tactics == [first.instance_id, second.instance_id]
    assert game.private_tactics[0] == []
    assert game.observation(1)["common_tactics"][1]["sun_tzu_legacy"]
    assert not game.observation(1)["common_tactics"][0]["sun_tzu_legacy"]


def test_tactic_undo_and_temporary_red():
    game = game_with_tactics()
    game.apply(0, SkipPoliticalAction())
    game.players[0].temporary_military_actions = 1
    game.players[0].available_military_actions += 1
    match = TTAMatch(game, [HumanAgent(), HumanAgent()])
    before = deepcopy(match.game.observation(0))
    action = play_action(match.game)
    match.submit_human_action(0, action)
    assert match.game.players[0].temporary_military_actions == 0
    assert match.can_undo(0)
    match.undo(0)
    assert match.game.observation(0) == before


def test_legal_copy_requires_two_red_and_sun_tzu_cards_stay_private():
    game = game_with_tactics()
    game.apply(0, SkipPoliticalAction())
    played = play_action(game)
    game.apply(0, played)
    finish_turn(game)
    finish_turn(game)
    game.apply(0, SkipPoliticalAction())
    finish_turn(game)
    game.apply(1, SkipPoliticalAction())
    game.players[1].available_military_actions = 1
    assert not any(isinstance(a, CopyTactic) for a in game.legal_actions(1))
    with pytest.raises(IllegalAction):
        game.apply(1, CopyTactic(played.instance_id))


@pytest.mark.parametrize("count", [2, 3, 4])
def test_publication_waits_for_owner_in_each_player_count(count):
    game = game_with_tactics(count)
    game.apply(0, SkipPoliticalAction())
    played = play_action(game)
    game.apply(0, played)
    finish_turn(game)
    for _ in range(count - 1):
        assert played.instance_id not in game.common_tactics
        finish_turn(game)
    assert game.current_player == 0
    assert played.instance_id in game.common_tactics


def test_sun_tzu_age_out_marks_only_current_card():
    game = game_with_tactics()
    player = game.players[0]
    leader = next(key for key, item in game.cards.items() if item.card.id == "sun_tzu")
    player.leader = leader
    player.leader_card_id = "sun_tzu"
    game.apply(0, SkipPoliticalAction())
    action = play_action(game)
    game.apply(0, action)
    game._resolve_end_of_age(1)
    assert player.leader is None
    assert game.sun_tzu_legacy_tactics == {action.instance_id}
    assert game.private_tactics[0] == [action.instance_id]
    game._publish_private_tactics(0)
    assert game.common_tactics == [action.instance_id]
