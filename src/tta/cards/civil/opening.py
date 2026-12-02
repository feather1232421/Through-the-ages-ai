"""Base A card-sheet inventory for an opening demo, NOT expansion setup.

Source: rule-book/base/civil card age A.jpg. Only acquisition metadata is
transcribed; printed effects and expansion revisions are not implemented.
"""

from tta.cards.models import CivilCard, CivilKind as Kind

LEADERS = tuple(CivilCard(key, name, Kind.LEADER) for key, name in (
    ("homer", "Homer"), ("moses", "Moses"),
    ("alexander", "Alexander the Great"), ("hammurabi", "Hammurabi"),
    ("julius_caesar", "Julius Caesar"), ("aristotle", "Aristotle"),
))
WONDERS = tuple(CivilCard(key, name, Kind.WONDER) for key, name in (
    ("library_of_alexandria", "Library of Alexandria"), ("colossus", "Colossus"),
    ("pyramids", "Pyramids"), ("hanging_gardens", "Hanging Gardens"),
))
ACTION_COPIES = tuple(
    CivilCard(key, name, Kind.ACTION)
    for key, name, copies in (
        ("urban_growth", "Urban Growth", 2), ("rich_land", "Rich Land", 2),
        ("frugality", "Frugality", 2), ("engineering_genius", "Engineering Genius", 1),
        ("stockpile", "Stockpile", 1), ("cultural_heritage", "Cultural Heritage", 1),
        ("patriotism", "Patriotism", 1),
    ) for _ in range(copies)
)
BASE_OPENING_DEMO = LEADERS + WONDERS + ACTION_COPIES
