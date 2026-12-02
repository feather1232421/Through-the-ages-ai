"""Audit unused civil actions and where ore/science are spent in battle replays.

Legal alternatives are opportunities, not claims that an alternative was good.
Only voluntary ore payments and actual research science payments enter spending.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from scripts.summarize_lite_evaluations import AuditedGame
from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
from tta.engine.actions import (
    Build, BuildMilitaryUnit, BuildWonder, ChangeGovernment,
    DevelopTechnology, EndTurn, IncreasePopulation, PlayActionCard,
    PlayBuildActionCard, PlayPopulationActionCard, PlayTechnologyActionCard,
    PlayUpgradeActionCard, PlayWonderActionCard, TakeCard, Upgrade,
    UpgradeMilitaryUnit,
)


AGE_NAMES = {0: "A", 1: "I", 2: "II", 3: "III", 4: "终局"}


def action_group(game: AuditedGame, player_id: int, action: object) -> str:
    if isinstance(action, (Build, Upgrade, PlayBuildActionCard,
                           PlayUpgradeActionCard)):
        technology_id = getattr(action, "technology_id", None) or getattr(action, "target_id", None)
        state = game.players[player_id].technologies.get(technology_id)
        if state is not None:
            kind = str(state.card.kind)
            return f"建造升级:{kind}"
        return "建造升级:其他"
    if isinstance(action, (BuildWonder, PlayWonderActionCard)):
        return "建造奇观"
    if isinstance(action, (BuildMilitaryUnit, UpgradeMilitaryUnit)):
        return "建造升级:军事"
    if isinstance(action, (DevelopTechnology, PlayTechnologyActionCard,
                           ChangeGovernment)):
        technology_id = action.technology_id
        state = game.players[player_id].technologies.get(technology_id)
        card = state.card if state is not None else CIVIL_TECHNOLOGIES_BY_ID.get(technology_id)
        return f"研发:{card.kind if card is not None else '其他'}"
    if isinstance(action, (IncreasePopulation, PlayPopulationActionCard)):
        return "增加人口"
    if isinstance(action, TakeCard):
        return "拿牌"
    if isinstance(action, PlayActionCard):
        return "打黄卡"
    if type(action).__name__.startswith("Play") and type(action).__name__.endswith("ActionCard"):
        return "打黄卡"
    return type(action).__name__


def is_constructive(group: str) -> bool:
    return (group.startswith(("建造升级:", "研发:"))
            or group in {"建造奇观", "增加人口", "打黄卡"})


class EconomyAuditGame(AuditedGame):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.idle = [defaultdict(Counter) for _ in self.players]
        self.idle_options = [defaultdict(Counter) for _ in self.players]
        self.idle_state = [defaultdict(Counter) for _ in self.players]
        self.idle_blockers = [defaultdict(Counter) for _ in self.players]
        self.ore_spending = [defaultdict(Counter) for _ in self.players]
        self.science_spending = [defaultdict(Counter) for _ in self.players]

    def apply(self, player_id, action):
        age = self.current_age
        player = self.players[player_id]
        audit = self.seat_audits[player_id]
        before_ore = audit.resource_payments["ore"]
        before_science = audit.science_flow["spend_research"]
        if isinstance(action, EndTurn) and self.phase == "civil_action":
            unused = player.available_civil_actions
            stats = self.idle[player_id][age]
            stats["turns"] += 1
            stats["unused_points"] += unused
            if unused:
                stats["idle_turns"] += 1
                groups = {
                    action_group(self, player_id, candidate)
                    for candidate in self.legal_actions(player_id)
                    if not isinstance(candidate, EndTurn)
                }
                if groups:
                    stats["with_legal_alternative"] += 1
                if "拿牌" in groups:
                    stats["with_take_alternative"] += 1
                    stats["points_with_take_alternative"] += unused
                constructive = any(is_constructive(group) for group in groups)
                if constructive:
                    stats["with_constructive_alternative"] += 1
                    stats["points_with_constructive_alternative"] += unused
                if "拿牌" in groups or constructive:
                    stats["with_take_or_constructive"] += 1
                    stats["points_with_take_or_constructive"] += unused
                hand = [self.cards[instance].card for instance in player.civil_hand]
                state = self.idle_state[player_id][age]
                state["ore"] += player.ore
                state["science"] += player.science
                state["food"] += player.food
                state["worker_pool"] += player.worker_pool
                state["hand_cards"] += len(hand)
                state["hand_technologies"] += sum(card.kind == "technology" for card in hand)
                state["hand_actions"] += sum(card.kind == "action" for card in hand)
                if "拿牌" not in groups and not constructive:
                    blockers = self.idle_blockers[player_id][age]
                    blockers["turns"] += 1
                    blockers["points"] += unused
                    blockers["no_free_worker"] += int(player.worker_pool == 0)
                    blockers["hand_full"] += int(len(hand) >= player.civil_hand_limit)
                    costs = [definition.research_cost
                             for card in hand if card.kind == "technology"
                             if (definition := CIVIL_TECHNOLOGIES_BY_ID.get(card.id)) is not None
                             and definition.research_cost is not None]
                    blockers["has_technology_card"] += int(bool(costs))
                    blockers["below_all_printed_research_costs"] += int(
                        bool(costs) and player.science < min(costs))
                for group in groups:
                    self.idle_options[player_id][age][group] += 1
        result = super().apply(player_id, action)
        ore_cost = audit.resource_payments["ore"] - before_ore
        science_cost = audit.science_flow["spend_research"] - before_science
        if ore_cost:
            self.ore_spending[player_id][age][action_group(self, player_id, action)] += ore_cost
        if science_cost:
            self.science_spending[player_id][age][action_group(self, player_id, action)] += science_cost
        return result


def collect(reports: list[Path]) -> dict:
    result: dict = {}
    for report_path in reports:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        matchup = report_path.stem
        result[matchup] = {}
        for index, spec in enumerate(report["agents"]):
            result[matchup][Path(spec).stem] = {
                "games": 0, "idle": defaultdict(Counter),
                "options": defaultdict(Counter), "idle_state": defaultdict(Counter),
                "blockers": defaultdict(Counter),
                "ore": defaultdict(Counter), "science": defaultdict(Counter),
            }
        for run in report["runs"]:
            path = Path(run["replay"])
            if not path.is_absolute() and not path.exists():
                path = report_path.parent / path
            game = EconomyAuditGame.from_jsonl(path.read_text(encoding="utf-8"))
            if [player.culture for player in game.players] != run["scores"]:
                raise ValueError(f"replay score mismatch: {path}")
            for identity, spec in enumerate(report["agents"]):
                seat = run["identity_by_seat"].index(identity)
                if (sum(sum(counts.values()) for counts in game.ore_spending[seat].values())
                        != game.seat_audits[seat].resource_payments["ore"]):
                    raise ValueError(f"ore ledger mismatch: {path}, seat {seat}")
                if (sum(sum(counts.values()) for counts in game.science_spending[seat].values())
                        != game.seat_audits[seat].science_flow["spend_research"]):
                    raise ValueError(f"science ledger mismatch: {path}, seat {seat}")
                if (sum(counts["unused_points"] for counts in game.idle[seat].values())
                        != game.seat_audits[seat].turn_totals["unused_civil_actions"]):
                    raise ValueError(f"civil-action ledger mismatch: {path}, seat {seat}")
                target = result[matchup][Path(spec).stem]
                target["games"] += 1
                for age in AGE_NAMES:
                    target["idle"][age].update(game.idle[seat][age])
                    target["options"][age].update(game.idle_options[seat][age])
                    target["idle_state"][age].update(game.idle_state[seat][age])
                    target["blockers"][age].update(game.idle_blockers[seat][age])
                    target["ore"][age].update(game.ore_spending[seat][age])
                    target["science"][age].update(game.science_spending[seat][age])
        for target in result[matchup].values():
            target["idle"] = {AGE_NAMES[age]: dict(counts)
                              for age, counts in target["idle"].items()}
            target["options"] = {AGE_NAMES[age]: dict(counts)
                                 for age, counts in target["options"].items()}
            target["idle_state"] = {AGE_NAMES[age]: dict(counts)
                                    for age, counts in target["idle_state"].items()}
            target["blockers"] = {AGE_NAMES[age]: dict(counts)
                                  for age, counts in target["blockers"].items()}
            target["ore"] = {AGE_NAMES[age]: dict(counts)
                             for age, counts in target["ore"].items()}
            target["science"] = {AGE_NAMES[age]: dict(counts)
                                 for age, counts in target["science"].items()}
    return result


def render(data: dict) -> str:
    lines = ["# 白点闲置与经济支出审核", "",
             "每组按换座重放；数字为每局均值。合法备选只代表规则允许，不能据此判定该动作值得执行。",
             "建设类备选仅包括研发、建造／升级、奇观、人口和黄卡；不把拆除、解散、战术等零成本动作算作有效白点去向。",
             "矿石只计主动付款，科技只计实际研发付款；腐败、事件和战争损失不混入。", ""]
    for matchup, models in data.items():
        lines.extend([f"## {matchup}", ""])
        for model, row in models.items():
            games = row["games"]
            lines.extend([f"### {model}（{games} 局）", "",
                          "| 时代 | 回合／局 | 闲置白点／局 | 有闲置的回合／局 | 可拿牌／局 | 可研发、建造、人口或打黄卡／局 | 两者都不可／局 |",
                          "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
            for age in AGE_NAMES.values():
                stats = row["idle"].get(age, {})
                lines.append(
                    f"| {age} | {stats.get('turns', 0)/games:.2f} | "
                    f"{stats.get('unused_points', 0)/games:.2f} | "
                    f"{stats.get('idle_turns', 0)/games:.2f} | "
                    f"{stats.get('with_take_alternative', 0)/games:.2f} | "
                    f"{stats.get('with_constructive_alternative', 0)/games:.2f} | "
                    f"{(stats.get('idle_turns', 0)-stats.get('with_take_or_constructive', 0))/games:.2f} |"
                )
            lines.extend(["", "| 时代 | 闲置且有可拿牌动作的白点／局 | 闲置且有建设类动作的白点／局 | 两者都不可的白点／局 |",
                          "| --- | ---: | ---: | ---: |"])
            for age in AGE_NAMES.values():
                stats = row["idle"].get(age, {})
                lines.append(
                    f"| {age} | {stats.get('points_with_take_alternative', 0)/games:.2f} | "
                    f"{stats.get('points_with_constructive_alternative', 0)/games:.2f} | "
                    f"{(stats.get('unused_points', 0)-stats.get('points_with_take_or_constructive', 0))/games:.2f} |"
                )
            lines.extend(["", "两者都不可的回合里，可能的约束（各列会重叠；每局均值）：", "",
                          "| 时代 | 这类回合 | 无空闲工人 | 手牌已满 | 有科技牌 | 科技低于手牌全部牌面研发费 |",
                          "| --- | ---: | ---: | ---: | ---: | ---: |"])
            for age in AGE_NAMES.values():
                blockers = row["blockers"].get(age, {})
                lines.append(
                    f"| {age} | {blockers.get('turns', 0)/games:.2f} | "
                    f"{blockers.get('no_free_worker', 0)/games:.2f} | "
                    f"{blockers.get('hand_full', 0)/games:.2f} | "
                    f"{blockers.get('has_technology_card', 0)/games:.2f} | "
                    f"{blockers.get('below_all_printed_research_costs', 0)/games:.2f} |"
                )
            lines.extend(["", "闲置回合结束时的平均库存（只以有闲置的回合作分母）：", "",
                          "| 时代 | 矿石 | 科技 | 空闲工人 | 手牌 | 其中科技牌 |",
                          "| --- | ---: | ---: | ---: | ---: | ---: |"])
            for age in AGE_NAMES.values():
                count = row["idle"].get(age, {}).get("idle_turns", 0)
                state = row["idle_state"].get(age, {})
                if not count:
                    continue
                lines.append(f"| {age} | {state.get('ore', 0)/count:.2f} | "
                             f"{state.get('science', 0)/count:.2f} | "
                             f"{state.get('worker_pool', 0)/count:.2f} | "
                             f"{state.get('hand_cards', 0)/count:.2f} | "
                             f"{state.get('hand_technologies', 0)/count:.2f} |")
            lines.extend(["", "| 时代 | 矿石主动支出／局 | 科技研发支出／局 | 闲置时常见的合法备选（回合／局） |",
                          "| --- | ---: | ---: | --- |"])
            for age in AGE_NAMES.values():
                ore = row["ore"].get(age, {})
                science = row["science"].get(age, {})
                options = row["options"].get(age, {})
                top = sorted(((name, count) for name, count in options.items()
                              if is_constructive(name) or name == "拿牌"),
                             key=lambda item: -item[1])[:5]
                choices = "、".join(f"{name} {count/games:.2f}" for name, count in top)
                lines.append(f"| {age} | {sum(ore.values())/games:.2f} | "
                             f"{sum(science.values())/games:.2f} | {choices} |")
            lines.extend(["", "III 时代及终局阶段支出明细（每局均值）：", "",
                          "| 支出用途 | 矿石 | 科技 |", "| --- | ---: | ---: |"])
            ore_total = Counter(row["ore"].get("III", {})) + Counter(row["ore"].get("终局", {}))
            science_total = (Counter(row["science"].get("III", {}))
                             + Counter(row["science"].get("终局", {})))
            for group in sorted(ore_total.keys() | science_total.keys(),
                                key=lambda name: -(ore_total[name] + science_total[name])):
                lines.append(f"| {group} | {ore_total[group]/games:.2f} | "
                             f"{science_total[group]/games:.2f} |")
            lines.append("")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", nargs="+", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = collect(args.reports)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render(data), encoding="utf-8")
    args.output.with_suffix(".json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
