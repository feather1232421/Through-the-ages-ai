"""Offline income-reward probes, separate from engine-rule tests."""

import pytest

pytest.importorskip("torch")

from scripts.diagnose_income_rewards import audit_game, diagnose_income
from tta.ai.income_reward import (income_reward, income_reward_v2,
                                  income_v3_progress_event, income_v4_government_reward,
                                  income_v4_population_reward, income_v4_turn_penalties,
                                  income_v5_civil_capacity_reward,
                                  opening_bronze_reward)
from tta.ai.war_reward import resolved_war_culture_reward
from tta.ai.lite_train import (create_model, create_tensorizer, early_destroy_reward,
                               play_selfplay)
from tta.engine.actions import (Build, ChangeGovernment, DevelopTechnology, Destroy, EndTurn,
                                IncreasePopulation, PlayPopulationActionCard,
                                PlayTechnologyActionCard, SkipPoliticalAction,
                                TakeCard)
from tta.engine.game import TTAGame
from tta.engine.player_board import PlayerBoard, TechnologyState
from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID


def test_random_income_counts_realized_ordinary_turns_only():
    run = audit_game(0, source="random")
    assert len(run["turns"]) == 40
    assert run["totals"] == [
        {"food": 1, "ore": 9, "science": 1},
        {"food": 52, "ore": 8, "science": 3},
    ]
    assert run["excluded_event_credits"] == {"food": 0, "ore": 0}


def test_event_production_is_reported_separately_from_ordinary_turns():
    run = audit_game(2, source="random")
    assert run["excluded_event_credits"]["ore"] == 5
    assert run["totals"][0]["ore"] == 82
    assert run["totals"][1]["ore"] == 38


def test_income_scale_probe_does_not_train_or_rewrite_rewards():
    report = diagnose_income((0,), (), unit_scales=(.001,))
    assert report["runs"][0]["equal_unit_scale_probe"]["0.001"] == [.011, .063]
    assert report["runs"][0]["income_v1_scale_probe"]["0.001"] != [.011, .063]
    assert report["limitations"][-1] == "No PPO update or model input uses this report"
    with pytest.raises(ValueError, match="distinct"):
        diagnose_income((0, 0), ())


def test_income_reward_has_coarse_age_weights():
    income = {"food": 2, "ore": 2, "science": 2}
    assert [income_reward(income, age=age) for age in range(5)] == pytest.approx(
        [.0075, .0075, .008, .006, .0035])
    with pytest.raises(ValueError, match="valid"):
        income_reward(income, age=5)


def test_income_v2_weights_and_age_iii_deck_midpoint():
    income = {"food": 2, "ore": 2, "science": 2}
    assert [income_reward_v2(income, age=age) for age in (0, 1, 2, 4)] == pytest.approx(
        [.0075, .0075, .0085, .0035])
    assert income_reward_v2(income, age=3, age_iii_deck_remaining=23,
                            age_iii_deck_total=44) == pytest.approx(.007)
    assert income_reward_v2(income, age=3, age_iii_deck_remaining=22,
                            age_iii_deck_total=44) == pytest.approx(.005)
    with pytest.raises(ValueError, match="deck progress"):
        income_reward_v2(income, age=3)


def test_ore_weight_schedule_covers_all_four_stages():
    income = {"food": 0, "ore": 2, "science": 0}
    options = {"age_iii_deck_total": 44, "ore_weights": (1., 1.25, 1., .3)}
    assert income_reward_v2(income, age=0, **options) == pytest.approx(.002)
    assert income_reward_v2(income, age=1, **options) == pytest.approx(.002)
    assert income_reward_v2(income, age=2, **options) == pytest.approx(.0025)
    assert income_reward_v2(income, age=3, age_iii_deck_remaining=23,
                            **options) == pytest.approx(.002)
    assert income_reward_v2(income, age=3, age_iii_deck_remaining=22,
                            **options) == pytest.approx(.0006)
    assert income_reward_v2(income, age=4, **options) == pytest.approx(.0006)
    with pytest.raises(ValueError, match="ore weights"):
        income_reward_v2(income, age=4, ore_weights=(1., 1.25, 1., -.1))


