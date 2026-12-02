#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: bash scripts/train_income_v5.sh --source CHECKPOINT --output-dir DIR [options]

Run the card-effect income_v5 experiment. Paths stay outside the tracked script.

Options:
  --python PATH                 Python interpreter (default: python3)
  --iterations N                Total iterations (default: 1000)
  --games-per-iteration N       Games per PPO iteration (default: 8)
  --collection-workers N        Parallel collectors (default: 8)
  --no-persistent-collection-workers  Restart parallel collectors each iteration
  --checkpoint-every N          Save interval (default: 50)
  --train-seed N                First training seed (default: 8200000)
  --eval-seeds N N              Evaluation seeds (default: 8210000 8210001)
  --resume-from CHECKPOINT      Resume using a saved checkpoint-iteration-N.pt
  --reward-mode MODE            income_v5 (default) or income_v6
  --opening-mode MODE           standard, free or bronze-philosophy
  --dry-run                     Print the resolved command without running it
  -h, --help                    Show this help
EOF
}

source_checkpoint=""
output_dir=""
python_bin="${PYTHON_BIN:-python3}"
iterations=1000
games_per_iteration=8
collection_workers=8
checkpoint_every=50
train_seed=8200000
eval_seed_1=8210000
eval_seed_2=8210001
resume_from=""
dry_run=false
collector_args=()
opening_mode=standard
reward_mode=income_v5

while (($#)); do
  case "$1" in
    --source) source_checkpoint="${2:?--source needs a path}"; shift 2 ;;
    --output-dir) output_dir="${2:?--output-dir needs a path}"; shift 2 ;;
    --python) python_bin="${2:?--python needs a path}"; shift 2 ;;
    --iterations) iterations="${2:?--iterations needs a value}"; shift 2 ;;
    --games-per-iteration) games_per_iteration="${2:?--games-per-iteration needs a value}"; shift 2 ;;
    --collection-workers) collection_workers="${2:?--collection-workers needs a value}"; shift 2 ;;
    --persistent-collection-workers|--no-persistent-collection-workers) collector_args=("$1"); shift ;;
    --checkpoint-every) checkpoint_every="${2:?--checkpoint-every needs a value}"; shift 2 ;;
    --train-seed) train_seed="${2:?--train-seed needs a value}"; shift 2 ;;
    --eval-seeds)
      eval_seed_1="${2:?--eval-seeds needs two values}"
      eval_seed_2="${3:?--eval-seeds needs two values}"
      shift 3 ;;
    --resume-from) resume_from="${2:?--resume-from needs a path}"; shift 2 ;;
    --reward-mode) reward_mode="${2:?missing mode}"; shift 2 ;;
    --opening-mode) opening_mode="${2:?missing mode}"; shift 2 ;;
    --dry-run) dry_run=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'Unknown option: %s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ -z "$source_checkpoint" || -z "$output_dir" ]]; then
  usage >&2
  exit 2
fi
if [[ ! -f "$source_checkpoint" ]]; then
  printf 'Source checkpoint does not exist: %s\n' "$source_checkpoint" >&2
  exit 2
fi
if [[ -n "$resume_from" && ! -f "$resume_from" ]]; then
  printf 'Resume checkpoint does not exist: %s\n' "$resume_from" >&2
  exit 2
fi
if ((collection_workers > games_per_iteration)); then
  printf 'Collection workers cannot exceed games per iteration.\n' >&2
  exit 2
fi

# Resolve paths before changing to the repository directory.
[[ "$source_checkpoint" = /* ]] || source_checkpoint="$PWD/$source_checkpoint"
[[ "$output_dir" = /* ]] || output_dir="$PWD/$output_dir"
if [[ -n "$resume_from" && "$resume_from" != /* ]]; then
  resume_from="$PWD/$resume_from"
fi

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
checkpoint="$output_dir/checkpoint.pt"
extra=()
if [[ -n "$resume_from" ]]; then
  checkpoint="$resume_from"
  extra+=(--resume)
fi
case "$reward_mode" in
  income_v5) bronze_bonus=0.04 ;;
  income_v6) bronze_bonus=0.03 ;;
  *) echo "unsupported reward mode" >&2; exit 2 ;;
esac
command=(
  "$python_bin" -u -m scripts.train_lite
  --init-checkpoint "$source_checkpoint"
  --checkpoint "$checkpoint"
  --report "$output_dir/report.json"
  --iterations "$iterations" --checkpoint-every "$checkpoint_every"
  --games-per-iteration "$games_per_iteration"
  --collection-workers "$collection_workers" "${collector_args[@]}"
  --train-seed "$train_seed" --eval-seeds "$eval_seed_1" "$eval_seed_2"
  --model-seed 17 --width 256 --heads 4 --layers 4
  --numeric-mode signed_log1p_v1
  --reward-mode "$reward_mode" --income-scale 0.001 --gae-lambda 0.95
  --food-weights 0.8 1.3 1 0.5 --ore-weights 1 1.25 1 0.3
  --opening-bronze-bonus "$bronze_bonus" --unused-civil-penalty 0
  --corruption-penalty-scale 0.001 --uprising-penalty 0.02
  --discontent-penalty 0.002 --civil-capacity-bonus 0.005
  --population-bonus 0.002
  --batch-size 32 --epochs 1 --max-actions 3000 --learning-rate 0.00003
  --device cuda --no-random-eval --opening-mode "$opening_mode"
  "${extra[@]}"
)

if "$dry_run"; then
  printf 'cd %q\n' "$repo_root"
  printf 'OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONPATH=%q ' "$repo_root/src"
  printf '%q ' "${command[@]}"
  printf '\n'
  exit 0
fi

cd -- "$repo_root"
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONPATH="$repo_root/src" "${command[@]}"
