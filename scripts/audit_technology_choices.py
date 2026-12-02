"""Count technology opportunities, picks, research and worker placement in battles."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
from tta.engine.actions import (Build, BuildMilitaryUnit, ChangeGovernment,
                                DevelopTechnology, PlayBuildActionCard,
                                PlayTechnologyActionCard, PlayUpgradeActionCard,
                                RecruitWithBarbarossa, TakeCard, Upgrade,
                                UpgradeMilitaryUnit)
from tta.engine.game import TTAGame


STAGES = ("offered", "taken", "researched", "worker_placed")


class TechnologyAuditGame(TTAGame):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.technology_events = [defaultdict(Counter) for _ in self.players]

    def apply(self, player_id, action):
        # A legal opportunity is counted once per card per decision, even if
        # duplicate copies or several slots offer the same technology.
        offered = set()
        for candidate in self.legal_actions(player_id):
            if isinstance(candidate, TakeCard):
                instance = self.public_board.civil_row[candidate.slot]
                card_id = self.cards[instance].card.id
                if card_id in CIVIL_TECHNOLOGIES_BY_ID:
                    offered.add(card_id)
        for card_id in offered:
            self.technology_events[player_id][card_id]["offered"] += 1

        card_id = stage = None
        if isinstance(action, TakeCard):
            instance = self.public_board.civil_row[action.slot]
            card_id, stage = self.cards[instance].card.id, "taken"
        elif isinstance(action, (DevelopTechnology, ChangeGovernment,
                                 PlayTechnologyActionCard)):
            card_id, stage = action.technology_id, "researched"
        elif isinstance(action, (Build, BuildMilitaryUnit,
                                 PlayBuildActionCard, RecruitWithBarbarossa)):
            card_id, stage = action.technology_id, "worker_placed"
        elif isinstance(action, (Upgrade, UpgradeMilitaryUnit,
                                 PlayUpgradeActionCard)):
            card_id, stage = action.target_id, "worker_placed"
        result = super().apply(player_id, action)
        if card_id in CIVIL_TECHNOLOGIES_BY_ID:
            self.technology_events[player_id][card_id][stage] += 1
        return result


def summarize(report_path: Path) -> dict:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("players") != 2 or not report.get("runs"):
        raise ValueError("expected a two-player battle_agents report")
    names = [Path(agent).stem for agent in report["agents"]]
    actions = [defaultdict(Counter) for _ in names]
    games = [defaultdict(lambda: defaultdict(set)) for _ in names]
    for index, run in enumerate(report["runs"]):
        replay = Path(run["replay"])
        if not replay.is_absolute() and not replay.exists():
            replay = report_path.parent / replay
        game = TechnologyAuditGame.from_jsonl(replay.read_text(encoding="utf-8"))
        if [player.culture for player in game.players] != run["scores"]:
            raise ValueError(f"replay score mismatch: {replay}")
        for seat, identity in enumerate(run["identity_by_seat"]):
            for card_id, stages in game.technology_events[seat].items():
                for stage, count in stages.items():
                    actions[identity][card_id][stage] += count
                    games[identity][card_id][stage].add(index)
    cards = []
    for card_id, technology in sorted(CIVIL_TECHNOLOGIES_BY_ID.items(),
                                       key=lambda item: (item[1].kind.value,
                                                         item[1].age, item[0])):
        cards.append({"id": card_id, "name": technology.name_zh,
                      "age": technology.age, "kind": technology.kind.value,
                      "agents": [{stage: {"actions": actions[identity][card_id][stage],
                                          "games": len(games[identity][card_id][stage])}
                                  for stage in STAGES}
                                 for identity in range(2)]})
    return {"report": str(report_path), "agents": report["agents"],
            "battle_games": len(report["runs"]), "cards": cards}


def markdown(summary: dict) -> str:
    lines = ["# 科技选择与使用", "",
             f"来源：`{summary['report']}`；{summary['battle_games']} 局。",
             "可拿局数表示该科技至少一次出现在合法拿牌选项中；拿牌、研发、上工均为动作次数。",
             "上工包括建造、升级和相应黄卡动作，不等于终局工人数。", ""]
    for identity, agent in enumerate(summary["agents"]):
        lines += [f"## {Path(agent).stem}", "",
                  "| 科技 | 时代 | 类别 | 可拿局数 | 拿牌 | 研发 | 上工 |",
                  "| --- | ---: | --- | ---: | ---: | ---: | ---: |"]
        for card in summary["cards"]:
            facts = card["agents"][identity]
            if not any(facts[stage]["actions"] for stage in STAGES):
                continue
            lines.append(f"| {card['name']} (`{card['id']}`) | {card['age']} | "
                         f"{card['kind']} | {facts['offered']['games']} | "
                         f"{facts['taken']['actions']} | "
                         f"{facts['researched']['actions']} | "
                         f"{facts['worker_placed']['actions']} |")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True,
                        help="Markdown output; a JSON file is written beside it")
    args = parser.parse_args()
    summary = summarize(args.report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(markdown(summary), encoding="utf-8")
    args.output.with_suffix(".json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
