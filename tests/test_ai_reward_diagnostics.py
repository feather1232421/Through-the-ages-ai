"""Reward diagnostics remain separate from engine and training tests."""

from copy import deepcopy
import json
from math import log1p

import pytest

from scripts.diagnose_rewards import diagnose, settled_corruption
from tta.ai.reward_diagnostics import (corruption_payment, corruption_penalty,
                                       economic_components, food_outlook, potential_delta,
                                       wonder_capital)
from tta.cards.models import TechnologyKind
from tta.engine.actions import action_to_data
from tta.engine.game import TTAGame


@pytest.mark.parametrize("gamma", [1, .99])
def test_discounted_potential_rewards_telescope_with_terminal_correction(gamma):
    potentials = [2., 4., 2., 9.]
    rewards = [potential_delta(before, after, gamma=gamma, terminal=index == 2)
               for index, (before, after) in enumerate(zip(potentials, potentials[1:]))]
    assert sum(gamma ** index * value for index, value in enumerate(rewards)) == pytest.approx(-2)
    assert potential_delta(2, 4) + potential_delta(4, 2) == 0


def test_food_buffer_saturates_and_ore_production_has_diminishing_returns():
    player = TTAGame(2, seed=0).observation(0)["players"][0]
    high = deepcopy(player)
    high["food"] = 10000
    assert economic_components(high, food_mode="legacy")["food_buffer"] <= 1
    initial = economic_components(player)["ore_production"]
    high["ore_production"] = player["ore_production"] + 1
    first = economic_components(high)["ore_production"] - initial
    high["ore_production"] += 1
    second = economic_components(high)["ore_production"] - initial - first
    assert 0 < second < first


def test_population_growth_with_nonnegative_food_balance_is_not_penalized():
    before = TTAGame(2, seed=0).observation(0)["players"][0]
    before["food"] = 4
    after = deepcopy(before)
    after["food"] = 0
    after["worker_pool"] += 1
    after["food_consumption"] = after["food_production"]
    first, last = economic_components(before), economic_components(after)
    assert last["net_food"] == first["net_food"] == 0
    assert last["food_buffer"] == first["food_buffer"] == 0
    assert sum(last.values()) > sum(first.values())


@pytest.mark.parametrize("food, expected_shortfall", [(5, 0), (4, 1)])
def test_population_crossing_consumption_threshold_accounts_for_stock(food, expected_shortfall):
    game = TTAGame(2, seed=0)
    board = game.players[0]
    board.yellow_bank = 9
    board.available_civil_actions = 4
    board.technologies["religion"].workers = 2
    board.culture = 20
    board.apply_gain(TechnologyKind.FARM, food, board.gain_plans(TechnologyKind.FARM, food)[0])
    before = game.observation(0)["players"][0]
    board.increase_population(board.payment_plans(TechnologyKind.FARM, board.population_cost)[0])
    after = game.observation(0)["players"][0]
    assert food_outlook(before)["next_food_shortfall"] == 0
    assert food_outlook(after)["net_production"] == -1
    assert food_outlook(after)["next_food_shortfall"] == expected_shortfall
    delta = sum(economic_components(after).values()) - sum(economic_components(before).values())
    assert (delta > 0) == (expected_shortfall == 0)
    assert not board.faces_uprising
    game._finish_ordinary_turn(0)
    assert board.culture == 20 + board.base_culture_production - 4 * expected_shortfall


def test_corruption_spends_ore_then_food_before_food_production():
    player = TTAGame(2, seed=0).observation(0)["players"][0]
    player.update(food=1, ore=0, corruption=1, food_production=2, food_consumption=3)
    assert food_outlook(player)["next_food_shortfall"] == 1
    player["ore"] = 1
    assert food_outlook(player)["next_food_shortfall"] == 0


def test_future_corruption_is_not_precharged_by_potential():
    player = TTAGame(2, seed=0).observation(0)["players"][0]
    player.update(corruption=0, ore=3, food=1, food_production=2, food_consumption=0)
    before = economic_components(player)
    player["corruption"] = 2
    after = economic_components(player)
    assert before == after
    assert corruption_payment(player) == {"ore": 2, "food": 0}
    assert settled_corruption("civil_action", player, {"action": "end_turn"},
                              "military_discard") == {"ore": 0, "food": 0}
    assert settled_corruption("civil_action", player, {"action": "end_turn"},
                              "political_action") == {"ore": 2, "food": 0}
    assert settled_corruption("civil_action", player, {"type": "end_turn"},
                              "political_action") == {"ore": 2, "food": 0}


def test_corruption_payment_only_counts_resources_actually_available():
    player = TTAGame(2, seed=0).observation(0)["players"][0]
    player.update(corruption=4, ore=1, food=2)
    assert corruption_payment(player) == {"ore": 1, "food": 2}
    player["faces_uprising"] = True
    assert corruption_payment(player) == {"ore": 0, "food": 0}


