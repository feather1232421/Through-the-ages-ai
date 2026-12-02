"""Pure optimal army grouping for printed tactics and leader substitutes."""

from collections import Counter
from collections.abc import Mapping, Sequence
from itertools import product

from tta.cards.military.tactic_faces import TACTIC_FACES


def tactical_result(card_id: str, age: int,
                    unit_levels: Mapping[str, Sequence[int]],
                    zizka_farms: int = 0,
                    genghis_infantry: bool = False,
                    dietrich_double_unit: bool = False) -> tuple[int, int]:
    """Return (tactic bonus, formed armies) for the strongest legal grouping.

    Unit levels are repeated once per worker. Each army uses its printed ground
    units and may use one air force. An air force doubles that army's tactical
    value, while its printed unit strength remains a separate contribution.
    Zizka farms each substitute one Age A infantry or artillery slot, without
    adding printed unit strength. They are never sent to colonies.
    Genghis may assign each real infantry unit to an infantry or cavalry slot;
    this changes only formation eligibility, not its printed strength.
    Dietrich may count one real infantry, cavalry, or artillery unit twice for
    tactics. The duplicate never adds printed strength or another sacrificed unit.
    """
    face = TACTIC_FACES[card_id]
    air_forces = len(unit_levels.get("air_force", ()))
    def score(levels: Mapping[str, Sequence[int]]) -> tuple[int, int]:
        if card_id == "hussars":
            # Pair high-level cavalry together to maximize lower levels.
            cavalry = sorted(levels.get("cavalry", ()), reverse=True)
            values = [2 + cavalry[index + 1]
                      for index in range(0, len(cavalry) - 1, 2)]
            values.sort(reverse=True)
            return sum(values) + sum(values[:air_forces]), len(values)
        requirements = Counter(face["units"])
        army_count = min(
            len(levels.get(kind, ())) // required
            for kind, required in requirements.items()
        )
        if not army_count:
            return 0, 0
        # Form as many non-outdated armies as possible first. This never
        # reduces the total number of armies because each type is independent.
        minimum_level = age - 1
        fresh_count = min(
            sum(level >= minimum_level for level in levels.get(kind, ()))
            // required
            for kind, required in requirements.items()
        )
        printed = face["strengths"]
        values = ([printed[0]] * fresh_count
                  + [printed[-1]] * (army_count - fresh_count))
        # An air force is optional and goes to an army with the largest bonus.
        values.sort(reverse=True)
        return sum(values) + sum(values[:air_forces]), army_count

    if genghis_infantry and "cavalry" in face["units"]:
        infantry_counts = Counter(unit_levels.get("infantry", ()))
        ages = sorted(infantry_counts)
        best = (0, 0)
        for assignments in product(*(range(infantry_counts[unit_age] + 1)
                                     for unit_age in ages)):
            levels = dict(unit_levels)
            levels["infantry"] = tuple(
                unit_age for unit_age, converted in zip(ages, assignments)
                for _ in range(infantry_counts[unit_age] - converted))
            levels["cavalry"] = (*unit_levels.get("cavalry", ()), *(
                unit_age for unit_age, converted in zip(ages, assignments)
                for _ in range(converted)))
            best = max(best, score(levels))
        return best

    if dietrich_double_unit:
        best = score(unit_levels)
        for kind in ("infantry", "cavalry", "artillery"):
            if kind not in face["units"]:
                continue
            for unit_age in set(unit_levels.get(kind, ())):
                levels = dict(unit_levels)
                levels[kind] = (*unit_levels[kind], unit_age)
                best = max(best, score(levels))
        return best

    if not zizka_farms or not {"infantry", "artillery"} & set(face["units"]):
        return score(unit_levels)
    if type(zizka_farms) is not int or zizka_farms < 0:
        raise ValueError("Zizka farms must be a non-negative integer")
    best = (0, 0)
    for infantry_farms in range(zizka_farms + 1):
        levels = dict(unit_levels)
        levels["infantry"] = (*unit_levels.get("infantry", ()), *([0] * infantry_farms))
        levels["artillery"] = (*unit_levels.get("artillery", ()),
                               *([0] * (zizka_farms - infantry_farms)))
        best = max(best, score(levels))
    return best


def tactical_strength(card_id: str, age: int,
                      unit_levels: Mapping[str, Sequence[int]]) -> int:
    """Return only the tactical bonus; printed unit strength is counted elsewhere."""
    return tactical_result(card_id, age, unit_levels)[0]
