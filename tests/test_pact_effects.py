"""Printed treaty effects and the shared blue-token return decision."""

import pytest

from tta.cards.models import TechnologyKind
from tta.engine.actions import (ChangeGovernment, DevelopTechnology,
                                ExchangePactGoods, PlayTechnologyActionCard,
                                ReturnBlueTokens)
from tta.engine.game import TTAGame


def install(game: TTAGame, card_id: str, *, proposer: int = 0,
            target: int = 1, a: int = 0) -> None:
    key = next(key for key, card in game.military_draw_cards.items()
               if card.id == card_id)
    game.active_pacts[proposer] = {
        "instance_id": key, "proposer_id": proposer,
        "target_player_id": target, "a_player_id": a,
        "b_player_id": target if a == proposer else proposer,
    }
    game._sync_pact_effects()


def test_continuous_pact_values_and_dynamic_tourism():
    game = TTAGame(3, seed=71)
    a, b = game.players[:2]
    base_red = a.base_military_actions
    base_strength = b.base_strength
    base_culture = game._production_strength_values(a)["culture_production"]
    install(game, "open_borders_agreement")
    assert a.base_military_actions == base_red + 1
    assert b.base_military_actions == base_red + 1
    assert game._open_borders_attack_bonus(0, 1) == 2
    assert game._open_borders_attack_bonus(0, 2) == 0
    install(game, "promise_of_military_protection", proposer=2, target=1, a=2)
    assert b.base_strength == base_strength + 4
    assert game._production_strength_values(game.players[2])["culture_production"] == base_culture + 1
    assert game._production_strength_values(b)["culture_production"] == max(0, base_culture - 1)
    install(game, "military_pact")
    assert a.base_strength >= 3
    assert b.base_strength == base_strength + 4 + 3
    install(game, "peace_treaty")
    assert game._production_strength_values(a)["culture_production"] == base_culture + 1
    install(game, "international_tourism")
    assert game._production_strength_values(a)["culture_production"] == base_culture
    wonder = next(key for key, card in game.cards.items()
                  if card.card.kind.value == "wonder")
    b.completed_wonders.append(wonder)
    assert game._production_strength_values(a)["culture_production"] == base_culture + 1


def test_trade_routes_free_exchange_once_per_pact_each_turn():
    game = TTAGame(3, seed=72)
    install(game, "trade_routes_agreement")
    game.phase = "civil_action"
    game.current_player = 0
    a = game.players[0]
    a.apply_gain(TechnologyKind.FARM, 1, a.gain_plans(TechnologyKind.FARM, 1)[0])
    action = ExchangePactGoods(0)
    assert action in game.legal_actions(0)
    before_food, before_ore = a.food, a.ore
    game.apply(0, action)
    assert (a.food, a.ore) == (before_food - 1, before_ore + 1)
    assert action not in game.legal_actions(0)
    game._start_player_turn()
    game.phase = "civil_action"
    assert action not in game.legal_actions(0)  # food was spent


def test_scientific_cooperation_discount_partner_payment_and_block():
    game = TTAGame(3, seed=73)
    install(game, "scientific_cooperation")
    game.phase = "civil_action"
    game.current_player = 0
    player, partner = game.players[:2]
    player.available_civil_actions = player.base_civil_actions
    key = next(key for key, card in game.cards.items()
               if card.card.id == "iron")
    player.civil_hand.append(key)
    from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
    printed_cost = player.effective_research_cost(CIVIL_TECHNOLOGIES_BY_ID["iron"])
    player.science = max(0, printed_cost - 2)
    partner.science = 0
    assert DevelopTechnology("iron") not in game.legal_actions(0)
    partner.science = 1
    assert DevelopTechnology("iron") in game.legal_actions(0)
    game.apply(0, DevelopTechnology("iron"))
    assert partner.science == 0
    assert player.science == 0
    assert "iron" in player.technologies


