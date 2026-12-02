"""Single lookup used by the engine for every implemented civil technology."""

from tta.cards.civil.age_i_technologies import AGE_I_CIVIL_TECHNOLOGIES
from tta.cards.civil.age_ii_technologies import AGE_II_CIVIL_TECHNOLOGIES
from tta.cards.civil.age_iii_technologies import AGE_III_CIVIL_TECHNOLOGIES
from tta.cards.models import TechnologyDefinition


CIVIL_TECHNOLOGIES_BY_AGE: dict[int, tuple[TechnologyDefinition, ...]] = {
    1: AGE_I_CIVIL_TECHNOLOGIES,
    2: AGE_II_CIVIL_TECHNOLOGIES,
    3: AGE_III_CIVIL_TECHNOLOGIES,
}

_all_technologies = tuple(
    technology
    for age in sorted(CIVIL_TECHNOLOGIES_BY_AGE)
    for technology in CIVIL_TECHNOLOGIES_BY_AGE[age]
)
if len({technology.id for technology in _all_technologies}) != len(
        _all_technologies):
    raise ValueError("civil technology IDs must be unique across ages")

CIVIL_TECHNOLOGIES_BY_ID = {
    technology.id: technology for technology in _all_technologies
}
