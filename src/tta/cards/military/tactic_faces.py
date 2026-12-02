"""Printed tactic faces shared by the military catalog and rules engine."""


def _face(name_zh: str, units: str, strengths: tuple[int, ...],
          strength_note: str | None = None) -> dict:
    return {
        "name_zh": name_zh,
        "units": tuple(units.split()),
        "strengths": strengths,
        "strength_note": strength_note,
    }


TACTIC_FACES: dict[str, dict] = {
    "legion": _face("军团", "infantry infantry infantry", (2,)),
    "fighting_band": _face("兵阵", "infantry infantry", (1,)),
    "phalanx": _face("方阵", "infantry infantry cavalry", (3,)),
    "heavy_cavalry": _face("重骑兵", "cavalry cavalry cavalry", (4,)),
    "medieval_army": _face("中古", "infantry cavalry", (2,)),
    "napoleonic_army": _face("拿破仑", "infantry cavalry artillery", (7, 4)),
    "mobile_artillery": _face("机动", "cavalry artillery", (5, 3)),
    "classic_army": _face("古典", "infantry infantry cavalry cavalry", (8, 4)),
    "fortifications": _face("防御工事", "artillery artillery", (5, 3)),
    "conquistadors": _face("征服者", "infantry cavalry cavalry", (5, 3)),
    "defensive_army": _face("防御", "infantry infantry artillery", (6, 3)),
    "hussars": _face("轻骑兵", "cavalry cavalry", (2,), "加上阵型中较低等级单位的等级"),
    "entrenchments": _face("战壕", "infantry artillery artillery", (9, 5)),
    "shock_troops": _face("突袭部队", "infantry cavalry cavalry cavalry", (11, 6)),
    "mechanized_army": _face("机械化部队", "cavalry artillery artillery", (10, 5)),
    "modern_army": _face("现代化部队", "infantry infantry cavalry artillery", (13, 7)),
    "positional_army": _face("阵地部队", "infantry infantry artillery artillery", (12, 6)),
}
