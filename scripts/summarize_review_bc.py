"""Combine a review-BC learning curve with paired, replay-audited battles."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from random import Random
from statistics import mean

from scripts.summarize_lite_evaluations import summarize_report, render_long
from scripts.train_review_bc import dump


def interval(pairs):
    rng = Random(1729)
    means = sorted(mean(rng.choices(pairs, k=len(pairs))) for _ in range(10000))
    return [means[249], means[9749]]


def summarize(root, battles):
    history = json.loads((root/'history.json').read_text(encoding='utf8'))
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf8'))
    selection = json.loads((root/'selection.json').read_text(encoding='utf8'))
    labels = {0: '原模型', 1: 'BC 1 epoch', 3: 'BC 3 epoch', 10: 'BC 10 epoch'}
    mixed = bool(manifest.get('mixed_source_weights'))
    source_description = ('两盘真人回放、旧 curate 与前六题共同训练，新增两题整题留出。'
                          if mixed else '前六题训练，新增两题整题留出；仍只有八个独立父局。')
    budget_description = ('每个 epoch 抽 48 条真人、24 条旧 curate、24 条审题示范。真人按两盘平衡，审题按六题平衡，旧 curate 均匀抽样。'
                          if mixed else '每个 epoch 各训练题抽 16 个状态，共 96 条。')
    lines = ['# 人工示范 BC 小实验', '',
        '这是小规模人类示范的可学习性试验，不是全面棋力训练。候选来自同一条含 KL 软约束的 BC 训练；取消 checkpoint 筛选时 KL≤0.1 的门槛，不等于训练时去掉 KL。', '',
        source_description + f"实际编码去重后为 {manifest['train_decisions']} 个训练状态、{manifest['validation_decisions']} 个留出状态。正常局面四局用于约束、四局用于漂移检查。", '',
        budget_description + f"batch {manifest['batch_size']}，学习率 {manifest['learning_rate']:g}，共 {selection['updates']} 次更新。BC 更新策略与共享主干，价值头参数冻结。", '',
        '## 局部学习曲线', '',
        '认可概率是示范及其中间状态的认可动作总概率，先逐题平均再宏平均；并非原始题面首步概率，也不是完整方案成功率。', '',
        '| 模型 | 训练认可概率 | 留出认可概率 | 留出首选命中 | 普通局面 KL | 首选改变 | 价值绝对漂移 |',
        '|---|---:|---:|---:|---:|---:|---:|']
    for h in history:
        a = h['anchor_drift']
        lines.append(f"| {labels.get(h['epoch'], h['epoch'])} | {h['train']['macro']['probability']:.1%} | {h['validation']['macro']['probability']:.1%} | {h['validation']['macro']['top1']:.1%} | {a['kl']:.4f} | {a['top1_changed']:.1%} | {a['value_delta']:.4f} |")
    lines += ['', '## 不加控制器的当前回合目标链', '',
        '每题每模型 16 次采样，策略随机种子配对；另存一次贪心轨迹。失败只表示没有完整执行这份指定目标链，不能把所有其他路线判为错误。', '',
        '| 题目 | 原模型 | BC 1 | BC 3 | BC 10 |', '|---|---:|---:|---:|---:|']
    cases = [r['id'] for r in history[0]['turn_probes']]
    for case in cases:
        values = []
        for h in history:
            row = next(p for p in h['turn_probes'] if p['id'] == case)
            values.append(f"{row['sampled_completed']}/{row['repetitions']}")
        lines.append('| '+case+' | '+' | '.join(values)+' |')
    lines += ['', '## 同种子、换边完整对战', '',
        '两组均对 MC-2000；8 个种子各换边一次，每组 16 局。置信区间按种子对进行 bootstrap，仅作小样本描述；不是两份 BC checkpoint 直接互战。', '',
        '| 候选 | 胜／负／平 | 候选／起点均分 | 平均文化分差 | 配对种子 bootstrap 95% 区间 |', '|---|---:|---:|---:|---:|']
    results = []
    audits = []
    identities = None
    for epoch, path in battles:
        raw = json.loads(path.read_text(encoding='utf8'))
        rows = raw['head_to_head']['runs']
        keys = sorted((r['seed'], r['candidate_seat']) for r in rows)
        if len(set(keys)) != len(keys) or (identities is not None and identities != keys):
            raise ValueError('battle seed/seat pairs differ')
        identities = keys
        grouped = defaultdict(list)
        for r in rows:
            seat = r['candidate_seat']
            grouped[r['seed']].append(r['scores'][seat]-r['scores'][1-seat])
        if any(len(x) != 2 for x in grouped.values()):
            raise ValueError('missing swapped seat')
        summary = summarize_report(path)  # Replays all games; validates scores and science accounts.
        audits.append(summary)
        candidate, opponent = summary['sides']
        pair_means = {seed: mean(gaps) for seed, gaps in grouped.items()}
        ci = interval(list(pair_means.values()))
        result = dict(epoch=epoch, wins=candidate['wins'], losses=candidate['losses'], ties=candidate['ties'],
                      candidate_score=mean(candidate['scores']), opponent_score=mean(opponent['scores']),
                      mean_gap=mean(pair_means.values()), paired_seed_ci95=ci, pair_gaps=pair_means)
        result['economy'] = []
        for side in summary['sides']:
            seats = side['audits']
            result['economy'].append(dict(
                population_actions=mean(a.population_actions for a in seats),
                uprising_turns=mean(a.turn_totals['uprising_turns'] for a in seats),
                corruption_ore=mean(a.resource_payments['corruption_ore'] for a in seats),
                final_food_production=mean(a.snapshots['final']['food_production'] for a in seats),
                final_ore_production=mean(a.snapshots['final']['ore_production'] for a in seats),
                final_science_production=mean(a.snapshots['final']['science_production'] for a in seats)))
        results.append(result)
        lines.append(f"| {labels.get(epoch, epoch)} | {result['wins']}/{result['losses']}/{result['ties']} | {result['candidate_score']:.2f}/{result['opponent_score']:.2f} | {result['mean_gap']:+.2f} | [{ci[0]:+.2f}, {ci[1]:+.2f}] |")
    lines += ['', '## 判读边界与后续', '',
        f"预设 KL 门槛筛选出的候选是 epoch {selection['epoch']}。KL 0.1 是本次保守筛选参数，未经 TTA 棋力校准，超过不等于棋力下降。本报告同时检查不同训练强度的实际对战结果。", '',
        '不能仅凭中间状态认可率宣称学会回合规划。需要结合指定回合链与完整棋力，查看自由行动在哪里偏离、是否花掉关键白点／矿物。真人回放与旧 curate 上的拟合指标属于训练成绩，不是独立泛化成绩。', '',
        '本批没有强制跟随示范进行评测，没有将八题的救场起点标成高价值，也没有将 BC optimizer 接入正在进行的 PPO。完整经济、人口、起义与文化分阶段数据见 battle-long.md。']
    dump(root/'battle-comparison.json', results)
    (root/'report.md').write_text('\n'.join(lines)+'\n', encoding='utf8')
    (root/'battle-long.md').write_text(render_long(audits), encoding='utf8')
    dump(root/'completion.json', dict(battle_epochs=[e for e, _ in battles], replay_audit_passed=True,
                                    ppo_started=False, source_unchanged=selection['source_unchanged']))
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment', type=Path, required=True)
    parser.add_argument('--battle', action='append', required=True, help='EPOCH=report.json')
    args = parser.parse_args()
    summarize(args.experiment, [(int(x.split('=', 1)[0]), Path(x.split('=', 1)[1])) for x in args.battle])
