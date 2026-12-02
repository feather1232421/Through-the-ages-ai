"""Experimental economic potentials shared by diagnostics and optional lite training."""

from math import isfinite, log1p, tanh
from typing import Mapping


def food_outlook(player: Mapping) -> dict[str, float]:
    spill = max(0, player["corruption"] - player["ore"])
    available = max(0, player["food"] - spill) + player["food_production"]
    return {"net_production": player["food_production"] - player["food_consumption"],
            "corruption_food_spill": spill,
            "next_food_margin": available - player["food_consumption"],
            "next_food_shortfall": max(0, player["food_consumption"] - available)}


def corruption_payment(player: Mapping) -> dict[str, int]:
    if player["faces_uprising"]:
        return {"ore": 0, "food": 0}
    ore = min(player["corruption"], player["ore"])
    return {"ore": ore, "food": min(player["corruption"] - ore, player["food"])}


def corruption_penalty(payment: Mapping, *, ore_weight: float = .1,
                       food_weight: float = .1) -> float:
    if any(not isfinite(weight) or weight < 0 for weight in (ore_weight, food_weight)):
        raise ValueError("corruption weights must be finite and nonnegative")
    return -(ore_weight * payment["ore"] + food_weight * payment["food"])


def settled_corruption(before_phase: str, before_player: Mapping, action: Mapping,
                       after_phase: str) -> dict[str, int]:
    action_name = action.get("action", action.get("type"))
    settled = ((before_phase == "civil_action" and action_name == "end_turn")
               or (before_phase == "military_discard"
                   and action_name == "discard_military_card"))
    if settled and after_phase != "military_discard":
        return corruption_payment(before_player)
    return {"ore": 0, "food": 0}


def wonder_capital(player: Mapping) -> float:
    unfinished = player["unfinished_wonder"]
    progress = player["unfinished_wonder_progress"]
    wonders = [(unfinished, progress)] if unfinished is not None else []
    wonders.extend((wonder, len(wonder["wonder_costs"]))
                   for wonder in player["completed_wonders"] if not wonder["destroyed"])
    return sum(.35 * log1p(sum(wonder["wonder_costs"])) *
               min(stages, len(wonder["wonder_costs"])) / len(wonder["wonder_costs"])
               for wonder, stages in wonders if wonder["wonder_costs"])


def economic_components(player: Mapping, *, food_mode: str = "reserve",
                        science_weight: float = 1.35) -> dict[str, float]:
    if food_mode not in ("reserve", "balance", "legacy"):
        raise ValueError("unknown food scoring mode")
    if science_weight < 0:
        raise ValueError("science weight must be nonnegative")
    population = player["worker_pool"] + sum(
        technology["workers"] for technology in player["technologies"].values())
    food_need = max(1, (player["population_cost"] or 0) + player["food_consumption"])
    return {
        "ore_production": log1p(max(0, player["ore_production"])),
        "science_production": science_weight * log1p(max(0, player["science_production"])),
        "culture_production": .6 * log1p(max(0, player["culture_production"])),
        "civil_actions": .8 * log1p(max(0, player["civil_actions"])),
        "wonder_capital": wonder_capital(player),
        "net_food": (tanh((player["food_production"] - player["food_consumption"]) / 2)
                     if food_mode == "legacy" else
                     -log1p(max(0, player["food_consumption"] -
                                   player["food"] - player["food_production"]))
                     if food_mode == "reserve" else
                     -log1p(max(0, player["food_consumption"] - player["food_production"]))),
        "food_buffer": tanh(player["food"] / food_need) if food_mode == "legacy" else 0.,
        "ore_stock": .1 * log1p(max(0, player["ore"])) if food_mode == "reserve" else 0.,
        "population": log1p(population),
    }


def potential_delta(before: float, after: float, *, gamma: float = 1,
                    terminal: bool = False) -> float:
    if not 0 < gamma <= 1:
        raise ValueError("gamma must be in (0, 1]")
    return gamma * (0 if terminal else after) - before


def describe(values: list[float]) -> dict[str, float | int]:
    if not values:
        return {"count": 0}
    ordered = sorted(values)
    mean = sum(values) / len(values)
    return {"count": len(values), "mean": mean,
            "std": (sum((value - mean) ** 2 for value in values) / len(values)) ** 0.5,
            "min": ordered[0], "max": ordered[-1],
            "p95_abs": sorted(abs(value) for value in values)[int((len(values) - 1) * .95)],
            "sum": sum(values), "absolute_sum": sum(abs(value) for value in values)}
