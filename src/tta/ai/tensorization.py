"""Prototype tensorization of seat-scoped, readable decision features."""

from __future__ import annotations

from dataclasses import dataclass, fields
import math
import re
from typing import Any, Mapping, Sequence

import torch

from tta.cards.civil import age_a_mix, age_i_mix, age_ii_mix, age_iii_mix
from tta.cards.civil.age_a import STARTING_TECHNOLOGIES
from tta.cards.civil.opening import ACTION_COPIES
from tta.cards.military.catalog import military_catalog
from tta.cards.models import CivilKind, MilitaryKind, TechnologyKind
from tta.ai.card_effect_observation import add_card_effects
from tta.ai.action_encoding import encode_legal_actions
from tta.ai.action_schema import action_field_paths
from tta.ai.encoding import (encode_players_area, encode_private_known_area,
                             encode_public_area)
from tta.ai.state_schema import state_field_paths
from tta.ai.transformer import TransformerInputs
from tta.engine.actions import ACTION_TYPES, Action


@dataclass(frozen=True)
class EncodedDecision:
    state: dict[str, Any]
    candidates: list[dict[str, Any]]
    actions: tuple[Action, ...]


def encode_decision(observation: Mapping[str, Any], player_id: int,
                    legal_actions: Sequence[Action], *,
                    card_effects: bool = False) -> EncodedDecision:
    """Use only one seat's observation; retain action indices for execution."""
    if not legal_actions:
        raise ValueError("a decision needs legal actions")
    state = {
        "public": encode_public_area(observation, player_id),
        "players": encode_players_area(observation, player_id),
        "private": encode_private_known_area(observation, player_id),
    }
    if card_effects:
        add_card_effects(state, observation, player_id)
    return EncodedDecision(
        state=state,
        candidates=encode_legal_actions(observation, player_id, legal_actions),
        actions=tuple(legal_actions),
    )


def _leaves(value: Any, path: tuple[str, ...] = ()) -> list[tuple[str, str | None, float]]:
    if isinstance(value, Mapping):
        return [leaf for key in sorted(value) for leaf in _leaves(value[key], (*path, key))]
    if isinstance(value, (list, tuple)):
        leaves = [("/".join((*path, "length")), None, float(len(value)))]
        for index, item in enumerate(value):
            leaves.extend(_leaves(item, (*path, str(index))))
        return leaves
    field = "/".join(path)
    if isinstance(value, str):
        return [(field, value, 0.0)]
    if value is None:
        return [(field, "<none>", 0.0)]
    if isinstance(value, (bool, int, float)):
        return [(field, None, float(value))]
    raise TypeError(f"unsupported feature at {field}: {type(value).__name__}")


def _action_leaves(value: Any, path: tuple[str, ...] = (), *,
                   position: int = 0) -> list[tuple[str, str | None, float, int]]:
    if isinstance(value, Mapping):
        return [leaf for key in sorted(value)
                for leaf in _action_leaves(value[key], (*path, key), position=position)]
    if isinstance(value, (list, tuple)):
        leaves = [("/".join((*path, "length")), None, float(len(value)), position)]
        for index, item in enumerate(value):
            if index >= 255:
                raise ValueError("action list exceeds supported position range")
            if position:
                item_path = (*path, str(index))
                item_position = position
            else:
                item_path = (*path, "*")
                item_position = index + 1
            leaves.extend(_action_leaves(item, item_path, position=item_position))
        return leaves
    field, category, number = _leaves(value, path)[0]
    return [(field, category, number, position)]


def _known_card_ids() -> set[str]:
    cards = (*STARTING_TECHNOLOGIES, *ACTION_COPIES)
    for age in (age_a_mix, age_i_mix, age_ii_mix, age_iii_mix):
        cards += (*age.LEADER_POOL, *age.WONDER_POOL)
        if age is not age_a_mix:
            cards += (*age.BASE_DECK, *age.THREE_PLUS, *age.FOUR_ONLY)
    return {card.id for card in cards} | {
        card["id"] for card in military_catalog(4)["cards"]
    }


_KNOWN_RULE_OPTIONS = frozenset({
    "<none>", "opening", "olympics_decision", "fleming_peek",
    "political_action", "civil_action", "event_choice", "pact_response",
    "aggression_defense", "attack_choice", "colonization_bid",
    "colonization_send", "colonization_reward", "suez_colonization",
    "technology_war", "war_himeji", "blue_token_return",
    "military_discard", "saladin_choice", "united_nations_event", "game_over",
    "bid", "send", "reward", "winner_choice", "return_blue",
    "player", "unknown", "current", "future", "public",
    "strength", "civil_actions", "culture", "military",
    "food", "resources", "science", "ore",
    "apply", "build", "declare_revolution", "develop_technology",
    "destroy", "destroy_urban", "discard_military", "gain_goods",
    "increase_population", "lose_blue", "lose_colony", "lose_goods",
    "lose_population", "move_worker", "pass", "retire_leader",
    "ruin_wonder", "steal_food", "steal_ore", "steal_science",
    "take_card", "annex_colony", "infiltrate_leader",
    "infiltrate_return_blue", "infiltrate_wonder", "kidnap_card",
    "plunder", "raid_stop", "raid_target",
})


