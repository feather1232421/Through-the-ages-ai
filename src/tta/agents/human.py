"""Non-blocking adapter for a human-controlled seat."""

from tta.agents.base import Observation
from tta.engine.actions import Action


class HumanInputRequired(RuntimeError):
    """Raised when the match asks a human agent to decide before UI input."""


class HumanActionPending(RuntimeError):
    """Raised when new UI input would overwrite an unconsumed action."""


class HumanAgent:
    """Receive one action from a console or web UI and return it via decide().

    The agent deliberately does not validate the submitted action.  TTAGame is
    the single rule authority and validates it again without mutating state on
    failure.
    """

    def __init__(self) -> None:
        self._pending_action: Action | None = None

    def submit(self, action: Action) -> None:
        if self._pending_action is not None:
            raise HumanActionPending("the previous human action is still pending")
        self._pending_action = action

    def decide(self, observation: Observation,
               legal_actions: tuple[Action, ...]) -> Action:
        del observation, legal_actions
        if self._pending_action is None:
            raise HumanInputRequired("waiting for a human action")
        action = self._pending_action
        self._pending_action = None
        return action
