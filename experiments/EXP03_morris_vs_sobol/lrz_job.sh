#!/usr/bin/env bash
# Proposed template only; validate scheduler, environment and storage on Linux.
#SBATCH --job-name=exp03
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=04:00:00

set -euo pipefail
: "${PACKAGE:?Set PACKAGE to the standalone package path}"
: "${MANIFEST:?Set MANIFEST to the Linux-generated EXP03 jobs.json}"
: "${JOB_ID:?Set JOB_ID from that manifest}"
: "${PHASE:?Set PHASE to preflight or simulate}"
PYTHON="${PYTHON:-$PACKAGE/.venv/bin/python}"
WORKERS="${WORKERS:-${SLURM_CPUS_PER_TASK:-2}}"
if [[ -n "${SLURM_CPUS_PER_TASK:-}" && "$WORKERS" -gt "$SLURM_CPUS_PER_TASK" ]]; then
    echo "WORKERS exceeds the scheduler CPU allocation" >&2
    exit 1
fi
case "$PHASE" in
    preflight) ;;
    simulate)
        if [[ "${APPROVE_SIMULATION:-}" != "YES" ]]; then
            echo "Simulation requires explicit separate approval" >&2
            exit 1
        fi
        ;;
    *) echo "Invalid PHASE" >&2; exit 1 ;;
esac
ARGS=(--manifest "$MANIFEST" --job-id "$JOB_ID" --phase "$PHASE" --workers "$WORKERS")
if [[ "$PHASE" == "simulate" ]]; then
    ARGS+=(--recovery)
    if [[ -n "${REPLICATIONS:-}" ]]; then ARGS+=(--replications "$REPLICATIONS"); fi
fi
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONNOUSERSITE=1
"$PYTHON" -B "$PACKAGE/experiments/EXP03_morris_vs_sobol/run_job.py" "${ARGS[@]}"