_DYNAMIC_NUMERIC_MAPS = frozenset({
    "past_by_card", "remaining_civil_cards", "effective_research_costs", "gutenberg_research_costs",
})


def _state_leaves(value: Any, path: tuple[str, ...] = (), *, owner: int = 0,
                  slot: int = 0) -> list[tuple[str, str | None, float, int, int]]:
    if isinstance(value, Mapping):
        if path and path[-1] == "leader_ability_costs":
            leaves = []
            for card_id, costs in sorted(value.items()):
                if not isinstance(card_id, str) or not isinstance(costs, Mapping):
                    raise TypeError("invalid leader ability costs")
                for resource, amount in sorted(costs.items()):
                    if not isinstance(resource, str) or not isinstance(amount, (int, float)):
                        raise TypeError("invalid leader ability cost")
                    leaves.append(("/".join((*path, resource)), card_id,
                                   float(amount), owner, slot))
            return leaves
        if path and path[-1] in _DYNAMIC_NUMERIC_MAPS:
            if not all(isinstance(key, str) and isinstance(amount, (int, float))
                       for key, amount in value.items()):
                raise TypeError(f"non-numeric dynamic map: {'/'.join(path)}")
            return [("/".join((*path, "entry")), key, float(amount), owner, slot)
                    for key, amount in sorted(value.items())]
        return [leaf for key in sorted(value)
                for leaf in _state_leaves(value[key], (*path, key), owner=owner, slot=slot)]
    if isinstance(value, (list, tuple)):
        leaves = [("/".join((*path, "length")), None, float(len(value)), owner, slot)]
        for index, item in enumerate(value):
            if index >= 255:
                raise ValueError("state list exceeds supported position range")
            next_owner = index + 1 if path == ("players", "players") else owner
            next_slot = slot if path == ("players", "players") else index + 1
            leaves.extend(_state_leaves(item, (*path, "*"), owner=next_owner,
                                         slot=next_slot))
        return leaves
    field, category, number = _leaves(value, path)[0]
    return [(field, category, number, owner, slot)]


