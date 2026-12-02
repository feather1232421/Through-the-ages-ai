"""MC critic targets must leave the sampled policy's GAE advantages intact."""

import pytest

torch = pytest.importorskip("torch")

from tta.ai.lite_train import create_model, create_tensorizer, economic_targets, play_selfplay


def test_mc_value_target_retains_gae_advantage_and_opponent_rewards():
    args = ([0, 1, 0], [.2, .3, .4], [(1., .5), (2., 3.), (4., 5.)])
    gae_returns, gae_advantages = economic_targets(*args, gae_lambda=.5)
    mc_returns, mc_advantages = economic_targets(*args, gae_lambda=.5, value_target="mc")
    assert gae_returns == pytest.approx([5.2, 8., 4.])
    assert mc_returns == pytest.approx([7., 8., 4.])
    assert mc_advantages == gae_advantages
    assert economic_targets(*args, gae_lambda=1.)[0] == pytest.approx(mc_returns)
    with pytest.raises(ValueError, match="value_target"):
        economic_targets(*args, value_target="unknown")


def test_complete_selfplay_mc_changes_value_targets_only():
    torch.set_num_threads(1)
    torch.manual_seed(21)
    tokenizer = create_tensorizer()
    model = create_model(tokenizer)
    options = dict(seed=11, max_actions=3000, reward_mode="income_v6", gae_lambda=.95)
    gae, old_report = play_selfplay(model, tokenizer, **options)
    mc, new_report = play_selfplay(model, tokenizer, value_target="mc", **options)
    assert new_report["value_target"] == "mc"
    assert old_report["scores"] == new_report["scores"]
    assert len(gae) == len(mc)
    for old, new in zip(gae, mc):
        assert old.action_index == new.action_index
        assert old.old_log_probability == new.old_log_probability
        assert old.old_value == new.old_value
        assert old.advantage == new.advantage
    assert any(abs(a.reward - b.reward) > 1e-4 for a, b in zip(gae, mc))
    first = mc[0]
    assert first.reward == pytest.approx(new_report["income_reward"]["full_episode_rewards"][first.player_id])
