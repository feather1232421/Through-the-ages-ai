"""Fork a linear-critic checkpoint with a function-preserving GELU value head."""

from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path

import torch

from tta.ai.lite_train import create_model, load_checkpoint


def migrate(source: Path, output: Path, *, hidden_width: int = 128) -> dict:
    if hidden_width < 2:
        raise ValueError("function-preserving migration requires at least two hidden units")
    if source.resolve() == output.resolve() or output.exists():
        raise FileExistsError("choose a new checkpoint output path")
    payload = torch.load(source, map_location="cpu", weights_only=True)
    if payload["model_config"].get("value_hidden_width", 0):
        raise ValueError("source must have a linear value head")
    with torch.random.fork_rng(devices=[]):
        old, tensorizer, optimizer, _, _ = load_checkpoint(
            source, learning_rate=payload["config"]["learning_rate"], device="cpu")
        architecture = {**payload["model_config"], "value_hidden_width": hidden_width}
        torch.manual_seed(1500)
        new = create_model(tensorizer, model_config=architecture)
        state = new.state_dict()
        for name, value in old.state_dict().items():
            if name not in ("value_head.1.weight", "value_head.1.bias"):
                state[name] = value.clone()
        # GELU(z) - GELU(-z) = z. Other units keep random inputs and zero
        # output weights, so they can learn without changing initial values.
        weight = old.value_head[1].weight.detach()[0]
        state["value_head.1.weight"][0] = weight
        state["value_head.1.weight"][1] = -weight
        state["value_head.1.bias"][:2] = 0
        state["value_head.3.weight"].zero_()
        state["value_head.3.weight"][0, :2] = torch.tensor([1., -1.])
        state["value_head.3.bias"] = old.value_head[1].bias.detach().clone()
        new.load_state_dict(state)

        if len(optimizer.param_groups) != 1:
            raise ValueError("migration currently supports the trainer's single Adam parameter group")
        new_optimizer = torch.optim.Adam(new.parameters(), lr=payload["config"]["learning_rate"])
        for key, value in optimizer.param_groups[0].items():
            if key != "params":
                new_optimizer.param_groups[0][key] = deepcopy(value)
        old_params = dict(old.named_parameters())
        preserved = []
        for name, param in new.named_parameters():
            if name.startswith(("value_head.1.", "value_head.3.")):
                continue
            previous = old_params[name]
            if previous in optimizer.state:
                new_optimizer.state[param] = deepcopy(optimizer.state[previous])
                preserved.append(name)

    payload["model_state"] = new.state_dict()
    payload["optimizer_state"] = new_optimizer.state_dict()
    payload["model_config"] = architecture
    payload["config"] = {**payload["config"], "value_hidden_width": hidden_width}
    migration = {"source": str(source.resolve()), "iteration": payload["iteration"],
                 "value_hidden_width": hidden_width, "preserved_adam_parameters": preserved,
                 "reset_adam_parameters": ["value_head.1.weight", "value_head.1.bias",
                                           "value_head.3.weight", "value_head.3.bias"]}
    payload["value_head_migration"] = migration
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    torch.save(payload, temporary)
    temporary.replace(output)
    return migration


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--hidden-width", type=int, default=128)
    args = parser.parse_args()
    result = migrate(args.source, args.output, hidden_width=args.hidden_width)
    print(f"Migrated iteration {result['iteration']} to {args.output}")


if __name__ == "__main__":
    main()
