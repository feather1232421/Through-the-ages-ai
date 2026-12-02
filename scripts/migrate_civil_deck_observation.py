"""Prepare a PPO checkpoint with per-card counts for the current civil deck."""

import argparse
from pathlib import Path

from tta.ai.lite_train import upgrade_civil_deck_checkpoint


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    upgrade_civil_deck_checkpoint(args.source, args.output)
