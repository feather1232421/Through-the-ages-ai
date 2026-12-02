"""Immutable card data. IDs are storage references, not model features."""

from dataclasses import dataclass
try:
    from enum import StrEnum
except ImportError:  # Python 3.10, used by the CPU-only release build.
    from enum import Enum

    class StrEnum(str, Enum):
        __str__ = str.__str__
from typing import Literal


class TechnologyKind(StrEnum):
    INFANTRY = "infantry"
    CAVALRY = "cavalry"
    ARTILLERY = "artillery"
    AIR_FORCE = "air_force"
    FARM = "farm"
    MINE = "mine"
    LAB = "lab"
    TEMPLE = "temple"
    LIBRARY = "library"
    THEATER = "theater"
    ARENA = "arena"
    GOVERNMENT = "government"
    MILITARY_SPECIAL = "military_special"
    CIVIL_SPECIAL = "civil_special"
    COLONIZATION_SPECIAL = "colonization_special"
    CONSTRUCTION_SPECIAL = "construction_special"


class CivilKind(StrEnum):
    LEADER = "leader"
    WONDER = "wonder"
    ACTION = "action"
    TECHNOLOGY = "technology"


@dataclass(frozen=True)
class CivilCard:
    """Acquisition metadata; implemented effects live in engine rule modules."""

    id: str
    name_en: str
    kind: CivilKind
    age: int = 0
    edition: str = "base"
    minimum_players: int = 2
    technology_kind: TechnologyKind | None = None
    wonder_costs: tuple[int, ...] = ()
    wonder_cost_kind: Literal["ore", "food"] = "ore"


@dataclass(frozen=True)
class CardInstance:
    id: str
    card: CivilCard


class MilitaryKind(StrEnum):
    EVENT = "event"
    TERRITORY = "territory"
    TACTIC = "tactic"
    BONUS = "bonus"
    TREATY = "treaty"
    AGGRESSION = "aggression"
    WAR = "war"


@dataclass(frozen=True)
class MilitaryCard:
    id: str
    name_en: str
    kind: MilitaryKind
    age: int = 0
    edition: str = "base"


URBAN_BUILDING_KINDS = frozenset({
    TechnologyKind.LAB,
    TechnologyKind.TEMPLE,
    TechnologyKind.LIBRARY,
    TechnologyKind.THEATER,
    TechnologyKind.ARENA,
})

CIVIL_WORKER_TECHNOLOGY_KINDS = frozenset({
    TechnologyKind.FARM,
    TechnologyKind.MINE,
    *URBAN_BUILDING_KINDS,
})

MILITARY_UNIT_TECHNOLOGY_KINDS = frozenset({
    TechnologyKind.INFANTRY,
    TechnologyKind.CAVALRY,
    TechnologyKind.ARTILLERY,
    TechnologyKind.AIR_FORCE,
})

SPECIAL_TECHNOLOGY_KINDS = frozenset({
    TechnologyKind.MILITARY_SPECIAL,
    TechnologyKind.CIVIL_SPECIAL,
    TechnologyKind.COLONIZATION_SPECIAL,
    TechnologyKind.CONSTRUCTION_SPECIAL,
})


def civil_card_color(card: CivilCard) -> str:
    """Rules color category, independent of the frontend's CSS palette."""
    if card.kind == CivilKind.LEADER:
        return "green"
    if card.kind == CivilKind.ACTION:
        return "yellow"
    if card.kind == CivilKind.WONDER:
        return "purple"
    return technology_color(card.technology_kind)


def technology_color(kind: TechnologyKind | None) -> str:
    """Shared color category for both card instances and initial technologies."""
    if kind in {TechnologyKind.FARM, TechnologyKind.MINE}:
        return "brown"
    if kind in URBAN_BUILDING_KINDS:
        return "gray"
    if kind in MILITARY_UNIT_TECHNOLOGY_KINDS:
        return "red"
    if kind == TechnologyKind.GOVERNMENT:
        return "orange"
    if kind in SPECIAL_TECHNOLOGY_KINDS:
        return "blue"
    raise ValueError("civil card has no rules color")


@dataclass(frozen=True)
class TechnologyDefinition:
    """Technology rules data, including technologies printed on player boards.

    This definition does not imply a movable physical card or deck instance.
    """

    id: str
    name_en: str
    name_zh: str
    kind: TechnologyKind
    age: int = 0  # A = 0, I = 1, II = 2, III = 3
    research_cost: int | None = None
    revolution_cost: int | None = None
    build_cost: int | None = None
    food: int = 0
    ore: int = 0
    ore_production: int = 0  # Flat resource production, not value per mine token.
    science_production: int = 0  # Points per worker during production.
    culture_production: int = 0
    # Worker technologies contribute these values per worker. Governments and
    # special technologies contribute them once while they are in play.
    strength: int = 0
    happiness: int = 0
    civil_actions: int = 0
    military_actions: int = 0
    urban_building_limit: int | None = None
    colonization_bonus: int = 0
    # Blue tokens gained while this technology is in play. They enter the bank;
    # losing them may also require returning tokens from farms or mines.
    blue_token_bonus: int = 0
    # Indexed by the urban building's age (A, I, II, III).
    urban_building_cost_reduction: tuple[int, int, int, int] = (0, 0, 0, 0)
    wonder_stages_per_action: int = 1
