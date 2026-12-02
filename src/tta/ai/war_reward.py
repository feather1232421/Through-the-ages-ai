"""Optional reward for realized culture transfers when a war resolves."""

from collections.abc import Mapping, Set
from math import isfinite


def resolved_war_culture_reward(before_wars: Set[int], after_wars: Set[int],
                                result: Mapping | None, *, player_count: int,
                                scale: float) -> tuple[float, ...]:
    if not isfinite(scale) or scale < 0 or player_count < 2:
        raise ValueError("war reward scale and player count must be valid")
    rewards = [0.] * player_count
    if result is None or result.get("transfer_kind") != "culture":
        return tuple(rewards)
    attacker = result["attacker_id"]
    if attacker not in before_wars or attacker in after_wars:
        return tuple(rewards)
    winner = result["winner_id"]
    loser = result["loser_id"]
    amount = result["transfer_amount"]
    if (winner is None or loser is None or winner == loser
            or winner not in range(player_count) or loser not in range(player_count)
            or amount < 0):
        raise ValueError("invalid resolved culture war")
    rewards[winner] = scale * amount
    rewards[loser] = -scale * amount
    return tuple(rewards)
