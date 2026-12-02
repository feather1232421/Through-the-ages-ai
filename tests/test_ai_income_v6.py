import pytest

from tta.ai.income_v6 import V6Rewards
from tta.cards.civil.age_a import PHILOSOPHY
from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID as cards


def test_v6_milestones_are_independent_by_stage_seat_and_category():
    tracker = V6Rewards([0, 1])
    assert tracker.milestone(0, PHILOSOPHY, "use") == 0
    assert tracker.milestone(0, cards["drama"], "use") == 0
    assert tracker.milestone(0, cards["alchemy"], "take") == .00075
    assert tracker.milestone(0, cards["scientific_method"], "take") == 0
    assert tracker.milestone(0, cards["scientific_method"], "develop") == .0018
    assert tracker.milestone(0, cards["computers"], "use") == .008
    assert tracker.milestone(0, cards["alchemy"], "use") == 0
    assert tracker.milestone(1, cards["alchemy"], "use") == .008
    for stage, full in (("take", .00075), ("develop", .0018), ("use", .008)):
        assert tracker.milestone(0, cards["mechanized_agriculture"], stage) == pytest.approx(full * .3)
    assert tracker.milestone(0, cards["multimedia"], "use") == .005
