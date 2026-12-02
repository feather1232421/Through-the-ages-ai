"""Real seat-scoped decisions can reach the optional Transformer safely."""

from copy import deepcopy
import json

import pytest

torch = pytest.importorskip("torch")

from tta.ai.tensorization import (DecisionTensorizer, encode_decision,
                                  sample_action, select_action)
from tta.ai.transformer import ActionConditionedTransformer
from tta.agents.transformer_agent import TransformerAgent
from tta.agents.random_agent import RandomAgent
from tta.engine.game import TTAGame
from tta.match import TTAMatch


@pytest.mark.parametrize("player_count", (2, 3, 4))
def test_real_decision_round_trip(player_count):
    game = TTAGame(player_count, seed=7)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    tensorizer = DecisionTensorizer([decision])
    inputs = tensorizer.transform([decision])
    network = ActionConditionedTransformer(
        **tensorizer.model_kwargs, width=32, heads=4, layers=1,
    ).eval()
    logits, values = network(inputs)
    assert logits.shape == (1, len(decision.actions))
    assert values.shape == (1,)
    assert torch.isfinite(logits).all()
    chosen = select_action(logits[0], decision)
    assert chosen is decision.actions[int(logits[0].argmax())]
    game.apply(player_id, chosen)


@pytest.mark.parametrize("player_count", (2, 3, 4))
def test_transformer_agent_plays_a_legal_match_step(player_count):
    game = TTAGame(player_count, seed=7)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    tensorizer = DecisionTensorizer([decision])
    model = ActionConditionedTransformer(
        **tensorizer.model_kwargs, width=32, heads=4, layers=1,
    )
    agents = [RandomAgent(seed=index) for index in range(player_count)]
    agents[player_id] = TransformerAgent(player_id, tensorizer, model, seed=3)
    match = TTAMatch(game, agents)
    match.step(player_id)
    assert len(game.action_history) == 1


def test_batch_only_pads_to_its_largest_decision():
    decisions = []
    for player_count in (2, 3, 4):
        game = TTAGame(player_count, seed=player_count)
        player_id = game.decision_player_ids()[0]
        decisions.append(encode_decision(game.observation(player_id), player_id,
                                         game.legal_actions(player_id)))
    tensorizer = DecisionTensorizer(decisions)
    inputs = tensorizer.transform(decisions)
    assert inputs.action_mask.shape == (3, max(len(d.actions) for d in decisions))
    for index, decision in enumerate(decisions):
        assert inputs.action_mask[index].sum() == len(decision.actions)
    network = ActionConditionedTransformer(
        **tensorizer.model_kwargs, width=32, heads=4, layers=1,
    ).eval()
    logits, _ = network(inputs)
    assert torch.isneginf(logits[~inputs.action_mask]).all()


@pytest.mark.parametrize("numeric_mode", ("raw", "signed_log1p_v1"))
def test_cached_decision_collation_matches_direct_tensorization(numeric_mode):
    decisions = []
    for player_count in (2, 3, 4):
        game = TTAGame(player_count, seed=player_count)
        seat = game.decision_player_ids()[0]
        decisions.append(encode_decision(game.observation(seat), seat,
                                         game.legal_actions(seat)))
    tensorizer = DecisionTensorizer(decisions, numeric_mode=numeric_mode)
    expected = tensorizer.transform(decisions)
    cached = [tensorizer.transform([decision]) for decision in decisions]
    actual = tensorizer.collate_prepared(cached)
    for name, tensor in vars(expected).items():
        assert torch.equal(tensor, getattr(actual, name)), name
    moved = tensorizer.move_inputs(cached[0], device="cpu")
    for name, tensor in vars(cached[0]).items():
        assert torch.equal(tensor, getattr(moved, name)), name


