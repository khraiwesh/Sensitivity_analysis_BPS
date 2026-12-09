#!/usr/bin/env bash
# Illustrative SLURM request only; confirm LRZ policies and validate on Linux.
#SBATCH --job-name=exp02
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=04:00:00

set -euo pipefail
: "${PACKAGE:?Set PACKAGE to the standalone package path}"
: "${JOBS_ROOT:?Set JOBS_ROOT to the prepared paired manifests}"
: "${RESULTS_ROOT:?Set RESULTS_ROOT outside the package}"
: "${VARIANT:?Set VARIANT to with_gateway or without_gateway}"
: "${JOB_ID:?Set JOB_ID from the manifest}"
: "${PHASE:?Set PHASE to preflight, simulate or validate}"
PYTHON="${PYTHON:-$PACKAGE/.venv/bin/python}"
WORKERS="${WORKERS:-${SLURM_CPUS_PER_TASK:-2}}"
if [[ -n "${SLURM_CPUS_PER_TASK:-}" && "$WORKERS" -gt "$SLURM_CPUS_PER_TASK" ]]; then
    echo "WORKERS exceeds the scheduler CPU allocation" >&2
    exit 1
fi
ARGS=(--phase "$PHASE" --jobs "$JOBS_ROOT" --results "$RESULTS_ROOT"
      --variant "$VARIANT" --job-id "$JOB_ID")
if [[ "$PHASE" != "validate" ]]; then ARGS+=(--workers "$WORKERS"); fi
if [[ "$PHASE" == "preflight" ]]; then
    : "${MODELS:?Set MODELS to the private model registry}"
    ARGS+=(--models "$MODELS")
fi
if [[ -n "${BASELINE:-}" && "$PHASE" != "validate" ]]; then ARGS+=(--baseline-dir "$BASELINE"); fi
if [[ -n "${REPLICATIONS:-}" && "$PHASE" == "simulate" ]]; then ARGS+=(--replications "$REPLICATIONS"); fi
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONNOUSERSITE=1
"$PYTHON" -B "$PACKAGE/experiments/EXP02_gateway_inclusion/run_job.py" "${ARGS[@]}"
