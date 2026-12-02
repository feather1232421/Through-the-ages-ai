"""Initialize a new checkpoint with event memory and endgame observation fields."""

import argparse
from pathlib import Path

from tta.ai.lite_train import upgrade_observation_checkpoint


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--learning-rate", type=float, default=.00001)
    args = parser.parse_args()
    upgrade_observation_checkpoint(args.source, args.output, learning_rate=args.learning_rate)
    print(f"Migrated weights to {args.output}; new inputs require fine-tuning and evaluation.")


if __name__ == "__main__":
    main()
