"""Final Age A event inventory: ten base events plus one expansion event."""

from tta.cards.models import MilitaryCard, MilitaryKind


def _event(card_id: str, name: str, edition: str = "base") -> MilitaryCard:
    return MilitaryCard(card_id, name, MilitaryKind.EVENT, edition=edition)


AGE_A_EVENTS = (
    _event("development_of_warfare", "Development of Warfare"),
    _event("development_of_religion", "Development of Religion"),
    _event("development_of_agriculture", "Development of Agriculture"),
    _event("development_of_science", "Development of Science"),
    _event("development_of_crafts", "Development of Crafts"),
    _event("development_of_settlement", "Development of Settlement"),
    _event("development_of_politics", "Development of Politics"),
    _event("development_of_trade_routes", "Development of Trade Routes"),
    _event("development_of_civilization", "Development of Civilization"),
    _event("development_of_markets", "Development of Markets"),
    _event("development_of_planning", "Development of Planning", "expansion"),
)
