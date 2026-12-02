"""Verify explicitly interpreted human plans against legal actions; never train.

Input plans are reviewed interpretations, not an automatic NLP labeler.
Enumerates bounded valid orderings and payment choices, preserving constraints.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from scripts.build_trusted_curriculum_pack import restore,rows_from_text,board_summary,settle_probe,check_roundtrip
from tta.engine.actions import TakeCard,action_to_data


def matches(game,action,goal):
    data=action_to_data(action)
    if data['type'] not in goal['types']:return False
    for key,value in goal.get('fields',{}).items():
        if data.get(key)!=value:return False
    if 'take_cards' in goal:
        if not isinstance(action,TakeCard):return False
        if game.cards[game.public_board.civil_row[action.slot]].card.id not in goal['take_cards']:return False
    return True


def search(game,context,seat,goals,limit=80,node_limit=5000):
    paths=[];visited=0;truncated=False
    def dfs(g,c,remaining,done,trace):
        nonlocal visited,truncated
        if visited>=node_limit or len(paths)>=limit:
            truncated=True;return
        visited+=1
        if not remaining:
            risk=settle_probe(g,seat)
            paths.append(dict(trace=trace,after=board_summary(g,seat),settlement=risk,
                              safe=bool(risk and risk['safe']),game=g,context=c))
            return
        if g.phase!='civil_action' or g.current_player!=seat:return
        legal=g.legal_actions(seat)
        for i,goal in enumerate(remaining):
            if not set(goal.get('requires',[]))<=done:continue
            for action in legal:
                if not matches(g,action,goal):continue
                branch,state=deepcopy((g,c));before=board_summary(branch,seat)
                state.apply(branch,seat,action)
                dfs(branch,state,remaining[:i]+remaining[i+1:],done|{goal['id']},
                    trace+[dict(goal=goal['id'],action=action_to_data(action),before=before,
                                after=board_summary(branch,seat))])
    dfs(game,context,goals,set(),[])
    return paths,dict(nodes=visited,truncated=truncated,legal_paths=len(paths),safe_paths=sum(p['safe'] for p in paths))


def verify(dataset,specs_path,output):
    specs=json.loads(specs_path.read_text(encoding='utf8'))
    entries={e['id']:e for e in map(json.loads,(dataset/'positions.jsonl').read_text(encoding='utf8').splitlines())}
    reviews={e['id']:e for e in map(json.loads,(dataset/'reviews.jsonl').read_text(encoding='utf8').splitlines())}
    original_hash=hashlib.sha256((dataset/'reviews.jsonl').read_bytes()).hexdigest()
    output.mkdir(parents=True,exist_ok=False);(output/'positions').mkdir();(output/'branches').mkdir()
    results=[]
    for spec in specs:
        entry=entries[spec['id']];review=reviews[spec['id']]
        raw=(dataset/entry['replay']).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==entry['replay_sha256']==review['replay_sha256']
        rows=rows_from_text(raw.decode('utf8'));cut=entry['action_count']-spec.get('rewind',0)
        game,context=restore(rows,cut)
        name=spec['id'];position=output/'positions'/f'{name}.jsonl'
        position.write_bytes(check_roundtrip(game,context).encode('utf8'))
        result=dict(spec)
        result.update(source_review=review,source_replay_sha256=entry['replay_sha256'],
                    action_count=cut,original_action_count=entry['action_count'],
                    initial=board_summary(game,entry['seat']),position=str(position.relative_to(output)),
                    interpretations_require_review=True,training_ready=False,plans=[])
        for index,plan in enumerate(spec['plans']):
            paths,stats=search(game,context,entry['seat'],plan['goals'])
            serialized=[]
            for j,path in enumerate(paths):
                branch=output/'branches'/f'{name}-p{index}-v{j}.jsonl'
                branch.write_bytes(check_roundtrip(path.pop('game'),path.pop('context')).encode('utf8'))
                serialized.append(dict(**path,replay=str(branch.relative_to(output))))
            first={json.dumps(p['trace'][0]['action'],sort_keys=True):p['trace'][0]['action'] for p in serialized if p['safe']}
            result['plans'].append(dict(name=plan['name'],**stats,paths=serialized,
                acceptable_first_actions=list(first.values()),status='legal_verified' if stats['legal_paths'] else 'not_found'))
            print(name,plan['name'],stats,flush=True)
        results.append(result)
    assert hashlib.sha256((dataset/'reviews.jsonl').read_bytes()).hexdigest()==original_hash
    (output/'verified-plans.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    (output/'manifest.json').write_text(json.dumps(dict(source_reviews_sha256=original_hash,
        interpretation_sha256=hashlib.sha256(specs_path.read_bytes()).hexdigest(),cases=len(results),
        training_executed=False,remaining_cases_untouched=True),indent=2),encoding='utf8')
    lines=[f'# {len(results)} 题：人类意见的结构化解释与合法性核验','',
        '这些是依据文字意见整理的候选方案。合法性不等于最优性；尚未进入训练，没有生成 imitation labels.jsonl。原始反馈及其余题目保持不变。',
        '“当回合安全”仅指实际结束回合结算时没有起义和缺粮，不代表没有腐败、军事风险或长期问题。不同顺序及支付方式会形成多条路径，它们不是独立训练样本。', '',
        '| 原题 | 重新分类 | 回退动作数 | 方案核验（合法／当回合安全路径） |', '|---|---|---:|---|']
    for r in results:
        detail='；'.join(f"{p['name']}：{p['legal_paths']}/{p['safe_paths']}"+('（搜索截断）' if p['truncated'] else '') for p in r['plans'])
        lines.append(f"| {r['id']} | {r['classification']} | {r.get('rewind',0)} | {detail} |")
    for r in results:
        lines+=['',f"## {r['id']}",'',r['interpretation'],'', '后续使用：'+r['intended_use']]
        if r.get('deferred'):lines+=['','未强行转成标签：'+r['deferred']]
        for p in r['plans']:
            if p['paths']:
                s=p['paths'][0]['after']
                lines+=['',f"{p['name']}的一条合法路径结束时：白点 {s['white']}，矿 {s['ore']}，粮 {s['food']}，灯 {s['science']}，矿产 {s['ore_production']}，粮产 {s['food_production']}，科研产 {s['science_production']}，结算前腐败档位 {s['corruption']}。"]
    (output/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset',type=Path,required=True);p.add_argument('--plans',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();verify(a.dataset,a.plans,a.output)
