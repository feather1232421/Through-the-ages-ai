"""Age II civil-card identities and public-mix quantities.

Only acquisition metadata lives here. Card effects are deliberately absent.
The target ruleset is the balanced base set plus the New Leaders and Wonders
expansion, using the expansion-revised version where a base card was replaced.
"""

from dataclasses import dataclass
from random import Random

from tta.cards.models import CivilCard, CivilKind, TechnologyKind


def _card(card_id: str, name: str, kind: CivilKind, *, copies: int = 1,
          minimum_players: int = 2, edition: str = "base",
          technology_kind: TechnologyKind | None = None,
          wonder_costs: tuple[int, ...] = ()) -> tuple[CivilCard, ...]:
    return tuple(CivilCard(card_id, name, kind, age=2, edition=edition,
                           minimum_players=minimum_players,
                           technology_kind=technology_kind,
                           wonder_costs=wonder_costs)
                 for _ in range(copies))


def _tech(card_id: str, name: str, technology_kind: TechnologyKind, **kwargs
          ) -> tuple[CivilCard, ...]:
    return _card(card_id, name, CivilKind.TECHNOLOGY,
                 technology_kind=technology_kind, **kwargs)


LEADER_POOL = (
    *_card("james_cook", "James Cook", CivilKind.LEADER),
    *_card("maximilien_robespierre", "Maximilien Robespierre", CivilKind.LEADER),
    *_card("johann_sebastian_bach", "Johann Sebastian Bach", CivilKind.LEADER,
           edition="expansion_revision"),
    *_card("isaac_newton", "Isaac Newton", CivilKind.LEADER),
    *_card("william_shakespeare", "William Shakespeare", CivilKind.LEADER,
           edition="expansion_revision"),
    *_card("napoleon_bonaparte", "Napoleon Bonaparte", CivilKind.LEADER,
           edition="expansion_revision"),
    *_card("antoni_gaudi", "Antoni Gaudí", CivilKind.LEADER, edition="expansion"),
    *_card("charles_darwin", "Charles Darwin", CivilKind.LEADER, edition="expansion"),
    *_card("james_watt", "James Watt", CivilKind.LEADER, edition="expansion"),
    *_card("alfred_nobel", "Alfred Nobel", CivilKind.LEADER, edition="expansion"),
    *_card("catherine_the_great", "Catherine the Great", CivilKind.LEADER,
           edition="expansion"),
    *_card("maria_theresa", "Maria Theresa", CivilKind.LEADER, edition="expansion"),
)

WONDER_POOL = (
    *_card("ocean_liner_service", "Ocean Liner Service", CivilKind.WONDER,
           edition="expansion_revision", wonder_costs=(4, 1, 1, 4)),
    *_card("kremlin", "Kremlin", CivilKind.WONDER, wonder_costs=(4, 4, 4)),
    *_card("eiffel_tower", "Eiffel Tower", CivilKind.WONDER,
           wonder_costs=(3, 7, 3)),
    *_card("transcontinental_railroad", "Transcontinental Railroad", CivilKind.WONDER,
           edition="expansion_revision", wonder_costs=(3, 3, 3, 3)),
    *_card("harvard_college", "Harvard College", CivilKind.WONDER,
           edition="expansion", wonder_costs=(3, 3, 5)),
    *_card("statue_of_liberty", "Statue of Liberty", CivilKind.WONDER,
           edition="expansion", wonder_costs=(7, 5)),
    *_card("louvre_museum", "Louvre Museum", CivilKind.WONDER,
           edition="expansion", wonder_costs=(4, 5, 4)),
    *_card("suez_canal", "Suez Canal", CivilKind.WONDER, edition="expansion",
           wonder_costs=(4, 3, 2, 2)),
)

