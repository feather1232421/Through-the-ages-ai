"""Implemented Age I civil technologies from the new-edition card sheet."""

from tta.cards.models import TechnologyDefinition, TechnologyKind as Kind


IRON = TechnologyDefinition(
    "iron", "Iron", "铁矿", Kind.MINE,
    age=1, research_cost=5, build_cost=5, ore=2,
)
IRRIGATION = TechnologyDefinition(
    "irrigation", "Irrigation", "灌溉", Kind.FARM,
    age=1, research_cost=3, build_cost=4, food=2,
)
PRINTING_PRESS = TechnologyDefinition(
    "printing_press", "Printing Press", "印刷术", Kind.LIBRARY,
    age=1, research_cost=3, build_cost=3,
    science_production=1, culture_production=1,
)
ALCHEMY = TechnologyDefinition(
    "alchemy", "Alchemy", "炼金术", Kind.LAB,
    age=1, research_cost=4, build_cost=6, science_production=2,
)
THEOLOGY = TechnologyDefinition(
    "theology", "Theology", "神学", Kind.TEMPLE,
    age=1, research_cost=2, build_cost=5,
    culture_production=1, happiness=2,
)
BREAD_AND_CIRCUSES = TechnologyDefinition(
    "bread_and_circuses", "Bread and Circuses", "面包和马戏", Kind.ARENA,
    age=1, research_cost=3, build_cost=3, strength=1, happiness=2,
)
DRAMA = TechnologyDefinition(
    "drama", "Drama", "戏剧", Kind.THEATER,
    age=1, research_cost=3, build_cost=4,
    culture_production=2, happiness=1,
)

SWORDSMEN = TechnologyDefinition(
    "swordsmen", "Swordsmen", "剑士", Kind.INFANTRY,
    age=1, research_cost=4, build_cost=3, strength=2,
)
KNIGHTS = TechnologyDefinition(
    "knights", "Knights", "骑士", Kind.CAVALRY,
    age=1, research_cost=5, build_cost=3, strength=2,
)

MONARCHY = TechnologyDefinition(
    "monarchy", "Monarchy", "君主制政体", Kind.GOVERNMENT,
    age=1, research_cost=8, revolution_cost=2,
    civil_actions=5, military_actions=3, urban_building_limit=3,
)
THEOCRACY = TechnologyDefinition(
    "theocracy", "Theocracy", "神权政体", Kind.GOVERNMENT,
    age=1, research_cost=6, revolution_cost=1,
    culture_production=1, strength=1, happiness=1,
    civil_actions=4, military_actions=3, urban_building_limit=3,
)

CODE_OF_LAWS = TechnologyDefinition(
    "code_of_laws", "Code of Laws", "法典", Kind.CIVIL_SPECIAL,
    age=1, research_cost=6, civil_actions=1,
)
MASONRY = TechnologyDefinition(
    "masonry", "Masonry", "砖石建筑", Kind.CONSTRUCTION_SPECIAL,
    age=1, research_cost=3,
    urban_building_cost_reduction=(0, 1, 1, 1),
    wonder_stages_per_action=2,
)
WARFARE = TechnologyDefinition(
    "warfare", "Warfare", "战争机构", Kind.MILITARY_SPECIAL,
    age=1, research_cost=5, strength=1, military_actions=1,
)
CARTOGRAPHY = TechnologyDefinition(
    "cartography", "Cartography", "制图学", Kind.COLONIZATION_SPECIAL,
    age=1, research_cost=4, strength=1, colonization_bonus=2,
)


AGE_I_WORKER_TECHNOLOGIES = (
    IRON,
    IRRIGATION,
    PRINTING_PRESS,
    ALCHEMY,
    THEOLOGY,
    BREAD_AND_CIRCUSES,
    DRAMA,
)

AGE_I_WORKER_TECHNOLOGIES_BY_ID = {
    technology.id: technology for technology in AGE_I_WORKER_TECHNOLOGIES
}

AGE_I_GOVERNMENTS = (MONARCHY, THEOCRACY)
AGE_I_SPECIAL_TECHNOLOGIES = (
    CODE_OF_LAWS,
    MASONRY,
    WARFARE,
    CARTOGRAPHY,
)
AGE_I_MILITARY_UNIT_TECHNOLOGIES = (SWORDSMEN, KNIGHTS)
AGE_I_CIVIL_TECHNOLOGIES = (
    *AGE_I_WORKER_TECHNOLOGIES,
    *AGE_I_MILITARY_UNIT_TECHNOLOGIES,
    *AGE_I_GOVERNMENTS,
    *AGE_I_SPECIAL_TECHNOLOGIES,
)
AGE_I_CIVIL_TECHNOLOGIES_BY_ID = {
    technology.id: technology for technology in AGE_I_CIVIL_TECHNOLOGIES
}
