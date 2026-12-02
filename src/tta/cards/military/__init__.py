"""Military card inventories and player-count deck eligibility."""

from tta.cards.models import MilitaryCard, MilitaryKind


def inventory_for_players(
    inventory: tuple[tuple[MilitaryCard, int], ...], player_count: int,
) -> tuple[tuple[MilitaryCard, int], ...]:
    """Return physical card entries eligible for a 2–4 player military deck."""
    if type(player_count) is not int or not 2 <= player_count <= 4:
        raise ValueError("player_count must be 2, 3, or 4")
    if player_count == 2:
        return tuple((card, count) for card, count in inventory
                     if card.kind != MilitaryKind.TREATY)
    return inventory
