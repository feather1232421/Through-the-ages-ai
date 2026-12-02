"""Historical reward eligibility, on-policy quotas, and complete suffix targets."""
from copy import deepcopy
import json
from pathlib import Path

import pytest
import torch

from scripts.build_trusted_curriculum_pack import restore, rows_from_text
from scripts.train_trusted_curriculum import QUOTAS, reward_options, select_quotas
from tta.ai.income_v6 import V6Rewards, RULES
from tta.ai.lite_train import create_model, create_tensorizer, _play_selfplay
from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID


PACK=Path(__file__).resolve().parents[1]/'runs/analysis/keep/curriculum-v1/trusted-neighbors-v1'


def case():
    if not PACK.exists():
        pytest.skip('local prototype pack not available')
    manifest=json.loads((PACK/'manifest.json').read_text(encoding='utf8'))
    entry=next(e for e in manifest['entries'] if e['id']=='tta-69120-lab-a48')
    return restore(rows_from_text((PACK/entry['replay']).read_text(encoding='utf8')))


def test_reward_history_restores_eligibility_without_aliasing():
    game, context=case()
    exported=context.export()
    before=deepcopy(exported)
    recovered=V6Rewards.from_context(game.players, exported)
    assert recovered.turn==context.v6.turn and recovered.turn[0]>2
    assert recovered.seen==context.v6.seen
    assert 'lab_develop' in recovered.seen[0]
    assert recovered.milestone(0,CIVIL_TECHNOLOGIES_BY_ID['alchemy'],'develop')==0
    recovered.seen[0].add('new-marker')
    recovered.turn[0]+=1
    assert exported==before
    exported['own_civil_turns'][0]=0
    with pytest.raises(ValueError,match='civil turn'):
        V6Rewards.from_context(game.players,exported)


def test_quota_selection_exact_reproducible_and_never_duplicate():
    groups={family:[((family,i),i//256) for i in range(quota+30)]
            for family,quota in QUOTAS.items()}
    selected,used=select_quotas(groups,51)
    assert len(selected)==len(set(selected))==2048
    assert sum(used.values())==2048
    assert {family:sum(item[0]==family for item in selected) for family in QUOTAS}==QUOTAS
    assert select_quotas(groups,51)==(selected,used)
    assert select_quotas(groups,52)[0]!=selected
    groups['mine']=[]
    with pytest.raises(ValueError,match='insufficient mine'):
        select_quotas(groups,51)


def test_reward_configuration_restores_nested_v5_and_original_ore():
    config=dict(reward_mode='income_v6',value_target='mc',gae_lambda=.95,
        income_v6_rules=RULES,ore_weights=[1.,1.25,1.,.3],income_scale=.001,
        opening_bronze_bonus=.03, max_actions=3000,
        income_v5_shaping=dict(unused_civil=0.,corruption=.001,uprising=.02,
                              discontent=.002,civil_capacity_bonus=.005,population_bonus=.002))
    result=reward_options(config)
    assert result['unused_civil_penalty']==0
    assert result['opening_bronze_bonus']==.03
    assert result['ore_weights']==[1.,1.25,1.,.3]
    assert result['opening_filter_actions']==0 and result['opening_mode']=='standard'
    config['ore_weights'][0]=1.5
    with pytest.raises(AssertionError): reward_options(config)


def test_complete_suffix_has_only_suffix_samples_and_mc_rewards():
    torch.set_num_threads(1)
    torch.manual_seed(71)
    tensorizer=create_tensorizer()
    model=create_model(tensorizer)
    game,context=case()
    history=context.export()
    before=deepcopy(history)
    prefix=len(game.action_history)
    samples,report=_play_selfplay(model,tensorizer,game=game,seed=1231,max_actions=3000,
        reward_mode='income_v6',value_target='mc',gae_lambda=.95,opening_bronze_bonus=.03,
        initial_reward_context=history)
    assert game.phase=='game_over'
    assert len(samples)==report['actions']==len(game.action_history)-prefix
    assert history==before
    reward=report['income_reward']
    assert reward['opening_bronze_bonus_totals']==[0.,0.]
    assert reward['opening_bronze_bonus_counts']==[0,0]
    assert reward['v6_counts'][0].get('lab_develop',0)==0
    assert reward['v6_counts'][0].get('second_turn_philosophy',0)==0
    assert samples[0].reward==pytest.approx(reward['full_episode_rewards'][samples[0].player_id])


def test_context_rejects_opening_controller_and_truncation():
    torch.set_num_threads(1)
    tensorizer=create_tensorizer()
    model=create_model(tensorizer)
    game,context=case()
    with pytest.raises(ValueError,match='unfiltered standard'):
        _play_selfplay(model,tensorizer,game=game,seed=1,max_actions=1,reward_mode='income_v6',
                       opening_mode='bronze-philosophy',initial_reward_context=context.export())
    with pytest.raises(RuntimeError,match='hit action limit'):
        _play_selfplay(model,tensorizer,game=game,seed=1,max_actions=1,reward_mode='income_v6',
                       initial_reward_context=context.export())


def test_checkpoint_resume_reproduces_next_ppo_update(tmp_path):
    from tta.ai.lite_train import TrainingSample, ppo_update, save_checkpoint, load_checkpoint
    from tta.ai.tensorization import encode_decision
    from tta.engine.game import TTAGame
    torch.set_num_threads(1)
    torch.manual_seed(97)
    tensorizer=create_tensorizer()
    model=create_model(tensorizer)
    optimizer=torch.optim.Adam(model.parameters(),lr=3e-5)
    game=TTAGame(2,seed=101)
    seat=game.decision_player_ids()[0]
    decision=encode_decision(game.observation(seat),seat,game.legal_actions(seat))
    prepared=tensorizer.transform([decision])
    with torch.no_grad():
        logits,values=model(prepared)
    samples=[TrainingSample(decision,seat,i,float(logits[0].log_softmax(-1)[i]),
        float(values[0]),target,advantage,prepared)
        for i,target,advantage in [(0,-.6,-.4),(1,.8,.7),(2,.2,-.1),(3,-.3,.2)]]
    ppo_update(model,tensorizer,optimizer,samples,batch_size=2,epochs=1)
    path=tmp_path/'latest.pt'
    save_checkpoint(path,model,optimizer,tensorizer,iteration=2000,
        config=dict(curriculum_round=17,parent_iteration=2000))
    expected=ppo_update(model,tensorizer,optimizer,samples,batch_size=2,epochs=1)
    restored,tokenizer,adam,parent,config=load_checkpoint(path,learning_rate=3e-5)
    actual=ppo_update(restored,tokenizer,adam,samples,batch_size=2,epochs=1)
    assert parent==2000 and config['curriculum_round']==17
    assert actual==expected
    assert all(torch.equal(value,restored.state_dict()[key]) for key,value in model.state_dict().items())