class DecisionTensorizer:
    """Frozen vocabularies with declared state/action paths and rule categories.

    Unseen paths or categories raise instead of silently dropping a feature.
    A checkpoint must save these vocabularies with model weights.
    """

    def __init__(self, decisions: Sequence[EncodedDecision], *, numeric_mode: str = "raw") -> None:
        self.numeric_mode = self.validate_numeric_mode(numeric_mode)
        if not decisions:
            raise ValueError("fit requires at least one decision")
        state_fields = state_field_paths()
        detail_fields = action_field_paths()
        categories: set[str] = _known_card_ids() | set(_KNOWN_RULE_OPTIONS)
        categories.update(kind.value for enum in (CivilKind, MilitaryKind, TechnologyKind)
                          for kind in enum)
        categories.update(f"{card['age']}:{card['id']}"
                          for card in military_catalog(4)["cards"])
        kinds = {re.sub(r"(?<!^)(?=[A-Z])", "_", action.__name__).lower()
                 for action in ACTION_TYPES}
        for decision in decisions:
            if not decision.actions or len(decision.actions) != len(decision.candidates):
                raise ValueError("candidate/action count mismatch")
            for field, category, _, _, _ in _state_leaves(decision.state):
                if field not in state_fields:
                    raise KeyError(f"unreviewed state field: {field!r}")
                if category is not None and category not in categories:
                    raise KeyError(f"unreviewed state category at {field}: {category!r}")
            for candidate in decision.candidates:
                if candidate["kind"] not in kinds:
                    raise KeyError(f"unreviewed action kind: {candidate['kind']!r}")
                for field, category, _, _ in _action_leaves(candidate["params"]):
                    if field not in detail_fields:
                        raise KeyError(f"unreviewed action field: {field!r}")
                    if category is not None and category not in categories:
                        raise KeyError(
                            f"unreviewed action category at {candidate['kind']}.{field}: "
                            f"{category!r}"
                        )
        self.state_fields = {field: index for index, field in enumerate(sorted(state_fields), 1)}
        self.detail_fields = {field: index for index, field in enumerate(sorted(detail_fields), 1)}
        self.categories = {category: index for index, category in enumerate(sorted(categories), 1)}
        self.kinds = {kind: index for index, kind in enumerate(sorted(kinds), 1)}

    def vocabulary(self) -> dict[str, dict[str, int]]:
        return {name: dict(getattr(self, name)) for name in
                ("state_fields", "detail_fields", "categories", "kinds")}

    @classmethod
    def from_vocabulary(cls, vocabulary: Mapping[str, Mapping[str, int]], *,
                        numeric_mode: str = "raw") -> DecisionTensorizer:
        names = ("state_fields", "detail_fields", "categories", "kinds")
        if set(vocabulary) != set(names):
            raise ValueError("incomplete tensorizer vocabulary")
        tensorizer = cls.__new__(cls)
        tensorizer.numeric_mode = cls.validate_numeric_mode(numeric_mode)
        for name in names:
            entries = dict(vocabulary[name])
            if any(type(key) is not str or type(value) is not int
                   for key, value in entries.items()) or \
                    sorted(entries.values()) != list(range(1, len(entries) + 1)):
                raise ValueError(f"invalid vocabulary: {name}")
            setattr(tensorizer, name, entries)
        return tensorizer

    @staticmethod
    def validate_numeric_mode(mode: str) -> str:
        if mode not in ("raw", "signed_log1p_v1"):
            raise ValueError(f"unsupported numeric mode: {mode}")
        return mode

    def numeric_value(self, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("numeric features must be finite")
        if self.numeric_mode == "signed_log1p_v1":
            return math.copysign(math.log1p(abs(value)) / math.log(2), value)
        if abs(value) > torch.finfo(torch.float32).max:
            raise ValueError("raw numeric feature exceeds float32 range")
        return value

    @property
    def model_kwargs(self) -> dict[str, int]:
        return {
            "card_count": len(self.categories) + 1,
            "action_kind_count": len(self.kinds) + 1,
            "detail_type_count": len(self.detail_fields) + 1,
            "state_type_count": len(self.state_fields) + 1,
            "state_numeric_size": 1,
            "action_numeric_size": 1,
        }

    @staticmethod
    def _lookup(vocabulary: Mapping[str, int], feature: str, context: str) -> int:
        try:
            return vocabulary[feature]
        except KeyError as exc:
            raise KeyError(f"unseen {context}: {feature!r}") from exc

    def transform(self, decisions: Sequence[EncodedDecision], *,
                  device: torch.device | str = "cpu") -> TransformerInputs:
        if not decisions:
            raise ValueError("batch needs at least one decision")
        states = []
        for decision in decisions:
            state = decision.state
            # Only explicitly versioned additions may be omitted for legacy
            # checkpoints; other unknown fields must still fail loudly.
            public = dict(state["public"])
            for key, field in (
                ("civil_selection", "public/civil_selection/length"),
                ("remaining_civil_cards", "public/remaining_civil_cards/entry"),
                ("final_turns_remaining", "public/final_turns_remaining"),
                ("nobel_prize_established", "public/nobel_prize_established"),
            ):
                if field not in self.state_fields:
                    public.pop(key, None)
            private = dict(state["private"])
            if "private/own_prepared_events/length" not in self.state_fields:
                private.pop("own_prepared_events", None)
            players = state["players"]
            field = "players/players/*/status/technologies_developed_this_turn"
            if field not in self.state_fields:
                rows = []
                for player in players["players"]:
                    status = dict(player["status"])
                    status.pop("technologies_developed_this_turn", None)
                    rows.append({**player, "status": status})
                players = {**players, "players": rows}
            state = {**state, "public": public, "private": private, "players": players}
            states.append(_state_leaves(state))
        details = [[_action_leaves(candidate["params"])
                    for candidate in decision.candidates]
                   for decision in decisions]
        if any(not decision.actions or len(decision.actions) != len(row)
               for decision, row in zip(decisions, details)):
            raise ValueError("candidate/action count mismatch")
        batch_size = len(decisions)
        max_state = max(map(len, states))
        max_actions = max(map(len, details))
        max_details = max(1, *(len(detail) for row in details for detail in row))

        def integer(*shape: int) -> torch.Tensor:
            return torch.zeros(*shape, dtype=torch.long)

        def number(*shape: int) -> torch.Tensor:
            return torch.zeros(*shape, dtype=torch.float32)

        def mask(*shape: int) -> torch.Tensor:
            return torch.zeros(*shape, dtype=torch.bool)

        result = TransformerInputs(
            state_type=integer(batch_size, max_state),
            state_card=integer(batch_size, max_state),
            state_owner=integer(batch_size, max_state),
            state_slot=integer(batch_size, max_state),
            state_numeric=number(batch_size, max_state, 1),
            state_mask=mask(batch_size, max_state),
            action_kind=integer(batch_size, max_actions),
            action_card=integer(batch_size, max_actions),
            action_target=integer(batch_size, max_actions),
            action_slot=integer(batch_size, max_actions),
            action_numeric=number(batch_size, max_actions, 1),
            action_mask=mask(batch_size, max_actions),
            detail_type=integer(batch_size, max_actions, max_details),
            detail_category=integer(batch_size, max_actions, max_details),
            detail_position=integer(batch_size, max_actions, max_details),
            detail_value=number(batch_size, max_actions, max_details),
            detail_mask=mask(batch_size, max_actions, max_details),
        )
        for batch_index, (decision, state, action_details) in enumerate(
            zip(decisions, states, details)
        ):
            for token_index, (field, category, value, owner, slot) in enumerate(state):
                result.state_type[batch_index, token_index] = self._lookup(
                    self.state_fields, field, "state field",
                )
                result.state_card[batch_index, token_index] = (
                    self._lookup(self.categories, category, f"state category at {field}")
                    if category is not None else 0
                )
                result.state_owner[batch_index, token_index] = owner
                result.state_slot[batch_index, token_index] = slot
                result.state_numeric[batch_index, token_index, 0] = self.numeric_value(value)
                result.state_mask[batch_index, token_index] = True
            for action_index, (candidate, leaves) in enumerate(
                zip(decision.candidates, action_details)
            ):
                params = candidate["params"]
                result.action_kind[batch_index, action_index] = self._lookup(
                    self.kinds, candidate["kind"], "action kind",
                )
                card = params.get("card") or params.get("row_card")
                if card is not None:
                    result.action_card[batch_index, action_index] = self._lookup(
                        self.categories, card["card_id"], "action card",
                    )
                target = params.get("target_offset")
                if target is not None:
                    result.action_target[batch_index, action_index] = target + 1
                slot = params.get("slot")
                if slot is not None:
                    result.action_slot[batch_index, action_index] = slot + 1
                result.action_mask[batch_index, action_index] = True
                for token_index, (field, category, value, position) in enumerate(leaves):
                    result.detail_type[batch_index, action_index, token_index] = self._lookup(
                        self.detail_fields, field, f"action field for {candidate['kind']}",
                    )
                    result.detail_category[batch_index, action_index, token_index] = (
                        self._lookup(self.categories, category,
                                     f"action category at {candidate['kind']}.{field}")
                        if category is not None else 0
                    )
                    result.detail_position[batch_index, action_index, token_index] = position
                    result.detail_value[batch_index, action_index, token_index] = self.numeric_value(value)
                    result.detail_mask[batch_index, action_index, token_index] = True
        return TransformerInputs(**{field.name: getattr(result, field.name).to(device)
                                    for field in fields(result)})

    @staticmethod
    def move_inputs(inputs: TransformerInputs, *,
                    device: torch.device | str) -> TransformerInputs:
        """Move a prepared input batch without encoding its decision again."""
        return TransformerInputs(**{field.name: getattr(inputs, field.name).to(device)
                                    for field in fields(inputs)})

    @staticmethod
    def collate_prepared(inputs: Sequence[TransformerInputs], *,
                         device: torch.device | str = "cpu") -> TransformerInputs:
        """Pad cached single-decision CPU tensors by whole slices."""
        if not inputs:
            raise ValueError("batch needs at least one prepared decision")
        batch = {}
        for field in fields(TransformerInputs):
            rows = [getattr(item, field.name) for item in inputs]
            if any(row.shape[0] != 1 or row.device.type != "cpu" for row in rows):
                raise ValueError("prepared inputs must contain one CPU decision each")
            shape = (len(rows), *(max(row.shape[axis] for row in rows)
                                  for axis in range(1, rows[0].ndim)))
            padded = torch.zeros(shape, dtype=rows[0].dtype)
            for index, row in enumerate(rows):
                padded[(index, *(slice(0, size) for size in row.shape[1:]))] = row[0]
            batch[field.name] = padded.to(device)
        return TransformerInputs(**batch)


def select_action(logits: torch.Tensor, decision: EncodedDecision) -> Action:
    """Map one decision's best candidate index to the original engine action."""
    if logits.ndim != 1 or logits.shape[0] != len(decision.actions):
        raise ValueError("logit count must equal legal action count")
    return decision.actions[int(logits.argmax().item())]


def sample_action(logits: torch.Tensor, decision: EncodedDecision, *,
                  generator: torch.Generator | None = None) -> tuple[Action, int, torch.Tensor]:
    """Sample one legal candidate and retain its differentiable log probability."""
    if logits.ndim != 1 or logits.shape[0] != len(decision.actions):
        raise ValueError("logit count must equal legal action count")
    if not torch.isfinite(logits).all():
        raise ValueError("legal action logits must be finite")
    index = int(torch.multinomial(torch.softmax(logits, dim=0), 1,
                                  generator=generator).item())
    return decision.actions[index], index, torch.log_softmax(logits, dim=0)[index]
