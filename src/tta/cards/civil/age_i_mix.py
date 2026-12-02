"""Age I deck metadata needed for setup and the A-to-I transition.

Card effects are deliberately absent. Counts follow the new-edition sheets and
the expansion's 3+ Rich Land plus public leader/wonder mix.
"""

from dataclasses import dataclass
from random import Random

from tta.cards.models import CivilCard, CivilKind, TechnologyKind


def _card(card_id: str, name: str, kind: CivilKind, *, copies: int = 1,
          minimum_players: int = 2, edition: str = "base",
          technology_kind: TechnologyKind | None = None,
          wonder_costs: tuple[int, ...] = ()) -> tuple[CivilCard, ...]:
    return tuple(CivilCard(card_id, name, kind, age=1, edition=edition,
                           minimum_players=minimum_players,
                           technology_kind=technology_kind,
                           wonder_costs=wonder_costs)
                 for _ in range(copies))


def _tech(card_id: str, name: str, technology_kind: TechnologyKind, **kwargs
          ) -> tuple[CivilCard, ...]:
    return _card(card_id, name, CivilKind.TECHNOLOGY,
                 technology_kind=technology_kind, **kwargs)


LEADER_POOL = (
    *_card("joan_of_arc", "Joan of Arc", CivilKind.LEADER),
    *_card("christopher_columbus", "Christopher Columbus", CivilKind.LEADER),
    *_card("leonardo_da_vinci", "Leonardo da Vinci", CivilKind.LEADER),
    *_card("michelangelo", "Michelangelo", CivilKind.LEADER,
           edition="expansion_revision"),
    *_card("frederick_barbarossa", "Frederick Barbarossa", CivilKind.LEADER),
    *_card("genghis_khan", "Genghis Khan", CivilKind.LEADER),
    *(card for key, name in (
        ("isabella_of_castile", "Isabella of Castile"),
        ("nostradamus", "Nostradamus"), ("jan_zizka", "Jan Zizka"),
        ("saladin", "Saladin"), ("eleanor_of_aquitaine", "Eleanor of Aquitaine"),
        ("johannes_gutenberg", "Johannes Gutenberg"),
    ) for card in _card(key, name, CivilKind.LEADER, edition="expansion")),
)
WONDER_POOL = (
    *_card("universitas_carolina", "Universitas Carolina", CivilKind.WONDER,
           wonder_costs=(3, 3, 3)),
    *_card("great_wall", "Great Wall", CivilKind.WONDER,
           wonder_costs=(2, 2, 3, 2)),
    *_card("taj_mahal", "Taj Mahal", CivilKind.WONDER,
           wonder_costs=(2, 4, 2)),
    *_card("st_peters_basilica", "St. Peter's Basilica", CivilKind.WONDER,
           edition="expansion_revision", wonder_costs=(1, 6, 1)),
    *_card("machu_picchu", "Machu Picchu", CivilKind.WONDER,
           edition="expansion", wonder_costs=(2, 3, 4)),
    *_card("himeji_castle", "Himeji Castle", CivilKind.WONDER,
           edition="expansion", wonder_costs=(4, 5)),
    *_card("forbidden_city", "Forbidden City", CivilKind.WONDER,
           edition="expansion", wonder_costs=(1, 3, 3, 1)),
    *_card("silk_road", "Silk Road", CivilKind.WONDER,
           edition="expansion", wonder_costs=(2, 1, 1, 1, 2)),
)

# Cards available at every supported player count.
BASE_DECK = (
    *_tech("monarchy", "Monarchy", TechnologyKind.GOVERNMENT),
    *_tech("theocracy", "Theocracy", TechnologyKind.GOVERNMENT),
    *_tech("swordsmen", "Swordsmen", TechnologyKind.INFANTRY, copies=2),
    *_tech("knights", "Knights", TechnologyKind.CAVALRY, copies=2),
    *_tech("printing_press", "Printing Press", TechnologyKind.LIBRARY, copies=2),
    *_tech("alchemy", "Alchemy", TechnologyKind.LAB, copies=2),
    *_tech("theology", "Theology", TechnologyKind.TEMPLE),
    *_tech("bread_and_circuses", "Bread and Circuses", TechnologyKind.ARENA),
    *_tech("drama", "Drama", TechnologyKind.THEATER),
    *_tech("iron", "Iron", TechnologyKind.MINE, copies=2),
    *_tech("irrigation", "Irrigation", TechnologyKind.FARM, copies=2),
    *_tech("code_of_laws", "Code of Laws", TechnologyKind.CIVIL_SPECIAL),
    *_tech("masonry", "Masonry", TechnologyKind.CONSTRUCTION_SPECIAL),
    *_tech("warfare", "Warfare", TechnologyKind.MILITARY_SPECIAL),
    *_tech("cartography", "Cartography", TechnologyKind.COLONIZATION_SPECIAL),
    *_card("rich_land_i", "Rich Land", CivilKind.ACTION, copies=2),
    *_card("engineering_genius_i", "Engineering Genius", CivilKind.ACTION),
    *_card("patriotism_i", "Patriotism", CivilKind.ACTION),
    *_card("cultural_heritage_i", "Cultural Heritage", CivilKind.ACTION),
    *_card("frugality_i", "Frugality", CivilKind.ACTION, copies=2),
    *_card("breakthrough", "Breakthrough", CivilKind.ACTION, copies=2),
    *_card("urban_growth_i", "Urban Growth", CivilKind.ACTION, copies=2),
    *_card("reserves", "Reserves", CivilKind.ACTION, copies=2),
)

THREE_PLUS = (
    *_tech("monarchy", "Monarchy", TechnologyKind.GOVERNMENT, minimum_players=3),
    *_tech("theology", "Theology", TechnologyKind.TEMPLE, minimum_players=3),
    *_tech("bread_and_circuses", "Bread and Circuses", TechnologyKind.ARENA,
           minimum_players=3),
    *_tech("drama", "Drama", TechnologyKind.THEATER, minimum_players=3),
    *_tech("code_of_laws", "Code of Laws", TechnologyKind.CIVIL_SPECIAL,
           minimum_players=3),
    *_tech("warfare", "Warfare", TechnologyKind.MILITARY_SPECIAL,
           minimum_players=3),
    *_card("rich_land_i", "Rich Land", CivilKind.ACTION, minimum_players=3,
           edition="expansion"),
)
FOUR_ONLY = (
    *_tech("knights", "Knights", TechnologyKind.CAVALRY, minimum_players=4),
    *_tech("alchemy", "Alchemy", TechnologyKind.LAB, minimum_players=4),
    *_tech("iron", "Iron", TechnologyKind.MINE, minimum_players=4),
)


@dataclass(frozen=True)
class AgeIMix:
    cards: tuple[CivilCard, ...]
    selected_leaders: tuple[str, ...]
    selected_wonders: tuple[str, ...]
    excluded: tuple[str, ...]


def select_age_i(player_count: int, rng: Random) -> AgeIMix:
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
    return AgeIMix(
        leaders + wonders + BASE_DECK + additional,
        tuple(card.id for card in leaders), tuple(card.id for card in wonders),
        tuple(sorted(card.id for card in LEADER_POOL + WONDER_POOL
                     if card.id not in selected)),
    )
