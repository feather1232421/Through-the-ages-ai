"""Build replay-verified curriculum prototypes near human games; no training.

The witness paths prove feasibility and one-turn safety, not optimality. Human
prefixes and generated preparation actions must never become PPO samples.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from random import Random

from tta.ai.income_reward import opening_bronze_reward, income_v5_civil_capacity_reward
from tta.ai.income_v6 import V6Rewards
from tta.agents.rule_agent import BUILD, USE, POP, CARDS, board_summary, card_id, settle_probe
from tta.cards.civil.display import civil_card_display
from tta.engine.actions import (PlayReserveActionCard, PlayStoredGoodsActionCard,
    TakeCard, EndTurn, action_from_data, action_to_data)
from tta.engine.game import TTAGame

FAMILIES = ('population', 'farm', 'mine', 'lab')
LABELS = {'population': '人口', 'farm': '农业', 'mine': '矿业', 'lab': '科研'}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode()).hexdigest()


def family_of(action):
    if isinstance(action, POP):
        return 'population'
    card = CARDS.get(card_id(action))
    if isinstance(action, USE) and card and card.kind.value in FAMILIES:
        return card.kind.value
    return None


@dataclass
class RewardContext:
    v6: V6Rewards
    bronze_paid: list
    first_age_i_ended: list
    civil_highs: list

    @classmethod
    def new(cls, game):
        n = len(game.players)
        return cls(V6Rewards(game.players), [False]*n, [False]*n,
                   [p.base_civil_actions for p in game.players])

    def apply(self, game, seat, action):
        if seat not in game.decision_player_ids() or action not in game.legal_actions(seat):
            raise ValueError('preparation/replay action is not legal for this seat')
        phase, age = game.phase, game.current_age
        bronze = opening_bronze_reward(action, age=age, phase=phase,
            first_age_i_turn_ended=self.first_age_i_ended[seat],
            already_rewarded=self.bronze_paid[seat], bonus=.03)
        values = self.v6.apply(game, seat, action)
        self.bronze_paid[seat] |= bool(bronze)
        if phase == 'civil_action' and age == 1 and isinstance(action, EndTurn):
            self.first_age_i_ended[seat] = True
        capacity = []
        for s, player in enumerate(game.players):
            bonus, self.civil_highs[s] = income_v5_civil_capacity_reward(
                self.civil_highs[s], player.base_civil_actions, scale=.005)
            capacity.append(bonus)
        # Only state-dependent milestones, not the full training reward.
        return dict(v6=values, bronze=bronze, civil_capacity=capacity)

    def export(self):
        return dict(schema_version=1, v6_seen=[sorted(s) for s in self.v6.seen],
            v6_counts=list(map(dict, self.v6.counts)),
            v6_totals=list(map(dict, self.v6.totals)), own_civil_turns=self.v6.turn,
            bronze_paid=self.bronze_paid, first_age_i_ended=self.first_age_i_ended,
            civil_capacity_highs=self.civil_highs)


def rows_from_text(text):
    return [json.loads(line) for line in text.lstrip('\ufeff').splitlines() if line.strip()]


def restore(rows, cut=None):
    moves = [r for r in rows if r.get('type') == 'action']
    cut = len(moves) if cut is None else cut
    if not 0 <= cut <= len(moves):
        raise ValueError('invalid replay cut')
    setup = [r for r in rows if r.get('type') in ('setup', 'random_results')]
    game = TTAGame.from_jsonl('\n'.join(json.dumps(r) for r in setup))
    context = RewardContext.new(game)
    for r in moves[:cut]:
        context.apply(game, r['player_id'], action_from_data({**r, 'type': r['action']}))
    detach_future(game)
    return game, context


def detach_future(game):
    """Keep realized random history, discard only forced future replay orders.

    Schema-2 replay's deterministic RNG continuation is retained. A new policy
    sampling seed does not create a new independent deck/setup.
    """
    game._forced_refill_order = None
    game._forced_military_refills = {}
    game._forced_event_promotions = {}


def check_roundtrip(game, context):
    text = game.to_jsonl()
    restored, ctx = restore(rows_from_text(text))
    assert restored.to_record() == game.to_record()
    assert ctx.export() == context.export()
    assert restored.decision_player_ids() == game.decision_player_ids()
    for seat in range(len(game.players)):
        assert restored.observation(seat) == game.observation(seat)
        assert restored.legal_actions(seat) == game.legal_actions(seat)
    # Private future-shuffle seeds and counters also must survive serialization.
    for key in ('_refill_seed', '_military_refill_seed', '_military_refill_index',
                '_event_promotion_index'):
        assert getattr(restored, key) == getattr(game, key), key
    return text


def find_witness(game, seat, family):
    if game.phase != 'civil_action' or game.current_player != seat:
        return None
    if family == 'population' and game.players[seat].worker_pool != 0:
        return None
    choices = [a for a in game.legal_actions(seat) if family_of(a) == family]
    # Advanced economic production, not initial A-age spam.
    if family != 'population':
        choices = [a for a in choices if CARDS[card_id(a)].age > 0]
    for first in choices:
        branch = deepcopy(game)
        branch.apply(seat, first)
        if family == 'population':
            seconds = [a for a in branch.legal_actions(seat)
                       if isinstance(a, BUILD) and family_of(a) in ('farm', 'mine', 'lab')]
        else:
            seconds = [None]
        for second in seconds:
            end = deepcopy(branch)
            if second is not None:
                end.apply(seat, second)
            risk = settle_probe(end, seat)
            if risk and risk['safe']:
                return dict(actions=[action_to_data(a) for a in (first, second) if a is not None],
                    before=board_summary(game, seat), after_actions=board_summary(end, seat),
                    settlement=risk, optimality='not_assessed', horizon='current_ordinary_turn_only')
    return None


def pick_anchors(rows, seat):
    """One early feasible anchor per family and original game, preferring real choices."""
    moves = [r for r in rows if r.get('type') == 'action']
    setup = [r for r in rows if r.get('type') in ('setup', 'random_results')]
    game = TTAGame.from_jsonl('\n'.join(json.dumps(r) for r in setup))
    context = RewardContext.new(game)
    candidates = {f: [] for f in FAMILIES}
    for index, row in enumerate(moves):
        action = action_from_data({**row, 'type': row['action']})
        if (row['player_id'] == seat and game.phase == 'civil_action'
                and game.current_age in (1, 2) and game.players[seat].available_civil_actions >= 2
                and not game.players[seat].faces_uprising):
            available = {family_of(a) for a in game.legal_actions(seat)}
            for family in FAMILIES:
                if family not in available:
                    continue
                # At most one fallback and one demonstrated opportunity per family.
                preferred = family_of(action) == family
                if any(c['preferred'] == preferred for c in candidates[family]):
                    continue
                clean = deepcopy(game)
                detach_future(clean)
                witness = find_witness(clean, seat, family)
                if witness:
                    candidates[family].append(dict(cut=index, preferred=preferred,
                        source_action=action_to_data(action), family=family))
        context.apply(game, row['player_id'], action)
    assert game.phase == 'game_over', 'source human game must be complete'
    expected = TTAGame.from_jsonl('\n'.join(json.dumps(r) for r in rows))
    assert game.to_record() == expected.to_record()
    selected = [min(values, key=lambda c: (not c['preferred'], c['cut']))
                for values in candidates.values() if values]
    return selected, [p.culture for p in game.players]


def preparation_options(game, seat, family):
    for action in game.legal_actions(seat):
        if isinstance(action, TakeCard):
            card = game.cards[game.public_board.civil_row[action.slot]].card
            technology = CARDS.get(card.id)
            if not (technology and technology.kind.value in ('farm', 'mine', 'lab')):
                if str(card.kind) != 'action':
                    continue
        elif isinstance(action, (PlayReserveActionCard, PlayStoredGoodsActionCard)):
            pass
        elif isinstance(action, POP) and family != 'population' and game.players[seat].worker_pool == 0:
            pass
        else:
            continue
        yield action


def variant_fingerprint(game, seat):
    row = board_summary(game, seat)
    return tuple(row[k] for k in ('food', 'ore', 'science', 'idle', 'white', 'consumption', 'required_happiness'))


def make_variants(game, context, seat, family, limit=2):
    """Bounded 1-2 legal setup actions; never perform this anchor's target skill."""
    base_workers = {k: t.workers for k, t in game.players[seat].technologies.items()}
    seen = {variant_fingerprint(game, seat)}
    selected = []
    queue = [(game, context, [])]
    attempts = Counter()
    while queue and len(selected) < limit and attempts['tested'] < 64:
        current, ctx, path = queue.pop(0)
        options = list(preparation_options(current, seat, family))
        # Prefer actual resource changes before spending a white action on a card.
        options.sort(key=lambda a: isinstance(a, TakeCard))
        for action in options[:16]:
            attempts['tested'] += 1
            branch, state = deepcopy((current, ctx))
            state.apply(branch, seat, action)
            if branch.phase != 'civil_action' or branch.current_player != seat:
                attempts['phase_changed'] += 1
                continue
            assert {k: t.workers for k, t in branch.players[seat].technologies.items()} == base_workers
            steps = path+[action_to_data(action)]
            signature = variant_fingerprint(branch, seat)
            witness = find_witness(branch, seat, family)
            if witness and signature not in seen:
                seen.add(signature)
                selected.append((branch, state, steps, witness))
                if len(selected) == limit:
                    break
            elif witness:
                attempts['duplicate_resource_conditions'] += 1
            else:
                attempts['no_safe_witness'] += 1
            if len(steps) < 2 and witness:
                queue.append((branch, state, steps))
            if attempts['tested'] >= 64:
                break
    return selected, dict(attempts)


