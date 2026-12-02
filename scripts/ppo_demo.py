"""Pack verified decisions once for a portable, low-frequency PPO auxiliary loss."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from random import Random

from scripts.train_review_bc import load_examples, load_human_examples, target_loss
from tta.ai.lite_train import load_checkpoint
from tta.ai.tensorization import EncodedDecision
from tta.engine.actions import action_from_data, action_to_data


def pack(args):
    _, tensorizer, _, _, _ = load_checkpoint(args.checkpoint, learning_rate=3e-5, device='cpu')
    reviews, _ = load_examples(args.verified, args.dataset, tensorizer)
    humans, _ = load_human_examples(args.human, args.curate, tensorizer)
    held_out, _ = load_examples(args.holdout, args.dataset, tensorizer)
    excluded = {ex.key for ex in held_out}
    rows = []
    for ex in reviews + humans:
        if ex.key in excluded:
            raise ValueError(f'training decision overlaps holdout: {ex.case}')
        d = ex.decision
        rows.append(dict(case=ex.case, source=ex.source, targets=sorted(ex.targets),
                         state=d.state, candidates=d.candidates, actions=[action_to_data(a) for a in d.actions]))
    with gzip.open(args.output, 'xt', encoding='utf8') as stream:
        json.dump(rows, stream, separators=(',', ':'))
    print(f'{len(rows)} training decisions, {len(excluded)} held out')


class DemoLoss:
    def __init__(self, path, seed):
        self.seed = seed
        self.groups = defaultdict(lambda: defaultdict(list))
        with gzip.open(path, 'rt', encoding='utf8') as stream:
            for row in json.load(stream):
                decision = EncodedDecision(row['state'], row['candidates'],
                                           tuple(action_from_data(a) for a in row['actions']))
                case = 'all' if row['source'] == 'curate' else row['case']
                self.groups[row['source']][case].append((decision, row['targets']))
        if set(self.groups) != {'human', 'review', 'curate'}:
            raise ValueError('expected human, review and curate samples')

    def __call__(self, model, tensorizer, step, device):
        rng = Random(f'{self.seed}:{step}')
        batch = []
        for source, count in [('human', 4), ('curate', 2), ('review', 2)]:
            groups = self.groups[source]
            for _ in range(count):
                batch.append(rng.choice(groups[rng.choice(sorted(groups))]))
        inputs = tensorizer.transform([d for d, _ in batch], device=device)
        logits, _ = model(inputs)
        return target_loss(logits, [targets for _, targets in batch]).mean()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('checkpoint', 'dataset', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('verified', 'holdout', 'human', 'curate'):
        parser.add_argument('--' + name, type=Path, nargs='+', required=True)
    pack(parser.parse_args())
