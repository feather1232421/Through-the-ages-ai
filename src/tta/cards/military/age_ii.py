"""Read-only Age II military inventory: 50 base cards and 6 expansion cards.

All base cards remain in the combined deck. Quantities describe physical cards;
this module does not create the game deck or grant card play actions.
"""

from tta.cards.models import MilitaryCard, MilitaryKind


def _card(card_id: str, name: str, kind: MilitaryKind, count: int = 1,
          edition: str = "base") -> tuple[MilitaryCard, int]:
    return MilitaryCard(card_id, name, kind, age=2, edition=edition), count


AGE_II_MILITARY_INVENTORY: tuple[tuple[MilitaryCard, int], ...] = (
    _card("military_bonus_ii", "Military Bonus II", MilitaryKind.BONUS, 7, "mixed"),
    _card("napoleonic_army", "Napoleonic Army", MilitaryKind.TACTIC),
    _card("mobile_artillery", "Mobile Artillery", MilitaryKind.TACTIC),
    _card("classic_army", "Classic Army", MilitaryKind.TACTIC),
    _card("fortifications", "Fortifications", MilitaryKind.TACTIC),
    _card("conquistadors", "Conquistadors", MilitaryKind.TACTIC),
    _card("defensive_army", "Defensive Army", MilitaryKind.TACTIC),
    _card("hussars", "Hussars", MilitaryKind.TACTIC, edition="expansion"),
    _card("plunder_ii", "Aggression: Plunder", MilitaryKind.AGGRESSION, 2),
    _card("spy", "Aggression: Spy", MilitaryKind.AGGRESSION, 2),
    _card("infiltrate", "Aggression: Infiltrate", MilitaryKind.AGGRESSION, 2),
    _card("raid_ii", "Aggression: Raid", MilitaryKind.AGGRESSION, 2),
    _card("annex", "Aggression: Annex", MilitaryKind.AGGRESSION),
    _card("war_over_territory", "War over Territory", MilitaryKind.WAR, 2),
    _card("war_over_technology", "War over Technology", MilitaryKind.WAR, 2),
    _card("promise_of_military_protection", "Promise of Military Protection",
          MilitaryKind.TREATY),
    _card("international_trade_agreement", "International Trade Agreement",
          MilitaryKind.TREATY),
    _card("scientific_cooperation", "Scientific Cooperation", MilitaryKind.TREATY),
    _card("acceptance_of_supremacy", "Acceptance of Supremacy", MilitaryKind.TREATY),
    _card("politics_of_strength", "Politics of Strength", MilitaryKind.EVENT),
    _card("popularization_of_science", "Popularization of Science", MilitaryKind.EVENT),
    _card("independence_declaration", "Independence Declaration", MilitaryKind.EVENT),
    _card("emigration", "Emigration", MilitaryKind.EVENT),
    _card("crime_wave", "Crime Wave", MilitaryKind.EVENT),
    _card("national_pride", "National Pride", MilitaryKind.EVENT),
    _card("civil_unrest", "Civil Unrest", MilitaryKind.EVENT),
    _card("terrorism", "Terrorism", MilitaryKind.EVENT),
    _card("ravages_of_time", "Ravages of Time", MilitaryKind.EVENT),
    _card("prosperity", "Prosperity", MilitaryKind.EVENT),
    _card("iconoclasm", "Iconoclasm", MilitaryKind.EVENT),
    _card("economic_progress", "Economic Progress", MilitaryKind.EVENT),
    _card("international_agreement", "International Agreement", MilitaryKind.EVENT),
    _card("cold_war", "Cold War", MilitaryKind.EVENT),
    _card("refugees", "Refugees", MilitaryKind.EVENT),
    _card("arms_industry", "Arms Industry", MilitaryKind.EVENT, edition="expansion"),
    _card("freedom_of_movement", "Freedom of Movement", MilitaryKind.EVENT,
          edition="expansion"),
    _card("international_negotiations", "International Negotiations",
          MilitaryKind.EVENT, edition="expansion"),
    _card("vast_territory_ii", "Vast Territory", MilitaryKind.TERRITORY),
    _card("inhabited_territory_ii", "Inhabited Territory", MilitaryKind.TERRITORY),
    _card("wealthy_territory_ii", "Wealthy Territory", MilitaryKind.TERRITORY),
    _card("historic_territory_ii", "Historic Territory", MilitaryKind.TERRITORY),
    _card("strategic_territory_ii", "Strategic Territory", MilitaryKind.TERRITORY),
    _card("developed_territory_ii", "Developed Territory", MilitaryKind.TERRITORY),
    _card("autonomous_territory", "Autonomous Territory", MilitaryKind.TERRITORY,
          edition="expansion"),
)
