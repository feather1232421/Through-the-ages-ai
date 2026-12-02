"""Small, case-balanced multi-answer BC experiment on verified human plans.

No PPO, reward changes, or human value targets. Source weights stay untouched.
All paths from a parent case stay in one split; optional military loops excluded.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from random import Random
from statistics import mean
import time

import torch

from scripts.build_trusted_curriculum_pack import restore, rows_from_text, board_summary, settle_probe
from scripts.verify_review_plans import matches
from tta.ai.card_effect_observation import uses_card_effects
from tta.ai.curation import position_decision
from tta.ai.lite_train import load_checkpoint, save_checkpoint
from tta.ai.tensorization import encode_decision, sample_action
from tta.engine.actions import EndTurn, action_from_data, action_to_data
from tta.engine.game import TTAGame


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    temporary.replace(path)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def decision_at(game, tensorizer, seat=None):
    seat = game.decision_player_ids()[0] if seat is None else seat
    return encode_decision(game.observation(seat), seat, game.legal_actions(seat),
                           card_effects=uses_card_effects(tensorizer))


def decision_key(decision):
    # Same network-visible state and same legal candidate ordering share targets.
    data = dict(state=decision.state, candidates=decision.candidates,
                actions=[action_to_data(a) for a in decision.actions])
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


@dataclass
class Example:
    case: str
    key: str
    decision: object
    targets: set[int]
    source: str = 'review'


def load_examples(roots, dataset, tensorizer):
    examples = []
    cases = []
    reviews = {r['id']: r for r in map(json.loads, (dataset/'reviews.jsonl').read_text(encoding='utf8').splitlines())}
    seen = set()
    for root in roots:
        for case in json.loads((root/'verified-plans.json').read_text(encoding='utf8')):
            name = case['id']
            if name in seen or reviews.get(name) != case['source_review']:
                raise ValueError(f'duplicate or stale human review: {name}')
            seen.add(name)
            text = (root/case['position']).read_text(encoding='utf8')
            rows = rows_from_text(text)
            initial, _ = restore(rows)
            nodes = {}
            kept_plans = []
            for plan in case['plans']:
                if any(step['action']['type'] == 'disband_military_unit'
                       for path in plan['paths'] for step in path['trace']):
                    continue
                if plan['truncated'] or not plan['paths']:
                    raise ValueError(f'incomplete verified plan: {name}')
                kept_plans.append(plan)
                for path in plan['paths']:
                    if not path['safe']:
                        raise ValueError('unsafe demonstration requires explicit handling')
                    game, context = restore(rows)
                    for step in path['trace']:
                        decision = decision_at(game, tensorizer)
                        action = action_from_data(step['action'])
                        if action not in decision.actions:
                            raise ValueError('demonstration action is no longer legal')
                        key = decision_key(decision)
                        example = nodes.setdefault(key, Example(name, key, decision, set()))
                        example.targets.add(decision.actions.index(action))
                        context.apply(game, game.current_player, action)
                    saved, saved_context = restore(rows_from_text((root/path['replay']).read_text(encoding='utf8')))
                    if game.to_record() != saved.to_record() or context.export() != saved_context.export():
                        raise ValueError('verified path no longer reproduces')
            # Goals are taken from the interpreted specs, matched by plan name.
            specification = case
            manifest = json.loads((root/'manifest.json').read_text(encoding='utf8'))
            candidates = sorted(dataset.glob('review-plans*.json'))
            spec_file = next((p for p in candidates if sha(p) == manifest['interpretation_sha256']), None)
            if spec_file is None:
                raise ValueError('missing exact interpretation source')
            specification = next(x for x in json.loads(spec_file.read_text(encoding='utf8')) if x['id'] == name)
            names = {p['name'] for p in kept_plans}
            cases.append(dict(id=name, rows=rows, plans=[p for p in specification['plans'] if p['name'] in names],
                              initial=board_summary(initial, initial.current_player),
                              position_sha256=hashlib.sha256(text.encode()).hexdigest()))
            examples.extend(nodes.values())
    return examples, cases


def target_loss(logits, targets):
    mask = torch.zeros_like(logits, dtype=torch.bool)
    for row, indices in enumerate(targets):
        if not indices:
            raise ValueError('empty acceptable action set')
        mask[row, list(indices)] = True
    return -torch.logsumexp(torch.log_softmax(logits, -1).masked_fill(~mask, -torch.inf), -1)


def policy_kl(logits, reference_log, mask):
    current = torch.log_softmax(logits, -1).masked_fill(~mask, 0)
    old = reference_log.masked_fill(~mask, 0)
    return (reference_log.exp() * (old - current)).sum(-1)


def balanced_epoch(examples, per_case, rng):
    groups = defaultdict(list)
    for example in examples:
        groups[example.case].append(example)
    chosen = [rng.choice(group) for group in groups.values() for _ in range(per_case)]
    rng.shuffle(chosen)
    return chosen


def load_human_examples(replays, curated_datasets, tensorizer):
    """Verify complete games, extracting only the identified human's choices.

    Older automatic extracts are verified too, then deduplicated against full
    replay labels. Explicit curation overrides an observed move at an identical
    encoded decision; AI opponent moves never become demonstration targets.
    """
    nodes = {}
    provenance = []
    sources = []
    parent_by_seed = {}
    for path in replays:
        rows = rows_from_text(path.read_text(encoding='utf8'))
        metadata = next(r for r in rows if r.get('type') == 'match_metadata')
        if metadata['seat_types'].count('human') != 1:
            raise ValueError('replay must identify exactly one human')
        human = metadata['seat_types'].index('human')
        parent = 'human-' + sha(path)
        # Existing curate datasets identify these originals by their match code.
        parent_by_seed[int(path.stem.rsplit('-', 1)[-1])] = parent
        setup = [r for r in rows if r.get('type') in ('setup', 'random_results')]
        game = TTAGame.from_jsonl('\n'.join(json.dumps(r) for r in setup))
        count = forced = 0
        ages = defaultdict(int)
        phases = defaultdict(int)
        for action_index, row in enumerate(r for r in rows if r.get('type') == 'action'):
            seat = row['player_id']
            action = action_from_data({**row, 'type': row['action']})
            legal = game.legal_actions(seat)
            if seat not in game.decision_player_ids() or action not in legal:
                raise ValueError(f'illegal human replay at {path}:{action_index}')
            if seat == human:
                count += 1
                if len(legal) == 1:
                    forced += 1
                else:
                    decision = decision_at(game, tensorizer, seat)
                    key = decision_key(decision)
                    example = nodes.setdefault(key, Example(parent, key, decision, set(), 'human'))
                    example.targets.add(decision.actions.index(action))
                    ages[game.current_age] += 1
                    phases[game.phase] += 1
                    provenance.append(dict(key=key, parent=parent, source='human', file=str(path),
                                           human_seat=human, action_index=action_index,
                                           action=action_to_data(action), age=game.current_age, phase=game.phase))
            game.apply(seat, action)
        if game.phase != 'game_over':
            raise ValueError('expected complete human game')
        sources.append(dict(file=str(path), sha256=sha(path), human_seat=human,
                            human_actions=count, forced_skipped=forced,
                            ages=dict(ages), phases=dict(phases), scores=[p.culture for p in game.players]))
    duplicate = overrides = curated = legacy_extra = 0
    for dataset in curated_datasets:
        entries = {e['id']: e for e in map(json.loads, (dataset/'positions.jsonl').read_text(encoding='utf8').splitlines())}
        labels = [json.loads(s) for s in (dataset/'labels.jsonl').read_text(encoding='utf8').splitlines() if s.strip()]
        sources.append(dict(dataset=str(dataset), labels=len(labels),
                            labels_sha256=sha(dataset/'labels.jsonl'), positions_sha256=sha(dataset/'positions.jsonl')))
        for label in labels:
            entry = entries[label['id']]
            game, seat, _ = position_decision(dataset, entry)
            decision = decision_at(game, tensorizer)
            action = action_from_data(label['chosen_action'])
            if action not in decision.actions:
                raise ValueError('old curation label is no longer legal')
            key = decision_key(decision)
            target = decision.actions.index(action)
            parent = parent_by_seed.get(entry['seed'], f"curate-parent-{entry['seed']}")
            explicit = entry['checkpoint'] != 'human-replay'
            previous = nodes.get(key)
            if previous is not None:
                duplicate += 1
                if explicit and previous.source == 'human':
                    overrides += int(previous.targets != {target})
                    nodes[key] = Example(parent, key, decision, {target}, 'curate')
                elif previous.source == 'curate' and not explicit:
                    pass  # Explicit correction has priority over an observed old action.
                else:
                    previous.targets.add(target)
            else:
                source = 'curate' if explicit else 'human'
                nodes[key] = Example(parent, key, decision, {target}, source)
                curated += int(explicit)
                legacy_extra += int(not explicit)
            provenance.append(dict(key=key, parent=parent, source='curate' if explicit else 'legacy-human-extract',
                                   dataset=str(dataset), id=entry['id'], action=action_to_data(action),
                                   replay_sha256=sha(dataset/entry['replay'])))
    return list(nodes.values()), dict(sources=sources, duplicate_labels=duplicate,
                                     explicit_overrides=overrides, new_curated=curated,
                                     legacy_human_extra=legacy_extra, provenance=provenance)


class MixedSampler:
    """50% complete human games, 25% explicit curate, 25% reviewed plans.

    Human games and review cases are balanced by parent. Explicit curate uses
    one shuffled pool, so a one-label old correction is not weighted like an
    entire opening. Each pool cycles without replacement before reshuffling.
    """
    def __init__(self, examples, rng):
        self.rng = rng
        self.pools = defaultdict(list)
        self.parents = defaultdict(set)
        self.offset = defaultdict(int)
        self.pending = {}
        for example in examples:
            parent = 'all' if example.source == 'curate' else example.case
            self.pools[example.source, parent].append(example)
            self.parents[example.source].add(parent)
        if set(self.parents) != {'human', 'curate', 'review'}:
            raise ValueError('mixed BC requires all three data sources')
        self.parents = {source: sorted(parents) for source, parents in self.parents.items()}

    def draw(self, source):
        parents = self.parents[source]
        parent = parents[self.offset[source] % len(parents)]
        self.offset[source] += 1
        key = source, parent
        if not self.pending.get(key):
            self.pending[key] = self.pools[key].copy()
            self.rng.shuffle(self.pending[key])
        return self.pending[key].pop()

    def epoch(self, count, batch_size):
        if batch_size % 4 or count % batch_size:
            raise ValueError('mixed batches require batch_size multiple of four and whole batches')
        result = []
        for _ in range(count//batch_size):
            group = [self.draw('human') for _ in range(batch_size//2)]
            group += [self.draw('curate') for _ in range(batch_size//4)]
            group += [self.draw('review') for _ in range(batch_size//4)]
            self.rng.shuffle(group)
            result.extend(group)
        return result


def load_anchors(replays, tensorizer, per_game=16):
    groups = []
    for path in replays:
        rows = rows_from_text(path.read_text(encoding='utf8'))
        moves = [r for r in rows if r.get('type') == 'action']
        # Restore each sampled prefix, never put replay-only hidden information in the network.
        cuts = sorted({round(i * (len(moves)-1)/(per_game*3)) for i in range(1, per_game*3)})
        decisions = []
        for cut in cuts:
            game, _ = restore(rows, cut)
            if game.phase != 'civil_action' or game.current_age == 0:
                continue
            decisions.append(decision_at(game, tensorizer))
        if not decisions:
            raise ValueError(f'no anchor decisions: {path}')
        if len(decisions) > per_game:
            decisions = [decisions[round(i*(len(decisions)-1)/(per_game-1))] for i in range(per_game)]
        groups.append((path, decisions))
    return groups


@torch.no_grad()
def reference_outputs(model, tensorizer, decisions, device):
    output = []
    for decision in decisions:
        inputs = tensorizer.transform([decision], device=device)
        logits, values = model(inputs)
        output.append((torch.log_softmax(logits[0], -1).detach(), float(values[0])))
    return output


@torch.no_grad()
def measure(model, tensorizer, examples, device):
    per_case = defaultdict(list)
    for example in examples:
        inputs = tensorizer.transform([example.decision], device=device)
        logits, _ = model(inputs)
        loss = float(target_loss(logits, [example.targets])[0])
        per_case[example.case].append(dict(nll=loss, probability=float(torch.exp(torch.tensor(-loss))),
                                          top1=int(int(logits[0].argmax()) in example.targets)))
    detail = {key: {metric: mean(r[metric] for r in rows) for metric in ('nll', 'probability', 'top1')}
              for key, rows in per_case.items()}
    return dict(macro={metric: mean(r[metric] for r in detail.values()) for metric in ('nll', 'probability', 'top1')},
                cases=detail)


@torch.no_grad()
def measure_drift(model, tensorizer, decisions, reference, device):
    rows = []
    for decision, (old, value) in zip(decisions, reference):
        inputs = tensorizer.transform([decision], device=device)
        logits, values = model(inputs)
        rows.append(dict(kl=float(policy_kl(logits, old[None], inputs.action_mask)[0]),
                         top1_changed=int(int(logits[0].argmax()) != int(old.argmax())),
                         value_delta=abs(float(values[0])-value)))
    return {key: mean(r[key] for r in rows) for key in rows[0]}


@torch.no_grad()
def probe_turns(model, tensorizer, cases, device, repetitions, output):
    results = []
    for case_index, case in enumerate(cases):
        runs = []
        for repetition in range(-1, repetitions):
            game, context = restore(case['rows'])
            seat = game.current_player
            seed = 16400000 + case_index*1000 + max(0, repetition)
            generator = torch.Generator(device=device).manual_seed(seed)
            progress = [set() for _ in case['plans']]
            trace = []
            settlement = None
            ended = False
            for _ in range(80):
                decision = decision_at(game, tensorizer)
                inputs = tensorizer.transform([decision], device=device)
                logits, _ = model(inputs)
                action = (decision.actions[int(logits[0].argmax())] if repetition == -1 else
                          sample_action(logits[0], decision, generator=generator)[0])
                if isinstance(action, EndTurn):
                    settlement = settle_probe(game, seat)
                    ended = True
                for plan, done in zip(case['plans'], progress):
                    for goal in plan['goals']:
                        if goal['id'] not in done and set(goal.get('requires', [])) <= done and matches(game, action, goal):
                            done.add(goal['id'])
                            break
                trace.append(action_to_data(action))
                context.apply(game, seat, action)
                if ended:
                    break
                if game.phase != 'civil_action' or game.current_player != seat:
                    raise RuntimeError('unexpected review-probe phase transition')
            completed = any(len(done) == len(p['goals']) for p, done in zip(case['plans'], progress))
            # Action-chain completion is not a claim that this is the only good plan.
            run = dict(repetition=repetition, greedy=repetition == -1, seed=seed,
                       ended=ended, completed=completed, settlement=settlement,
                       progress=[sorted(done) for done in progress], actions=trace)
            replay = output/'replays'/f"{case['id']}-rep{repetition}.jsonl"
            replay.parent.mkdir(parents=True, exist_ok=True)
            replay.write_text(game.to_jsonl(), encoding='utf8')
            run['replay'] = str(replay)
            runs.append(run)
        sampled = [r for r in runs if not r['greedy']]
        result = dict(id=case['id'], greedy_completed=runs[0]['completed'],
                      sampled_completed=sum(r['completed'] and r['ended'] for r in sampled),
                      repetitions=repetitions, runs=runs)
        results.append(result)
        print('probe', output.name, case['id'], result['sampled_completed'], '/', repetitions, flush=True)
    dump(output/'turn-probes.json', results)
    return [{k: v for k, v in r.items() if k != 'runs'} for r in results]


def run(args):
    if (args.output.exists() or args.epochs < 1 or args.per_case < 1 or args.repetitions < 1
        or args.batch_size < 1 or args.learning_rate <= 0 or min(args.review_kl, args.anchor_kl) < 0):
        raise ValueError('unused output directory and positive budgets required')
    torch.set_num_threads(1)
    started = time.monotonic()
    model, tensorizer, _, iteration, config = load_checkpoint(args.source, learning_rate=args.learning_rate, device=args.device)
    model.eval()
    examples, cases = load_examples(args.verified, args.dataset, tensorizer)
    holdout = set(args.holdout)
    if not holdout < {c['id'] for c in cases} or not holdout:
        raise ValueError('holdout must be a nonempty proper subset of parent cases')
    train = [e for e in examples if e.case not in holdout]
    validation = [e for e in examples if e.case in holdout]
    review_train = train.copy()
    extra = []
    extra_manifest = None
    if getattr(args, 'human_replays', None) or getattr(args, 'curated_datasets', None):
        extra, extra_manifest = load_human_examples(args.human_replays, args.curated_datasets, tensorizer)
        if {e.key for e in extra} & {e.key for e in examples}:
            raise ValueError('human/curate overlaps reviewed cases; reconcile explicitly before splitting')
        train += extra
    if {e.key for e in train} & {e.key for e in validation}:
        raise ValueError('identical network-visible decisions cross the split')
    anchor_groups = load_anchors(args.anchor_replays, tensorizer)
    if len(anchor_groups) < 4:
        raise ValueError('need at least four separate anchor games')
    midpoint = len(anchor_groups)//2
    anchor_train = [d for _, group in anchor_groups[:midpoint] for d in group]
    anchor_test = [d for _, group in anchor_groups[midpoint:] for d in group]
    args.output.mkdir(parents=True)
    manifest = dict(source=str(args.source), source_sha256=sha(args.source),
        train_cases=sorted({e.case for e in train}), validation_cases=sorted(holdout),
        train_decisions=len(train), validation_decisions=len(validation),
        learning_rate=args.learning_rate, epochs=args.epochs, per_case_per_epoch=args.per_case,
        batch_size=args.batch_size, review_kl_weight=args.review_kl, anchor_kl_weight=args.anchor_kl,
        anchor_train_games=[str(p) for p, _ in anchor_groups[:midpoint]],
        anchor_test_games=[str(p) for p, _ in anchor_groups[midpoint:]],
        anchor_sha256={str(p): sha(p) for p, _ in anchor_groups},
        verified_sha256={str(root): sha(root/'verified-plans.json') for root in args.verified},
        seed=args.seed, device=args.device, model_config={k: config[k] for k in ('width', 'heads', 'layers')},
        value_hidden_width=model.value_hidden_width, ppo_updates=0,
        value_targets_used=False, value_head_frozen=True, shared_trunk_updated=True,
        mixed_source_weights={'human': .5, 'curate': .25, 'review': .25} if extra else None,
        epoch_decisions=len({e.case for e in review_train})*args.per_case,
        training_counts_by_source={s: sum(e.source == s for e in train) for s in sorted({e.source for e in train})},
        selection='lowest heldout-case macro NLL among saved epochs, including baseline, with heldout-anchor mean KL <= 0.1',
        limitations=['Reviewed holdout was already inspected during task design; only two heldout cases',
                     'Human replay and explicit curate fit metrics are training metrics, not heldout performance',
                     'Acceptable actions are partial human guidance, not all optimal actions',
                     'Turn probes measure specified goal chains, not all good alternatives',
                     'Anchor value drift measures change from source, not value accuracy',
                     'BC optimizer must not be resumed as PPO optimizer'])
    dump(args.output/'manifest.json', manifest)
    if extra_manifest:
        dump(args.output/'human-curate-provenance.json', extra_manifest)
    dump(args.output/'labels.json', [dict(case=e.case, key=e.key, targets=sorted(e.targets),
        source=e.source, actions=[action_to_data(e.decision.actions[i]) for i in sorted(e.targets)]) for e in examples+extra])
    reference = reference_outputs(model, tensorizer, [e.decision for e in train], args.device)
    ref_by_key = {(e.case, e.key): r[0] for e, r in zip(train, reference)}
    anchor_reference = reference_outputs(model, tensorizer, anchor_train, args.device)
    test_reference = reference_outputs(model, tensorizer, anchor_test, args.device)
    for parameter in model.value_head.parameters():
        parameter.requires_grad_(False)
    optimizer = torch.optim.Adam(model.parameters(), lr=args.learning_rate)
    rng = Random(args.seed)
    mixed = MixedSampler(train, rng) if extra else None
    history = []
    updates = 0
    def evaluate(epoch, checkpoint):
        entry = dict(epoch=epoch, updates=updates, checkpoint=str(checkpoint),
                     train=measure(model, tensorizer, train, args.device),
                     validation=measure(model, tensorizer, validation, args.device),
                     anchor_drift=measure_drift(model, tensorizer, anchor_test, test_reference, args.device))
        entry['train_by_source'] = {source: measure(model, tensorizer, [e for e in train if e.source == source], args.device)
                                    for source in sorted({e.source for e in train})} if extra else {}
        entry['turn_probes'] = probe_turns(model, tensorizer, cases, args.device, args.repetitions,
                                           args.output/f'epoch-{epoch}')
        history.append(entry)
        dump(args.output/'history.json', history)
        print('EPOCH', epoch, 'train', entry['train']['macro'], 'holdout', entry['validation']['macro'],
              'drift', entry['anchor_drift'], flush=True)
    evaluate(0, args.source)
    save_epochs = {1, 3, args.epochs}
    for epoch in range(1, args.epochs+1):
        order = (mixed.epoch(manifest['epoch_decisions'], args.batch_size) if mixed else
                 balanced_epoch(train, args.per_case, rng))
        for start in range(0, len(order), args.batch_size):
            group = order[start:start+args.batch_size]
            inputs = tensorizer.transform([e.decision for e in group], device=args.device)
            logits, _ = model(inputs)
            old = logits.new_full(logits.shape, -torch.inf)
            for row, e in enumerate(group):
                ref = ref_by_key[e.case, e.key]
                old[row, :len(ref)] = ref
            loss = target_loss(logits, [e.targets for e in group]).mean()
            loss += args.review_kl * policy_kl(logits, old, inputs.action_mask).mean()
            anchor_ids = [rng.randrange(len(anchor_train)) for _ in group]
            anchor_inputs = tensorizer.transform([anchor_train[i] for i in anchor_ids], device=args.device)
            anchor_logits, _ = model(anchor_inputs)
            anchor_old = anchor_logits.new_full(anchor_logits.shape, -torch.inf)
            for row, i in enumerate(anchor_ids):
                ref = anchor_reference[i][0]
                anchor_old[row, :len(ref)] = ref
            loss += args.anchor_kl * policy_kl(anchor_logits, anchor_old, anchor_inputs.action_mask).mean()
            if not torch.isfinite(loss):
                raise ValueError('non-finite BC loss')
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=True)
            optimizer.step()
            updates += 1
        print('trained epoch', epoch, 'updates', updates, flush=True)
        if epoch in save_epochs:
            checkpoint = args.output/f'checkpoint-bc-epoch-{epoch}.pt'
            save_checkpoint(checkpoint, model, optimizer, tensorizer, iteration=iteration,
                            config={**config, 'review_bc': {**manifest, 'epoch': epoch, 'updates': updates}},
                            model_config=manifest['model_config'])
            evaluate(epoch, checkpoint)
    eligible = [h for h in history if h['anchor_drift']['kl'] <= .1]
    best = min(eligible, key=lambda h: h['validation']['macro']['nll'])
    if sha(args.source) != manifest['source_sha256']:
        raise RuntimeError('source checkpoint changed')
    dump(args.output/'selection.json', dict(epoch=best['epoch'], checkpoint=best['checkpoint'],
        elapsed_seconds=time.monotonic()-started, updates=updates,
        source_unchanged=True, battle_strength_not_yet_tested=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--verified', type=Path, nargs='+', required=True)
    parser.add_argument('--human-replays', type=Path, nargs='*', default=[])
    parser.add_argument('--curated-datasets', type=Path, nargs='*', default=[])
    parser.add_argument('--holdout', nargs='+', required=True)
    parser.add_argument('--anchor-replays', type=Path, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', default='cuda', choices=('cuda', 'cpu'))
    parser.add_argument('--epochs', type=int, default=10)
    parser.add_argument('--per-case', type=int, default=16)
    parser.add_argument('--batch-size', type=int, default=8)
    parser.add_argument('--learning-rate', type=float, default=1e-5)
    parser.add_argument('--review-kl', type=float, default=.2)
    parser.add_argument('--anchor-kl', type=float, default=.5)
    parser.add_argument('--repetitions', type=int, default=16)
    parser.add_argument('--seed', type=int, default=1729)
    run(parser.parse_args())