def test_hidden_opponent_hand_and_log_do_not_enter_tensor():
    game = TTAGame(3, seed=11)
    player_id = game.decision_player_ids()[0]
    observation = game.observation(player_id)
    actions = game.legal_actions(player_id)
    baseline = encode_decision(observation, player_id, actions)
    changed = deepcopy(observation)
    opponent = next(player for player in changed["players"]
                    if player["player_id"] != player_id)
    opponent["military_hand"] = [{"id": "secret", "age": 3,
                                  "kind": "war", "instance_id": "secret-instance"}]
    changed["action_log"] = [{"secret": "future deck"}]
    alternate = encode_decision(changed, player_id, actions)
    tensorizer = DecisionTensorizer([baseline])
    first = tensorizer.transform([baseline])
    second = tensorizer.transform([alternate])
    for field in first.__dataclass_fields__:
        assert torch.equal(getattr(first, field), getattr(second, field))


def test_unseen_feature_is_not_silently_discarded():
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    tensorizer = DecisionTensorizer([decision])
    decision.state["unexpected"] = "new feature"
    with pytest.raises(KeyError, match="unseen state field"):
        tensorizer.transform([decision])


def test_late_leader_ability_costs_use_known_fields():
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    tensorizer = DecisionTensorizer([decision])
    decision.state["players"]["players"][0]["leader_ability_costs"] = {
        "warriors": {"food": 2, "ore": 1},
    }
    inputs = tensorizer.transform([decision])
    assert inputs.state_mask.any()


def test_current_civil_deck_is_an_unordered_card_count_map():
    game = TTAGame(2, seed=17)
    seat = game.decision_player_ids()[0]
    legal = game.legal_actions(seat)
    decision = encode_decision(game.observation(seat), seat, legal)
    tensorizer = DecisionTensorizer([decision])
    inputs = tensorizer.transform([decision])
    field = tensorizer.state_fields["public/remaining_civil_cards/entry"]
    selected = inputs.state_type[0] == field
    expected = game.observation(seat)["remaining_civil_cards"]
    assert selected.sum().item() == len(expected)
    for card, count in expected.items():
        mask = selected & (inputs.state_card[0] == tensorizer.categories[card])
        assert inputs.state_numeric[0, mask, 0].tolist() == [count]
    game.public_board.civil_deck.reverse()
    reordered = encode_decision(game.observation(seat), seat, legal)
    assert decision.state == reordered.state
    # Keep both the total and all non-deck observations identical.
    changed_view = game.observation(seat)
    changed_counts = changed_view["remaining_civil_cards"]
    first, second = list(changed_counts)[:2]
    changed_counts[second] += changed_counts.pop(first)
    changed = encode_decision(changed_view, seat, legal)
    assert not torch.equal(inputs.state_card, tensorizer.transform([changed]).state_card)
    vocabulary = tensorizer.vocabulary()
    fields = sorted(vocabulary["state_fields"].keys() - {"public/remaining_civil_cards/entry"})
    vocabulary["state_fields"] = {key: i for i, key in enumerate(fields, 1)}
    legacy = DecisionTensorizer.from_vocabulary(vocabulary)
    old_input, changed_input = (legacy.transform([d]) for d in (decision, changed))
    assert all(torch.equal(value, getattr(changed_input, key)) for key, value in vars(old_input).items())
    game.public_board.civil_deck.clear()
    empty = encode_decision(game.observation(seat), seat, legal)
    assert not (tensorizer.transform([empty]).state_type == field).any()


def test_late_gutenberg_costs_use_known_dynamic_map_field():
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    tensorizer = DecisionTensorizer([decision])
    decision.state["players"]["players"][0]["gutenberg_research_costs"] = {
        "warriors": 1,
    }
    inputs = tensorizer.transform([decision])
    field = tensorizer.state_fields["players/players/*/gutenberg_research_costs/entry"]
    category = tensorizer.categories["warriors"]
    matching = ((inputs.state_type[0] == field) & (inputs.state_card[0] == category))
    assert matching.sum() == 1
    assert inputs.state_numeric[0, matching, 0].item() == 1


def test_rule_options_and_pact_paths_are_preseeded():
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    tensorizer = DecisionTensorizer([decision])
    assert {"saladin_choice", "strength", "civil_actions", "gain_goods",
            "culture", "military"} <= tensorizer.categories.keys()
    assert "public/active_pacts/*/exchange_used_offsets/*" in tensorizer.state_fields


