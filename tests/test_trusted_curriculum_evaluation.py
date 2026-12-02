"""Metric boundaries for frozen prototype evaluation (no GPU required)."""
import hashlib
import json
from types import SimpleNamespace

import pytest
pytest.importorskip('torch')

from scripts.build_trusted_curriculum_pack import restore, rows_from_text
from scripts.evaluate_trusted_curriculum import matches_goal, probability_summary, load_case
from tta.engine.actions import (Build, Upgrade, PlayBuildActionCard,
    IncreasePopulation, EndTurn, SkipPoliticalAction, action_to_data)
from tta.engine.game import TTAGame


def test_checkpoint_validation_keeps_baseline_guard_and_rejects_wrong_round():
    from scripts.evaluate_trusted_curriculum import validate_checkpoint
    payload={'iteration':2000,'config':dict(value_target='mc',gae_lambda=.95,value_hidden_width=128,
        curriculum_round=500,parent_iteration=2000,training_stage='trusted_curriculum_pilot')}
    assert validate_checkpoint(payload,'different-hash',500)=='curriculum-500'
    with pytest.raises(AssertionError): validate_checkpoint(payload,'different-hash')
    with pytest.raises(AssertionError): validate_checkpoint(payload,'different-hash',1000)


def test_population_chain_requires_new_economic_job_in_same_civil_turn():
    from scripts.compare_trusted_curriculum import chain
    payment=TokenPayment(())
    def step(action,turn=0,phase='civil_action'):
        return dict(chosen=action_to_data(action),relative_turn=turn,phase=phase)
    pop=step(IncreasePopulation(payment))
    assert chain({'trace':[pop,step(Build('alchemy',payment))]})
    assert not chain({'trace':[pop,step(Upgrade('philosophy','alchemy',payment))]})
    assert not chain({'trace':[pop,step(Build('religion',payment))]})
    assert not chain({'trace':[pop,step(Build('alchemy',payment),turn=1)]})
    assert not chain({'trace':[step(Build('alchemy',payment)),pop]})
from tta.engine.player_board import TokenPayment


def test_mine_goal_includes_upgrade_and_yellow_but_not_bronze():
    payment=TokenPayment(())
    iron=Build('iron', payment)
    entry={'family':'mine','witness':{'actions':[action_to_data(iron)]}}
    assert matches_goal(iron,entry)
    assert matches_goal(Upgrade('bronze','iron',payment),entry)
    assert matches_goal(PlayBuildActionCard('rich_land','iron',4,payment),entry)
    assert not matches_goal(Build('bronze',payment),entry)
    assert not matches_goal(IncreasePopulation(payment),entry)
    assert not matches_goal(EndTurn(),entry)


def test_probability_counts_all_target_options_and_separates_witness():
    payment=TokenPayment(())
    build=Build('iron',payment)
    upgrade=Upgrade('bronze','iron',payment)
    entry={'family':'mine','witness':{'actions':[action_to_data(build)]}}
    d=SimpleNamespace(actions=(build,upgrade,Build('bronze',payment),EndTurn()))
    result=probability_summary(d,[.1,.2,.6,.1],entry)
    assert result['goal_probability']==pytest.approx(.3)
    assert result['witness_first_probability']==pytest.approx(.1)
    assert result['best_goal_rank']==2
    assert result['goal_action_count']==2


def test_load_case_resets_prefix_audit_and_rejects_changed_bytes(tmp_path):
    game,context=restore(rows_from_text(TTAGame(2,seed=9).to_jsonl()))
    for _ in range(20):
        if game.phase=='civil_action':
            break
        seat=game.decision_player_ids()[0]
        action=SkipPoliticalAction() if game.phase=='political_action' else EndTurn()
        context.apply(game,seat,action)
    seat=game.current_player
    bronze=next(a for a in game.legal_actions(seat) if isinstance(a,Build) and a.technology_id=='bronze')
    context.apply(game,seat,bronze)
    raw=game.to_jsonl().encode('utf8')
    (tmp_path/'case.jsonl').write_bytes(raw)
    (tmp_path/'context.json').write_text(json.dumps(context.export()),encoding='utf8')
    entry={'replay':'case.jsonl','context':'context.json','replay_sha256':hashlib.sha256(raw).hexdigest()}
    probe,turns=load_case(tmp_path,entry)
    assert turns==context.v6.turn
    assert not any(a.resource_payments for a in probe.seat_audits)
    assert not any(a.science_flow for a in probe.seat_audits)
    assert probe.observation(seat)==game.observation(seat)
    probe.apply(seat,EndTurn())
    assert probe.production[seat]['ore']>0
    assert len(probe.settlements[seat])==1
    (tmp_path/'case.jsonl').write_bytes(raw+b'\n')
    with pytest.raises(AssertionError):
        load_case(tmp_path,entry)