# Cards present at every supported player count. Repeated entries represent
# physical copies because each copy becomes a distinct CardInstance in TTAGame.
BASE_DECK = (
    *_tech("selective_breeding", "Selective Breeding", TechnologyKind.FARM),
    *_tech("coal", "Coal", TechnologyKind.MINE),
    *_tech("scientific_method", "Scientific Method", TechnologyKind.LAB, copies=2),
    *_tech("organized_religion", "Organized Religion", TechnologyKind.TEMPLE,
           copies=2),
    *_tech("team_sports", "Team Sports", TechnologyKind.ARENA),
    *_tech("journalism", "Journalism", TechnologyKind.LIBRARY, copies=2),
    *_tech("opera", "Opera", TechnologyKind.THEATER, copies=2),
    *_tech("riflemen", "Riflemen", TechnologyKind.INFANTRY),
    *_tech("cavalrymen", "Cavalrymen", TechnologyKind.CAVALRY, copies=2),
    *_tech("cannon", "Cannon", TechnologyKind.ARTILLERY),
    *_tech("republic", "Republic", TechnologyKind.GOVERNMENT,
           edition="expansion_revision"),
    *_tech("constitutional_monarchy", "Constitutional Monarchy",
           TechnologyKind.GOVERNMENT),
    *_tech("strategy", "Strategy", TechnologyKind.MILITARY_SPECIAL),
    *_tech("justice_system", "Justice System", TechnologyKind.CIVIL_SPECIAL),
    *_tech("navigation", "Navigation", TechnologyKind.COLONIZATION_SPECIAL),
    *_tech("architecture", "Architecture", TechnologyKind.CONSTRUCTION_SPECIAL),
    *_card("breakthrough_ii", "Breakthrough", CivilKind.ACTION, copies=2),
    *_card("efficient_upgrade_ii", "Efficient Upgrade", CivilKind.ACTION, copies=2),
    *_card("engineering_genius_ii", "Engineering Genius", CivilKind.ACTION),
    *_card("frugality_ii", "Frugality", CivilKind.ACTION),
    *_card("patriotism_ii", "Patriotism", CivilKind.ACTION),
    *_card("reserves_ii", "Reserves", CivilKind.ACTION, copies=2),
    *_card("revolutionary_idea_ii", "Revolutionary Idea", CivilKind.ACTION),
    *_card("rich_land_ii", "Rich Land", CivilKind.ACTION),
    *_card("urban_growth_ii", "Urban Growth", CivilKind.ACTION),
    *_card("wave_of_nationalism_ii", "Wave of Nationalism", CivilKind.ACTION),
)

THREE_PLUS = (
    *_tech("selective_breeding", "Selective Breeding", TechnologyKind.FARM,
           minimum_players=3),
    *_tech("coal", "Coal", TechnologyKind.MINE, minimum_players=3),
    *_tech("riflemen", "Riflemen", TechnologyKind.INFANTRY, minimum_players=3),
    *_tech("cannon", "Cannon", TechnologyKind.ARTILLERY, minimum_players=3),
    *_tech("republic", "Republic", TechnologyKind.GOVERNMENT, minimum_players=3,
           edition="expansion_revision"),
    *_tech("constitutional_monarchy", "Constitutional Monarchy",
           TechnologyKind.GOVERNMENT, minimum_players=3),
    *_tech("architecture", "Architecture", TechnologyKind.CONSTRUCTION_SPECIAL,
           minimum_players=3),
    *_card("frugality_ii", "Frugality", CivilKind.ACTION, minimum_players=3,
           edition="expansion"),
    *_card("urban_growth_ii", "Urban Growth", CivilKind.ACTION,
           minimum_players=3, edition="expansion"),
)

FOUR_ONLY = (
    *_tech("selective_breeding", "Selective Breeding", TechnologyKind.FARM,
           minimum_players=4),
    *_tech("cannon", "Cannon", TechnologyKind.ARTILLERY, minimum_players=4),
)


@dataclass(frozen=True)
class AgeIIMix:
    cards: tuple[CivilCard, ...]
    selected_leaders: tuple[str, ...]
    selected_wonders: tuple[str, ...]
    excluded: tuple[str, ...]


def select_age_ii(player_count: int, rng: Random) -> AgeIIMix:
    if type(player_count) is not int or player_count not in (2, 3, 4):
        raise ValueError("player_count must be 2, 3 or 4")
    leaders = tuple(sorted(rng.sample(LEADER_POOL, 6 if player_count == 2 else 7),
                           key=lambda card: card.id))
    wonders = tuple(sorted(rng.sample(WONDER_POOL, 4 if player_count == 2 else 5),
                           key=lambda card: card.id))
    additional = (() if player_count == 2 else THREE_PLUS)
    if player_count == 4:
        additional += FOUR_ONLY
    selected = {card.id for card in leaders + wonders}
    return AgeIIMix(
        leaders + wonders + BASE_DECK + additional,
        tuple(card.id for card in leaders),
        tuple(card.id for card in wonders),
        tuple(sorted(card.id for card in LEADER_POOL + WONDER_POOL
                     if card.id not in selected)),
    )
