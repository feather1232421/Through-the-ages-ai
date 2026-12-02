"""Age III civil-card identities and public-mix quantities.

Only acquisition metadata lives here. Card effects are deliberately absent.
The target ruleset is the balanced base set plus the New Leaders and Wonders
expansion, using expansion replacements where required.
"""

from dataclasses import dataclass
from random import Random
from typing import Literal

from tta.cards.models import CivilCard, CivilKind, TechnologyKind


def _card(card_id: str, name: str, kind: CivilKind, *, copies: int = 1,
          minimum_players: int = 2, edition: str = "base",
          technology_kind: TechnologyKind | None = None,
          wonder_cost_kind: Literal["ore", "food"] = "ore",
          wonder_costs: tuple[int, ...] = ()) -> tuple[CivilCard, ...]:
    return tuple(CivilCard(card_id, name, kind, age=3, edition=edition,
                           minimum_players=minimum_players,
                           technology_kind=technology_kind,
                           wonder_cost_kind=wonder_cost_kind,
                           wonder_costs=wonder_costs)
                 for _ in range(copies))


def _tech(card_id: str, name: str, technology_kind: TechnologyKind, **kwargs
          ) -> tuple[CivilCard, ...]:
    return _card(card_id, name, CivilKind.TECHNOLOGY,
                 technology_kind=technology_kind, **kwargs)


LEADER_POOL = (
    *_card("mahatma_gandhi", "Mahatma Gandhi", CivilKind.LEADER,
           edition="expansion_revision"),
    *_card("bill_gates", "Bill Gates", CivilKind.LEADER),
    *_card("sid_meier", "Sid Meier", CivilKind.LEADER),
    *_card("winston_churchill", "Winston Churchill", CivilKind.LEADER),
    *_card("albert_einstein", "Albert Einstein", CivilKind.LEADER),
    *_card("charlie_chaplin", "Charlie Chaplin", CivilKind.LEADER),
    *_card("marie_curie_sklodowska", "Marie Curie Sklodowska", CivilKind.LEADER,
           edition="expansion"),
    *_card("marlene_dietrich", "Marlene Dietrich", CivilKind.LEADER,
           edition="expansion"),
    *_card("steve_jobs", "Steve Jobs", CivilKind.LEADER, edition="expansion"),
    *_card("nelson_mandela", "Nelson Mandela", CivilKind.LEADER,
           edition="expansion"),
    *_card("pierre_de_coubertin", "Pierre de Coubertin", CivilKind.LEADER,
           edition="expansion"),
    *_card("ian_fleming", "Ian Fleming", CivilKind.LEADER, edition="expansion"),
)

WONDER_POOL = (
    *_card("fast_food_chains", "Fast Food Chains", CivilKind.WONDER,
           wonder_costs=(4, 4, 4, 4)),
    *_card("first_space_flight", "First Space Flight", CivilKind.WONDER,
           wonder_costs=(1, 2, 4, 9)),
    *_card("hollywood", "Hollywood", CivilKind.WONDER,
           wonder_costs=(5, 6, 5)),
    *_card("internet", "Internet", CivilKind.WONDER,
           wonder_costs=(2, 3, 4, 3, 2)),
    *_card("empire_state_building", "Empire State Building", CivilKind.WONDER,
           edition="expansion", wonder_costs=(17,)),
    *_card("united_nations", "United Nations", CivilKind.WONDER,
           edition="expansion", wonder_costs=(8, 8)),
    *_card("international_red_cross", "International Red Cross", CivilKind.WONDER,
           edition="expansion", wonder_cost_kind="food",
           wonder_costs=(3, 3, 3, 3, 3)),
    *_card("manhattan_project", "Manhattan Project", CivilKind.WONDER,
           edition="expansion", wonder_costs=(4, 6, 4)),
)

