"""Uniform random baseline agent."""

from random import Random

from tta.agents.base import Observation
from tta.engine.actions import Action


class NoLegalActions(RuntimeError):
    """Raised when an agent is asked to move without any legal action."""


class RandomAgent:
    def __init__(self, seed: int | None = None) -> None:
        self._rng = Random(seed)

    def decide(self, observation: Observation,
               legal_actions: tuple[Action, ...]) -> Action:
        del observation
        if not legal_actions:
            raise NoLegalActions("cannot decide without a legal action")
        return self._rng.choice(legal_actions)