def test_food_weight_schedule_splits_age_iii_and_preserves_old_default():
    income = {"food": 2, "ore": 0, "science": 0}
    options = {"age_iii_deck_total": 44, "food_weights": (.8, 1.3, 1., .5)}
    assert income_reward_v2(income, age=0, **options) == pytest.approx(.0016)
    assert income_reward_v2(income, age=1, **options) == pytest.approx(.0016)
    assert income_reward_v2(income, age=2, **options) == pytest.approx(.0026)
    assert income_reward_v2(income, age=3, age_iii_deck_remaining=23,
                            **options) == pytest.approx(.002)
    assert income_reward_v2(income, age=3, age_iii_deck_remaining=22,
                            **options) == pytest.approx(.001)
    assert income_reward_v2(income, age=4, **options) == pytest.approx(.001)
    assert income_reward_v2(income, age=3, age_iii_deck_remaining=22,
                            age_iii_deck_total=44) == pytest.approx(.0015)
    with pytest.raises(ValueError, match="food weights"):
        income_reward_v2(income, age=4, food_weights=(.8, 1.3, 1., -.1))


def test_income_v3_rewards_only_first_farm_or_mine_progress_and_attenuates_age_iii():
    rewarded = set()
    take = income_v3_progress_event(TakeCard(0), taken_card_id="iron",
                                    rewarded=rewarded, income_scale=.001)
    assert take[:2] == ("take", "iron")
    assert take[2] == pytest.approx(.0005)
    rewarded.add(take[:2])
    assert income_v3_progress_event(TakeCard(0), taken_card_id="iron",
                                    rewarded=rewarded, income_scale=.001) is None
    develop = income_v3_progress_event(DevelopTechnology("iron"), taken_card_id=None,
                                       rewarded=rewarded, income_scale=.001)
    assert develop[:2] == ("develop", "iron")
    assert develop[2] == pytest.approx(.0015)
    rewarded.add(develop[:2])
    assert income_v3_progress_event(DevelopTechnology("iron"), taken_card_id=None,
                                    rewarded=rewarded, income_scale=.001) is None
    assert income_v3_progress_event(
        PlayTechnologyActionCard("breakthrough", "coal", 0, 0),
        taken_card_id=None, rewarded=rewarded, income_scale=.001)[2] == pytest.approx(.0015)
    assert income_v3_progress_event(TakeCard(0), taken_card_id="oil",
                                    rewarded=rewarded, income_scale=.001)[2] == pytest.approx(.00015)
    assert income_v3_progress_event(DevelopTechnology("oil"), taken_card_id=None,
                                    rewarded=rewarded, income_scale=.001)[2] == pytest.approx(.00045)
    assert income_v3_progress_event(TakeCard(0), taken_card_id="printing_press",
                                    rewarded=rewarded, income_scale=.001) is None
    assert income_v3_progress_event(EndTurn(), taken_card_id=None,
                                    rewarded=rewarded, income_scale=.001) is None


def test_income_v4_turn_penalties_apply_only_at_civil_end():
    state = {"available_civil_actions": 2, "corruption": 4,
             "faces_uprising": False}
    scales = {"unused_civil_scale": .001, "corruption_scale": .001,
              "uprising_scale": .02}
    assert income_v4_turn_penalties(EndTurn(), phase="civil_action",
                                    player=state, **scales) == {
        "unused_civil": -.002, "corruption": -.004,
        "uprising": 0., "discontent": 0.}
    assert all(amount == 0 for amount in income_v4_turn_penalties(
        EndTurn(), phase="age_a", player=state, **scales).values())
    assert all(amount == 0 for amount in income_v4_turn_penalties(
        TakeCard(0), phase="civil_action", player=state, **scales).values())
    uprising = income_v4_turn_penalties(EndTurn(), phase="civil_action",
        player={**state, "faces_uprising": True}, **scales)
    assert uprising == {"unused_civil": -.002, "corruption": 0.,
                        "uprising": -.02, "discontent": 0.}
    with pytest.raises(ValueError, match="nonnegative"):
        income_v4_turn_penalties(EndTurn(), phase="civil_action", player=state,
                                 **{**scales, "uprising_scale": -.01})


