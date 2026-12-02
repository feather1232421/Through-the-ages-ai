"""Realized ordinary-turn income for experimental training rewards."""

from tta.cards.models import TechnologyKind
from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
from tta.engine.actions import (Build, ChangeGovernment, DevelopTechnology,
                                DiscardMilitaryCard, EndTurn, IncreasePopulation,
                                PlayPopulationActionCard, PlayTechnologyActionCard,
                                TakeCard)
from tta.engine.game import TTAGame


INCOME_V3_TAKE_MULTIPLIER = .5
INCOME_V3_DEVELOP_MULTIPLIER = 1.5
INCOME_V3_AGE_III_FACTOR = .3
INCOME_V4_UNUSED_CIVIL_PENALTY = .001
INCOME_V4_CORRUPTION_PENALTY = .001
INCOME_V4_UPRISING_PENALTY = .02
INCOME_V4_GOVERNMENT_CIVIL_BONUS = .005
INCOME_V4_POPULATION_BONUS = .002
INCOME_V5_CIVIL_CAPACITY_BONUS = .005
INCOME_V5_CIVIL_CAPACITY_CAP = 6
INCOME_V5_DISCONTENT_PENALTY = .002


def income_v4_population_reward(action: object, *, scale: float) -> float:
    """Reward a deliberate population action, once per action."""
    if scale < 0:
        raise ValueError("population reward scale must be nonnegative")
    return (scale if isinstance(action, (IncreasePopulation, PlayPopulationActionCard))
            else 0.)


def income_v4_government_reward(action: object, *, before_civil_actions: int,
                                after_civil_actions: int, scale: float) -> float:
    """Reward civil-action capacity gained from adopting a government."""
    if scale < 0:
        raise ValueError("government reward scale must be nonnegative")
    government_action = (isinstance(action, ChangeGovernment)
                         or (isinstance(action, PlayTechnologyActionCard)
                             and CIVIL_TECHNOLOGIES_BY_ID[action.technology_id].kind
                             == TechnologyKind.GOVERNMENT))
    return (scale * max(0, after_civil_actions - before_civil_actions)
            if government_action else 0.)


def income_v5_civil_capacity_reward(previous_high: int, current_capacity: int,
                                    *, scale: float,
                                    cap: int = INCOME_V5_CIVIL_CAPACITY_CAP
                                    ) -> tuple[float, int]:
    """Reward a player's newly reached white-action capacity, from any source.

    Return both the reward and the updated historical high. A later loss and
    regain of the same capacity cannot earn the reward twice.
    """
    if min(previous_high, current_capacity, scale) < 0 or cap <= 0:
        raise ValueError("capacity, reward scale and cap must be nonnegative")
    gained = max(0, min(current_capacity, cap) - min(previous_high, cap))
    return scale * gained, max(previous_high, current_capacity)


def income_v4_turn_penalties(action: object, *, phase: str, player: dict,
                             unused_civil_scale: float,
                             corruption_scale: float,
                             uprising_scale: float, age: int = 0,
                             discontent_scale: float = 0.) -> dict[str, float]:
    """Penalize end-of-turn losses on the acting player's decision only."""
    if min(unused_civil_scale, corruption_scale, uprising_scale,
           discontent_scale) < 0:
        raise ValueError("income_v4 penalty scales must be nonnegative")
    if phase != "civil_action" or not isinstance(action, EndTurn):
        return {"unused_civil": 0., "corruption": 0.,
                "uprising": 0., "discontent": 0.}
    uprising = bool(player["faces_uprising"])
    return {
        "unused_civil": -unused_civil_scale * player["available_civil_actions"],
        "corruption": 0. if uprising else -corruption_scale * player["corruption"],
        "uprising": -uprising_scale if uprising else 0.,
        "discontent": (-discontent_scale * player["discontent_workers"]
                       if age in (2, 3) and not uprising else 0.),
    }


class OrdinaryIncomeRecorder:
    def __init__(self, game: TTAGame) -> None:
        self.game = game
        self._original_production = game._produce_stored_goods
        self.credits = [{"food": 0, "ore": 0} for _ in game.players]
        game._produce_stored_goods = self._record_production

    def _record_production(self, player_id: int, kind: TechnologyKind) -> None:
        resource = "food" if kind == TechnologyKind.FARM else "ore"
        before = getattr(self.game.players[player_id], resource)
        self._original_production(player_id, kind)
        self.credits[player_id][resource] += max(
            0, getattr(self.game.players[player_id], resource) - before)

    def begin_step(self) -> None:
        self.credits = [{"food": 0, "ore": 0} for _ in self.game.players]

    def settled_income(self, actor: int, action: object, before_phase: str,
                       science_before: int) -> dict[str, int] | None:
        settled = ((before_phase == "civil_action" and isinstance(action, EndTurn))
                   or (before_phase == "military_discard"
                       and isinstance(action, DiscardMilitaryCard)))
        if not settled or self.game.phase == "military_discard":
            return None
        return {**self.credits[actor],
                "science": max(0, self.game.players[actor].science - science_before)}


