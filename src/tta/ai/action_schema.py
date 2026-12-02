"""Field paths emitted by the seat-scoped legal-action encoder."""

from dataclasses import fields

from tta.engine.actions import ACTION_TYPES


def action_field_paths() -> set[str]:
    paths = {f"{name}/{part}" for name in ("card", "row_card")
             for part in ("card_id", "age", "kind")}
    for action_type in ACTION_TYPES:
        for field in fields(action_type):
            name = field.name
            if name == "instance_id":
                continue
            if name in {"instance_ids", "bonus_cards", "cook_cards"}:
                paths.add(f"{'cards' if name == 'instance_ids' else name}/length")
            elif name.endswith("player_id") or name == "proposer_id":
                paths.add(name.removesuffix("_id") + "_offset")
            elif name not in {"payment", "food_payment", "resource_gain", "food_gain",
                              "gain", "units", "blue_loss", "technology_ids"}:
                paths.add(name)

    for name in ("cards", "bonus_cards", "cook_cards"):
        paths.update(f"{name}/*/{part}" for part in ("card_id", "age", "kind"))
    for name in ("payment", "food_payment", "resource_gain", "food_gain", "gain",
                 "units", "blue_loss/from_technologies"):
        paths.update({f"{name}/length", f"{name}/*/length",
                      f"{name}/*/0", f"{name}/*/1"})
    paths.update({"blue_loss/from_bank", "technology_ids/length",
                  "technology_ids/*"})
    return paths