def test_income_v5_discontent_penalty_only_in_middle_ages_without_uprising():
    state = {"available_civil_actions": 0, "corruption": 0,
             "discontent_workers": 2, "faces_uprising": False}
    scales = {"unused_civil_scale": 0., "corruption_scale": .001,
              "uprising_scale": .02, "discontent_scale": .002}
    for age in (0, 1, 4):
        assert income_v4_turn_penalties(EndTurn(), phase="civil_action",
                                        player=state, age=age, **scales)["discontent"] == 0.
    for age in (2, 3):
        penalties = income_v4_turn_penalties(EndTurn(), phase="civil_action",
                                             player=state, age=age, **scales)
        assert penalties["discontent"] == pytest.approx(-.004)
        assert penalties["uprising"] == 0.
    uprising = income_v4_turn_penalties(EndTurn(), phase="civil_action",
        player={**state, "faces_uprising": True}, age=2, **scales)
    assert uprising["discontent"] == 0.
    assert uprising["uprising"] == pytest.approx(-.02)


def test_income_v4_government_bonus_tracks_gained_white_actions():
    assert income_v4_government_reward(ChangeGovernment("republic"),
        before_civil_actions=4, after_civil_actions=6, scale=.005) == pytest.approx(.01)
    assert income_v4_government_reward(ChangeGovernment("republic"),
        before_civil_actions=4, after_civil_actions=4, scale=.005) == 0
    assert income_v4_government_reward(DevelopTechnology("iron"),
        before_civil_actions=4, after_civil_actions=5, scale=.005) == 0
    with pytest.raises(ValueError, match="nonnegative"):
        income_v4_government_reward(ChangeGovernment("republic"),
            before_civil_actions=4, after_civil_actions=5, scale=-.001)


def test_income_v4_population_bonus_counts_deliberate_actions():
    assert income_v4_population_reward(IncreasePopulation(None), scale=.002) == .002
    assert income_v4_population_reward(
        PlayPopulationActionCard("immigration", 0, None, None), scale=.002) == .002
    assert income_v4_population_reward(EndTurn(), scale=.002) == 0


def test_income_v5_rewards_first_white_capacity_from_every_source_up_to_six():
    boards = [PlayerBoard.initial(seat, turn_order=seat) for seat in range(4)]
    boards[0].government = CIVIL_TECHNOLOGIES_BY_ID["republic"]
    boards[1].technologies["code_of_laws"] = TechnologyState(
        CIVIL_TECHNOLOGIES_BY_ID["code_of_laws"])
    boards[2].completed_wonders.append("pyramids-test")
    boards[2].wonder_card_ids["pyramids-test"] = "pyramids"
    boards[3].colonies.append("autonomous-test")
    boards[3].colony_card_ids["autonomous-test"] = "autonomous_territory"
    assert [board.base_civil_actions for board in boards] == [7, 5, 5, 5]
    assert [income_v5_civil_capacity_reward(4, board.base_civil_actions,
                                            scale=.005)[0] for board in boards] == [
        .01, .005, .005, .005]
    reward, high = income_v5_civil_capacity_reward(6, 5, scale=.005)
    assert (reward, high) == (0., 6)
    assert income_v5_civil_capacity_reward(high, 6, scale=.005) == (0., 6)
    assert income_v5_civil_capacity_reward(7, 8, scale=.005) == (0., 8)


def test_income_v5_selfplay_records_civil_capacity_without_government_bonus():
    torch = pytest.importorskip("torch")
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    _, report = play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                              reward_mode="income_v5",
                              food_weights=(.8, 1.3, 1., .5),
                              ore_weights=(1., 1.25, 1., .3))
    income = report["income_reward"]
    assert income["civil_capacity_cap"] == 6
    assert "government_bonus_totals" not in income
    assert [sum(row.values()) for row in income["civil_capacity_bonus_sources"]] == pytest.approx(
        income["civil_capacity_bonus_totals"])
    assert all(total <= .01 for total in income["civil_capacity_bonus_totals"])
    assert income["full_episode_rewards"] == pytest.approx([
        report["rewards"][seat] + income["income_reward_totals"][seat]
        + sum(income["progress_reward_totals"][seat].values())
        + sum(income["turn_penalty_totals"][seat].values())
        + income["civil_capacity_bonus_totals"][seat]
        + income["population_bonus_totals"][seat]
        for seat in range(2)])


