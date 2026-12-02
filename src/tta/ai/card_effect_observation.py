"""Optional printed technology effects for visible civil cards.

Legacy checkpoints keep their original input. A migrated checkpoint opts in by
including these field paths in its saved state vocabulary.
"""

from __future__ import annotations

from typing import Any, Mapping

from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID


PRINTED_FIELDS = (
    "technology_kind", "research_cost", "build_cost", "food", "ore",
    "science_production", "culture_production", "strength", "happiness",
)
CARD_EFFECT_FIELD = "public/civil_row/*/printed/technology_kind"
CARD_EFFECT_FIELDS = frozenset(
    f"{prefix}/printed/{field}"
    for prefix in ("public/civil_row/*", "players/players/*/civil_hand/*")
    for field in PRINTED_FIELDS
)


def uses_card_effects(tensorizer: Any) -> bool:
    return CARD_EFFECT_FIELD in tensorizer.state_fields


def _printed(face: Mapping[str, Any] | None) -> dict[str, str | int] | None:
    if face is None:
        return None
    technology = CIVIL_TECHNOLOGIES_BY_ID.get(face.get("card_id", face.get("id")))
    if technology is None:
        return None
    return {
        "technology_kind": technology.kind.value,
        "research_cost": technology.research_cost or 0,
        "build_cost": technology.build_cost or 0,
        "food": technology.food,
        "ore": technology.ore,
        "science_production": technology.science_production,
        "culture_production": technology.culture_production,
        "strength": technology.strength,
        "happiness": technology.happiness,
    }


def add_card_effects(state: dict[str, Any], observation: Mapping[str, Any],
                     decision_player_id: int) -> None:
    """Add printed effects only for visible technology cards, in place."""
    for encoded, face in zip(state["public"]["civil_row"],
                             observation["civil_row"], strict=True):
        if printed := _printed(face):
            encoded["printed"] = printed

    by_id = {player["player_id"]: player for player in observation["players"]}
    for encoded_player in state["players"]["players"]:
        player_id = ((decision_player_id + encoded_player["offset"])
                     % len(by_id))
        raw_hand = {
            (face.get("card_id", face.get("id")), face["age"]): face
            for face in by_id[player_id]["civil_hand"]
        }
        for encoded_card in encoded_player["civil_hand"]:
            face = raw_hand.get((encoded_card["card_id"], encoded_card["age"]))
            if printed := _printed(face):
                encoded_card["printed"] = printed
