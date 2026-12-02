"""Read-only Age III military inventory: 45 base + 6 expansion cards.

All base cards remain in the combined deck. The seven military bonus cards
comprise six base copies plus one expansion copy of the same face.
"""

from tta.cards.models import MilitaryCard, MilitaryKind


def _card(card_id: str, name: str, kind: MilitaryKind, count: int = 1,
          edition: str = "base") -> tuple[MilitaryCard, int]:
    return MilitaryCard(card_id, name, kind, age=3, edition=edition), count


AGE_III_MILITARY_INVENTORY: tuple[tuple[MilitaryCard, int], ...] = (
    _card("military_bonus_iii", "Military Bonus III", MilitaryKind.BONUS, 7, "mixed"),
    _card("entrenchments", "Entrenchments", MilitaryKind.TACTIC),
    _card("shock_troops", "Shock Troops", MilitaryKind.TACTIC),
    _card("mechanized_army", "Mechanized Army", MilitaryKind.TACTIC, 2),
    _card("modern_army", "Modern Army", MilitaryKind.TACTIC, 2),
    _card("positional_army", "Positional Army", MilitaryKind.TACTIC,
          edition="expansion"),
    _card("military_pact", "Military Pact", MilitaryKind.TREATY),
    _card("international_tourism", "International Tourism", MilitaryKind.TREATY),
    _card("peace_treaty", "Peace Treaty", MilitaryKind.TREATY),
    _card("loss_of_sovereignty", "Loss of Sovereignty", MilitaryKind.TREATY),
    _card("war_over_culture", "War over Culture", MilitaryKind.WAR, 6),
    _card("hybrid_war", "Hybrid War", MilitaryKind.WAR, edition="expansion"),
    _card("armed_intervention", "Aggression: Armed Intervention",
          MilitaryKind.AGGRESSION, 4),
    _card("raid_iii", "Aggression: Raid", MilitaryKind.AGGRESSION, 2),
    _card("plunder_iii", "Aggression: Plunder", MilitaryKind.AGGRESSION, 2),
    _card("occupy", "Aggression: Occupy", MilitaryKind.AGGRESSION,
          edition="expansion"),
    _card("impact_of_population", "Impact of Population", MilitaryKind.EVENT),
    _card("impact_of_wonders", "Impact of Wonders", MilitaryKind.EVENT),
    _card("impact_of_colonies", "Impact of Colonies", MilitaryKind.EVENT),
    _card("impact_of_competition", "Impact of Competition", MilitaryKind.EVENT),
    _card("impact_of_agriculture", "Impact of Agriculture", MilitaryKind.EVENT),
    _card("impact_of_progress", "Impact of Progress", MilitaryKind.EVENT),
    _card("impact_of_industry", "Impact of Industry", MilitaryKind.EVENT),
    _card("impact_of_science", "Impact of Science", MilitaryKind.EVENT),
    _card("impact_of_technology", "Impact of Technology", MilitaryKind.EVENT),
    _card("impact_of_happiness", "Impact of Happiness", MilitaryKind.EVENT),
    _card("impact_of_architecture", "Impact of Architecture", MilitaryKind.EVENT),
    _card("impact_of_strength", "Impact of Strength", MilitaryKind.EVENT),
    _card("impact_of_government", "Impact of Government", MilitaryKind.EVENT),
    _card("impact_of_variety", "Impact of Variety", MilitaryKind.EVENT),
    _card("impact_of_balance", "Impact of Balance", MilitaryKind.EVENT),
    _card("impact_of_harmony", "Impact of Harmony", MilitaryKind.EVENT,
          edition="expansion"),
    _card("impact_of_culture", "Impact of Culture", MilitaryKind.EVENT,
          edition="expansion"),
)
