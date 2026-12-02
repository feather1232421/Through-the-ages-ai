"""Create an opt-in printed-card-effects checkpoint from an existing model.

Only the new state-field embedding rows are initialized. All old field rows,
card embeddings, numeric projections, Transformer layers and heads are copied.
The optimizer is deliberately reset for the new PPO branch.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import torch

from tta.ai.card_effect_observation import CARD_EFFECT_FIELD, CARD_EFFECT_FIELDS
from tta.ai.lite_train import create_model, load_checkpoint, save_checkpoint
from tta.ai.tensorization import DecisionTensorizer
from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID


def migrate(source: Path, output: Path, *, learning_rate: float = 3e-5) -> dict:
    if output.exists():
        raise FileExistsError(output)
    if learning_rate <= 0:
        raise ValueError("learning rate must be positive")
    old_model, old_tensorizer, _, source_iteration, source_config = load_checkpoint(
        source, learning_rate=learning_rate)
    old_vocabulary = old_tensorizer.vocabulary()
    old_fields = old_vocabulary["state_fields"]
    if CARD_EFFECT_FIELD in old_fields:
        raise ValueError("source checkpoint already has printed card effects")
    missing_categories = {
        technology.kind.value for technology in CIVIL_TECHNOLOGIES_BY_ID.values()
    } - old_vocabulary["categories"].keys()
    if missing_categories:
        raise ValueError(f"source vocabulary lacks categories: {missing_categories}")

    new_vocabulary = {**old_vocabulary, "state_fields": {
        field: index for index, field in enumerate(
            sorted(set(old_fields) | CARD_EFFECT_FIELDS), 1)
    }}
    tensorizer = DecisionTensorizer.from_vocabulary(
        new_vocabulary, numeric_mode=old_tensorizer.numeric_mode)
    model_config = {key: source_config[key] for key in ("width", "heads", "layers")}
    model = create_model(tensorizer, model_config=model_config)
    old_state = old_model.state_dict()
    state = model.state_dict()
    embedding_name = "state_type_embedding.weight"
    for name, value in old_state.items():
        if name != embedding_name:
            if state[name].shape != value.shape:
                raise ValueError(f"parameter shape changed: {name}")
            state[name] = value.clone()
    state[embedding_name][0] = old_state[embedding_name][0]
    for field, old_index in old_fields.items():
        state[embedding_name][tensorizer.state_fields[field]] = (
            old_state[embedding_name][old_index])
    model.load_state_dict(state)
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    save_checkpoint(
        output, model, optimizer, tensorizer, iteration=0,
        config={**source_config, "card_effect_observation_source": str(source),
                "card_effect_source_iteration": source_iteration},
        model_config=model_config)
    return {"source_iteration": source_iteration,
            "old_state_fields": len(old_fields),
            "new_state_fields": len(tensorizer.state_fields),
            "parameter_count": sum(parameter.numel() for parameter in model.parameters()),
            "output": str(output)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--learning-rate", type=float, default=3e-5)
    args = parser.parse_args()
    print(migrate(args.source, args.output, learning_rate=args.learning_rate))


if __name__ == "__main__":
    main()
