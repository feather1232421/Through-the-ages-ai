"""Helpers for tests focused on civil turns rather than political decisions."""

from tta.engine.actions import EndTurn, SkipPoliticalAction
from tta.engine.game import TTAGame


def finish_turn(game: TTAGame, player_id: int) -> None:
    enter_action_phase(game)
    while game.phase == "military_discard":
        game.apply(game.current_player, game.legal_actions(game.current_player)[0])
    game.apply(player_id, EndTurn())
    while game.phase == "military_discard":
        game.apply(game.current_player, game.legal_actions(game.current_player)[0])
    enter_action_phase(game)


def enter_action_phase(game: TTAGame) -> None:
    if game.phase == "political_action":
        game.apply(game.current_player, SkipPoliticalAction())
