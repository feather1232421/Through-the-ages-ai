"""Small action-conditioned Transformer policy/value architecture prototype."""

from __future__ import annotations

from dataclasses import dataclass

import torch
from torch import Tensor, nn


@dataclass(frozen=True)
class TransformerInputs:
    state_type: Tensor
    state_card: Tensor
    state_owner: Tensor
    state_slot: Tensor
    state_numeric: Tensor
    state_mask: Tensor
    action_kind: Tensor
    action_card: Tensor
    action_target: Tensor
    action_slot: Tensor
    action_numeric: Tensor
    action_mask: Tensor
    detail_type: Tensor
    detail_category: Tensor
    detail_position: Tensor
    detail_value: Tensor
    detail_mask: Tensor


class ActionConditionedTransformer(nn.Module):
    """Encode a seat-scoped state once, then score only its legal candidates.

    Masks use True for real state/action/detail entries. Category zero is
    reserved for padding; tokenization and legal-action indexing live outside
    this module. This prototype deliberately has no training loop.
    """

    def __init__(self, *, card_count: int, action_kind_count: int,
                 detail_type_count: int, state_type_count: int,
                 state_numeric_size: int, action_numeric_size: int,
                 width: int = 128, heads: int = 4, layers: int = 2,
                 value_hidden_width: int = 0) -> None:
        super().__init__()
        if width <= 0 or width % heads or layers <= 0:
            raise ValueError("width must be positive and divisible by heads; layers must be positive")
        if value_hidden_width < 0:
            raise ValueError("value_hidden_width must be nonnegative")
        self.value_hidden_width = value_hidden_width
        if min(card_count, action_kind_count, detail_type_count,
               state_type_count, state_numeric_size, action_numeric_size) <= 0:
            raise ValueError("vocabulary and numeric dimensions must be positive")

        self.state_type_embedding = nn.Embedding(state_type_count, width)
        self.card_embedding = nn.Embedding(card_count, width)
        self.owner_embedding = nn.Embedding(5, width)
        self.slot_embedding = nn.Embedding(256, width)
        self.kind_embedding = nn.Embedding(action_kind_count, width)
        self.target_embedding = nn.Embedding(5, width)
        self.detail_embedding = nn.Embedding(detail_type_count, width)
        self.detail_category_embedding = nn.Embedding(card_count, width)
        self.detail_position_embedding = nn.Embedding(256, width)
        self.state_numeric_projection = nn.Linear(state_numeric_size, width)
        self.action_numeric_projection = nn.Linear(action_numeric_size, width)
        self.detail_value_projection = nn.Linear(1, width, bias=False)
        self.detail_projection = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, width),
                                               nn.GELU())
        self.state_cls = nn.Parameter(torch.zeros(1, 1, width))
        encoder_layer = nn.TransformerEncoderLayer(
            width, heads, dim_feedforward=width * 4, dropout=0.1,
            batch_first=True, norm_first=True,
        )
        self.state_encoder = nn.TransformerEncoder(
            encoder_layer, layers, enable_nested_tensor=False,
        )
        self.action_attention = nn.MultiheadAttention(width, heads, batch_first=True)
        self.action_norm = nn.LayerNorm(width)
        self.action_head = nn.Sequential(nn.Linear(width, width), nn.GELU(),
                                         nn.Linear(width, 1))
        self.value_head = (
            nn.Sequential(nn.LayerNorm(width), nn.Linear(width, value_hidden_width),
                          nn.GELU(), nn.Linear(value_hidden_width, 1))
            if value_hidden_width else nn.Sequential(nn.LayerNorm(width), nn.Linear(width, 1))
        )

    def forward(self, inputs: TransformerInputs) -> tuple[Tensor, Tensor]:
        if inputs.state_mask.dtype != torch.bool or inputs.action_mask.dtype != torch.bool \
                or inputs.detail_mask.dtype != torch.bool:
            raise ValueError("all masks must be boolean")
        if not torch.all(inputs.action_mask.any(dim=1)):
            raise ValueError("each decision must have at least one legal action")

        state = (self.state_type_embedding(inputs.state_type)
                 + self.card_embedding(inputs.state_card)
                 + self.owner_embedding(inputs.state_owner)
                 + self.slot_embedding(inputs.state_slot)
                 + self.state_numeric_projection(inputs.state_numeric))
        batch_size = state.shape[0]
        cls = self.state_cls.expand(batch_size, -1, -1)
        state = torch.cat((cls, state), dim=1)
        state_mask = torch.cat((inputs.state_mask.new_ones((batch_size, 1)),
                                inputs.state_mask), dim=1)
        memory = self.state_encoder(state, src_key_padding_mask=~state_mask)

        details = (self.detail_embedding(inputs.detail_type)
                   + self.detail_category_embedding(inputs.detail_category)
                   + self.detail_position_embedding(inputs.detail_position)
                   + self.detail_value_projection(inputs.detail_value.unsqueeze(-1)))
        details = (self.detail_projection(details)
                   * inputs.detail_mask.unsqueeze(-1)).sum(dim=2)
        actions = (self.kind_embedding(inputs.action_kind)
                   + self.card_embedding(inputs.action_card)
                   + self.target_embedding(inputs.action_target)
                   + self.slot_embedding(inputs.action_slot)
                   + self.action_numeric_projection(inputs.action_numeric)
                   + details)
        attended, _ = self.action_attention(actions, memory, memory,
                                             key_padding_mask=~state_mask,
                                             need_weights=False)
        logits = self.action_head(self.action_norm(actions + attended)).squeeze(-1)
        logits = logits.masked_fill(~inputs.action_mask, -torch.inf)
        value = self.value_head(memory[:, 0]).squeeze(-1)
        return logits, value
