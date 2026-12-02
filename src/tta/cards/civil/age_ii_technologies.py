"""Implemented Age II civil technologies from the adopted card sheets.

The project uses the expansion-revised Republic.  All other definitions in
this module are transcribed from the base Age II technology cards.
"""

from tta.cards.models import TechnologyDefinition, TechnologyKind as Kind


SELECTIVE_BREEDING = TechnologyDefinition(
    "selective_breeding", "Selective Breeding", "选择性育种", Kind.FARM,
    age=2, research_cost=5, build_cost=6, food=3,
)
COAL = TechnologyDefinition(
    "coal", "Coal", "煤矿", Kind.MINE,
    age=2, research_cost=7, build_cost=8, ore=3,
)
SCIENTIFIC_METHOD = TechnologyDefinition(
    "scientific_method", "Scientific Method", "科学理论", Kind.LAB,
    age=2, research_cost=6, build_cost=8, science_production=3,
)
ORGANIZED_RELIGION = TechnologyDefinition(
    "organized_religion", "Organized Religion", "组织化宗教", Kind.TEMPLE,
    age=2, research_cost=4, build_cost=7,
    culture_production=1, happiness=3,
)
TEAM_SPORTS = TechnologyDefinition(
    "team_sports", "Team Sports", "团队体育", Kind.ARENA,
    age=2, research_cost=5, build_cost=5, strength=2, happiness=3,
)
JOURNALISM = TechnologyDefinition(
    "journalism", "Journalism", "新闻业", Kind.LIBRARY,
    age=2, research_cost=6, build_cost=8,
    science_production=2, culture_production=2,
)
OPERA = TechnologyDefinition(
    "opera", "Opera", "歌剧", Kind.THEATER,
    age=2, research_cost=7, build_cost=8,
    culture_production=3, happiness=1,
)

RIFLEMEN = TechnologyDefinition(
    "riflemen", "Riflemen", "火枪手", Kind.INFANTRY,
    age=2, research_cost=6, build_cost=5, strength=3,
)
CAVALRYMEN = TechnologyDefinition(
    "cavalrymen", "Cavalrymen", "近代骑兵", Kind.CAVALRY,
    age=2, research_cost=6, build_cost=5, strength=3,
)
CANNON = TechnologyDefinition(
    "cannon", "Cannon", "加农炮", Kind.ARTILLERY,
    age=2, research_cost=6, build_cost=5, strength=3,
)

CONSTITUTIONAL_MONARCHY = TechnologyDefinition(
    "constitutional_monarchy", "Constitutional Monarchy", "君主立宪政体",
    Kind.GOVERNMENT, age=2, research_cost=12, revolution_cost=6,
    civil_actions=6, military_actions=4, urban_building_limit=3,
)
REPUBLIC = TechnologyDefinition(
    "republic", "Republic", "共和制政体", Kind.GOVERNMENT,
    age=2, research_cost=11, revolution_cost=2,
    civil_actions=7, military_actions=2, urban_building_limit=3,
)

STRATEGY = TechnologyDefinition(
    "strategy", "Strategy", "战略", Kind.MILITARY_SPECIAL,
    age=2, research_cost=8, strength=3, military_actions=2,
)
JUSTICE_SYSTEM = TechnologyDefinition(
    "justice_system", "Justice System", "司法体系", Kind.CIVIL_SPECIAL,
    age=2, research_cost=7, civil_actions=1, blue_token_bonus=3,
)
NAVIGATION = TechnologyDefinition(
    "navigation", "Navigation", "航海学", Kind.COLONIZATION_SPECIAL,
    age=2, research_cost=6, strength=2, colonization_bonus=3,
)
ARCHITECTURE = TechnologyDefinition(
    "architecture", "Architecture", "建筑学", Kind.CONSTRUCTION_SPECIAL,
    age=2, research_cost=6,
    urban_building_cost_reduction=(0, 1, 2, 2),
    wonder_stages_per_action=3,
)


AGE_II_WORKER_TECHNOLOGIES = (
    SELECTIVE_BREEDING,
    COAL,
    SCIENTIFIC_METHOD,
    ORGANIZED_RELIGION,
    TEAM_SPORTS,
    JOURNALISM,
    OPERA,
)
AGE_II_MILITARY_UNIT_TECHNOLOGIES = (RIFLEMEN, CAVALRYMEN, CANNON)
AGE_II_GOVERNMENTS = (CONSTITUTIONAL_MONARCHY, REPUBLIC)
AGE_II_SPECIAL_TECHNOLOGIES = (
    JUSTICE_SYSTEM,
    ARCHITECTURE,
    NAVIGATION,
    STRATEGY,
)
AGE_II_CIVIL_TECHNOLOGIES = (
    *AGE_II_WORKER_TECHNOLOGIES,
    *AGE_II_MILITARY_UNIT_TECHNOLOGIES,
    *AGE_II_GOVERNMENTS,
    *AGE_II_SPECIAL_TECHNOLOGIES,
)
AGE_II_CIVIL_TECHNOLOGIES_BY_ID = {
    technology.id: technology for technology in AGE_II_CIVIL_TECHNOLOGIES
}
