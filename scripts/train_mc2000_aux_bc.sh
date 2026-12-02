#!/usr/bin/env bash
# Usage: bash scripts/train_mc2000_aux_bc.sh MC2000.pt demos.json.gz output-dir
set -euo pipefail
source_ckpt=${1:?MC-2000 checkpoint required}
pack=${2:?demonstration pack required}
out=${3:?new output directory required}
export PYTHONPATH="src:.:${PYTHONPATH:-}"
python -u -m scripts.train_lite \
  --init-checkpoint "$source_ckpt" --keep-init-optimizer --demo-pack "$pack" \
  --checkpoint "$out/initial.pt" --report "$out/report.json" \
  --iterations 500 --checkpoint-every 50 --games-per-iteration 8 --collection-workers 8 \
  --device cuda --width 256 --heads 4 --layers 4 --value-hidden-width 128 \
  --numeric-mode signed_log1p_v1 --reward-mode income_v6 --opening-mode standard \
  --value-target mc --gae-lambda .95 --ore-weights 1 1.25 1 .3 --food-weights .8 1.3 1 .5 \
  --unused-civil-penalty 0 --opening-bronze-bonus .03 --income-scale .001 --learning-rate .00003 --batch-size 32 \
  --epochs 1 --max-actions 3000 --model-seed 17 --train-seed 8416000 \
  --eval-seeds 8210000 8210001 --no-random-eval
