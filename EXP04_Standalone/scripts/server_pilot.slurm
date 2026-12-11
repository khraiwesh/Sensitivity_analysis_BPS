#!/usr/bin/env bash
#SBATCH --job-name=exp04-pilot
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=04:00:00
#SBATCH --output=exp04-pilot-%j.out
#SBATCH --error=exp04-pilot-%j.err
set -euo pipefail

# Copy this template outside the package and obtain supervisor approval before
# submitting. Adjust memory/time to server policy; these are not measurements.
: "${EXP04_PACKAGE:?Set EXP04_PACKAGE to the verified standalone package}"
: "${EXP04_PYTHON:?Set EXP04_PYTHON to the isolated Python executable}"
: "${EXP04_STORE:?Set EXP04_STORE to a persistent pilot directory}"
if [[ "${EXP04_APPROVED:-}" != "yes" ]]; then
    echo "Pilot is not authorized: EXP04_APPROVED must be yes." >&2
    exit 2
fi
bash "$EXP04_PACKAGE/scripts/server_pilot.sh" --execute-approved
