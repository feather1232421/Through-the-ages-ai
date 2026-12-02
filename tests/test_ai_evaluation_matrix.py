"""Head-to-head report summaries, separate from engine-rule tests."""

from collections import Counter
import json

import pytest

from scripts.summarize_lite_evaluations import (
    AuditedGame, SeatAudit, _behavior_cells, render_long, render_matrix,
    summarize_report,
)
from tta.engine.actions import (Build, EndTurn, IncreasePopulation,
                                PlayTechnologyActionCard, SkipPoliticalAction)
from tta.engine.game import TTAGame
from tta.cards.models import TechnologyKind


def test_matrix_reads_both_seats_and_their_replays(tmp_path):
    replay = tmp_path / "game.jsonl"
    game = TTAGame(2, seed=0)
    replay.write_text(game.to_jsonl(), encoding="utf-8")
    report = tmp_path / "report.json"
    report.write_text(json.dumps({
        "candidate_checkpoint": "checkpoint-iteration-320.pt",
        "opponent_checkpoint": "checkpoint-iteration-256.pt",
        "seeds": [0],
        "head_to_head": {"runs": [
            {"candidate_seat": 0, "scores": [0, 0], "winner_seats": [0],
             "replay": str(replay)},
            {"candidate_seat": 1, "scores": [0, 0], "winner_seats": [0],
             "replay": str(replay)},
        ]},
    }), encoding="utf-8")

    summary = summarize_report(report)
    assert summary["games"] == 2
    assert summary["seeds"] == 1
    assert [(side["wins"], side["losses"], side["ties"])
            for side in summary["sides"]] == [(1, 1, 0), (1, 1, 0)]
    assert "320 对 256" in render_matrix([summary])

    report_data = json.loads(report.read_text(encoding="utf-8"))
    report_data["head_to_head"]["runs"][0]["scores"] = [1, 0]
    report.write_text(json.dumps(report_data), encoding="utf-8")
    with pytest.raises(ValueError, match="replay scores differ"):
        summarize_report(report)


def test_behavior_cells_keep_war_and_building_denominators():
    audit = SeatAudit(
        bronze_first_40=1, bronze_first_60=2,
        war_declaration_gaps=[-3, 4], war_results=Counter({"loss": 1}),
        culture_workers=Counter({"drama": 2}),
        high_culture_workers=Counter({"drama": 2}),
        culture_wonders=Counter({"eiffel_tower": 1}),
        age_iii_wonders=Counter({"hollywood": 1}),
    )
    cells = _behavior_cells([audit, SeatAudit()])
    assert cells == ["1/2（前60：1）", "0/1/0/1（宣战 2；军优 1）",
                     "1/2", "1/2", "1/1", "1/1"]


def test_long_audit_accepts_battle_agents_report(tmp_path):
    game = TTAGame(2, seed=1)
    replay = tmp_path / "game.jsonl"
    replay.write_text(game.to_jsonl(), encoding="utf-8")
    report = tmp_path / "battle.json"
    report.write_text(json.dumps({
        "agents": ["first.pt", "second.pt"], "players": 2, "seeds": [1],
        "runs": [{"identity_by_seat": [1, 0], "scores": [0, 0],
                  "winner_seats": [0], "replay": str(replay)}],
    }), encoding="utf-8")

    summary = summarize_report(report)
    assert [side["wins"] for side in summary["sides"]] == [0, 1]
    output = render_long([summary])
    assert "## 经济与行动审核" in output
    assert "| 科技产量 |" in output
    assert "| 剩余白点合计 |" in output
    assert "| 整局矿石使用（主动支付） |" in output
    assert "| 腐败实际扣除矿石 |" in output
    assert "| 整局获得科技合计 |" in output
    assert "| 其中：自然生产科技 |" in output
    assert "| 其中：黄卡获得科技 |" in output
    assert "| 整局研发实际使用科技 |" in output
    assert "| 其他科技扣除（非研发） |" in output
    assert "进入 II 时代：至少一局未到达该阶段" in output


def test_resource_payments_count_actual_actions_without_turn_upkeep():
    game = AuditedGame(2, seed=0)
    for _ in range(2):
        game.apply(game.current_player, EndTurn())
    game.apply(game.current_player, SkipPoliticalAction())
    seat = game.current_player
    actions = game.legal_actions(seat)
    population = next(action for action in actions
                      if isinstance(action, IncreasePopulation))
    food_before = game.players[seat].food
    game.apply(seat, population)
    assert game.seat_audits[seat].resource_payments["food"] == (
        food_before - game.players[seat].food)

    bronze = next(action for action in game.legal_actions(seat)
                  if isinstance(action, Build) and action.technology_id == "bronze")
    ore_before = game.players[seat].ore
    game.apply(seat, bronze)
    assert game.seat_audits[seat].resource_payments["ore"] == (
        ore_before - game.players[seat].ore)

    paid_before_turn_end = game.seat_audits[seat].resource_payments.copy()
    game.apply(seat, EndTurn())
    assert game.seat_audits[seat].resource_payments["ore"] == paid_before_turn_end["ore"]
    assert game.seat_audits[seat].resource_payments["food"] == paid_before_turn_end["food"]

    board = game.players[seat]
    ore_before_corruption = board.ore
    game._pay_automatic(board, TechnologyKind.MINE, 1, reason="corruption")
    assert game.seat_audits[seat].resource_payments["corruption_ore"] == (
        ore_before_corruption - board.ore)
    assert game.seat_audits[seat].resource_payments["ore"] == paid_before_turn_end["ore"]

    food_before_upkeep = board.food
    recorded_upkeep_before = game.seat_audits[seat].resource_payments["food_consumption_food"]
    game._pay_automatic(board, TechnologyKind.FARM, 1,
                        reason="food_consumption")
    assert (game.seat_audits[seat].resource_payments["food_consumption_food"]
            - recorded_upkeep_before) == (
        food_before_upkeep - board.food)
    assert game.seat_audits[seat].resource_payments["food"] == paid_before_turn_end["food"]


def test_science_flow_keeps_gross_research_cost_and_card_gain_separate():
    game = AuditedGame(2, seed=0)
    for _ in range(2):
        game.apply(game.current_player, EndTurn())
    game.apply(game.current_player, SkipPoliticalAction())
    seat = game.current_player
    board = game.players[seat]
    assert game.seat_audits[seat].science_flow["gain_production"] > 0

    for card_id in ("breakthrough", "iron"):
        instance_id = next(key for key, card in game.cards.items()
                           if card.card.id == card_id)
        for collection in (game.public_board.civil_row,
                           game.public_board.civil_deck,
                           *game.public_board.future_civil_decks.values()):
            if instance_id in collection:
                collection.remove(instance_id)
        board.civil_hand.append(instance_id)
    board.science = 10  # Controlled setup; the audit only observes replayed actions.
    action = next(action for action in game.legal_actions(seat)
                  if isinstance(action, PlayTechnologyActionCard)
                  and action.card_id == "breakthrough"
                  and action.technology_id == "iron")
    before = board.science
    game.apply(seat, action)
    flow = game.seat_audits[seat].science_flow
    assert flow["spend_research"] > 0
    assert flow["gain_action_card"] > 0
    assert board.science - before == flow["gain_action_card"] - flow["spend_research"]
    assert flow["loss_other"] == 0
