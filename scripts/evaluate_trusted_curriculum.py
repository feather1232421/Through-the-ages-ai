"""Frozen CUDA policy probabilities and full continuations of trusted prototypes."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
from statistics import mean
import time

os.environ.setdefault('OMP_NUM_THREADS', '1')
os.environ.setdefault('MKL_NUM_THREADS', '1')
import torch

from scripts.audit_lite_economy import EconomyAuditGame
from scripts.summarize_lite_evaluations import SeatAudit
from scripts.build_trusted_curriculum_pack import (
    CARDS, BUILD, LABELS, POP, USE, action_label, board_summary, card_id,
    detach_future, family_of, restore, rows_from_text)
from tta.ai.card_effect_observation import uses_card_effects
from tta.ai.lite_train import load_inference_checkpoint
from tta.ai.tensorization import encode_decision, sample_action
from tta.engine.actions import EndTurn, action_from_data, action_to_data
from tta.engine.game import TTAGame


class ProbeGame(EconomyAuditGame):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.suffix_active = False
        self.production = [Counter(), Counter()]
        self.settlements = [[], []]

    def begin_suffix(self):
        self.seat_audits = [SeatAudit(), SeatAudit()]
        for key in ('idle', 'idle_options', 'idle_state', 'idle_blockers', 'ore_spending', 'science_spending'):
            setattr(self, key, [defaultdict(Counter), defaultdict(Counter)])
        self.production = [Counter(), Counter()]
        self.settlements = [[], []]
        self.suffix_active = True

    def _produce_stored_goods(self, seat, kind):
        resource = 'food' if str(kind) == 'farm' else 'ore'
        before = getattr(self.players[seat], resource)
        result = super()._produce_stored_goods(seat, kind)
        if self.suffix_active:
            self.production[seat][resource] += max(0, getattr(self.players[seat], resource)-before)
        return result

    def _finish_ordinary_turn(self, seat):
        if self.suffix_active:
            self.settlements[seat].append(board_summary(self, seat))
        return super()._finish_ordinary_turn(seat)

    def _pay_automatic(self, player, kind, amount, *, reason='other'):
        shortfall = super()._pay_automatic(player, kind, amount, reason=reason)
        if self.suffix_active and reason == 'food_consumption' and shortfall:
            seat = next(s for s, p in enumerate(self.players) if p is player)
            self.production[seat]['starvation_culture'] += min(player.culture, 4*shortfall)
        return shortfall


def matches_goal(action, entry):
    """The investment offered by this anchor, not any construction of its family."""
    if entry['family'] == 'population':
        return isinstance(action, POP)
    targets = {a.get('target_id', a.get('technology_id')) for a in entry['witness']['actions']}
    return isinstance(action, USE) and card_id(action) in targets


def distribution(model, tensorizer, game, seat):
    decision = encode_decision(game.observation(seat), seat, game.legal_actions(seat),
                               card_effects=uses_card_effects(tensorizer))
    inputs = tensorizer.transform([decision], device='cuda')
    with torch.inference_mode():
        logits, values = model(inputs)
    return decision, logits[0], logits[0].softmax(-1).cpu().tolist(), float(values[0])


def probability_summary(decision, probabilities, entry):
    goal = [i for i, a in enumerate(decision.actions) if matches_goal(a, entry)]
    order = sorted(range(len(probabilities)), key=probabilities.__getitem__, reverse=True)
    first = action_from_data(entry['witness']['actions'][0])
    return dict(goal_probability=sum(probabilities[i] for i in goal),
        witness_first_probability=sum(p for p, a in zip(probabilities, decision.actions) if a == first),
        goal_action_count=len(goal), legal_action_count=len(decision.actions),
        best_goal_rank=min((order.index(i)+1 for i in goal), default=None),
        top=[dict(action=action_to_data(decision.actions[i]), probability=probabilities[i]) for i in order[:5]])


def load_case(dataset, entry):
    path = dataset/entry['replay']
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == entry['replay_sha256']
    text = raw.decode('utf8')
    reference, context = restore(rows_from_text(text))
    expected_context = json.loads((dataset/entry['context']).read_text(encoding='utf8'))
    assert context.export() == expected_context
    game = ProbeGame.from_jsonl(text)
    detach_future(game)
    for seat in (0, 1):
        assert game.observation(seat) == reference.observation(seat)
        assert game.legal_actions(seat) == reference.legal_actions(seat)
    game.begin_suffix()
    return game, list(context.v6.turn)


def run_one(model, tensorizer, dataset, output, entry, repetition, seed):
    game, own_turns = load_case(dataset, entry)
    focal = entry['focal_seat']
    initial = [board_summary(game, seat) for seat in (0, 1)]
    start_turn = own_turns[focal]
    generators = [torch.Generator(device='cuda').manual_seed(seed*2+s) for s in (0, 1)]
    trace, goals, actions_taken, event_additions = [], [], Counter(), Counter()
    first_turn_snapshot = None
    started = time.monotonic()
    for step in range(3000):
        if game.phase == 'game_over':
            break
        actor = game.decision_player_ids()[0]
        phase = game.phase
        relative_turn = own_turns[focal]-start_turn
        decision, logits, probabilities, _ = distribution(model, tensorizer, game, actor)
        action, _, _ = sample_action(logits, decision, generator=generators[actor])
        observed = None
        if actor == focal:
            actions_taken[type(action).__name__+':'+str(card_id(action) or '')] += 1
            is_goal = phase == 'civil_action' and matches_goal(action, entry)
            if is_goal:
                goals.append(dict(step=step, own_turn=own_turns[focal], relative_turn=relative_turn,
                                  action=action_to_data(action)))
            if relative_turn < 3:
                observed=dict(step=step, phase=phase, own_turn=own_turns[focal],
                    relative_turn=relative_turn, before=board_summary(game, focal),
                    goal_probability=sum(p for p, a in zip(probabilities, decision.actions) if matches_goal(a, entry)),
                    goal_legal=any(matches_goal(a, entry) for a in decision.actions),
                    chosen=action_to_data(action), chosen_probability=probabilities[decision.actions.index(action)],
                    chosen_is_goal=is_goal)
        before_workers = {k: t.workers for k, t in game.players[focal].technologies.items()}
        game.apply(actor, action)
        if phase == 'event_choice':
            for cid, technology in game.players[focal].technologies.items():
                added = max(0, technology.workers-before_workers.get(cid, 0))
                if added:
                    event_additions[cid] += added
        if observed is not None:
            observed['after'] = board_summary(game, focal)
            observed['goal_legal_after'] = (game.phase == 'civil_action' and game.current_player == focal
                and any(matches_goal(a, entry) for a in game.legal_actions(focal)))
            trace.append(observed)
        if phase == 'civil_action' and isinstance(action, EndTurn):
            own_turns[actor] += 1
            if actor == focal and relative_turn == 0:
                first_turn_snapshot = board_summary(game, focal)
    else:
        raise RuntimeError(f'{entry["id"]} exceeded action budget')
    assert game.phase == 'game_over'
    final = [board_summary(game, seat) for seat in (0, 1)]
    for seat in (0, 1):
        audit = game.seat_audits[seat]
        flow = audit.science_flow
        assert initial[seat]['science']+flow['gain_total']-flow['spend_research']-flow['loss_other'] == final[seat]['science']
        assert sum(sum(c.values()) for c in game.ore_spending[seat].values()) == audit.resource_payments['ore']
    relative = Path('replays')/f'{entry["id"]}-rep-{repetition}.jsonl'
    replay = game.to_jsonl()
    (output/relative).write_bytes(replay.encode('utf8'))
    restored = TTAGame.from_jsonl(replay)
    assert [p.culture for p in restored.players] == [p.culture for p in game.players]
    winners = [r['player_id'] for r in game.final_standings() if r['rank'] == 1]
    return dict(case=entry['id'], anchor=entry['anchor_id'], parent=entry['independent_split_group'],
        family=entry['family'], kind=entry['kind'], repetition=repetition, policy_seed=seed, focal_seat=focal,
        initial=initial, final=final, initial_gap=initial[focal]['culture']-initial[1-focal]['culture'],
        final_gap=final[focal]['culture']-final[1-focal]['culture'], winners=winners,
        goal_actions=goals, goal_this_turn=any(g['relative_turn']==0 for g in goals),
        goal_within_three_turns=any(g['relative_turn']<3 for g in goals),
        first_turn_snapshot=first_turn_snapshot, trace=trace, action_counts=dict(actions_taken),
        event_worker_additions=dict(event_additions),
        audits=[vars(a) for a in game.seat_audits], ore_spending=list(map(dict, game.ore_spending)),
        production=list(map(dict, game.production)), settlements=game.settlements,
        replay=relative.as_posix(), replay_sha256=hashlib.sha256(replay.encode()).hexdigest(),
        seconds=time.monotonic()-started)


def summarize(output, entries, probabilities, results, label='MC-2000'):
    summaries=[]
    for entry in entries:
        runs=[r for r in results if r['case']==entry['id']]
        n=len(runs)
        f=entry['focal_seat']
        summaries.append(dict(case=entry['id'], family=entry['family'], kind=entry['kind'],
            games=n, initial_goal_probability=probabilities[entry['id']]['goal_probability'],
            goals_this_turn=sum(r['goal_this_turn'] for r in runs),
            goals_three_turns=sum(r['goal_within_three_turns'] for r in runs),
            wins=sum(r['winners']==[f] for r in runs), ties=sum(len(r['winners'])==2 for r in runs),
            initial_gap=runs[0]['initial_gap'], mean_final_gap=mean(r['final_gap'] for r in runs),
            mean_remaining_gap_change=mean(r['final_gap']-r['initial_gap'] for r in runs),
            mean_corruption_ore=mean(r['audits'][f]['resource_payments'].get('corruption_ore',0) for r in runs),
            mean_ore_spent=mean(r['audits'][f]['resource_payments'].get('ore',0) for r in runs),
            mean_uprising_turns=mean(r['audits'][f]['turn_totals'].get('uprising_turns',0) for r in runs),
            mean_final_food_production=mean(r['final'][f]['food_production'] for r in runs),
            mean_final_ore_production=mean(r['final'][f]['ore_production'] for r in runs),
            mean_final_science_production=mean(r['final'][f]['science_production'] for r in runs)))
    (output/'summary.json').write_text(json.dumps(summaries, ensure_ascii=False, indent=2), encoding='utf8')
    lines=[f'# {label}：可信邻近课程的冻结评估', '',
        f'{len(entries)} 个局面，每处 {len(results)//len(entries)} 次自由续局，共 {len(results)} 局；双方均为同一个冻结 {label}。CUDA 推理，不训练、不强制投资。',
        '同一锚点的原局面和变体配对使用相同策略随机种子；分支动作不同会改变随机流消费和后续牌局，不是严格因果干预。底层仍只有两盘原局，不能按独立正常开局的胜率解释。',
        '本报告只统计接管后的行动、支付、产出与损失。初始文化优势单列；不将继承的好经济算作本次学习效果。', '',
        '## 初始概率与实际选择', '',
        '“目标”指题目提供的高级科技建造／升级（包括黄牌），人口题为主动拉人；不把铜矿或事件免费建造混入高级矿目标。前三回合包含接管时剩余的当前民政回合及随后两个自己的民政回合。', '',
        '| 局面 | 类别 | 首步目标概率 | 当回合完成 | 前三回合完成 | 首选动作 |',
        '|---|---|---:|---:|---:|---|']
    for s in summaries:
        top=probabilities[s['case']]['top'][0]
        lines.append(f"| {s['case']} | {LABELS[s['family']]} | {s['initial_goal_probability']*100:.6g}% | "
            f"{s['goals_this_turn']}/{s['games']} | {s['goals_three_turns']}/{s['games']} | {action_label(top['action'])}（{top['probability']:.1%}） |")
    lines += ['', '## 后续兑现与代价', '',
        '| 局面 | 胜／平／负 | 初始分差 | 终局分差均值 | 后续分差变化 | 主动耗矿 | 腐败损矿 | 起义回合 |',
        '|---|---|---:|---:|---:|---:|---:|---:|']
    for s in summaries:
        lines.append(f"| {s['case']} | {s['wins']}/{s['ties']}/{s['games']-s['wins']-s['ties']} | {s['initial_gap']:+} | "
            f"{s['mean_final_gap']:+.2f} | {s['mean_remaining_gap_change']:+.2f} | {s['mean_ore_spent']:.2f} | "
            f"{s['mean_corruption_ore']:.2f} | {s['mean_uprising_turns']:.2f} |")
    lines += ['', '## 如何解释', '',
        '- 有概率或自然完成目标，只说明存在探索入口；没有进行训练，不能声称课程已经提升模型。',
        '- 完成目标不等于动作最优。还需看配套、资源使用及终局；4 次续局不足以区分细小收益或给动作贴正确标签。',
        '- 原节点与变体全部属于原父局，不能相互拆成训练／验证集。',
        '- 价值头原始输出保存在 probabilities.json，目标是混合回报而非胜率；本次不进行价值校准。',
        '- 每局全量回放及初始三个自己回合的决策轨迹已保存，科技与耗矿账及回放终局比分核验通过。', '',
        '数据：[summary.json](summary.json) · [probabilities.json](probabilities.json) · [results.jsonl](results.jsonl) · [manifest.json](manifest.json)']
    (output/'report.md').write_text('\n'.join(lines)+'\n', encoding='utf8')
    return summaries


def validate_checkpoint(payload, checkpoint_hash, curriculum_round=None):
    config=payload['config']
    assert payload['iteration']==2000 and config['value_target']=='mc' and config['gae_lambda']==.95 and config['value_hidden_width']==128
    if curriculum_round is None:
        assert checkpoint_hash=='c1e054d1fc2d439794ec9b68730160cac4f7be889b5915e822e0a82fc0b6e843'
        return 'MC-2000'
    assert curriculum_round>0 and config['curriculum_round']==curriculum_round
    assert config['parent_iteration']==2000 and config['training_stage']=='trusted_curriculum_pilot'
    return f'curriculum-{curriculum_round}'


def evaluate(dataset, checkpoint, output, repeats=4, curriculum_round=None, shards=1, shard_index=0):
    if repeats<=0:
        raise ValueError('repeats must be positive')
    if output.exists():
        raise FileExistsError(output)
    assert torch.cuda.is_available(), 'CUDA required; never silently fall back to CPU'
    torch.set_num_threads(1)
    data=json.loads((dataset/'manifest.json').read_text(encoding='utf8'))
    checkpoint_hash=hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    payload=torch.load(checkpoint,map_location='cpu',weights_only=True)
    config=payload['config']
    label=validate_checkpoint(payload,checkpoint_hash,curriculum_round)
    assert 0<=shard_index<shards<=len(data['entries'])
    model,tensorizer=load_inference_checkpoint(checkpoint,device='cuda')
    model.eval().requires_grad_(False)
    assert next(model.parameters()).is_cuda
    output.mkdir(parents=True)
    (output/'replays').mkdir()
    anchors={a:i for i,a in enumerate(sorted({e['anchor_id'] for e in data['entries']}))}
    data['entries']=data['entries'][shard_index::shards]
    manifest=dict(dataset=str(dataset), dataset_sha256=hashlib.sha256((dataset/'manifest.json').read_bytes()).hexdigest(),
        checkpoint=str(checkpoint), checkpoint_sha256=checkpoint_hash, config=config,
        device=torch.cuda.get_device_name(0), workers=1, repetitions=repeats,
        cases=len(data['entries']), source_games=data['independent_parent_games'],
        generator_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        policy_seed_rule='9910000 + anchor_index * 100 + repetition; each seat uses seed * 2 + seat',
        anchors=anchors, training=False, label=label, shards=shards, shard_index=shard_index)
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
    probabilities={}
    for entry in data['entries']:
        game,_=load_case(dataset,entry)
        decision,_,probs,value=distribution(model,tensorizer,game,entry['focal_seat'])
        probabilities[entry['id']]=dict(probability_summary(decision,probs,entry), value=value)
    (output/'probabilities.json').write_text(json.dumps(probabilities,ensure_ascii=False,indent=2),encoding='utf8')
    print('CUDA',manifest['device'],'INITIAL_PROBABILITIES_READY',len(probabilities),flush=True)
    results=[]
    with (output/'results.jsonl').open('x',encoding='utf8') as stream:
        for entry in data['entries']:
            for repetition in range(repeats):
                seed=9910000+100*anchors[entry['anchor_id']]+repetition
                result=run_one(model,tensorizer,dataset,output,entry,repetition,seed)
                stream.write(json.dumps(result,ensure_ascii=False)+'\n');stream.flush()
                results.append(result)
                print('DONE',len(results),'/',len(data['entries'])*repeats,entry['id'],
                      'goal_this_turn',result['goal_this_turn'],'gap',result['final_gap'],
                      'seconds',round(result['seconds'],1),flush=True)
    assert len(results)==len(data['entries'])*repeats
    assert hashlib.sha256(checkpoint.read_bytes()).hexdigest()==checkpoint_hash
    summarize(output,data['entries'],probabilities,results,label=label)
    (output/'completion.json').write_text(json.dumps(dict(games=len(results),
        peak_cuda_bytes=torch.cuda.max_memory_allocated(), checkpoint_unchanged=True)),encoding='utf8')
    print('COMPLETE',len(results),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',type=Path,required=True)
    parser.add_argument('--checkpoint',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--repeats',type=int,default=4)
    parser.add_argument('--curriculum-round',type=int)
    parser.add_argument('--shards',type=int,default=1)
    parser.add_argument('--shard-index',type=int,default=0)
    args=parser.parse_args()
    evaluate(args.dataset,args.checkpoint,args.output,args.repeats,args.curriculum_round,args.shards,args.shard_index)
