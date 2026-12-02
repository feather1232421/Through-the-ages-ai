"""Inference adapter for the optional action-conditioned Transformer."""

import torch

from tta.agents.base import Observation
from tta.ai.card_effect_observation import uses_card_effects
from tta.ai.tensorization import DecisionTensorizer, encode_decision, sample_action
from tta.ai.transformer import ActionConditionedTransformer
from tta.engine.actions import Action


class TransformerAgent:
    def __init__(self, player_id: int, tensorizer: DecisionTensorizer,
                 model: ActionConditionedTransformer, seed: int = 0) -> None:
        self.player_id = player_id
        self.tensorizer = tensorizer
        self.model = model.eval()
        self.device = next(model.parameters()).device
        self.generator = torch.Generator(device=self.device).manual_seed(seed)

    def decide(self, observation: Observation,
               legal_actions: tuple[Action, ...]) -> Action:
        decision = encode_decision(
            observation, self.player_id, legal_actions,
            card_effects=uses_card_effects(self.tensorizer))
        inputs = self.tensorizer.transform([decision], device=self.device)
        with torch.inference_mode():
            logits, _ = self.model(inputs)
            action, _, _ = sample_action(logits[0], decision, generator=self.generator)
        return action