def test_income_v4_selfplay_reports_penalties_separately():
    torch = pytest.importorskip("torch")
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    _, report = play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                              reward_mode="income_v4")
    income = report["income_reward"]
    assert any(row["unused_civil"] < 0 for row in income["turn_penalty_totals"])
    assert income["full_episode_rewards"] == pytest.approx([
        report["rewards"][seat] + income["income_reward_totals"][seat]
        + sum(income["progress_reward_totals"][seat].values())
        + sum(income["turn_penalty_totals"][seat].values())
        + income["government_bonus_totals"][seat]
        + income["population_bonus_totals"][seat]
        for seat in range(2)])


def test_income_v3_selfplay_accounts_for_progress_without_changing_income_reward():
    torch = pytest.importorskip("torch")
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    _, report = play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                              reward_mode="income_v3")
    income = report["income_reward"]
    assert income["full_episode_rewards"] == pytest.approx([
        report["rewards"][seat] + income["income_reward_totals"][seat]
        + sum(income["progress_reward_totals"][seat].values())
        for seat in range(2)])
    assert all(income["progress_reward_totals"][seat][stage] >= 0
               for seat in range(2) for stage in ("take", "develop"))


def test_opening_bronze_bonus_applies_on_any_action_of_first_age_i_turn_once():
    game = TTAGame(2, seed=0)
    for _ in range(2):
        game.apply(game.decision_player_ids()[0], EndTurn())
    assert game.current_age == 1
    actor = game.decision_player_ids()[0]
    game.apply(actor, SkipPoliticalAction())
    take = next(action for action in game.legal_actions(actor)
                if isinstance(action, TakeCard))
    game.apply(actor, take)
    bronze = next(action for action in game.legal_actions(actor)
                  if isinstance(action, Build) and action.technology_id == "bronze")
    kwargs = {"age": game.current_age, "phase": game.phase,
              "first_age_i_turn_ended": False, "already_rewarded": False,
              "bonus": .02}
    assert opening_bronze_reward(bronze, **kwargs) == pytest.approx(.02)
    assert opening_bronze_reward(bronze, **{**kwargs, "already_rewarded": True}) == 0
    assert opening_bronze_reward(bronze, **{**kwargs, "first_age_i_turn_ended": True}) == 0
    assert opening_bronze_reward(bronze, **{**kwargs, "age": 0}) == 0
    assert opening_bronze_reward(bronze, **{**kwargs, "phase": "political_action"}) == 0
    assert opening_bronze_reward(EndTurn(), **kwargs) == 0
    assert opening_bronze_reward(
        Build("agriculture", bronze.payment), **kwargs) == 0
    assert .007 < .02 < .5  # A larger nudge than one ordinary late-III income.
    with pytest.raises(ValueError, match="nonnegative"):
        opening_bronze_reward(bronze, **{**kwargs, "bonus": -.01})


def test_income_v3_opening_bronze_bonus_is_reported_separately(monkeypatch):
    import torch
    import tta.ai.lite_train as lite_train

    original_sample_action = lite_train.sample_action

    def prefer_bronze(logits, decision, *, generator):
        for index, action in enumerate(decision.actions):
            if isinstance(action, Build) and action.technology_id == "bronze":
                return action, index, torch.log_softmax(logits, dim=-1)[index]
        return original_sample_action(logits, decision, generator=generator)

    monkeypatch.setattr(lite_train, "sample_action", prefer_bronze)
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    samples, report = play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                                    reward_mode="income_v3", opening_bronze_bonus=.02)
    baseline_samples, _ = play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                                        reward_mode="income_v3")
    income = report["income_reward"]
    assert income["opening_bronze_bonus_counts"] == [1, 1]
    assert income["opening_bronze_bonus_totals"] == pytest.approx([.02, .02])
    assert income["full_episode_rewards"] == pytest.approx([
        report["rewards"][seat] + income["income_reward_totals"][seat]
        + sum(income["progress_reward_totals"][seat].values()) + .02
        for seat in range(2)])
    assert len(samples) == len(baseline_samples)
    first_bronze_by_seat = {}
    for sample, baseline in zip(samples, baseline_samples):
        assert sample.player_id == baseline.player_id
        assert sample.action_index == baseline.action_index
        action = sample.decision.actions[sample.action_index]
        if (isinstance(action, Build) and action.technology_id == "bronze"
                and sample.player_id not in first_bronze_by_seat):
            first_bronze_by_seat[sample.player_id] = sample.reward - baseline.reward
    assert first_bronze_by_seat == pytest.approx({0: .02, 1: .02})
    with pytest.raises(ValueError, match="requires income_v3"):
        play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                      opening_bronze_bonus=.02)


