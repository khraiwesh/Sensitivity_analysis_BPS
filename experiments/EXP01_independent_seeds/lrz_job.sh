#!/usr/bin/env bash
# Illustrative SLURM defaults only; verify the LRZ scheduler and limits.
#SBATCH --job-name=exp01
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=04:00:00

set -euo pipefail
: "${PACKAGE:?Set PACKAGE to the standalone package path}"
: "${OUT:?Set OUT to the external job output path}"
: "${PHASE:?Set PHASE to preflight, simulate or validate}"
JOBS="${JOBS:-${SLURM_CPUS_PER_TASK:-2}}"
if [[ -n "${SLURM_CPUS_PER_TASK:-}" && "$JOBS" -gt "$SLURM_CPUS_PER_TASK" ]]; then
    echo "JOBS exceeds the scheduler CPU allocation" >&2
    exit 1
fi
PYTHON="${PYTHON:-$PACKAGE/.venv/bin/python}"
E="$PACKAGE/experiments/EXP01_independent_seeds"
ARGS=()
if [[ -n "${BASELINE:-}" ]]; then ARGS+=(--baseline-dir "$BASELINE"); fi
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONNOUSERSITE=1
case "$PHASE" in
    preflight)
        : "${PLAN:?Set PLAN to the authorized job plan}"
        : "${MODELS:?Set MODELS to the private model registry}"
        "$PYTHON" -B "$E/run_experiment.py" --phase preflight --plan "$PLAN" --models "$MODELS" --output "$OUT" --jobs "$JOBS" "${ARGS[@]}"
        ;;
    simulate)
        : "${REPLICATIONS:?Set REPLICATIONS to the separately approved count}"
        "$PYTHON" -B "$E/run_experiment.py" --phase simulate --output "$OUT" --jobs "$JOBS" --recovery --replications "$REPLICATIONS" "${ARGS[@]}"
        ;;
    validate)
        "$PYTHON" -B "$E/validate_results.py" --output "$OUT"
        ;;
    *)
        echo "PHASE must be preflight, simulate or validate" >&2
        exit 1
        ;;
esac