def income_reward(income: dict[str, int], *, age: int, scale: float = .001) -> float:
    if scale <= 0 or age not in range(5):
        raise ValueError("income scale and age must be valid")
    science_weight = 2. if age <= 2 else 1. if age == 3 else .25
    food_weight = .75 if age <= 1 else 1. if age <= 3 else .5
    return scale * (income["ore"] + food_weight * income["food"]
                    + science_weight * income["science"])


def income_reward_v2(income: dict[str, int], *, age: int,
                     age_iii_deck_remaining: int | None = None,
                     age_iii_deck_total: int | None = None,
                     ore_weights: tuple[float, float, float, float] | None = None,
                     food_weights: tuple[float, float, float, float] | None = None,
                     scale: float = .001) -> float:
    """Reward realized income with age-specific weights and a late-III split."""
    if scale <= 0 or age not in range(5):
        raise ValueError("income scale and age must be valid")
    if ore_weights is not None and (len(ore_weights) != 4 or
                                    any(weight < 0 for weight in ore_weights)):
        raise ValueError("ore weights must contain four nonnegative values")
    if food_weights is not None and (len(food_weights) != 4 or
                                     any(weight < 0 for weight in food_weights)):
        raise ValueError("food weights must contain four nonnegative values")
    if age == 3:
        if (age_iii_deck_remaining is None or age_iii_deck_total is None
                or age_iii_deck_total <= 0
                or not 0 <= age_iii_deck_remaining <= age_iii_deck_total):
            raise ValueError("age III civil deck progress must be valid")
        science_weight = (1.5 if 2 * age_iii_deck_remaining > age_iii_deck_total
                          else .5)
    else:
        science_weight = 2. if age <= 2 else .25
    stage = (0 if age <= 1 else 1 if age == 2 else
             2 if age == 3 and 2 * age_iii_deck_remaining > age_iii_deck_total
             else 3)
    food_weight = (food_weights[stage] if food_weights is not None else
                   .75 if age <= 1 or age == 3 else 1.25 if age == 2 else .5)
    if ore_weights is None:
        ore_weight = 1.25 if age == 3 else 1.
    else:
        ore_weight = ore_weights[stage]
    return scale * (ore_weight * income["ore"] + food_weight * income["food"]
                    + science_weight * income["science"])


def income_v3_progress_event(action: object, *, taken_card_id: str | None,
                             rewarded: set[tuple[str, str]],
                             income_scale: float) -> tuple[str, str, float] | None:
    """One-time farm/mine acquisition or research bonus, before applying action.

    The caller adds the returned (stage, technology ID) to ``rewarded`` only
    after the engine successfully applies the action.
    """
    if income_scale <= 0:
        raise ValueError("income scale must be positive")
    if isinstance(action, TakeCard):
        stage, card_id, multiplier = "take", taken_card_id, INCOME_V3_TAKE_MULTIPLIER
    elif isinstance(action, (DevelopTechnology, PlayTechnologyActionCard)):
        stage, card_id, multiplier = ("develop", action.technology_id,
                                      INCOME_V3_DEVELOP_MULTIPLIER)
    else:
        return None
    technology = CIVIL_TECHNOLOGIES_BY_ID.get(card_id)
    if (technology is None
            or technology.kind not in (TechnologyKind.FARM, TechnologyKind.MINE)
            or (stage, card_id) in rewarded):
        return None
    age_factor = INCOME_V3_AGE_III_FACTOR if technology.age == 3 else 1.
    return stage, card_id, income_scale * multiplier * age_factor


def opening_bronze_reward(action: object, *, age: int, phase: str,
                          first_age_i_turn_ended: bool, already_rewarded: bool,
                          bonus: float) -> float:
    """Reward one Bronze build on a player's first post-opening civil turn."""
    if bonus < 0:
        raise ValueError("opening bronze bonus must be nonnegative")
    return (bonus if bonus and age == 1 and phase == "civil_action"
            and not first_age_i_turn_ended and not already_rewarded
            and isinstance(action, Build) and action.technology_id == "bronze"
            else 0.)