def test_war_reward_uses_only_realized_culture_transfer_once():
    result = {"attacker_id": 1, "winner_id": 0, "loser_id": 1,
              "transfer_kind": "culture", "transfer_amount": 39}
    assert resolved_war_culture_reward({1}, set(), result, player_count=2,
                                       scale=.001) == pytest.approx((.039, -.039))
    assert resolved_war_culture_reward(set(), set(), result, player_count=2,
                                       scale=.001) == (0., 0.)
    assert resolved_war_culture_reward({1}, {1}, result, player_count=2,
                                       scale=.001) == (0., 0.)
    assert resolved_war_culture_reward({1}, set(), {**result, "transfer_kind": "science"},
                                       player_count=2, scale=.001) == (0., 0.)
    with pytest.raises(ValueError, match="valid"):
        resolved_war_culture_reward({1}, set(), result, player_count=2, scale=-.001)


def test_optional_war_reward_keeps_income_training_accounting():
    torch = pytest.importorskip("torch")
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    _, report = play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                              reward_mode="income_v1", war_culture_scale=.001)
    income = report["income_reward"]
    assert income["war_culture_scale"] == .001
    assert sum(income["war_culture_reward_totals"]) == pytest.approx(0.)
    assert income["full_episode_rewards"] == pytest.approx([
        report["rewards"][seat] + income["income_reward_totals"][seat]
        + income["war_culture_reward_totals"][seat] for seat in range(2)])
    with pytest.raises(ValueError, match="war culture reward requires an income reward mode"):
        play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                      war_culture_scale=.001)


def test_early_destroy_penalty_only_applies_to_destroy_in_window():
    assert early_destroy_reward(Destroy("bronze"), action_count=0,
                                penalty=.03, action_limit=60) == pytest.approx(-.03)
    assert early_destroy_reward(Destroy("iron"), action_count=59,
                                penalty=.03, action_limit=60) == pytest.approx(-.03)
    assert early_destroy_reward(Destroy("bronze"), action_count=60,
                                penalty=.03, action_limit=60) == 0
    assert early_destroy_reward(EndTurn(), action_count=0,
                                penalty=.03, action_limit=60) == 0
    assert early_destroy_reward(Destroy("bronze"), action_count=0,
                                penalty=0, action_limit=60) == 0


@pytest.mark.parametrize("reward_mode", ("income_v1", "income_v2"))
def test_income_selfplay_keeps_terminal_reward_and_reports_actual_income(reward_mode):
    torch = pytest.importorskip("torch")
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    samples, report = play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                                    reward_mode=reward_mode)
    income = report["income_reward"]
    assert len(samples) == report["actions"]
    assert all(sample.prepared_inputs is not None for sample in samples)
    assert all(sample.advantage is not None for sample in samples)
    assert income["full_episode_rewards"] == pytest.approx([
        report["rewards"][seat] + income["income_reward_totals"][seat]
        for seat in range(2)])
    assert any(value > 0 for value in income["income_reward_totals"])
    assert "economic_reward" not in report


def test_income_selfplay_reports_early_destroy_penalty_separately():
    torch = pytest.importorskip("torch")
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    _, report = play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                              reward_mode="income_v1", early_destroy_penalty=.03,
                              destroy_penalty_actions=60)
    income = report["income_reward"]
    assert income["early_destroy_penalty"] == .03
    assert income["destroy_penalty_actions"] == 60
    assert income["destroy_penalty_totals"] == pytest.approx(
        [-.03 * count for count in income["penalized_destroys"]])
    assert income["full_episode_rewards"] == pytest.approx([
        report["rewards"][seat] + income["income_reward_totals"][seat]
        + income["destroy_penalty_totals"][seat] for seat in range(2)])
    with pytest.raises(ValueError, match="requires an income reward mode"):
        play_selfplay(model, tensorizer, seed=0, max_actions=3000,
                      early_destroy_penalty=.03)
