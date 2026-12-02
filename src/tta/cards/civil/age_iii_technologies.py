"""Age III technology values transcribed from the local base/revision sheets.

The New Leaders and Wonders revisions replace Professional Sports, Communism,
and Fundamentalism.  Their printed values are used here, not the base versions.
"""

from tta.cards.models import TechnologyDefinition, TechnologyKind as Kind


MECHANIZED_AGRICULTURE = TechnologyDefinition(
    "mechanized_agriculture", "Mechanized Agriculture", "机械化农业",
    Kind.FARM, age=3, research_cost=7, build_cost=8, food=5,
)
OIL = TechnologyDefinition(
    "oil", "Oil", "油矿", Kind.MINE,
    age=3, research_cost=9, build_cost=11, ore=5,
)
COMPUTERS = TechnologyDefinition(
    "computers", "Computers", "计算机", Kind.LAB,
    age=3, research_cost=8, build_cost=11, science_production=5,
)
PROFESSIONAL_SPORTS = TechnologyDefinition(
    "professional_sports", "Professional Sports", "体育竞技", Kind.ARENA,
    age=3, research_cost=7, build_cost=7, strength=4, happiness=4,
)
MULTIMEDIA = TechnologyDefinition(
    "multimedia", "Multimedia", "多媒体", Kind.LIBRARY,
    age=3, research_cost=9, build_cost=11,
    science_production=3, culture_production=3,
)
MOVIES = TechnologyDefinition(
    "movies", "Movies", "电影", Kind.THEATER,
    age=3, research_cost=10, build_cost=11,
    culture_production=4, happiness=1,
)

MODERN_INFANTRY = TechnologyDefinition(
    "modern_infantry", "Modern Infantry", "现代步兵", Kind.INFANTRY,
    age=3, research_cost=10, build_cost=7, strength=5,
)
TANKS = TechnologyDefinition(
    "tanks", "Tanks", "坦克", Kind.CAVALRY,
    age=3, research_cost=9, build_cost=7, strength=5,
)
ROCKETS = TechnologyDefinition(
    "rockets", "Rockets", "火箭", Kind.ARTILLERY,
    age=3, research_cost=8, build_cost=7, strength=5,
)
AIR_FORCES = TechnologyDefinition(
    "air_forces", "Air Forces", "战斗机", Kind.AIR_FORCE,
    age=3, research_cost=12, build_cost=7, strength=5,
)

COMMUNISM = TechnologyDefinition(
    "communism", "Communism", "共产主义政体", Kind.GOVERNMENT,
    age=3, research_cost=18, revolution_cost=1,
    civil_actions=7, military_actions=5, urban_building_limit=4,
    happiness=-1, ore_production=1,
)
FUNDAMENTALISM = TechnologyDefinition(
    "fundamentalism", "Fundamentalism", "原教旨主义政体",
    Kind.GOVERNMENT, age=3, research_cost=16, revolution_cost=5,
    civil_actions=6, military_actions=5, urban_building_limit=4,
    strength=6, science_production=-2,
)
DEMOCRACY = TechnologyDefinition(
    "democracy", "Democracy", "民主制政体", Kind.GOVERNMENT,
    age=3, research_cost=17, revolution_cost=9,
    civil_actions=7, military_actions=3, urban_building_limit=4,
    culture_production=3,
)

MILITARY_THEORY = TechnologyDefinition(
    "military_theory", "Military Theory", "军事理论",
    Kind.MILITARY_SPECIAL, age=3, research_cost=11,
    strength=5, military_actions=3,
)
CIVIL_SERVICE = TechnologyDefinition(
    "civil_service", "Civil Service", "行政服务",
    Kind.CIVIL_SPECIAL, age=3, research_cost=10,
    civil_actions=2, blue_token_bonus=3,
)
SATELLITES = TechnologyDefinition(
    "satellites", "Satellites", "人造卫星",
    Kind.COLONIZATION_SPECIAL, age=3, research_cost=8,
    strength=3, colonization_bonus=4,
)
ENGINEERING = TechnologyDefinition(
    "engineering", "Engineering", "工程学",
    Kind.CONSTRUCTION_SPECIAL, age=3, research_cost=9,
    urban_building_cost_reduction=(0, 1, 2, 3),
    wonder_stages_per_action=4,
)

AGE_III_WORKER_TECHNOLOGIES = (
    MECHANIZED_AGRICULTURE, OIL, COMPUTERS, PROFESSIONAL_SPORTS,
    MULTIMEDIA, MOVIES,
)
AGE_III_MILITARY_UNIT_TECHNOLOGIES = (
    MODERN_INFANTRY, TANKS, ROCKETS, AIR_FORCES,
)
AGE_III_GOVERNMENTS = (COMMUNISM, FUNDAMENTALISM, DEMOCRACY)
AGE_III_SPECIAL_TECHNOLOGIES = (
    CIVIL_SERVICE, ENGINEERING, SATELLITES, MILITARY_THEORY,
)
AGE_III_CIVIL_TECHNOLOGIES = (
    *AGE_III_WORKER_TECHNOLOGIES,
    *AGE_III_MILITARY_UNIT_TECHNOLOGIES,
    *AGE_III_GOVERNMENTS,
    *AGE_III_SPECIAL_TECHNOLOGIES,
)
