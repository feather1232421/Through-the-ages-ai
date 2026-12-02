"""Permanent territory symbols, separate from one-time colonization rewards."""

COLONY_EFFECTS = {
    "developed_territory": {"yellow_tokens": 1, "blue_tokens": 1},
    "vast_territory": {"yellow_tokens": 3, "blue_tokens": -1},
    "wealthy_territory": {"blue_tokens": 3},
    "inhabited_territory": {"yellow_tokens": 2},
    "historic_territory": {"happiness": 1},
    "strategic_territory": {"strength": 2},
    "vast_territory_ii": {"yellow_tokens": 4, "blue_tokens": -1},
    "inhabited_territory_ii": {"yellow_tokens": 3},
    "wealthy_territory_ii": {"blue_tokens": 4},
    "historic_territory_ii": {"happiness": 2},
    "strategic_territory_ii": {"strength": 4},
    "developed_territory_ii": {"yellow_tokens": 2, "blue_tokens": 2},
    "autonomous_territory": {"civil_actions": 1, "military_actions": 1,
                             "blue_tokens": -2},
}