def test_scientific_cooperation_covers_revolution_and_action_card_research():
    game = TTAGame(3, seed=77)
    install(game, "scientific_cooperation")
    game.phase = "civil_action"
    game.current_player = 0
    player, partner = game.players[:2]
    player.available_civil_actions = player.base_civil_actions
    government = next(key for key, card in game.cards.items()
                      if card.card.id == "monarchy")
    player.civil_hand.append(government)
    partner.science = 1
    assert ChangeGovernment("monarchy", revolution=True) in game.legal_actions(0)
    game.apply(0, ChangeGovernment("monarchy", revolution=True))
    assert partner.science == 0 and player.government.id == "monarchy"

    # Technology action cards share the same discount and partner payment.
    game2 = TTAGame(3, seed=78)
    install(game2, "scientific_cooperation")
    game2.phase = "civil_action"
    game2.current_player = 0
    owner, ally = game2.players[:2]
    owner.available_civil_actions = owner.base_civil_actions
    for card_id in ("iron", "breakthrough"):
        key = next(key for key, card in game2.cards.items()
                   if card.card.id == card_id)
        owner.civil_hand.append(key)
    from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
    cost = max(0, owner.effective_research_cost(CIVIL_TECHNOLOGIES_BY_ID["iron"]) - 2)
    owner.science = cost
    ally.science = 1
    action = next(action for action in game2.legal_actions(0)
                  if isinstance(action, PlayTechnologyActionCard)
                  and action.card_id == "breakthrough" and action.technology_id == "iron")
    assert action.science_cost == cost
    game2.apply(0, action)
    assert ally.science == 0 and "iron" in owner.technologies


def test_naval_trade_uses_shared_return_task_and_replayable_action():
    game = TTAGame(3, seed=74)
    game.phase = "civil_action"
    game.current_player = 0
    a, b = game.players[:2]
    a.blue_bank = 0
    a.technologies["bronze"].blue_tokens = 1
    install(game, "naval_trade_agreement")
    game._enter_blue_token_return()
    assert game.phase == "blue_token_return"
    assert game.pending_blue_token_returns == [{
        "player_id": 0, "amount": 1, "reason": "naval_trade_agreement",
    }]
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, ReturnBlueTokens))
    game.apply(0, action)
    assert game.phase == "civil_action"
    assert a.technologies["bronze"].blue_tokens == 0
    assert b.blue_bank == 18
    assert game.pending_blue_token_returns == []


@pytest.mark.parametrize("card_id, a_values, b_values", [
    ("international_trade_agreement", {"ore_production": 1}, {"food_production": 1}),
    ("acceptance_of_supremacy", {"ore_production": 1}, {"ore_production": -1}),
    ("loss_of_sovereignty", {"culture_production": 2}, {"culture_production": -1}),
])
def test_asymmetric_production_faces(card_id, a_values, b_values):
    game = TTAGame(3, seed=75)
    before = [game._production_strength_values(player) for player in game.players[:2]]
    install(game, card_id)
    after = [game._production_strength_values(player) for player in game.players[:2]]
    for seat, expected in enumerate((a_values, b_values)):
        for key, delta in expected.items():
            expected_value = before[seat][key] + delta
            if key == "culture_production":
                expected_value = max(0, expected_value)
            assert after[seat][key] == expected_value


def test_naval_trade_cancel_returns_a_token_and_queues_b_choice():
    game = TTAGame(3, seed=76)
    install(game, "naval_trade_agreement")
    a, b = game.players[:2]
    assert a.pact_colonization_bonus == 1
    assert a.blue_bank == 15 and b.blue_bank == 18
    b.blue_bank = 1
    b.technologies["bronze"].blue_tokens = 1
    game.active_pacts.clear()
    game._sync_pact_effects()
    game.phase = "civil_action"
    game.current_player = 0
    game._enter_blue_token_return()
    assert a.blue_bank == 16 and a.pact_colonization_bonus == 0
    assert game.phase == "blue_token_return" and game.current_player == 1
    action = next(action for action in game.legal_actions(1)
                  if action.blue_loss.from_technologies)
    game.apply(1, action)
    assert b.blue_bank == 0 and b.technologies["bronze"].blue_tokens == 0
    assert game.phase == "civil_action" and game.current_player == 0


def test_age_expiry_removes_open_borders_actions_and_attack_bonus():
    game = TTAGame(3, seed=79)
    initial = game.players[0].base_military_actions
    install(game, "open_borders_agreement")
    assert game.players[0].base_military_actions == initial + 1
    game._resolve_end_of_age(2)  # Age III begins: Age I pacts expire.
    assert game.players[0].base_military_actions == initial
    assert game._open_borders_attack_bonus(0, 1) == 0
