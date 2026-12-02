"""Audit farm, mine, and urban-building technology use in battle replays.

The audit replays recorded games to count legal card-taking opportunities. It
does not load model weights or run new battles.
"""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
from tta.cards.models import TechnologyKind, URBAN_BUILDING_KINDS
from tta.engine.actions import Build, DevelopTechnology, TakeCard, Upgrade
from tta.engine.game import TTAGame


KINDS = frozenset({TechnologyKind.FARM, TechnologyKind.MINE, *URBAN_BUILDING_KINDS})
TECHS = {key: value for key, value in CIVIL_TECHNOLOGIES_BY_ID.items()
         if value.kind in KINDS}
STAGES = ("available", "taken", "researched", "worker_placed")
KIND_NAMES = {
    "farm": "农场", "mine": "矿场", "lab": "实验室", "temple": "神庙",
    "library": "图书馆", "theater": "剧院", "arena": "竞技场",
}


class AuditGame(TTAGame):
    """Collect action facts while the engine validates and replays a game."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.events = defaultdict(lambda: defaultdict(Counter))

    def apply(self, player_id, action):
        # A game with several copies or several opportunities counts once per
        # card in the final per-game metric; raw action/decision counts remain.
        available = set()
        for legal in self.legal_actions(player_id):
            if isinstance(legal, TakeCard):
                instance_id = self.public_board.civil_row[legal.slot]
                card_id = self.cards[instance_id].card.id
                if card_id in TECHS:
                    available.add(card_id)
        for card_id in available:
            self.events[player_id][card_id]["available"] += 1

        if isinstance(action, TakeCard):
            instance_id = self.public_board.civil_row[action.slot]
            card_id, stage = self.cards[instance_id].card.id, "taken"
        elif isinstance(action, DevelopTechnology):
            card_id, stage = action.technology_id, "researched"
        elif isinstance(action, Build):
            card_id, stage = action.technology_id, "worker_placed"
        elif isinstance(action, Upgrade):
            card_id, stage = action.target_id, "worker_placed"
        else:
            card_id = stage = None
        if card_id in TECHS:
            self.events[player_id][card_id][stage] += 1
        return super().apply(player_id, action)


def resolve_input(raw: str, report_dir: Path | None = None) -> Path:
    path = Path(raw)
    if path.is_absolute():
        return path
    root_path = ROOT / path
    if root_path.exists() or report_dir is None:
        return root_path
    return report_dir / path


def summarize(report_path: Path) -> dict:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    runs = report["head_to_head"]["runs"]
    if not runs:
        raise ValueError("head_to_head.runs is empty")
    game_sets = defaultdict(set)
    action_counts = Counter()
    for index, run in enumerate(runs):
        replay = resolve_input(run["replay"], report_path.parent)
        game = AuditGame.from_jsonl(replay.read_text(encoding="utf-8"))
        if len(game.players) != 2:
            raise ValueError(f"run {index}: this report needs a two-player replay")
        candidate_seat = run["candidate_seat"]
        if candidate_seat not in (0, 1):
            raise ValueError(f"run {index}: invalid candidate_seat")
        for seat, cards in game.events.items():
            side = "candidate" if seat == candidate_seat else "opponent"
            for card_id, stages in cards.items():
                kind = TECHS[card_id].kind.value
                for stage, count in stages.items():
                    game_sets[(side, "card", card_id, stage)].add(index)
                    game_sets[(side, "kind", kind, stage)].add(index)
                    game_sets[(side, "all", "all", stage)].add(index)
                    action_counts[(side, "card", card_id, stage)] += count
                    action_counts[(side, "kind", kind, stage)] += count
                    action_counts[(side, "all", "all", stage)] += count

    def metrics(side: str, level: str, key: str) -> dict:
        return {stage: {"games": len(game_sets[(side, level, key, stage)]),
                        "actions": action_counts[(side, level, key, stage)]}
                for stage in STAGES}

    cards = sorted(TECHS.values(), key=lambda tech: (tech.kind.value, tech.age, tech.id))
    return {
        "source_report": report_path.relative_to(ROOT).as_posix() if report_path.is_relative_to(ROOT) else report_path.name,
        "games": len(runs),
        "definition": {
            "available": "At least one legal TakeCard for this technology during a game; actions count decisions, not legal slots.",
            "taken": "TakeCard of this technology.",
            "researched": "DevelopTechnology of this technology.",
            "worker_placed": "Build or Upgrade into this technology, regardless of final worker count.",
        },
        "sides": {
            side: {
                "all": metrics(side, "all", "all"),
                "kinds": {kind: metrics(side, "kind", kind) for kind in KIND_NAMES},
                "cards": {
                    tech.id: {"name_zh": tech.name_zh, "age": tech.age,
                              "kind": tech.kind.value, **metrics(side, "card", tech.id)}
                    for tech in cards
                },
            }
            for side in ("candidate", "opponent")
        },
    }


def markdown(result: dict) -> str:
    lines = ["# 农场、矿场与城市建筑科技使用统计", "",
             f"来源：`{result['source_report']}`；{result['games']} 场双人对局。",
             "", "各列是发生过该阶段的**对局数**，不是动作次数。可拿牌指至少一次合法拿取；",
             "放工人包括建造或升级到该科技，不保证终局仍保留。类别汇总按对局去重。", ""]
    for side, label in (("candidate", "候选模型"), ("opponent", "对手模型")):
        data = result["sides"][side]
        lines.extend([f"## {label}", "", "| 类别 | 可拿牌 | 拿牌 | 研发 | 放工人 |",
                      "| --- | ---: | ---: | ---: | ---: |"])
        for kind, name in KIND_NAMES.items():
            row = data["kinds"][kind]
            lines.append("| " + name + " | " + " | ".join(str(row[stage]["games"])
                         for stage in STAGES) + " |")
        lines.extend(["", "| 科技 | 时代 | 类别 | 可拿牌 | 拿牌 | 研发 | 放工人 |",
                      "| --- | ---: | --- | ---: | ---: | ---: | ---: |"])
        for card_id, card in data["cards"].items():
            lines.append("| " + f"{card['name_zh']} (`{card_id}`) | {card['age']} | "
                         + KIND_NAMES[card["kind"]] + " | "
                         + " | ".join(str(card[stage]["games"]) for stage in STAGES) + " |")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    report_path = resolve_input(config["report"]).resolve()
    output_dir = resolve_input(config.get("output_dir", "runs/analysis/civil-building-audit"))
    result = summarize(report_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = output_dir / f"civil-building-audit-{stamp}"
    base.with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=2)
                                         + "\n", encoding="utf-8")
    base.with_suffix(".md").write_text(markdown(result), encoding="utf-8")
    print(f"Audited {result['games']} games; JSON: {base.with_suffix('.json')}; Markdown: {base.with_suffix('.md')}")


if __name__ == "__main__":
    main()
