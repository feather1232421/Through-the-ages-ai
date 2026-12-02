"""Printed red-dot counts, for the read-only military card catalog.

These are card-face data, not an implementation of aggression or war actions.
"""


RED_ACTION_COUNTS: dict[str, int] = {
    # Age I: Enslave has two dots; the other aggressions have one.
    "plunder": 1,
    "raid": 1,
    "enslave": 2,
    "kidnap": 1,
    # Age II: Raid and Infiltrate have two; the other aggressions have one.
    "plunder_ii": 1,
    "spy": 1,
    "infiltrate": 2,
    "raid_ii": 2,
    "annex": 1,
    "war_over_territory": 2,
    "war_over_technology": 2,
    # Age III: the four aggressions and two wars have different costs.
    "armed_intervention": 2,
    "raid_iii": 3,
    "plunder_iii": 1,
    "occupy": 3,
    "war_over_culture": 3,
    "hybrid_war": 2,
}