BASE_DECK = (
    *_tech("mechanized_agriculture", "Mechanized Agriculture",
           TechnologyKind.FARM),
    *_tech("oil", "Oil", TechnologyKind.MINE),
    *_tech("computers", "Computers", TechnologyKind.LAB, copies=2),
    *_tech("professional_sports", "Professional Sports", TechnologyKind.ARENA,
           edition="expansion_revision"),
    *_tech("multimedia", "Multimedia", TechnologyKind.LIBRARY, copies=2),
    *_tech("movies", "Movies", TechnologyKind.THEATER, copies=2),
    *_tech("modern_infantry", "Modern Infantry", TechnologyKind.INFANTRY),
    *_tech("tanks", "Tanks", TechnologyKind.CAVALRY),
    *_tech("rockets", "Rockets", TechnologyKind.ARTILLERY),
    *_tech("air_forces", "Air Forces", TechnologyKind.AIR_FORCE, copies=2),
    *_tech("communism", "Communism", TechnologyKind.GOVERNMENT,
           edition="expansion_revision"),
    *_tech("fundamentalism", "Fundamentalism", TechnologyKind.GOVERNMENT,
           edition="expansion_revision"),
    *_tech("democracy", "Democracy", TechnologyKind.GOVERNMENT),
    *_tech("military_theory", "Military Theory", TechnologyKind.MILITARY_SPECIAL),
    *_tech("civil_service", "Civil Service", TechnologyKind.CIVIL_SPECIAL),
    *_tech("satellites", "Satellites", TechnologyKind.COLONIZATION_SPECIAL),
    *_tech("engineering", "Engineering", TechnologyKind.CONSTRUCTION_SPECIAL),
    *_card("efficient_upgrade_iii", "Efficient Upgrade", CivilKind.ACTION,
           copies=2),
    *_card("endowment_for_the_arts", "Endowment for the Arts", CivilKind.ACTION),
    *_card("engineering_genius_iii", "Engineering Genius", CivilKind.ACTION),
    *_card("military_build_up", "Military Build-Up", CivilKind.ACTION),
    *_card("patriotism_iii", "Patriotism", CivilKind.ACTION),
    *_card("reserves_iii", "Reserves", CivilKind.ACTION, copies=3),
    *_card("revolutionary_idea_iii", "Revolutionary Idea", CivilKind.ACTION,
           copies=2),
    *_card("urban_growth_iii", "Urban Growth", CivilKind.ACTION, copies=2),
)

THREE_PLUS = (
    *_tech("mechanized_agriculture", "Mechanized Agriculture",
           TechnologyKind.FARM, minimum_players=3),
    *_tech("oil", "Oil", TechnologyKind.MINE, minimum_players=3),
    *_tech("professional_sports", "Professional Sports", TechnologyKind.ARENA,
           minimum_players=3, edition="expansion_revision"),
    *_tech("modern_infantry", "Modern Infantry", TechnologyKind.INFANTRY,
           minimum_players=3),
    *_tech("tanks", "Tanks", TechnologyKind.CAVALRY, minimum_players=3),
    *_tech("rockets", "Rockets", TechnologyKind.ARTILLERY, minimum_players=3),
    *_tech("democracy", "Democracy", TechnologyKind.GOVERNMENT,
           minimum_players=3),
    *_tech("military_theory", "Military Theory", TechnologyKind.MILITARY_SPECIAL,
           minimum_players=3, edition="expansion_revision"),
    *_card("reserves_iii", "Reserves", CivilKind.ACTION, minimum_players=3,
           edition="expansion"),
    *_card("patriotism_iii", "Patriotism", CivilKind.ACTION, minimum_players=3,
           edition="expansion"),
    *_card("revolutionary_idea_iii", "Revolutionary Idea", CivilKind.ACTION,
           minimum_players=3, edition="expansion"),
)

FOUR_ONLY = (
    *_tech("air_forces", "Air Forces", TechnologyKind.AIR_FORCE,
           minimum_players=4),
)


@dataclass(frozen=True)
class AgeIIIMix:
    cards: tuple[CivilCard, ...]
    selected_leaders: tuple[str, ...]
    selected_wonders: tuple[str, ...]
    excluded: tuple[str, ...]


def select_age_iii(player_count: int, rng: Random) -> AgeIIIMix:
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
    return AgeIIIMix(
        leaders + wonders + BASE_DECK + additional,
        tuple(card.id for card in leaders),
        tuple(card.id for card in wonders),
        tuple(sorted(card.id for card in LEADER_POOL + WONDER_POOL
                     if card.id not in selected)),
    )
