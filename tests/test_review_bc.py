from collections import Counter
from random import Random

import pytest

torch = pytest.importorskip('torch')

from scripts.train_review_bc import Example, MixedSampler, balanced_epoch, load_human_examples, policy_kl, target_loss


def test_multi_answer_loss_rewards_total_mass_not_one_arbitrary_order():
    logits = torch.tensor([[0., 0., 0., float('-inf')]], requires_grad=True)
    loss = target_loss(logits, [{0, 1}]).mean()
    loss.backward()
    assert logits.grad[0, 0] < 0 and logits.grad[0, 1] < 0
    assert logits.grad[0, 2] > 0 and logits.grad[0, 3] == 0
    # Moving mass within the accepted set should not be penalized.
    a = torch.tensor([[.2, .5, .3]]).log()
    b = torch.tensor([[.6, .1, .3]]).log()
    torch.testing.assert_close(target_loss(a, [{0, 1}]), target_loss(b, [{0, 1}]))
    with pytest.raises(ValueError, match='empty'):
        target_loss(a, [set()])


def test_case_balance_does_not_weight_a_permutation_rich_case_more():
    examples = [Example('short', 's', None, {0})]
    examples += [Example('long', str(i), None, {0, 1}) for i in range(55)]
    chosen = balanced_epoch(examples, 16, Random(1729))
    assert Counter(e.case for e in chosen) == {'short': 16, 'long': 16}
    assert chosen == balanced_epoch(examples, 16, Random(1729))


def test_policy_anchor_handles_variable_legal_action_masks():
    logits = torch.tensor([[1., 2., float('-inf')], [0., 1., 2.]], requires_grad=True)
    mask = torch.tensor([[True, True, False], [True, True, True]])
    reference = torch.log_softmax(logits.detach(), -1)
    penalty = policy_kl(logits, reference, mask)
    torch.testing.assert_close(penalty, torch.zeros(2))
    penalty.sum().backward()
    assert torch.isfinite(logits.grad).all()
    perturbed = logits.detach().clone()
    perturbed[0, 0] += 2
    assert policy_kl(perturbed, reference, mask)[0] > 0


def test_mixed_sampler_keeps_total_budget_and_source_ratio_in_each_batch():
    examples = [Example(f'human-{p}', f'h{p}-{i}', None, {0}, 'human') for p in range(2) for i in range(8)]
    examples += [Example(f'review-{p}', f'r{p}-{i}', None, {0}, 'review') for p in range(6) for i in range(3)]
    examples += [Example('curate', f'c{i}', None, {0}, 'curate') for i in range(10)]
    sampler = MixedSampler(examples, Random(1729))
    rows = sampler.epoch(96, 8)
    assert len(rows) == 96
    for start in range(0, 96, 8):
        assert Counter(e.source for e in rows[start:start+8]) == {'human': 4, 'curate': 2, 'review': 2}
    assert Counter(e.case for e in rows if e.source == 'human') == {'human-0': 24, 'human-1': 24}
    assert set(Counter(e.case for e in rows if e.source == 'review').values()) == {4}
    first_human = [e.key for e in rows if e.source == 'human'][:16]
    assert len(set(first_human)) == 16  # Each game's pool is exhausted before repeats.


def test_complete_replay_labels_exclude_ai_and_deduplicate_legacy_extract(tmp_path):
    import json
    from tta.ai.curation import add_label, save_position
    from tta.ai.lite_train import create_tensorizer
    from tta.engine.actions import EndTurn, SkipPoliticalAction, action_to_data
    from tta.engine.game import TTAGame

    game = TTAGame(2, seed=97)
    dataset = tmp_path/'curate'
    expected = []
    saved = False
    for _ in range(1000):
        if game.phase == 'game_over':
            break
        seat = game.decision_player_ids()[0]
        legal = game.legal_actions(seat)
        action = next((a for a in legal if isinstance(a, (EndTurn, SkipPoliticalAction))), legal[0])
        if seat == 0 and len(legal) > 1:
            expected.append(action_to_data(action))
            if not saved:
                entry = save_position(dataset, game, seed=97, checkpoint='human-replay')
                add_label(dataset, entry, legal.index(action))
                saved = True
        game.apply(seat, action)
    assert game.phase == 'game_over'
    path = tmp_path/'tta-97.jsonl'
    path.write_text(game.to_jsonl()+'\n'+json.dumps({'type':'match_metadata','seat_types':['human','model']})+'\n', encoding='utf8')
    examples, report = load_human_examples([path], [dataset], create_tensorizer())
    full = [r for r in report['provenance'] if r['source'] == 'human']
    assert [r['action'] for r in full] == expected
    assert all(r['human_seat'] == 0 for r in full)
    assert report['duplicate_labels'] == 1 and report['legacy_human_extra'] == 0
    assert all(e.source == 'human' for e in examples)


def test_human_loader_accepts_out_of_order_sealed_event_responses(tmp_path):
    import json
    from tta.ai.lite_train import create_tensorizer
    from tta.cards.military.age_a import AGE_A_EVENTS
    from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
    from tta.cards.models import MilitaryKind
    from tta.engine.actions import EndTurn, PrepareEvent, SkipPoliticalAction
    from tta.engine.game import TTAGame

    event = next(c for c in AGE_A_EVENTS if c.id == 'development_of_markets')
    draw = next(c for c, _ in AGE_I_MILITARY_INVENTORY if c.kind == MilitaryKind.EVENT)
    game = TTAGame(2, seed=63, _preordered=True,
                   age_a_events=(event, *(c for c in AGE_A_EVENTS if c != event)),
                   age_i_military_cards=(draw,)*24)
    for _ in range(2):
        game.apply(game.current_player, EndTurn())
    for _ in range(2):
        seat = game.current_player
        game.apply(seat, SkipPoliticalAction())
        game.apply(seat, EndTurn())
    game.apply(game.current_player, next(a for a in game.legal_actions(game.current_player) if isinstance(a, PrepareEvent)))
    assert game.decision_player_ids() == (0, 1)
    out_of_order_index = len(game.action_history)
    game.apply(1, game.legal_actions(1)[0])
    for _ in range(1000):
        if game.phase == 'game_over':
            break
        seat = game.decision_player_ids()[0]
        legal = game.legal_actions(seat)
        action = next((a for a in legal if isinstance(a, (EndTurn, SkipPoliticalAction))), legal[0])
        game.apply(seat, action)
    assert game.phase == 'game_over'
    path = tmp_path/'tta-63.jsonl'
    path.write_text(game.to_jsonl()+'\n'+json.dumps({'type':'match_metadata','seat_types':['model','human']})+'\n', encoding='utf8')
    _, report = load_human_examples([path], [], create_tensorizer())
    row = next(r for r in report['provenance'] if r['action_index'] == out_of_order_index)
    assert row['human_seat'] == 1 and row['phase'] == 'event_choice'
