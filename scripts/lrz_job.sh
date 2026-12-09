#!/bin/bash
# Example only: verify partition, resource limits, modules and scratch policy.
#SBATCH --job-name=configuration-g
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=00:30:00

set -euo pipefail
: "${G_PACKAGE_ROOT:?Set G_PACKAGE_ROOT to the package directory}"
: "${G_CONFIG:?Set G_CONFIG to an experiment JSON path}"
: "${G_OUTPUT_DIR:?Set G_OUTPUT_DIR to a new output directory}"
: "${SLURM_CPUS_PER_TASK:?Request CPUs with sbatch --cpus-per-task}"
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
cd "$G_PACKAGE_ROOT"
.venv/bin/python backend/run_configuration_g.py \
  --config "$G_CONFIG" --output-dir "$G_OUTPUT_DIR" --jobs "$SLURM_CPUS_PER_TASK"