def random_completion(game, seed):
    """Engine-only smoke; not a model evaluation or a measure of teaching quality."""
    g = deepcopy(game)
    rng = Random(seed)
    for i in range(3000):
        if g.phase == 'game_over':
            return dict(completed=True, decisions=i, scores=[p.culture for p in g.players])
        seat = g.decision_player_ids()[0]
        legal = g.legal_actions(seat)
        g.apply(seat, rng.choice(legal))
    raise AssertionError('random continuation exceeded action budget')


def save_case(root, case_id, game, context, meta):
    text = check_roundtrip(game, context)
    folder = root/'positions'
    folder.mkdir(exist_ok=True)
    path = folder/(case_id+'.jsonl')
    # Hash the exact bytes on disk, independent of Windows newline conversion.
    path.write_bytes(text.encode('utf8'))
    context_path = folder/(case_id+'-context.json')
    context_path.write_text(json.dumps(context.export(), ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    row = dict(id=case_id, **meta, action_count=len(game.action_history),
        seat=game.decision_player_ids()[0], replay=path.relative_to(root).as_posix(),
        replay_sha256=hashlib.sha256(text.encode()).hexdigest(),
        context=context_path.relative_to(root).as_posix(),
        state=board_summary(game, meta['focal_seat']),
        roundtrip_verified=True, training_ready=False,
        random_smoke=random_completion(game, seed=int(digest(case_id)[:8], 16)))
    # Check real continuation equality, including event promotion and deck refills.
    again, _ = restore(rows_from_text(text))
    assert random_completion(again, seed=int(digest(case_id)[:8], 16)) == row['random_smoke']
    return row


def build_pack(sources, output):
    if output.exists():
        raise FileExistsError(f'Choose a new output directory: {output}')
    output.mkdir(parents=True)
    entries, source_rows, rejected = [], [], []
    for source in sources:
        text = source.read_text(encoding='utf-8-sig')
        rows = rows_from_text(text)
        metadata = next(r for r in rows if r.get('type') == 'match_metadata')
        if metadata['seat_types'].count('human') != 1:
            raise ValueError('each source must identify exactly one human seat')
        seat = metadata['seat_types'].index('human')
        parent = hashlib.sha256(source.read_bytes()).hexdigest()
        anchors, scores = pick_anchors(rows, seat)
        source_rows.append(dict(file=str(source), sha256=parent, human_seat=seat,
            verified_terminal_scores=scores, anchors=len(anchors)))
        for anchor in anchors:
            family, cut = anchor['family'], anchor['cut']
            game, context = restore(rows, cut)
            witness = find_witness(game, seat, family)
            assert witness
            base_id=f'{source.stem}-{family}-a{cut}'
            common=dict(parent_game_sha256=parent, source=str(source), source_cut=cut,
                family=family, focal_seat=seat, own_civil_turn=context.v6.turn[seat],
                anchor_id=base_id, reference_action=anchor['source_action'],
                reference_is_training_label=False, independent_split_group=parent)
            entries.append(save_case(output, base_id, game, context,
                dict(**common, kind='original', preparation=[], witness=witness)))
            variants, attempts = make_variants(game, context, seat, family)
            rejected.append(dict(anchor_id=base_id, **attempts, accepted=len(variants)))
            for i, (branch, ctx, steps, proof) in enumerate(variants, 1):
                entries.append(save_case(output, base_id+f'-v{i}', branch, ctx,
                    dict(**common, kind='legal_neighbor', preparation=steps, witness=proof)))
    manifest=dict(schema_version=1, status='prototype_not_training_dataset',
        sources=source_rows, independent_parent_games=len(source_rows), entries=entries,
        variant_generation=rejected, training_executed=False, model_evaluation_executed=False,
        future_randomness='schema-2 deterministic replay continuation; no forced future source events',
        limits=['no optimal-action labels', 'one-turn feasibility is not long-term value',
                'neighbors share original parent and must never cross train/test splits',
                'reward context tracks milestones; formal training integration remains unimplemented'])
    (output/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    write_report(output, manifest)
    return dict(cases=len(entries), anchors=sum(e['kind']=='original' for e in entries),
                independent_parent_games=len(source_rows), output=str(output))


def action_label(action, game=None):
    target = action.get('target_id', action.get('technology_id', action.get('card_id', '')))
    if target in CARDS:
        target = CARDS[target].name_zh
    if action['type'] == 'take_card':
        target = '牌列槽位 '+str(action['slot'])
        if game is not None:
            card = game.cards[game.public_board.civil_row[action['slot']]].card
            target = civil_card_display(card).name_zh
    if target == 'stockpile':
        target = '库存物资'
    names = {'increase_population': '拉人', 'play_population_action_card': '黄牌拉人',
        'build': '建造', 'upgrade': '升级', 'play_build_action_card': '黄牌建造',
        'play_upgrade_action_card': '黄牌升级', 'take_card': '拿牌',
        'play_stored_goods_action_card': '打出', 'play_reserve_action_card': '打出'}
    return names.get(action['type'], action['type'])+('：'+str(target) if target else '')


def write_report(root, manifest):
    rows=manifest['entries']
    lines=['# 人工回放附近的课程原型包', '',
        f"来自 {len(manifest['sources'])} 个原局；{sum(e['kind']=='original' for e in rows)} 个原节点，"
        f"{sum(e['kind']=='legal_neighbor' for e in rows)} 个合法邻近变体。变体不算新独立对局。", '',
        '本包没有训练或模型续局评估，也没有正确动作标签。合法路径只证明当前回合可以完成投资并安全生产，不证明最优或长期有益。', '',
        '## 原回放核验', '']
    for source in manifest['sources']:
        lines.append(f"- {Path(source['file']).name}：终局文化 {source['verified_terminal_scores']}；人工座位 {source['human_seat']}。")
    lines += ['', '## 局面清单', '',
        '| 局面／回放 | 类别 | 自己回合 | 粮／矿／灯 | 闲人／白点 | 合法准备动作 | 可行路径（不是答案） |',
        '|---|---|---:|---|---|---|---|']
    for e in rows:
        s=e['state']
        original, context = restore(rows_from_text(Path(e['source']).read_text(encoding='utf-8-sig')), e['source_cut'])
        descriptions=[]
        for action in e['preparation']:
            descriptions.append(action_label(action, original))
            context.apply(original, e['focal_seat'], action_from_data(action))
        prep='；'.join(descriptions) or '原局面'
        witness=' → '.join(action_label(a) for a in e['witness']['actions'])
        lines.append(f"| [{e['id']}]({e['replay']}) | {LABELS[e['family']]} | {e['own_civil_turn']} | "
            f"{s['food']}／{s['ore']}／{s['science']} | {s['idle']}／{s['white']} | {prep} | {witness} |")
    lines += ['', '## 已完成检查', '',
        '- 原回放全部动作合法并能复现终局；每个保存局面恢复后，双方观察、合法动作、随机状态计数与奖励里程碑上下文一致。',
        '- 变体仅执行记录中的 1～2 个合法准备动作，没有编辑库存、工人、科技或牌库；目标投资仍留给后续决策。',
        '- 每个局面均有一条通过实际回合结算检查的路径：该回合无起义、无供养缺口。人口题要求原先无闲人，并实际验证拉人后可安排经济建设。',
        '- 每个局面原对象与恢复对象采用相同随机策略完整续打，均正常终局且统计相同。这只是引擎冒烟，不是模型能力或学习收益证据。',
        '- 保存 V6 已领集合、真实回合、铜奖励标记与白点历史高水位；尚未接入正式采样器，不能直接作为 PPO 起点训练。', '',
        '## 局限与下一步', '',
        '只有两个独立来源，农业题可能集中在其中一盘；不拆成训练／验证集宣称泛化。准备动作未必是好棋，只有局面可行性经验证。',
        '先用冻结 MC-2000 对原节点和变体做 CUDA 自由续局，观察动作概率、投资兑现和资源代价。若值得继续，再补独立来源及正式训练接管。',
        '机器可读条件、路径、上下文与生成淘汰统计见 [manifest.json](manifest.json)。']
    (root/'report.md').write_text('\n'.join(lines)+'\n', encoding='utf8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replays', nargs='+', type=Path, default=[Path('tta/tta-69120.jsonl'),Path('tta/tta-87559.jsonl')])
    parser.add_argument('--output', type=Path, required=True)
    args=parser.parse_args()
    print(json.dumps(build_pack(args.replays, args.output), ensure_ascii=False))


if __name__ == '__main__':
    main()
