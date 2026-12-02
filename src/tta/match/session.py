"""Seat orchestration and human-only undo for a local match."""

from copy import deepcopy
from dataclasses import dataclass

from tta.agents.base import Agent
from tta.agents.human import HumanAgent
from tta.agents.rule_agent import RuleAgent
from tta.engine.actions import Action, EndTurn, PrepareEvent, ColonizeWithColumbus, ColonizeWithSuez, RevealUnitedNationsEvent, PeekFlemingHand, SubmitEventChoice, RespondPact, DefendAggression, ConcedeAggression, ChooseHimejiUnit, BidColony, PassColony, SendColonists, ChooseColonyReward
from tta.engine.game import TTAGame


class MatchFinished(RuntimeError):
    pass


class NotHumanSeat(ValueError):
    pass


class UndoUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class DecisionRequest:
    player_id: int
    observation: dict
    legal_actions: tuple[Action, ...]


class TTAMatch:
    """Connect seats to a game while keeping rules inside TTAGame.

    Successful human actions store snapshots until the turn ends or a hidden
    event is revealed. Undo cannot cross either boundary. It is a UI/session
    command, not a legal game action or part of JSONL action history.
    """

    def __init__(self, game: TTAGame, agents: list[Agent | RuleAgent] | tuple[Agent | RuleAgent, ...]):
        if len(agents) != len(game.players):
            raise ValueError("one agent is required for each player")
        self.game = game
        self.agents = tuple(agents)
        self._human_undo: list[tuple[int, TTAGame]] = []

    def decision_request(self, player_id: int | None = None) -> DecisionRequest:
        if self.game.phase == "game_over":
            raise MatchFinished("the game is already over")
        if player_id is None:
            player_id = self.game.decision_player_ids()[0]
        legal_actions = self.game.legal_actions(player_id)
        if not legal_actions:
            raise NotHumanSeat("this seat has no pending decision")
        return DecisionRequest(
            player_id=player_id,
            observation=self.game.observation(player_id),
            legal_actions=legal_actions,
        )

    def step(self, player_id: int | None = None) -> Action:
        return self._step_request(self.decision_request(player_id))

    def _step_request(self, request: DecisionRequest) -> Action:
        agent = self.agents[request.player_id]
        if isinstance(agent, RuleAgent):
            action = agent.decision(self.game, request.player_id)
        else:
            action = agent.decide(request.observation, request.legal_actions)

        undo_boundary = isinstance(action, (EndTurn, PrepareEvent, ColonizeWithColumbus, ColonizeWithSuez, RevealUnitedNationsEvent, PeekFlemingHand, SubmitEventChoice, RespondPact, DefendAggression, ConcedeAggression, ChooseHimejiUnit, BidColony, PassColony, SendColonists, ChooseColonyReward))
        snapshot = None
        if isinstance(agent, HumanAgent) and not undo_boundary:
            snapshot = deepcopy(self.game)

        # TTAGame validates every human and AI choice.  If it raises, neither
        # the game nor the undo history changes.
        self.game._apply_with_legal_actions(
            request.player_id, action, request.legal_actions)

        if isinstance(agent, HumanAgent):
            if undo_boundary:
                self._human_undo.clear()
            else:
                assert snapshot is not None
                self._human_undo.append((request.player_id, snapshot))
        else:
            self._human_undo.clear()
        return action

    def submit_human_action(self, player_id: int, action: Action) -> Action:
        request = self.decision_request(player_id)
        agent = self.agents[player_id]
        if not isinstance(agent, HumanAgent):
            raise NotHumanSeat("the current seat is not human-controlled")
        agent.submit(action)
        return self._step_request(request)

    def can_undo(self, player_id: int) -> bool:
        return (
            player_id == self.game.current_player
            and isinstance(self.agents[player_id], HumanAgent)
            and bool(self._human_undo)
            and self._human_undo[-1][0] == player_id
        )

    def undo(self, player_id: int) -> None:
        if player_id != self.game.current_player:
            raise UndoUnavailable("undo cannot cross a turn boundary")
        if not isinstance(self.agents[player_id], HumanAgent):
            raise UndoUnavailable("only a human-controlled seat can undo")
        if not self._human_undo or self._human_undo[-1][0] != player_id:
            raise UndoUnavailable("there is no action to undo in this turn")
        self.game = self._human_undo.pop()[1]
