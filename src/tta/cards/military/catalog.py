"""Public, read-only military card identities for the catalog preview."""

from tta.cards.military import inventory_for_players
from tta.cards.military.age_a import AGE_A_EVENTS
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.military.age_ii import AGE_II_MILITARY_INVENTORY
from tta.cards.military.age_iii import AGE_III_MILITARY_INVENTORY
from tta.cards.military.aggression_faces import AGGRESSION_FACES
from tta.cards.military.event_faces import EVENT_FACES, TERRITORY_FACES, TERRITORY_REWARDS
from tta.cards.military.red_actions import RED_ACTION_COUNTS
from tta.cards.military.tactic_faces import TACTIC_FACES
from tta.cards.military.treaty_faces import TREATY_FACES
from tta.cards.military.war_faces import WAR_FACES
from tta.cards.models import MilitaryCard, MilitaryKind


BONUS_FACES = {
    1: ("奖励卡I", 2, 1),
    2: ("奖励卡II", 4, 2),
    3: ("奖励卡III", 6, 3),
}


def military_catalog(player_count: int) -> dict:
    """Return fixed-order card identities, not a shuffled game deck."""
    # Validate here as well: Age A alone would otherwise accept bad counts.
    inventory_for_players((), player_count)
    inventory: tuple[tuple[MilitaryCard, int], ...] = (
        *((card, 1) for card in AGE_A_EVENTS),
        *inventory_for_players(AGE_I_MILITARY_INVENTORY, player_count),
        *inventory_for_players(AGE_II_MILITARY_INVENTORY, player_count),
        *inventory_for_players(AGE_III_MILITARY_INVENTORY, player_count),
    )
    cards = []
    for card, count in inventory:
        name_zh, strength, colonization = BONUS_FACES.get(card.age, (None, None, None)) \
            if card.kind == MilitaryKind.BONUS else (None, None, None)
        effect_zh = None
        if card.kind == MilitaryKind.EVENT:
            name_zh, effect_zh = EVENT_FACES[card.id]
        elif card.kind == MilitaryKind.TERRITORY:
            name_zh, effect_zh = TERRITORY_FACES[card.id]
        elif card.kind == MilitaryKind.AGGRESSION:
            name_zh, effect_zh = AGGRESSION_FACES[card.id]
        elif card.kind == MilitaryKind.WAR:
            name_zh, effect_zh = WAR_FACES[card.id]
        elif card.kind == MilitaryKind.TACTIC:
            name_zh = TACTIC_FACES[card.id]["name_zh"]
        elif card.kind == MilitaryKind.TREATY:
            name_zh, effect_zh = TREATY_FACES[card.id]
        cards.append({
            "id": card.id,
            "name_en": card.name_en,
            "name_zh": name_zh,
            "kind": card.kind.value,
            "age": card.age,
            "count": count,
            "bonus_strength": strength,
            "bonus_colonization": colonization,
            "red_action_count": RED_ACTION_COUNTS.get(card.id),
            "effect_zh": effect_zh,
            "territory_rewards": TERRITORY_REWARDS[card.id] if card.kind == MilitaryKind.TERRITORY else None,
            "tactic_face": {key: value for key, value in TACTIC_FACES[card.id].items() if key != "name_zh"}
                if card.kind == MilitaryKind.TACTIC else None,
        })
    return {"player_count": player_count, "cards": cards}
