"""Printed tactic strength and its shared military comparison entry point."""

from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.engine.actions import DeclareAggression, EndTurn, PlayTactic, SkipPoliticalAction
from tta.engine.game import TTAGame
from tta.engine.player_board import TechnologyState
from tta.engine.tactics import tactical_strength


def card(card_id):
    return next(card for card, _ in AGE_I_MILITARY_INVENTORY if card.id == card_id)


def end_turn(game):
    seat = game.current_player
    if game.phase == "political_action":
        game.apply(seat, SkipPoliticalAction())
    game.apply(seat, EndTurn())
    while game.phase == "military_discard":
        game.apply(seat, game.legal_actions(seat)[0])


def test_multiple_armies_optional_aircraft_and_unused_ground_unit():
    ground = {"infantry": [0] * 7}
    assert tactical_strength("legion", 1, ground) == 4
    assert tactical_strength("legion", 1, {**ground, "air_force": [3]}) == 6
    assert tactical_strength("legion", 1, {**ground, "air_force": [3] * 3}) == 8
    assert tactical_strength("legion", 1, {"infantry": [3] * 2, "air_force": [3]}) == 0


def test_outdated_armies_and_aircraft_go_to_highest_bonus():
    units = {
        "infantry": [0, 2],
        "cavalry": [1, 1],
        "artillery": [2, 2],
    }
    assert tactical_strength("napoleonic_army", 2, units) == 11
    assert tactical_strength("napoleonic_army", 2, {**units, "air_force": [3]}) == 18
    assert tactical_strength("napoleonic_army", 2, {**units, "air_force": [3, 3]}) == 22
    modern = {
        "infantry": [1, 1, 2, 2],
        "cavalry": [1, 2],
        "artillery": [1, 2],
    }
    assert tactical_strength("modern_army", 3, modern) == 20
    assert tactical_strength("modern_army", 3, {**modern, "air_force": [3]}) == 33


def test_hussars_pair_highest_cavalry_and_double_best_armies():
    cavalry = {"cavalry": [3, 3, 2, 1, 1, 0]}
    assert tactical_strength("hussars", 2, cavalry) == 10
    assert tactical_strength("hussars", 2, {**cavalry, "air_force": [3, 3]}) == 18
    assert tactical_strength("hussars", 2, {"cavalry": [1]}) == 0


def test_total_strength_separates_printed_aircraft_and_tactic_bonus():
    game = TTAGame(2, seed=31)
    key = next(key for key, card in game.military_draw_cards.items()
               if card.id == "legion")
    player = game.players[0]
    player.technologies["warriors"].workers = 3
    player.technologies["air_forces"] = TechnologyState(
        CIVIL_TECHNOLOGIES_BY_ID["air_forces"], workers=1)
    assert player.base_strength == 8
    assert game.military_strength(0) == 8
    game.current_tactics[0] = key
    assert game.military_strength(0) == 12
    assert game.observation(1)["players"][0]["strength"] == 12
    assert game.observation(1)["players"][0]["military_hand"] is None


def test_played_tactic_changes_aggression_legality_and_strength_snapshot():
    deck = (card("fighting_band"), card("plunder"),
            card("legion"), card("plunder"), card("phalanx"))
    game = TTAGame(2, age_i_military_cards=deck, seed=37, _preordered=True)
    for _ in range(2):
        game.apply(game.current_player, EndTurn())
    for _ in range(2):
        end_turn(game)
    for player in game.players:
        player.technologies["warriors"].workers = 2
    assert game.current_player == 0 and game.phase == "political_action"
    assert not any(isinstance(a, DeclareAggression) for a in game.legal_actions(0))
    game.apply(0, SkipPoliticalAction())
    play = next(a for a in game.legal_actions(0)
                if isinstance(a, PlayTactic)
                and game.military_draw_cards[a.instance_id].id == "fighting_band")
    game.apply(0, play)
    assert game.players[0].base_strength == 2
    assert game.military_strength(0) == 3
    end_turn(game)
    end_turn(game)
    aggression = next(a for a in game.legal_actions(0)
                      if isinstance(a, DeclareAggression))
    game.apply(0, aggression)
    assert game.pending_aggression["attacker_strength"] == 3
    assert game.pending_aggression["defender_strength"] == 2


def test_ranking_and_delayed_war_use_current_formation_strength():
    game = TTAGame(2, seed=43)
    tactic_key = next(key for key, card in game.military_draw_cards.items()
                      if card.id == "fighting_band")
    war_key = next(key for key, card in game.military_draw_cards.items()
                   if card.id == "war_over_territory")
    game.current_tactics[0] = tactic_key
    for player in game.players:
        player.technologies["warriors"].workers = 2
    assert game.military_strength_ranking() == (0, 1)
    game.pending_wars[0] = {
        "attacker_id": 0, "defender_id": 1,
        "instance_id": war_key, "red_cost": 2,
    }
    game.players[1].technologies["warriors"].workers = 4
    game._resolve_pending_war()
    assert game.last_war_result["attacker_strength"] == 3
    assert game.last_war_result["defender_strength"] == 4
    assert game.last_war_result["winner_id"] == 1
    assert game.military_strength_ranking() == (1, 0)
