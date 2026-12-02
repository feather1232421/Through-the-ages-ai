"""Spending probes are separate from engine rule tests."""

import pytest

torch = pytest.importorskip("torch")

from scripts.diagnose_spending import audit_random


def test_random_spending_probe_counts_only_actual_end_turns():
    run = audit_random(0, max_actions=3000)
    assert run["actions"] > 0
    assert run["end_turns"] == len(run["end_turn_details"])
    assert run["development_chosen"] <= run["development_decisions"]
    assert (run["end_turn_with_ore_at_least_4_and_construction_option"]
            <= run["end_turn_with_construction_option"])
    assert all(entry["ore"] >= 0 and entry["food"] >= 0
               for entry in run["end_turn_details"])
