"""Action-space sampling must count legal choices without changing their meaning."""

from scripts.measure_action_space import _distribution, _index_signature, measure_action_space


def test_distribution_uses_nearest_rank_and_handles_empty():
    assert _distribution([]) == {"decisions": 0}
    assert _distribution([1, 2, 3, 4])["p95"] == 4
    assert _distribution([1, 2, 3, 4])["p50"] == 2


def test_index_signature_keeps_choice_but_omits_row_contents():
    action = {"kind": "take_card", "params": {
        "slot": 2, "use_gutenberg": False,
        "row_card": {"card_id": "iron", "age": 1, "kind": "technology"}}}
    signature = _index_signature(action)
    action["params"]["row_card"]["card_id"] = "coal"
    assert _index_signature(action) == signature
    action["params"]["slot"] = 3
    assert _index_signature(action) != signature


def test_index_signature_normalizes_civil_copy_number():
    action = {"kind": "play_leader", "params": {"leader_id": "civil-1-caesar-0"}}
    signature = _index_signature(action)
    action["params"]["leader_id"] = "civil-1-caesar-2"
    assert _index_signature(action) == signature


def test_sampled_games_count_every_decision_and_candidate():
    report = measure_action_space((2,), (0,))
    result = report["players"]["2"]
    assert result["games"] == 2
    assert result["overall"]["decisions"] > 0
    assert result["total_candidate_occurrences"] >= result["overall"]["decisions"]
    assert result["distinct_index_signatures"] <= result["distinct_encoded_signatures"]
    assert result["max_decision"]["candidates"] == result["overall"]["max"]
