"""Public-mix acquisition metadata; card effects remain unimplemented.

Sources: expansion civil A sheet and expansion rules pp. 2–5.
Revisions retain logical card IDs, with edition marking the active version.
"""

from dataclasses import dataclass
from random import Random

from tta.cards.civil.opening import ACTION_COPIES
from tta.cards.models import CivilCard, CivilKind

REVISED_IDS = frozenset({"hammurabi", "julius_caesar", "hanging_gardens", "colossus"})


def _card(card_id: str, name: str, kind: CivilKind,
          edition: str = "base", *,
          wonder_costs: tuple[int, ...] = ()) -> CivilCard:
    return CivilCard(
        card_id, name, kind, edition=edition, wonder_costs=wonder_costs,
    )


# These are the final versions used by this project. Replaced base cards are not
# retained as a second playable ruleset.
LEADER_POOL = (
    _card("homer", "Homer", CivilKind.LEADER),
    _card("moses", "Moses", CivilKind.LEADER),
    _card("alexander", "Alexander the Great", CivilKind.LEADER),
    _card("aristotle", "Aristotle", CivilKind.LEADER),
    _card("hammurabi", "Hammurabi", CivilKind.LEADER, "expansion_revision"),
    _card("julius_caesar", "Julius Caesar", CivilKind.LEADER, "expansion_revision"),
    *(_card(key, name, CivilKind.LEADER, "expansion") for key, name in (
        ("ashoka", "Ashoka"), ("cleopatra", "Cleopatra"), ("sun_tzu", "Sun Tzu"),
        ("confucius", "Confucius"), ("boudica", "Boudica"),
        ("hippocrates", "Hippocrates"),
    )),
)
WONDER_POOL = (
    _card("library_of_alexandria", "Library of Alexandria", CivilKind.WONDER,
          wonder_costs=(1, 4, 1)),
    _card("pyramids", "Pyramids", CivilKind.WONDER,
          wonder_costs=(3, 2, 1)),
    _card("colossus", "Colossus", CivilKind.WONDER, "expansion_revision",
          wonder_costs=(3, 3)),
    _card("hanging_gardens", "Hanging Gardens", CivilKind.WONDER,
          "expansion_revision", wonder_costs=(2, 2, 2)),
    _card("colosseum", "Colosseum", CivilKind.WONDER, "expansion",
          wonder_costs=(2, 1, 3)),
    _card("roman_roads", "Roman Roads", CivilKind.WONDER, "expansion",
          wonder_costs=(2, 1, 1, 1)),
    _card("stonehenge", "Stonehenge", CivilKind.WONDER, "expansion",
          wonder_costs=(1, 2, 2, 1)),
    _card("acropolis", "Acropolis", CivilKind.WONDER, "expansion",
          wonder_costs=(2, 3)),
)


@dataclass(frozen=True)
class AgeAMix:
    cards: tuple[CivilCard, ...]  # Unshuffled; TTAGame performs the deck shuffle.
    selected_leaders: tuple[str, ...]
    selected_wonders: tuple[str, ...]
    excluded: tuple[str, ...]


def select_age_a(player_count: int, rng: Random) -> AgeAMix:
    if type(player_count) is not int or player_count not in (2, 3, 4):
        raise ValueError("player_count must be 2, 3 or 4")
    leaders = tuple(sorted(rng.sample(LEADER_POOL, 6 if player_count == 2 else 7),
                           key=lambda card: card.id))
    wonders = tuple(sorted(rng.sample(WONDER_POOL, 4 if player_count == 2 else 5),
                           key=lambda card: card.id))
    selected = {card.id for card in leaders + wonders}
    return AgeAMix(
        leaders + wonders + ACTION_COPIES,
        tuple(card.id for card in leaders), tuple(card.id for card in wonders),
        tuple(sorted(card.id for card in LEADER_POOL + WONDER_POOL if card.id not in selected)),
    )
