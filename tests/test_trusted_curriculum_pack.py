"""Replay/branch invariants for the small human-neighbor curriculum prototype."""
from copy import deepcopy
import json
import hashlib
from pathlib import Path

import pytest

from scripts.build_trusted_curriculum_pack import (RewardContext, build_pack,
    check_roundtrip, detach_future, restore, rows_from_text, settle_probe,
    find_witness, random_completion)
from tta.engine.actions import EndTurn, SkipPoliticalAction, Build, action_from_data
from tta.engine.game import TTAGame


ROOT = Path(__file__).resolve().parents[1]


def civil_game():
    # Restore through the same schema-2 path used by exported curriculum cases.
    game, context = restore(rows_from_text(TTAGame(2, seed=31).to_jsonl()))
    for _ in range(20):
        if game.phase == 'civil_action':
            return game, context
        seat = game.decision_player_ids()[0]
        action = SkipPoliticalAction() if game.phase == 'political_action' else EndTurn()
        assert action in game.legal_actions(seat)
        context.apply(game, seat, action)
    raise AssertionError('did not reach first civil turn')


def test_prefix_context_keeps_first_bronze_and_real_turn_number():
    game, context = civil_game()
    seat = game.current_player
    bronze = next(a for a in game.legal_actions(seat)
                  if isinstance(a, Build) and a.technology_id == 'bronze')
    reward = context.apply(game, seat, bronze)
    assert reward['bronze'] == .03
    assert context.bronze_paid[seat]
    assert context.v6.turn[seat] == 1
    context.apply(game, seat, EndTurn())
    assert context.v6.turn[seat] == 2
    assert context.first_age_i_ended[seat]
    restored, recovered = restore(rows_from_text(check_roundtrip(game, context)))
    assert recovered.export() == context.export()
    actor = game.decision_player_ids()[0]
    action = game.legal_actions(actor)[0]
    assert context.apply(game, actor, action) == recovered.apply(restored, actor, action)
    assert restored.to_record() == game.to_record()


def test_unknown_future_random_results_are_not_exported_or_retained():
    game, _ = civil_game()
    rows = rows_from_text(game.to_jsonl())
    random_row = next((r for r in rows if r['type'] == 'random_results'), None)
    if random_row is None:
        random_row = {'type': 'random_results'}
        rows.insert(1, random_row)
    random_row['event_promotion_9999'] = ['not-a-real-future-card']
    random_row['military_refill_9999'] = ['not-a-real-future-card']
    restored, context = restore(rows)
    assert restored._forced_event_promotions == {}
    assert restored._forced_military_refills == {}
    assert '9999' not in restored.to_jsonl()
    check_roundtrip(restored, context)


def test_settlement_probe_does_not_change_the_live_game():
    game, context = civil_game()
    before = game.to_record()
    state = deepcopy(context.export())
    risk = settle_probe(game, game.current_player)
    assert risk['safe'] and risk['settled']
    assert game.to_record() == before
    assert context.export() == state


def test_illegal_preparation_is_rejected_before_mutation():
    game, context = civil_game()
    before = game.to_record()
    with pytest.raises(ValueError, match='not legal'):
        context.apply(game, 1-game.current_player, EndTurn())
    assert game.to_record() == before
    with pytest.raises(ValueError, match='invalid replay cut'):
        restore(rows_from_text(game.to_jsonl()), 9999)


def test_population_question_rejects_existing_idle_worker():
    game, _ = civil_game()
    assert game.players[game.current_player].worker_pool == 1
    assert find_witness(game, game.current_player, 'population') is None


def test_build_pack_preserves_sources_and_legal_paths(tmp_path):
    sources = [ROOT/'tta/tta-69120.jsonl', ROOT/'tta/tta-87559.jsonl']
    if not all(p.exists() for p in sources):
        pytest.skip('local human replays are not part of every checkout')
    before = [p.read_bytes() for p in sources]
    output = tmp_path/'pack'
    result = build_pack(sources, output)
    data = json.loads((output/'manifest.json').read_text(encoding='utf8'))
    assert result['independent_parent_games'] == 2
    assert [p.read_bytes() for p in sources] == before
    assert {e['family'] for e in data['entries']} == {'population', 'farm', 'mine', 'lab'}
    assert len({e['independent_split_group'] for e in data['entries']}) == 2
    assert not data['training_executed'] and not data['model_evaluation_executed']
    assert not (output/'labels.jsonl').exists()
    for entry in data['entries']:
        assert hashlib.sha256((output/entry['replay']).read_bytes()).hexdigest() == entry['replay_sha256']
        rows = rows_from_text((output/entry['replay']).read_text(encoding='utf8'))
        game, context = restore(rows)
        assert context.export() == json.loads((output/entry['context']).read_text(encoding='utf8'))
        assert game.phase == 'civil_action'
        seat = entry['focal_seat']
        source_rows = rows_from_text(Path(entry['source']).read_text(encoding='utf-8-sig'))
        base, base_context = restore(source_rows, entry['source_cut'])
        for action in entry['preparation']:
            base_context.apply(base, seat, action_from_data(action))
        assert base.to_record() == game.to_record()
        assert base_context.export() == context.export()
        for action in entry['witness']['actions']:
            context.apply(game, seat, action_from_data(action))
        assert settle_probe(game, seat)['safe']
        assert entry['random_smoke']['completed']
    with pytest.raises(FileExistsError):
        build_pack(sources, output)
