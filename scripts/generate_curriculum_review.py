"""Legal scripted economic prefixes from NEW seeds, for human review only."""
from copy import deepcopy
import argparse
import hashlib
import json
from pathlib import Path
from random import Random

from scripts.build_trusted_curriculum_pack import (RewardContext, board_summary,
    check_roundtrip, settle_probe, family_of,
    action_label, restore, rows_from_text)
from tta.agents.rule_agent import (BUILD, USE, POP, CARDS, CARD_ASSISTED, card_id,
    choose, choose_plan, research_priority, take_priority)
from tta.agents import rule_agent
from tta.engine.actions import action_to_data
from tta.engine.game import TTAGame

TOPICS=('mine_upgrade','mine_build','population','farm','lab')
NAMES={'mine_upgrade':'升级矿场','mine_build':'新建矿场','population':'人口与生产岗位',
       'farm':'农业投资','lab':'科研投资'}

def witness(game,seat,topic):
    board=game.players[seat]
    state=board_summary(game,seat)
    if (game.current_age not in (1,2,3) or state['white']<2 or state['uprising']
        or state['ore_production']<3 or state['science_production']<2
        or state['food_production']<state['consumption']+1):
        return None
    legal=game.legal_actions(seat)
    if topic=='population':
        if board.worker_pool:return None
        firsts=[a for a in legal if isinstance(a,POP)]
    else:
        family='mine' if topic.startswith('mine') else topic
        firsts=[a for a in legal if isinstance(a,USE) and family_of(a)==family and CARDS[card_id(a)].age>0]
        if topic=='mine_build':firsts=[a for a in firsts if isinstance(a,BUILD)]
        if topic=='mine_upgrade':firsts=[a for a in firsts if not isinstance(a,BUILD)]
    for first in sorted(firsts, key=lambda a: not isinstance(a, CARD_ASSISTED)):
        branch=deepcopy(game);branch.apply(seat,first)
        seconds=([a for a in branch.legal_actions(seat) if isinstance(a,BUILD)
                  and family_of(a) in ('farm','mine','lab') and CARDS[card_id(a)].age>0]
                 if topic=='population' else [None])
        for second in sorted(seconds, key=lambda a: not isinstance(a, CARD_ASSISTED)):
            end=deepcopy(branch)
            if second:end.apply(seat,second)
            risk=settle_probe(end,seat)
            if risk and risk['safe']:
                return dict(actions=[action_to_data(a) for a in (first,second) if a],
                            settlement=risk,optimality='not_assessed')
    return None


def generate(output,seed_start=15000000,seeds=32,max_actions=450, *, target_age=None):
    output.mkdir(parents=True,exist_ok=False)
    (output/'positions').mkdir()
    entries=[];attempts=[]
    for offset in range(seeds):
        seed=seed_start+offset;topic=TOPICS[offset%len(TOPICS)]
        game=TTAGame(2,seed=seed);context=RewardContext.new(game);rng=Random(seed)
        history=[];entry=None
        pending = ()
        for step in range(max_actions):
            if game.phase=='game_over' or game.current_age>(target_age or 2):break
            seat=game.decision_player_ids()[0]
            if game.phase=='civil_action' and seat==0 and target_age in (None,game.current_age):
                proof=witness(game,seat,topic)
                if proof:
                    # Canonical replay restoration verifies both views, legal sets,
                    # milestones and future shuffle counters without board mutation.
                    canonical,ctx=restore(rows_from_text(game.to_jsonl()))
                    text=check_roundtrip(canonical,ctx)
                    assert canonical.observation(0)==game.observation(0)
                    assert canonical.observation(1)==game.observation(1)
                    case=f'seed-{seed}-{topic}'
                    replay=f'positions/{case}.jsonl'
                    (output/replay).write_bytes(text.encode('utf8'))
                    context_file=f'positions/{case}-context.json'
                    (output/context_file).write_text(json.dumps(ctx.export(),ensure_ascii=False,indent=2),encoding='utf8')
                    entry=dict(id=case,seed=seed,seat=seat,phase=game.phase,action_count=len(game.action_history),
                        replay=replay,replay_sha256=hashlib.sha256(text.encode()).hexdigest(),context=context_file,
                        checkpoint='scripted-legal-prefix',review_only=True,training_ready=False,
                        parent_group=f'new-seed-{seed}',topic=topic,title=NAMES[topic],
                        state=board_summary(game,seat),own_turn=context.v6.turn[seat],
                        preparation=[dict(action=action_label(x['action']),reason=x['reason']) for x in history if x['seat']==seat][-10:],
                        witness=proof)
                    entries.append(entry);break
            if not pending:
                pending = choose_plan(game,seat,rng,own_turn=context.v6.turn[seat])
            (action, reason), *pending = pending
            assert action in game.legal_actions(seat)
            history.append(dict(seat=seat,action=action_to_data(action),reason=reason))
            context.apply(game,seat,action)
        attempts.append(dict(seed=seed,topic=topic,actions=len(history),found=entry is not None,age=game.current_age))
        print('SEED',seed,topic,'FOUND' if entry else 'no eligible opportunity',len(history),flush=True)
    (output/'positions.jsonl').write_text(''.join(json.dumps(e,ensure_ascii=False)+'\n' for e in entries),encoding='utf8')
    (output/'review-mode.json').write_text(json.dumps(dict(review_only=True,description='新种子合法准备策略生成的候选题；请审核，不是正确答案。'),ensure_ascii=False),encoding='utf8')
    (output/'generation.json').write_text(json.dumps(dict(seed_start=seed_start,seeds=seeds,entries=len(entries),
        independent_parents=len(entries),attempts=attempts,policy='scripted-economic-preparation-v15',target_age=target_age,
        training_executed=False,limitations=['opponent uses same preparation rules','no proof of long-term optimality',
        'only current settlement safety verified','no human games or model checkpoints used'],
        policy_sha256=hashlib.sha256(Path(rule_agent.__file__).read_bytes()).hexdigest(),
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()),ensure_ascii=False,indent=2),encoding='utf8')
    return entries


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--seed-start',type=int,default=15000000)
    p.add_argument('--seeds',type=int,default=32)
    p.add_argument('--target-age',type=int,choices=(1,2,3),help='只在指定时代收题，默认 I–II')
    args=p.parse_args();generate(args.output,args.seed_start,args.seeds,target_age=args.target_age)
