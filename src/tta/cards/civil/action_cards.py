"""Implemented civil action-card rules data."""

from dataclasses import dataclass

from tta.cards.models import TechnologyKind, URBAN_BUILDING_KINDS


@dataclass(frozen=True)
class DevelopmentDiscount:
    allowed_kinds: frozenset[TechnologyKind]
    resources: int


@dataclass(frozen=True)
class StoredGoodsGain:
    food: int
    resources: int


IMMEDIATE_ACTION_CARD_IDS = frozenset({
    "cultural_heritage",
    "cultural_heritage_i",
    "patriotism",
    "patriotism_i",
    "patriotism_ii",
    "revolutionary_idea_ii",
    "wave_of_nationalism_ii",
    "endowment_for_the_arts",
    "military_build_up",
    "patriotism_iii",
    "revolutionary_idea_iii",
})

DEVELOPMENT_DISCOUNTS = {
    "rich_land": DevelopmentDiscount(
        frozenset({TechnologyKind.FARM, TechnologyKind.MINE}), 1,
    ),
    "rich_land_i": DevelopmentDiscount(
        frozenset({TechnologyKind.FARM, TechnologyKind.MINE}), 2,
    ),
    "rich_land_ii": DevelopmentDiscount(
        frozenset({TechnologyKind.FARM, TechnologyKind.MINE}), 3,
    ),
    "urban_growth": DevelopmentDiscount(URBAN_BUILDING_KINDS, 1),
    "urban_growth_i": DevelopmentDiscount(URBAN_BUILDING_KINDS, 2),
    "urban_growth_ii": DevelopmentDiscount(URBAN_BUILDING_KINDS, 3),
    "urban_growth_iii": DevelopmentDiscount(URBAN_BUILDING_KINDS, 4),
}

UPGRADE_DISCOUNTS = {
    "efficient_upgrade_ii": DevelopmentDiscount(
        frozenset({TechnologyKind.FARM, TechnologyKind.MINE})
        | URBAN_BUILDING_KINDS, 3,
    ),
    "efficient_upgrade_iii": DevelopmentDiscount(
        frozenset({TechnologyKind.FARM, TechnologyKind.MINE})
        | URBAN_BUILDING_KINDS, 4,
    ),
}

POPULATION_FOOD_GAINS = {
    "frugality": 1,
    "frugality_i": 2,
    "frugality_ii": 3,
}

STORED_GOODS_GAINS = {
    "stockpile": StoredGoodsGain(food=1, resources=1),
}

RESERVE_GAINS = {
    "reserves": 2,
    "reserves_ii": 3,
    "reserves_iii": 4,
}

WONDER_STAGE_DISCOUNTS = {
    "engineering_genius": 2,
    "engineering_genius_i": 3,
    "engineering_genius_ii": 4,
    "engineering_genius_iii": 5,
}

TECHNOLOGY_SCIENCE_GAINS = {
    "breakthrough": 2,
    "breakthrough_ii": 3,
}

IMPLEMENTED_ACTION_CARD_IDS = frozenset({
    *IMMEDIATE_ACTION_CARD_IDS,
    *DEVELOPMENT_DISCOUNTS,
    *UPGRADE_DISCOUNTS,
    *POPULATION_FOOD_GAINS,
    *STORED_GOODS_GAINS,
    *RESERVE_GAINS,
    *WONDER_STAGE_DISCOUNTS,
    *TECHNOLOGY_SCIENCE_GAINS,
})
