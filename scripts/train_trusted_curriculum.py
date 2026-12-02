"""Small human-neighbor curriculum pilot, not an independent-source benchmark.

Exactly 2048 on-policy decisions per round: 1024 normal, 256 per family.
Full episodes are evaluated before sampling quotas. No witness actions are used.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import inspect
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import pickle
from random import Random
import shutil
import time

os.environ.setdefault('OMP_NUM_THREADS', '1')
os.environ.setdefault('MKL_NUM_THREADS', '1')
import torch

from scripts.build_trusted_curriculum_pack import restore, rows_from_text
from tta.ai.income_v6 import RULES
from tta.ai.lite_train import (_play_selfplay, load_checkpoint, play_selfplay,
    ppo_update, save_checkpoint, synchronized_time, archive_failure)
from tta.engine.game import TTAGame

QUOTAS = {'normal': 1024, 'population': 256, 'farm': 256, 'mine': 256, 'lab': 256}
SOURCE_SHA = 'c1e054d1fc2d439794ec9b68730160cac4f7be889b5915e822e0a82fc0b6e843'
PER_GAME_CAP = 256
_MODEL = _TENSORIZER = None


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    temp.replace(path)


def reward_options(config):
    assert config['reward_mode'] == 'income_v6' and config['value_target'] == 'mc'
    assert config['gae_lambda'] == .95 and config['income_v6_rules'] == RULES
    assert config['ore_weights'] == [1., 1.25, 1., .3]
    keys = inspect.signature(play_selfplay).parameters
    options = {key: value for key, value in config.items() if key in keys}
    shape = config['income_v5_shaping']
    options.update(unused_civil_penalty=shape['unused_civil'],
        corruption_penalty_scale=shape['corruption'], uprising_penalty=shape['uprising'],
        discontent_penalty=shape['discontent'], civil_capacity_bonus=shape['civil_capacity_bonus'],
        population_bonus=shape['population_bonus'], opening_mode='standard', opening_filter_actions=0)
    return options


def verify_pack(dataset):
    data = json.loads((dataset/'manifest.json').read_text(encoding='utf8'))
    for entry in data['entries']:
        assert sha(dataset/entry['replay']) == entry['replay_sha256']
        game, ctx = restore(rows_from_text((dataset/entry['replay']).read_text(encoding='utf8')))
        assert ctx.export() == json.loads((dataset/entry['context']).read_text(encoding='utf8'))
        assert game.phase == 'civil_action' and game.current_player == entry['focal_seat']
    assert set(e['family'] for e in data['entries']) == set(QUOTAS)-{'normal'}
    return data


def init_worker(checkpoint):
    global _MODEL, _TENSORIZER
    torch.set_num_threads(1)
    _MODEL, _TENSORIZER, _, _, _ = load_checkpoint(checkpoint, learning_rate=3e-5, device='cuda')


def collect(job):
    # Each pool is created from this round's frozen snapshot; no stale policies.
    seed, entry, dataset, options, failure_dir, replay_dir = job
    if entry is None:
        game, context = TTAGame(2, seed=seed), None
    else:
        text = (Path(dataset)/entry['replay']).read_text(encoding='utf8')
        assert hashlib.sha256(text.encode()).hexdigest() == entry['replay_sha256']
        game, restored = restore(rows_from_text(text))
        context = restored.export()
        assert context == json.loads((Path(dataset)/entry['context']).read_text(encoding='utf8'))
    prefix_actions = len(game.action_history)
    initial_scores = [p.culture for p in game.players]
    try:
        samples, report = _play_selfplay(_MODEL, _TENSORIZER, game=game, seed=seed,
            initial_reward_context=context, **options)
    except Exception as error:
        archive_failure(game, Path(failure_dir), label=f'curriculum-{seed}', error=error,
                        numeric_mode=_TENSORIZER.numeric_mode)
        raise
    assert game.phase == 'game_over'
    assert len(game.action_history)-prefix_actions == len(samples) == report['actions']
    report.update(case=entry['id'] if entry else None, family=entry['family'] if entry else 'normal',
        parent=entry['independent_split_group'] if entry else f'normal-{seed}',
        focal_seat=entry['focal_seat'] if entry else None,
        prefix_actions=prefix_actions, initial_scores=initial_scores,
        all_decisions=len(samples), eligible_decisions=min(PER_GAME_CAP, len(samples)))
    if replay_dir:
        path = Path(replay_dir)/f'seed-{seed}.jsonl'
        path.parent.mkdir(parents=True, exist_ok=True)
        text = game.to_jsonl()
        path.write_bytes(text.encode('utf8'))
        assert [p.culture for p in TTAGame.from_jsonl(text).players] == report['scores']
        report['replay'] = str(path)
    # Limit one episode to 1/8 of the total update; selection ignores rewards.
    chosen = Random(seed+1700000000).sample(range(len(samples)), report['eligible_decisions'])
    return pickle.dumps(([samples[i] for i in chosen], report), protocol=pickle.HIGHEST_PROTOCOL)


def select_quotas(groups, seed):
    rng = Random(seed)
    selected, used = [], Counter()
    for family, quota in QUOTAS.items():
        if len(groups[family]) < quota:
            raise ValueError(f'insufficient {family} samples')
        for sample, game_index in rng.sample(groups[family], quota):
            selected.append(sample)
            used[game_index] += 1
    rng.shuffle(selected)
    return selected, used


def gather(checkpoint, dataset, data, output, options, round_number, seed_base, workers):
    groups = {key: [] for key in QUOTAS}
    reports = []
    rng = Random(seed_base+round_number*1000+900)
    entries = {family: [e for e in data['entries'] if e['family']==family]
               for family in QUOTAS if family != 'normal'}
    save_replays = round_number <= 8 or round_number % 100 == 0
    with ProcessPoolExecutor(max_workers=workers, initializer=init_worker,
                             initargs=(checkpoint,), mp_context=mp.get_context('spawn')) as pool:
        while any(len(groups[key]) < quota for key, quota in QUOTAS.items()):
            jobs = []
            for family, quota in QUOTAS.items():
                missing = max(0, quota-len(groups[family]))
                for _ in range(math.ceil(missing/PER_GAME_CAP)):
                    job_index = len(reports)+len(jobs)
                    if job_index >= 64:
                        raise RuntimeError('quota requires too many episodes; inspect before continuing')
                    entry = None if family=='normal' else rng.choice(entries[family])
                    seed = seed_base+round_number*1000+job_index
                    jobs.append((seed, entry, str(dataset), options, str(output/'failures'),
                        str(output/'replays'/f'round-{round_number}') if save_replays else None))
            for payload in pool.map(collect, jobs):
                samples, report = pickle.loads(payload)
                index = len(reports)
                reports.append(report)
                groups[report['family']].extend((sample,index) for sample in samples)
    samples, used = select_quotas(groups, seed_base+round_number*1000+901)
    for index, report in enumerate(reports):
        report['used_decisions'] = used[index]
    return samples, reports


def evaluate_job(candidate, opponent, output, seed_start):
    from scripts.evaluate_lite import evaluate_checkpoints
    if output.exists():
        return
    result = evaluate_checkpoints(candidate, opponent,
        seeds=tuple(range(seed_start, seed_start+32)), device='cuda',
        archive_dir=output.parent/'failures', include_random=False,
        replay_dir=output.parent/output.stem)
    write_json(output, result)
    print('EVAL', output.name, result['head_to_head']['candidate_outright_wins'], '/64', flush=True)


def train(args):
    assert torch.cuda.is_available(), 'CUDA required; no CPU fallback'
    torch.set_num_threads(1)
    dataset, source, output = args.dataset.resolve(), args.checkpoint.resolve(), args.output.resolve()
    assert sha(source) == SOURCE_SHA
    assert args.rounds > 0 and 1 <= args.workers <= 8
    assert args.seed_base >= 10000000
    data = verify_pack(dataset)
    payload = torch.load(source, map_location='cpu', weights_only=True)
    config = payload['config']
    assert payload['iteration']==2000 and config['value_hidden_width']==128
    assert config['batch_size']==32 and config['epochs']==1 and config['learning_rate']==3e-5
    options = reward_options(config)
    if args.resume:
        manifest = json.loads((output/'manifest.json').read_text(encoding='utf8'))
        assert manifest['dataset_sha256']==sha(dataset/'manifest.json')
        assert manifest['rounds']==args.rounds and manifest['seed_base']==args.seed_base
        assert manifest['workers']==args.workers
        assert manifest['code_sha256']==code_hashes()
        checkpoint = output/'latest.pt'
    else:
        output.mkdir(parents=True, exist_ok=False)
        manifest = dict(parent_iteration=2000, checkpoint=str(source), checkpoint_sha256=SOURCE_SHA,
            dataset=str(dataset), dataset_sha256=sha(dataset/'manifest.json'),
            rounds=args.rounds, seed_base=args.seed_base, workers=args.workers,
            quotas=QUOTAS, per_game_cap=PER_GAME_CAP, device=torch.cuda.get_device_name(0),
            code_sha256=code_hashes(), reward_options=options,
            training_scope='15-case pilot, two parent games; no held-out curriculum claims',
            independent_parents=data['independent_parent_games'],
            policy_seeds='seed_base + curriculum_round * 1000 + game_index (0..63)',
            startup_time=time.time(), evaluation_every=500 if args.evaluations else None,
            control_checkpoint=str(args.control_checkpoint) if args.control_checkpoint else None)
        write_json(output/'manifest.json', manifest)
        checkpoint = source
    model,tensorizer,optimizer,_,saved_config = load_checkpoint(checkpoint, learning_rate=3e-5,device='cuda')
    current = saved_config.get('curriculum_round', 0)
    if args.resume:
        assert saved_config['curriculum_dataset_sha256']==manifest['dataset_sha256']
    checkpoint_config = dict(config, training_stage='trusted_curriculum_pilot',parent_iteration=2000,
                             curriculum_dataset_sha256=manifest['dataset_sha256'])
    # Crash after a saved round but before evaluation: run the pending evaluation.
    if args.evaluations and current and current%500==0:
        evaluate_job(checkpoint,source,output/f'eval-round-{current}-vs-start.json',9930000)
        model,tensorizer,optimizer,_,_=load_checkpoint(checkpoint,learning_rate=3e-5,device='cuda')
    while current < args.rounds:
        if shutil.disk_usage(output).free < 3*1024**3:
            raise RuntimeError('less than 3 GiB free; refusing to lose checkpoints')
        number = current+1
        write_json(output/'status.json',dict(stage='collecting',round=number,pid=os.getpid(),time=time.time()))
        started = synchronized_time('cuda')
        samples,reports = gather(checkpoint,dataset,data,output,options,number,args.seed_base,args.workers)
        collected = synchronized_time('cuda')
        assert len(samples)==2048
        update = ppo_update(model,tensorizer,optimizer,samples,batch_size=32,epochs=1)
        updated = synchronized_time('cuda')
        assert update['updates']==64 and all(math.isfinite(x) for x in update.values())
        row = dict(curriculum_round=number,used_decisions=2048,used_decisions_total=number*2048,
            minibatch_updates_total=number*64,games=reports,update=update,
            timing=dict(collection_seconds=collected-started,update_seconds=updated-collected),
            sampled_decisions=sum(r['all_decisions'] for r in reports),
            cuda_peak_allocated_bytes=torch.cuda.max_memory_allocated())
        checkpoint_config['curriculum_round']=number
        checkpoint = output/'latest.pt'
        write_json(output/f'round-{number:04}.json',row)
        save_checkpoint(checkpoint,model,optimizer,tensorizer,iteration=2000,
                        config=checkpoint_config,model_config=payload['model_config'])
        if number%100==0 or number==args.rounds:
            shutil.copyfile(checkpoint,output/f'checkpoint-round-{number}.pt')
        print('ROUND',number,'games',len(reports),'collect',round(collected-started,2),
              'update',round(updated-collected,2),'used',2048,flush=True)
        current=number
        if args.evaluations and number%500==0:
            write_json(output/'status.json',dict(stage='evaluation',round=number,pid=os.getpid(),time=time.time()))
            evaluate_job(checkpoint,source,output/f'eval-round-{number}-vs-start.json',9930000)
            # load_checkpoint inside the evaluator resets the global RNG; reload
            # the training snapshot so evaluation cannot change PPO permutations.
            model,tensorizer,optimizer,_,_=load_checkpoint(checkpoint,learning_rate=3e-5,device='cuda')
    if args.evaluations and args.control_checkpoint:
        evaluate_job(args.control_checkpoint,source,output/'eval-control2500-vs-start.json',9930000)
        evaluate_job(checkpoint,args.control_checkpoint,output/f'eval-round-{current}-vs-control2500.json',9930000)
    assert sha(source)==SOURCE_SHA
    write_json(output/'status.json',dict(stage='complete',round=current,pid=os.getpid(),time=time.time()))


def code_hashes():
    root=Path(__file__).resolve().parents[1]
    paths=[*sorted((root/'src').rglob('*.py')),Path(__file__),
           root/'scripts/build_trusted_curriculum_pack.py',root/'scripts/evaluate_lite.py']
    return {p.relative_to(root).as_posix():sha(p) for p in paths}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',type=Path,required=True)
    parser.add_argument('--checkpoint',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--rounds',type=int,default=1000)
    parser.add_argument('--workers',type=int,default=8)
    parser.add_argument('--seed-base',type=int,default=12000000)
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--evaluations',action='store_true')
    parser.add_argument('--control-checkpoint',type=Path)
    train(parser.parse_args())
