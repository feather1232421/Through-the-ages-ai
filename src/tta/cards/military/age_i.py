"""Read-only Age I military inventory for the base + expansion deck.

The expansion supplies a complete reprinted deck. Its Wealthy Territory
replaces the base card; entries here are physical quantities, not actions.
"""

from tta.cards.models import MilitaryCard, MilitaryKind


def _card(card_id: str, name: str, kind: MilitaryKind, count: int = 1,
          edition: str = "base") -> tuple[MilitaryCard, int]:
    return MilitaryCard(card_id, name, kind, age=1, edition=edition), count


AGE_I_MILITARY_INVENTORY: tuple[tuple[MilitaryCard, int], ...] = (
    _card("legion", "Legion", MilitaryKind.TACTIC, 2),
    _card("fighting_band", "Fighting Band", MilitaryKind.TACTIC, 2),
    _card("phalanx", "Phalanx", MilitaryKind.TACTIC, 2),
    _card("heavy_cavalry", "Heavy Cavalry", MilitaryKind.TACTIC, 2),
    _card("medieval_army", "Medieval Army", MilitaryKind.TACTIC, 2),
    _card("military_bonus_i", "Military Bonus I", MilitaryKind.BONUS, 7, "mixed"),
    _card("trade_routes_agreement", "Trade Routes Agreement", MilitaryKind.TREATY),
    _card("open_borders_agreement", "Open Borders Agreement", MilitaryKind.TREATY),
    _card("naval_trade_agreement", "Naval Trade Agreement", MilitaryKind.TREATY,
          edition="expansion"),
    _card("plunder", "Aggression: Plunder", MilitaryKind.AGGRESSION, 2),
    _card("raid", "Aggression: Raid", MilitaryKind.AGGRESSION, 2),
    _card("enslave", "Aggression: Enslave", MilitaryKind.AGGRESSION, 2),
    _card("kidnap", "Aggression: Kidnap", MilitaryKind.AGGRESSION,
          edition="expansion"),
    _card("barbarians", "Barbarians", MilitaryKind.EVENT),
    _card("foray", "Foray", MilitaryKind.EVENT),
    _card("raiders", "Raiders", MilitaryKind.EVENT),
    _card("pestilence", "Pestilence", MilitaryKind.EVENT),
    _card("rats", "Rats", MilitaryKind.EVENT),
    _card("scientific_breakthrough", "Scientific Breakthrough", MilitaryKind.EVENT),
    _card("new_deposits", "New Deposits", MilitaryKind.EVENT),
    _card("good_harvest", "Good Harvest", MilitaryKind.EVENT),
    _card("rebellion", "Rebellion", MilitaryKind.EVENT),
    _card("border_conflict", "Border Conflict", MilitaryKind.EVENT),
    _card("crusades", "Crusades", MilitaryKind.EVENT),
    _card("reign_of_terror", "Reign of Terror", MilitaryKind.EVENT),
    _card("uncertain_borders", "Uncertain Borders", MilitaryKind.EVENT),
    _card("immigration", "Immigration", MilitaryKind.EVENT),
    _card("cultural_influence", "Cultural Influence", MilitaryKind.EVENT),
    _card("dark_ages", "Dark Ages", MilitaryKind.EVENT, edition="expansion"),
    _card("knowledge_of_the_ancients", "Knowledge of the Ancients",
          MilitaryKind.EVENT, edition="expansion"),
    _card("call_to_arms", "Call to Arms", MilitaryKind.EVENT, edition="expansion"),
    _card("developed_territory", "Developed Territory", MilitaryKind.TERRITORY),
    _card("vast_territory", "Vast Territory", MilitaryKind.TERRITORY),
    _card("wealthy_territory", "Wealthy Territory", MilitaryKind.TERRITORY,
          edition="expansion"),
    _card("inhabited_territory", "Inhabited Territory", MilitaryKind.TERRITORY),
    _card("historic_territory", "Historic Territory", MilitaryKind.TERRITORY),
    _card("strategic_territory", "Strategic Territory", MilitaryKind.TERRITORY),
)
