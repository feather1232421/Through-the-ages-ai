"""Summarize checkpoint head-to-head results and replayed behavior as Markdown."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path
from unittest.mock import patch

from tta.cards.models import TechnologyKind, URBAN_BUILDING_KINDS
from tta.engine.actions import (Build, BuildMilitaryUnit, BuildWonder, ChangeGovernment,
                                DeclareWar, DevelopTechnology, EndTurn,
                                IncreasePopulation, PlayActionCard, PlayBuildActionCard,
                                PlayPopulationActionCard, PlayUpgradeActionCard,
                                PlayTechnologyActionCard, PlayWonderActionCard,
                                RecruitWithBarbarossa, SendColonists,
                                SubmitTechnologyWar, Upgrade, UpgradeMilitaryUnit)
from tta.engine.game import TTAGame
from tta.engine.player_board import COMPLETED_WONDER_EFFECTS, WONDER_AGE_PRODUCTION
from tta.engine.player_board import PlayerBoard


@dataclass
class SeatAudit:
    bronze_first_40: int = 0
    bronze_first_60: int = 0
    war_declaration_gaps: list[int] = field(default_factory=list)
    war_results: Counter[str] = field(default_factory=Counter)
    culture_workers: Counter[str] = field(default_factory=Counter)
    high_culture_workers: Counter[str] = field(default_factory=Counter)
    culture_wonders: Counter[str] = field(default_factory=Counter)
    age_iii_wonders: Counter[str] = field(default_factory=Counter)
    population_actions: int = 0
    turn_totals: Counter[str] = field(default_factory=Counter)
    resource_payments: Counter[str] = field(default_factory=Counter)
    science_flow: Counter[str] = field(default_factory=Counter)
    snapshots: dict[str, dict[str, float]] = field(default_factory=dict)


STAGES = ("age_ii_entry", "age_iii_entry", "final")
STAGE_LABELS = {"age_ii_entry": "进入 II 时代", "age_iii_entry": "进入 III 时代",
                "final": "终局"}
SNAPSHOT_METRICS = {
    "population": "人口", "worker_pool": "空闲工人", "farm_workers": "农场工人",
    "mine_workers": "矿场工人", "culture_workers": "文化建筑工人",
    "food": "粮食库存", "food_production": "粮食产量",
    "food_consumption": "粮食消耗", "ore": "矿石库存",
    "ore_production": "矿石产量", "science": "科技分",
    "science_production": "科技产量", "culture": "文化分",
    "culture_production": "文化产量", "required_happiness": "幸福需求",
    "happiness": "幸福供给", "discontent_workers": "不满工人",
    "corruption": "当前腐败费用", "faces_uprising": "面临起义",
    "civil_actions": "白点上限", "military_actions": "红点上限",
}
TURN_METRICS = {
    "turns": "结束的回合", "unused_civil_actions": "剩余白点合计",
    "unused_military_actions": "剩余红点合计",
    "corruption_turns": "有腐败的回合", "corruption_amount": "腐败费用合计",
    "uprising_turns": "起义回合", "discontent_turns": "有不满工人的回合",
}
PAYMENT_METRICS = {
    "ore": "整局矿石使用（主动支付）",
    "food_used": "整局粮食使用（主动支付＋供养）",
    "food": "其中：主动支付粮食",
    "food_consumption_food": "其中：供养实际支付粮食",
    "corruption_ore": "腐败实际扣除矿石",
    "corruption_food": "腐败实际扣除粮食",
    "other_ore": "其他非自动矿石扣除",
    "other_food": "其他非自动粮食扣除",
}
SCIENCE_METRICS = {
    "gain_total": "整局获得科技合计",
    "gain_production": "其中：自然生产科技",
    "gain_action_card": "其中：黄卡获得科技",
    "gain_other": "其中：事件／其他获得科技",
    "spend_research": "整局研发实际使用科技",
    "loss_other": "其他科技扣除（非研发）",
}
SCIENCE_SPEND_ACTIONS = (
    DevelopTechnology, ChangeGovernment, PlayTechnologyActionCard,
    SubmitTechnologyWar,
)
VOLUNTARY_PAYMENT_ACTIONS = (
    Build, BuildMilitaryUnit, BuildWonder, IncreasePopulation,
    PlayBuildActionCard, PlayPopulationActionCard, PlayUpgradeActionCard,
    PlayWonderActionCard, RecruitWithBarbarossa, SendColonists,
    Upgrade, UpgradeMilitaryUnit,
)


class AuditedGame(TTAGame):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.seat_audits = [SeatAudit() for _ in self.players]
        self._recording_automatic_payment = False
        self._recording_science_production = False
        self.seen_war_results: set[str] = set()
        self.age_iii_wonder_ids = {
            card["id"] for card in self._setup_record["age_iii_civil_order"]
            if card["kind"] == "wonder"
        }

    def capture(self, stage: str) -> None:
        for seat, player in enumerate(self.observation(None)["players"]):
            technologies = player["technologies"].values()
            self.seat_audits[seat].snapshots[stage] = {
                "population": player["worker_pool"] + sum(t["workers"] for t in technologies),
                "worker_pool": player["worker_pool"],
                "farm_workers": sum(t["workers"] for t in technologies if t["kind"] == "farm"),
                "mine_workers": sum(t["workers"] for t in technologies if t["kind"] == "mine"),
                "culture_workers": sum(t["workers"] for t in technologies
                                       if t["kind"] in ("temple", "theater", "library")),
                "food": player["food"], "food_production": player["food_production"],
                "food_consumption": player["food_consumption"],
                "ore": player["ore"], "ore_production": player["ore_production"],
                "science": player["science"],
                "science_production": player["science_production"],
                "culture": player["culture"],
                "culture_production": player["culture_production"],
                "required_happiness": player["required_happiness"],
                "happiness": player["happiness"],
                "discontent_workers": player["discontent_workers"],
                "corruption": player["corruption"],
                "faces_uprising": int(player["faces_uprising"]),
                "civil_actions": player["civil_actions"],
                "military_actions": player["military_actions"],
            }

    def apply(self, player_id, action):
        age_before = self.current_age
        if isinstance(action, EndTurn) and self.phase == "civil_action":
            player_state = self.observation(None)["players"][player_id]
            totals = self.seat_audits[player_id].turn_totals
            totals["turns"] += 1
            totals["unused_civil_actions"] += player_state["available_civil_actions"]
            totals["unused_military_actions"] += player_state["available_military_actions"]
            totals["corruption_turns"] += int(player_state["corruption"] > 0)
            totals["corruption_amount"] += player_state["corruption"]
            totals["uprising_turns"] += int(player_state["faces_uprising"])
            totals["discontent_turns"] += int(player_state["discontent_workers"] > 0)
        player = self.players[player_id]
        before_bronze = player.technologies["bronze"].workers
        before_culture_workers = {
            technology_id: state.workers
            for technology_id, state in player.technologies.items()
            if state.card.kind in URBAN_BUILDING_KINDS
            and state.card.culture_production > 0
        }
        before_wonders = set(player.completed_wonders)
        action_index = len(self.action_history)
        war_gap = (self.military_strength(player_id)
                   - self.military_strength(action.target_player_id)
                   if isinstance(action, DeclareWar) else None)

        original_payment = PlayerBoard.apply_payment
        original_lose_all = PlayerBoard.lose_all
        original_setattr = PlayerBoard.__setattr__

        def record_science(board, name, value):
            before = board.__dict__.get("science") if name == "science" else None
            original_setattr(board, name, value)
            if name != "science" or before is None or value == before:
                return
            for seat, player_board in enumerate(self.players):
                if board is player_board:
                    flow = self.seat_audits[seat].science_flow
                    delta = value - before
                    if delta > 0:
                        flow["gain_total"] += delta
                        key = ("gain_production" if self._recording_science_production
                               else "gain_action_card"
                               if seat == player_id
                               and isinstance(action, (PlayActionCard, PlayTechnologyActionCard))
                               else "gain_other")
                        flow[key] += delta
                    else:
                        key = ("spend_research" if seat == player_id
                               and isinstance(action, SCIENCE_SPEND_ACTIONS)
                               else "loss_other")
                        flow[key] -= delta
                    break

        def record_payment(board, kind, cost, payment):
            original_payment(board, kind, cost, payment)
            if cost <= 0 or self._recording_automatic_payment:
                return
            for seat, player_board in enumerate(self.players):
                if board is player_board:
                    resource = "food" if kind == TechnologyKind.FARM else "ore"
                    key = (resource if seat == player_id
                           and isinstance(action, VOLUNTARY_PAYMENT_ACTIONS)
                           else f"other_{resource}")
                    self.seat_audits[seat].resource_payments[key] += cost
                    break

        def record_lose_all(board, kind):
            lost = original_lose_all(board, kind)
            if lost > 0 and not self._recording_automatic_payment:
                for seat, player_board in enumerate(self.players):
                    if board is player_board:
                        resource = "food" if kind == TechnologyKind.FARM else "ore"
                        self.seat_audits[seat].resource_payments[f"other_{resource}"] += lost
                        break
            return lost

        # Legal-action enumeration can pay on trial copies. Identity checks above
        # ensure that only payments on the live boards enter the audit.
        with (patch.object(PlayerBoard, "__setattr__", record_science),
              patch.object(PlayerBoard, "apply_payment", record_payment),
              patch.object(PlayerBoard, "lose_all", record_lose_all)):
            result = super().apply(player_id, action)
        audit = self.seat_audits[player_id]
        if isinstance(action, (IncreasePopulation, PlayPopulationActionCard)):
            audit.population_actions += 1
        if age_before < 2 and self.current_age == 2:
            self.capture("age_ii_entry")
        if age_before < 3 and self.current_age == 3:
            self.capture("age_iii_entry")
        added_bronze = player.technologies["bronze"].workers - before_bronze
        if added_bronze > 0:
            if action_index < 40:
                audit.bronze_first_40 += added_bronze
            if action_index < 60:
                audit.bronze_first_60 += added_bronze
        if war_gap is not None:
            audit.war_declaration_gaps.append(war_gap)
        for technology_id, state in player.technologies.items():
            if technology_id not in before_culture_workers:
                if (state.card.kind not in URBAN_BUILDING_KINDS
                        or state.card.culture_production <= 0):
                    continue
            added = state.workers - before_culture_workers.get(technology_id, 0)
            if added > 0:
                audit.culture_workers[technology_id] += added
                if state.card.culture_production > 1:
                    audit.high_culture_workers[technology_id] += added
        for instance_id in set(player.completed_wonders) - before_wonders:
            card_id = player.wonder_card_ids[instance_id]
            effects = COMPLETED_WONDER_EFFECTS.get(card_id, {})
            age_effects = WONDER_AGE_PRODUCTION.get(card_id, {})
            if (effects.get("culture_production", 0) > 0
                    or any(value.get("culture_production", 0) > 0
                           for value in age_effects.values())):
                audit.culture_wonders[card_id] += 1
            if card_id in self.age_iii_wonder_ids:
                audit.age_iii_wonders[card_id] += 1
        war = self.last_war_result
        if war is not None and war["instance_id"] not in self.seen_war_results:
            self.seen_war_results.add(war["instance_id"])
            outcome = ("win" if war["winner_id"] == war["attacker_id"]
                       else "tie" if war["winner_id"] is None else "loss")
            self.seat_audits[war["attacker_id"]].war_results[outcome] += 1
        return result

    def _pay_automatic(self, player, kind, amount, *, reason="other"):
        resource = "food" if kind == TechnologyKind.FARM else "ore"
        before = player.food if resource == "food" else player.ore
        previous = self._recording_automatic_payment
        self._recording_automatic_payment = True
        try:
            shortfall = super()._pay_automatic(player, kind, amount,
                                               reason=reason)
        finally:
            self._recording_automatic_payment = previous
        paid = before - (player.food if resource == "food" else player.ore)
        for seat, player_board in enumerate(self.players):
            if player is player_board:
                self.seat_audits[seat].resource_payments[f"{reason}_{resource}"] += paid
                break
        return shortfall

    def _gain_science_production(self, player, amount):
        previous = self._recording_science_production
        self._recording_science_production = True
        try:
            super()._gain_science_production(player, amount)
        finally:
            self._recording_science_production = previous


def _model_name(path: str) -> str:
    checkpoint = Path(path)
    name = checkpoint.stem.removeprefix("checkpoint-iteration-")
    return f"{checkpoint.parent.name}/{name}"


def summarize_report(path: Path) -> dict:
    report = json.loads(path.read_text(encoding="utf-8"))
    modern = "runs" in report
    runs = report["runs"] if modern else report["head_to_head"]["runs"]
    if not runs:
        raise ValueError(f"head-to-head report has no games: {path}")
    if modern and report["players"] != 2:
        raise ValueError("this audit currently supports two-player battles")
    labels = (tuple(_model_name(spec) for spec in report["agents"]) if modern else
              (_model_name(report["candidate_checkpoint"]),
               _model_name(report["opponent_checkpoint"])))
    sides = [{"name": label, "scores": [], "wins": 0, "losses": 0,
              "ties": 0, "audits": [], "final_culture_production": []}
             for label in labels]
    for run in runs:
        if not run.get("replay"):
            raise ValueError("battle report has no replay; rerun battle with replay recording")
        replay_path = Path(run["replay"])
        if not replay_path.is_absolute() and not replay_path.exists():
            replay_path = path.parent / replay_path
        game = AuditedGame.from_jsonl(replay_path.read_text(encoding="utf-8"))
        game.capture("final")
        for seat, player in enumerate(game.players):
            flow = game.seat_audits[seat].science_flow
            if (flow["gain_total"] - flow["spend_research"]
                    - flow["loss_other"] != player.science):
                raise ValueError(f"science flow differs from final stock: {replay_path}, seat {seat}")
        if [player.culture for player in game.players] != run["scores"]:
            raise ValueError(f"replay scores differ from report: {replay_path}")
        seats = (tuple(run["identity_by_seat"].index(identity) for identity in (0, 1))
                 if modern else (run["candidate_seat"], 1 - run["candidate_seat"]))
        for side_index, seat in enumerate(seats):
            side = sides[side_index]
            side["scores"].append(run["scores"][seat])
            side["audits"].append(game.seat_audits[seat])
            side["final_culture_production"].append(
                game.players[seat].base_culture_production)
            if len(run["winner_seats"]) > 1:
                side["ties"] += 1
            elif seat in run["winner_seats"]:
                side["wins"] += 1
            else:
                side["losses"] += 1
    return {"report": str(path), "games": len(runs), "seeds": len(set(report["seeds"])),
            "sides": sides}


def render_long(summaries: list[dict]) -> str:
    lines = [render_matrix(summaries), "", "## 经济与行动审核", "",
             "每项为每局每名模型的均值。时代入口为时代切换后的公开状态；"
             "剩余行动点在结束民政阶段前统计，红点未使用时仍可能用于抽军牌。"
             "整局使用按实际库存扣款累计：矿石为建造、升级、奇观、军事单位和殖民等主动支付；"
             "粮食还包含每回合实际支付的供养。腐败实际扣除单列，不计入使用；"
             "事件／战争等未归入主动支付的资源扣除列作其他非自动扣除。"
             "腐败费用合计为回合结束前按蓝点计算的应付值，可与实际扣除不同。"
             "科技收入区分自然生产、黄卡和事件／其他；研发支出按实际扣除统计，"
             "事件、协定等造成的扣除单列。", ""]
    for summary in summaries:
        lines.extend([f"### {summary['sides'][0]['name']} vs {summary['sides'][1]['name']}", ""])
        audits_by_side = [side["audits"] for side in summary["sides"]]
        lines.extend(["| 回合指标 | " + " | ".join(side["name"] for side in summary["sides"]) + " |",
                      "| --- | ---: | ---: |"])
        for key, label in [("population_actions", "增加人口动作"),
                           *PAYMENT_METRICS.items(), *SCIENCE_METRICS.items(),
                           *TURN_METRICS.items()]:
            values = [(sum(a.population_actions if key == "population_actions" else
                           (a.resource_payments["food"]
                            + a.resource_payments["food_consumption_food"])
                           if key == "food_used" else
                           a.resource_payments[key] if key in PAYMENT_METRICS else
                           a.science_flow[key] if key in SCIENCE_METRICS else
                           a.turn_totals[key] for a in audits) / len(audits))
                      for audits in audits_by_side]
            lines.append(f"| {label} | " + " | ".join(f"{value:.2f}" for value in values) + " |")
        lines.append("")
        for stage in STAGES:
            if any(stage not in audit.snapshots for audits in audits_by_side for audit in audits):
                lines.append(f"{STAGE_LABELS[stage]}：至少一局未到达该阶段，省略该阶段。")
                lines.append("")
                continue
            lines.extend([f"#### {STAGE_LABELS[stage]}", "",
                          "| 指标 | " + " | ".join(side["name"] for side in summary["sides"]) + " |",
                          "| --- | ---: | ---: |"])
            for key, label in SNAPSHOT_METRICS.items():
                values = [(sum(a.snapshots[stage][key] for a in audits) / len(audits))
                          for audits in audits_by_side]
                lines.append(f"| {label} | " + " | ".join(f"{value:.2f}" for value in values) + " |")
            lines.append("")
    return "\n".join(lines)


def _behavior_cells(audits: list[SeatAudit]) -> list[str]:
    bronze_40 = sum(audit.bronze_first_40 > 0 for audit in audits)
    bronze_60 = sum(audit.bronze_first_60 > 0 for audit in audits)
    gaps = [gap for audit in audits for gap in audit.war_declaration_gaps]
    results = sum((audit.war_results for audit in audits), Counter())
    unresolved = len(gaps) - results.total()
    culture_workers = sum((audit.culture_workers for audit in audits), Counter())
    high_workers = sum((audit.high_culture_workers for audit in audits), Counter())
    culture_wonders = sum((audit.culture_wonders for audit in audits), Counter())
    age_iii_wonders = sum((audit.age_iii_wonders for audit in audits), Counter())
    return [f"{bronze_40}/{len(audits)}（前60：{bronze_60}）",
            f"{results['win']}/{results['loss']}/{results['tie']}/{unresolved}"
            f"（宣战 {len(gaps)}；军优 {sum(gap > 0 for gap in gaps)}）",
            f"{sum(bool(a.culture_workers) for a in audits)}/{culture_workers.total()}",
            f"{sum(bool(a.high_culture_workers) for a in audits)}/{high_workers.total()}",
            f"{sum(bool(a.culture_wonders) for a in audits)}/{culture_wonders.total()}",
            f"{sum(bool(a.age_iii_wonders) for a in audits)}/{age_iii_wonders.total()}"]
def render_matrix(summaries: list[dict]) -> str:
    lines = ["# Lite checkpoint 评估矩阵", "",
             "每组使用同一批种子并轮换座位；不同组的对手或种子不同，"
             "不可直接横向比较均分。重放仅用于审计。", ""]
    for summary in summaries:
        candidate, opponent = summary["sides"]
        lines.extend([f"## {candidate['name'].lstrip('/')} 对 "
                      f"{opponent['name'].lstrip('/')}", "",
                      f"来源：`{summary['report']}`；{summary['seeds']} 种子，"
                      f"{summary['games']} 场。", "",
                      "| 模型 | 胜／负／平 | 终局文化分均值 | 最低～最高 | 终局基础文化产量均值 |",
                      "| --- | ---: | ---: | ---: | ---: |"])
        for side in summary["sides"]:
            scores = side["scores"]
            production = side["final_culture_production"]
            lines.append(f"| {side['name']} | {side['wins']}／{side['losses']}／"
                         f"{side['ties']} | {sum(scores) / len(scores):.2f} | "
                         f"{min(scores)}～{max(scores)} | "
                         f"{sum(production) / len(production):.2f} |")
        lines.extend(["", "| 模型 | 前 40 步建铜局数 | 宣战胜／负／平／未结 | "
                      "文化建筑局数／工人数 | 高产文化建筑局数／工人数 | "
                      "产文化奇观局数／座数 | III 时代奇观局数／座数 |",
                      "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
        for side in summary["sides"]:
            lines.append("| " + " | ".join([side["name"],
                                           *_behavior_cells(side["audits"])]) + " |")
        lines.append("")
    lines.extend(["口径：开局建铜指前 40 个全局动作中铜矿工人增加的对局数，"
                  "括号内另列前 60 步；每位玩家开局已有铜矿工人。"
                  "宣战军优按宣战当下公开军力比较，胜负按战争实际结算；"
                  "未结不计作失败。文化建筑为印刷文化产量大于 0 的城市建筑；"
                  "高产指单工人印刷产量大于 1；工人数统计建造／升级导致的增加。"
                  "产文化奇观按完成后持续增加文化产量计，III 奇观另计所有 III 时代奇观。", ""])
    return "\n".join(lines)
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    detail = parser.add_mutually_exclusive_group()
    detail.add_argument("--short", action="store_true", help="existing battle and culture summary (default)")
    detail.add_argument("--long", action="store_true", help="also show economy, population, happiness, corruption and actions")
    args = parser.parse_args()
    summaries = [summarize_report(path) for path in args.reports]
    matrix = render_long(summaries) if args.long else render_matrix(summaries)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(matrix, encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
