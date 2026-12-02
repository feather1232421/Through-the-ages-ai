"""Semantic technology categories used by rules, models and rendering."""

from random import Random

from tta.cards.civil.age_a_mix import select_age_a
from tta.cards.civil.age_i_mix import select_age_i
from tta.cards.civil.age_ii_mix import select_age_ii
from tta.cards.civil.age_iii_mix import select_age_iii
from tta.cards.models import CivilKind, TechnologyKind


def all_cards():
    rng = Random(41)
    return (
        *select_age_a(4, rng).cards,
        *select_age_i(4, rng).cards,
        *select_age_ii(4, rng).cards,
        *select_age_iii(4, rng).cards,
    )


def test_every_technology_has_a_semantic_subtype():
    for card in all_cards():
        if card.kind == CivilKind.TECHNOLOGY:
            assert card.technology_kind is not None, card.id
        else:
            assert card.technology_kind is None, card.id


def test_representative_rendering_categories_are_recorded():
    by_id = {card.id: card for card in all_cards()}
    expected = {
        "irrigation": TechnologyKind.FARM,
        "iron": TechnologyKind.MINE,
        "alchemy": TechnologyKind.LAB,
        "printing_press": TechnologyKind.LIBRARY,
        "swordsmen": TechnologyKind.INFANTRY,
        "knights": TechnologyKind.CAVALRY,
        "cannon": TechnologyKind.ARTILLERY,
        "air_forces": TechnologyKind.AIR_FORCE,
        "warfare": TechnologyKind.MILITARY_SPECIAL,
        "code_of_laws": TechnologyKind.CIVIL_SPECIAL,
        "cartography": TechnologyKind.COLONIZATION_SPECIAL,
        "masonry": TechnologyKind.CONSTRUCTION_SPECIAL,
        "monarchy": TechnologyKind.GOVERNMENT,
    }
    assert {card_id: by_id[card_id].technology_kind for card_id in expected} == expected
