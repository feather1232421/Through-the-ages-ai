"""Public action log uses printed Chinese names and the right building type."""

import pytest

from tta.engine.actions import Destroy, EndTurn, SkipPoliticalAction
from tta.engine.game import TTAGame


@pytest.mark.parametrize("technology_id, expected", [
    ("agriculture", "拆除农场：农业"),
    ("bronze", "拆除矿山：铜矿"),
    ("philosophy", "拆除城市建筑：哲学"),
])
def test_destroy_log_classifies_starting_technology(technology_id, expected):
    game = TTAGame(2, seed=41)
    while game.phase == "opening":
        game.apply(game.current_player, EndTurn())
    game.apply(game.current_player, SkipPoliticalAction())

    action = Destroy(technology_id)
    assert action in game.legal_actions(game.current_player)
    game.apply(game.current_player, action)

    assert game.observation(0)["action_log"][-1]["label"] == expected