def test_corruption_penalty_uses_paid_amounts_and_rejects_invalid_weights():
    assert corruption_penalty({"ore": 2, "food": 1}) == pytest.approx(-.3)
    assert corruption_penalty({"ore": 2, "food": 1}, ore_weight=.1,
                              food_weight=.5) == pytest.approx(-.7)
    assert corruption_penalty({"ore": 0, "food": 0}) == 0
    with pytest.raises(ValueError, match="finite and nonnegative"):
        corruption_penalty({"ore": 1, "food": 0}, ore_weight=float("nan"))


def test_mining_investment_is_positive_but_destroy_rebuild_does_not_print_rewards():
    game = TTAGame(2, seed=0)
    board = game.players[0]
    board.available_civil_actions = 4
    board.apply_gain(TechnologyKind.MINE, 4, board.gain_plans(TechnologyKind.MINE, 4)[0])

    def score():
        return sum(economic_components(game.observation(0)["players"][0]).values())

    initial = score()
    board.build("bronze", board.payment_plans(TechnologyKind.MINE, 2)[0])
    built = score()
    assert built > initial
    board.destroy("bronze")
    destroyed = score()
    board.build("bronze", board.payment_plans(TechnologyKind.MINE, 2)[0])
    rebuilt = score()
    assert destroyed < built
    assert potential_delta(built, destroyed) + potential_delta(destroyed, rebuilt) < 0


def test_empty_population_bank_is_valid_for_diagnostics():
    player = TTAGame(2, seed=0).observation(0)["players"][0]
    player["population_cost"] = None
    assert economic_components(player)


@pytest.mark.parametrize("weight", [1.2, 1.35, 1.5])
def test_science_production_weight_raises_lab_value(weight):
    player = TTAGame(2, seed=0).observation(0)["players"][0]
    higher = deepcopy(player)
    higher["science_production"] += 1
    gain = (economic_components(higher, science_weight=weight)["science_production"] -
            economic_components(player, science_weight=weight)["science_production"])
    assert gain == pytest.approx(weight * (log1p(higher["science_production"]) -
                                          log1p(player["science_production"])))


def test_real_philosophy_build_has_positive_science_value():
    game = TTAGame(2, seed=0)
    board = game.players[0]
    board.apply_gain(TechnologyKind.MINE, 4, board.gain_plans(TechnologyKind.MINE, 4)[0])
    before = economic_components(game.observation(0)["players"][0])
    board.build("philosophy", board.payment_plans(TechnologyKind.MINE, 3)[0])
    after = economic_components(game.observation(0)["players"][0])
    assert after["science_production"] > before["science_production"]
    assert sum(after.values()) > sum(before.values())


def test_wonder_capital_carries_through_completion_without_double_credit():
    player = TTAGame(2, seed=0).observation(0)["players"][0]
    wonder = TTAGame(2, seed=0).observation(0)["civil_card_selection"][0]["wonders"][0]
    unfinished = deepcopy(player)
    unfinished["unfinished_wonder"] = wonder
    unfinished["unfinished_wonder_progress"] = len(wonder["wonder_costs"]) - 1
    complete = deepcopy(unfinished)
    complete["unfinished_wonder"] = None
    complete["unfinished_wonder_progress"] = 0
    complete["completed_wonders"].append(wonder)
    step = .35 * log1p(sum(wonder["wonder_costs"])) / len(wonder["wonder_costs"])
    assert wonder_capital(complete) - wonder_capital(unfinished) == pytest.approx(step)
    assert wonder_capital(complete) == pytest.approx(.35 * log1p(sum(wonder["wonder_costs"])))


def test_diagnostic_reconstructs_legal_model_actions_and_human_prefixes(tmp_path):
    game = TTAGame(2, seed=7)
    seat = game.decision_player_ids()[0]
    action = game.legal_actions(seat)[0]
    game.apply(seat, action)
    openings = tmp_path / "openings"
    openings.mkdir()
    (openings / "seed-7.jsonl").write_text(game.to_jsonl(), encoding="utf-8")
    report = tmp_path / "model.json"
    payload = {"runs": [{"seed": 7, "model": "before", "opening": {
        "actions": [{"seat": seat, "action": action_to_data(action)}]}}]}
    report.write_text(json.dumps(payload), encoding="utf-8")
    result = diagnose(tmp_path, report, [.03])
    human, model = result["runs"]
    assert human["actions"] == model["actions"] == 1
    assert human["seats"] == model["seats"]
    payload["runs"][0]["opening"]["actions"][0]["seat"] = 1 - seat
    report.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="not legal"):
        diagnose(tmp_path, report, [.03])