def test_fitting_rejects_unreviewed_category():
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    decision.state["players"]["players"][0]["status"]["saladin_bonus"] = "invented_bonus"
    with pytest.raises(KeyError, match="unreviewed state category"):
        DecisionTensorizer([decision])


def test_nested_leader_ability_costs_keep_card_and_resource_pairing():
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    costs = decision.state["players"]["players"][0]["leader_ability_costs"]
    costs.update({"warriors": {"food": 2, "ore": 1},
                  "swordsmen": {"food": 1, "ore": 2}})
    tensorizer = DecisionTensorizer([decision])
    inputs = tensorizer.transform([decision])
    assert inputs.state_mask.sum() > 0
    assert "players/players/*/leader_ability_costs/food" in tensorizer.state_fields
    assert "players/players/*/leader_ability_costs/ore" in tensorizer.state_fields
    food_field = tensorizer.state_fields["players/players/*/leader_ability_costs/food"]
    warriors = tensorizer.categories["warriors"]
    matching = ((inputs.state_type[0] == food_field)
                & (inputs.state_card[0] == warriors))
    assert matching.sum() == 1
    assert inputs.state_numeric[0, matching, 0].item() == 2


def test_action_index_mapping_rejects_wrong_logit_count():
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    with pytest.raises(ValueError, match="logit count"):
        select_action(torch.zeros(len(decision.actions) + 1), decision)


def test_sample_and_one_optimizer_step_on_real_decision():
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    tensorizer = DecisionTensorizer([decision])
    network = ActionConditionedTransformer(
        **tensorizer.model_kwargs, width=32, heads=4, layers=1,
    )
    optimizer = torch.optim.Adam(network.parameters(), lr=0.001)
    logits, values = network(tensorizer.transform([decision]))
    action, index, log_probability = sample_action(
        logits[0], decision, generator=torch.Generator().manual_seed(7),
    )
    assert action is decision.actions[index]
    assert torch.isfinite(log_probability)
    before = network.action_head[0].weight.detach().clone()
    loss = -log_probability + (values[0] - 1).square()
    optimizer.zero_grad()
    loss.backward()
    optimizer.step()
    assert not torch.equal(before, network.action_head[0].weight)
    game.apply(player_id, action)


def test_vocabulary_json_round_trip_and_all_action_kinds():
    game = TTAGame(2, seed=0)
    player_id = game.decision_player_ids()[0]
    decision = encode_decision(game.observation(player_id), player_id,
                               game.legal_actions(player_id))
    tensorizer = DecisionTensorizer([decision])
    restored = DecisionTensorizer.from_vocabulary(
        json.loads(json.dumps(tensorizer.vocabulary())),
    )
    assert restored.model_kwargs == tensorizer.model_kwargs
    assert len(restored.kinds) == 60
    assert "use_hammurabi" in restored.detail_fields
    original = tensorizer.transform([decision])
    reproduced = restored.transform([decision])
    for field in original.__dataclass_fields__:
        assert torch.equal(getattr(original, field), getattr(reproduced, field))
    unseen_game = TTAGame(2, seed=1)
    unseen_player = unseen_game.decision_player_ids()[0]
    unseen_decision = encode_decision(unseen_game.observation(unseen_player),
                                      unseen_player, unseen_game.legal_actions(unseen_player))
    assert restored.transform([unseen_decision]).action_mask.sum() == len(unseen_decision.actions)


def test_random_response_decision_can_be_tensorized():
    game = TTAGame(3, seed=0)
    agents = [RandomAgent(index) for index in range(3)]
    for _ in range(1000):
        player_id = game.decision_player_ids()[0]
        actions = game.legal_actions(player_id)
        if game.phase in {"pact_response", "aggression_defense", "event_choice"}:
            decision = encode_decision(game.observation(player_id), player_id, actions)
            tensorizer = DecisionTensorizer([decision])
            inputs = tensorizer.transform([decision])
            network = ActionConditionedTransformer(
                **tensorizer.model_kwargs, width=32, heads=4, layers=1,
            ).eval()
            logits, _ = network(inputs)
            game.apply(player_id, select_action(logits[0], decision))
            return
        game.apply(player_id, agents[player_id].decide({}, actions))
    pytest.fail("Random game did not reach a response phase")
