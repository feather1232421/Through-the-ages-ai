"""Six starting technologies, from the new-edition player board."""

from tta.cards.models import TechnologyDefinition, TechnologyKind as Kind

WARRIORS = TechnologyDefinition("warriors", "Warriors", "战士", Kind.INFANTRY,
                         build_cost=2, strength=1)
AGRICULTURE = TechnologyDefinition("agriculture", "Agriculture", "农业", Kind.FARM,
                            build_cost=2, food=1)
BRONZE = TechnologyDefinition("bronze", "Bronze", "铜矿", Kind.MINE,
                       build_cost=2, ore=1)
PHILOSOPHY = TechnologyDefinition("philosophy", "Philosophy", "哲学", Kind.LAB,
                           build_cost=3, science_production=1)
RELIGION = TechnologyDefinition("religion", "Religion", "宗教", Kind.TEMPLE,
                         build_cost=3, culture_production=1, happiness=1)
DESPOTISM = TechnologyDefinition("despotism", "Despotism", "专制", Kind.GOVERNMENT,
                          civil_actions=4, military_actions=2,
                          urban_building_limit=2)

STARTING_TECHNOLOGIES = (
    WARRIORS, AGRICULTURE, BRONZE, PHILOSOPHY, RELIGION, DESPOTISM,
)
