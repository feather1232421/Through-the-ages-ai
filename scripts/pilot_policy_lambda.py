"""Small matched PPO experiment. Run from the same checkout for both arms."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser()
    for name in ("start", "pack", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    for path, expected in (
        (args.start, "895aab9b407ff1fe3359231377302125cc790f5abbb3d3e6f07b58db7d8fbf84"),
        (args.pack, "193c2c2278c56b141346103ba2b941b96ea0f631ed044890600cedf8da0c987f"),
    ):
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Unexpected input digest for {path}")
    args.out.mkdir(parents=True, exist_ok=False)
    for label, lam in (("A", ".95"), ("B", "1.0")):
        dest = args.out / label
        dest.mkdir()
        cmd = [sys.executable, "-u", "-m", "scripts.train_lite",
               "--init-checkpoint", str(args.start), "--keep-init-optimizer",
               "--demo-pack", str(args.pack), "--report", str(dest / "report.json"),
               "--checkpoint", str(dest / "initial.pt"), "--gae-lambda", lam]
        cmd.extend(("--iterations 4 --checkpoint-every 4 --games-per-iteration 8 "
                    "--collection-workers 8 --device cuda --width 256 --heads 4 --layers 4 "
                    "--value-hidden-width 128 --numeric-mode signed_log1p_v1 --reward-mode income_v6 "
                    "--opening-mode standard --value-target mc --ore-weights 1 1.25 1 .3 "
                    "--food-weights .8 1.3 1 .5 --unused-civil-penalty 0 --opening-bronze-bonus .03 "
                    "--income-scale .001 --learning-rate .00003 --batch-size 32 --epochs 1 "
                    "--max-actions 3000 --model-seed 17 --train-seed 17210000 "
                    "--eval-seeds 17220000 17220001 --no-random-eval").split())
        subprocess.run(cmd, check=True)
    final = "checkpoint-iteration-4.pt"
    report = args.out / "battle.json"
    subprocess.run([sys.executable, "-m", "scripts.evaluate_lite", "--candidate",
                    str(args.out / "B" / final), "--opponent", str(args.out / "A" / final),
                    "--seed-start", "17230000", "--seed-count", "8", "--head-to-head-only",
                    "--device", "cuda", "--output", str(report)], check=True)
    runs = json.loads(report.read_text())["head_to_head"]["runs"]
    assert len(runs) == 16
    margins = [r["scores"][r["candidate_seat"]] - r["scores"][1-r["candidate_seat"]] for r in runs]
    print("MC wins/draws/losses, mean margin:", sum(m > 0 for m in margins),
          margins.count(0), sum(m < 0 for m in margins), sum(margins) / len(margins))


if __name__ == "__main__":
    main()
