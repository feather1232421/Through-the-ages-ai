"""Run the public A opening and show the first ordinary civil-action state."""

import json
import sys

from tta.engine.actions import TakeCard
from tta.engine.game import TTAGame


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    game = TTAGame(2, seed=7)
    while game.phase == "opening":
        player = game.current_player
        actions = game.legal_actions(player)
        action = next((a for a in actions if isinstance(a, TakeCard)), actions[-1])
        game.apply(player, action)
        print(f"Player {player}: {action}")
    print(json.dumps(game.observation(0), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
