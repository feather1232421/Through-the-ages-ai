"""Common decision protocol for human and machine-controlled seats."""

from typing import Mapping, Protocol

from tta.engine.actions import Action


Observation = Mapping[str, object]


class Agent(Protocol):
    """Choose one atomic action from the current decision request."""

    def decide(self, observation: Observation,
               legal_actions: tuple[Action, ...]) -> Action:
        ...
