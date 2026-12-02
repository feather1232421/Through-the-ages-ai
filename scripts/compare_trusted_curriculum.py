"""Compare paired frozen curriculum probes without treating variants as new games."""
import argparse
import json
from pathlib import Path
from statistics import mean

from scripts.build_trusted_curriculum_pack import family_of, BUILD, POP
from tta.engine.actions import action_from_data


def load(folder):
    results=[json.loads(line) for line in (folder/'results.jsonl').read_text(encoding='utf8').splitlines()]
    assert len(results)==60
    return {(x['case'],x['repetition']):x for x in results}


def chain(row, turns=1):
    """Population followed by economic NEW construction within the same own turn."""
    recruited=set()
    for step in row['trace']:
        turn=step['relative_turn']
        if turn>=turns or step['phase']!='civil_action':
            continue
        action=action_from_data(step['chosen'])
        if isinstance(action,POP):recruited.add(turn)
        if turn in recruited and isinstance(action,BUILD) and family_of(action) in ('farm','mine','lab'):
            return True
    return False


def aggregate(rows):
    return dict(games=len(rows),now=sum(x['goal_this_turn'] for x in rows),
        three=sum(x['goal_within_three_turns'] for x in rows),ever=sum(bool(x['goal_actions']) for x in rows),
        gap=mean(x['final_gap'] for x in rows),
        uprising=mean(x['audits'][x['focal_seat']]['turn_totals'].get('uprising_turns',0) for x in rows),
        corruption=mean(x['audits'][x['focal_seat']]['resource_payments'].get('corruption_ore',0) for x in rows),
        starvation=mean(x['production'][x['focal_seat']].get('starvation_culture',0) for x in rows))


def compare(baseline, candidate, output):
    a,b=load(baseline),load(candidate)
    assert set(a)==set(b)
    for key in a:
        assert a[key]['policy_seed']==b[key]['policy_seed']
        assert a[key]['initial']==b[key]['initial']
    probabilities=[json.loads((folder/'probabilities.json').read_text(encoding='utf8')) for folder in (baseline,candidate)]
    summary={}
    lines=['# 课程 500 放回原题：与 MC-2000 的配对复测','',
        '15 个原局面及邻近变体，每处 4 次，共 60 次。初始双方状态与策略种子逐条相同。每组双方都使用该组冻结模型；因此后续分差、风险变化同时包含对手策略变化，不能单独解释为某次投资的因果收益。',
        '题目来自课程训练使用的两个父局，这是训练题上的学习检查，不是泛化测试。当前回合指接管时剩余民政回合；前三回合含当前及随后两个自己的回合。', '',
        '| 目标 | 局数 | 当回合：起点→课程 | 前三回合：起点→课程 | 终局前曾完成：起点→课程 |',
        '|---|---:|---:|---:|---:|']
    labels={'population':'拉人','farm':'灌溉建设／升级','mine':'铁矿建设／升级','lab':'炼金术建设／升级'}
    for family,label in labels.items():
        old=[x for x in a.values() if x['family']==family]
        new=[x for x in b.values() if x['family']==family]
        s,t=aggregate(old),aggregate(new);summary[family]={'baseline':s,'candidate':t}
        lines.append(f"| {label} | {len(old)} | {s['now']}→{t['now']} | {s['three']}→{t['three']} | {s['ever']}→{t['ever']} |")
    pop=[[x for x in side.values() if x['family']=='population'] for side in (a,b)]
    summary['population_chain']={'same_turn':[sum(chain(x) for x in rows) for rows in pop],
                                 'within_three':[sum(chain(x,3) for x in rows) for rows in pop]}
    lines += ['',f"人口题当回合完整拉人→新建农／矿／科研链条：{summary['population_chain']['same_turn'][0]}/4 → {summary['population_chain']['same_turn'][1]}/4。升级不消耗闲人，不算这条上工链；事件建设不算主动完成。",'',
        '## 分节点：原节点与邻近变体分别保留','',
        '| 局面 | 首步目标概率：起点→课程 | 当回合：起点→课程 | 前三回合：起点→课程 | 首次投入回合（课程，当前为 0） |',
        '|---|---:|---:|---:|---|']
    for case in probabilities[0]:
        old=[a[(case,i)] for i in range(4)];new=[b[(case,i)] for i in range(4)]
        first=[x['goal_actions'][0]['relative_turn'] if x['goal_actions'] else None for x in new]
        pa,pb=[p[case]['goal_probability'] for p in probabilities]
        lines.append(f"| {case} | {pa*100:.6g}%→{pb*100:.6g}% | {sum(x['goal_this_turn'] for x in old)}→{sum(x['goal_this_turn'] for x in new)} | {sum(x['goal_within_three_turns'] for x in old)}→{sum(x['goal_within_three_turns'] for x in new)} | {first} |")
    lines += ['', '## 接管后的风险与兑现（焦点玩家均值）','',
        '| 题型 | 起义回合：起点→课程 | 腐败损矿：起点→课程 | 缺粮文化损失：起点→课程 | 终局分差：起点→课程 |',
        '|---|---:|---:|---:|---:|']
    for family,label in labels.items():
        s,t=summary[family]['baseline'],summary[family]['candidate']
        lines.append(f"| {label} | {s['uprising']:.2f}→{t['uprising']:.2f} | {s['corruption']:.2f}→{t['corruption']:.2f} | {s['starvation']:.2f}→{t['starvation']:.2f} | {s['gap']:+.2f}→{t['gap']:+.2f} |")
    lines += ['', '各类分母不等，邻近变体相关，不能把 60 次当作 60 个独立局面，也不以完成率直接证明动作最优。矿目标限定铁矿，科研目标限定炼金术；未完成目标不等于没有投入其他更高级科技。', '']
    output.write_text('\n'.join(lines),encoding='utf8')
    output.with_suffix('.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--candidate',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(compare(args.baseline,args.candidate,args.output),ensure_ascii=False))
