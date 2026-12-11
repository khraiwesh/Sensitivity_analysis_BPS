#!/usr/bin/env bash
set -euo pipefail

if [[ "${1:-}" != "--execute-approved" || $# -ne 1 ]]; then
    echo "Not running: explicit supervisor approval and --execute-approved are required." >&2
    exit 2
fi
: "${EXP04_PYTHON:?Set EXP04_PYTHON to the isolated Python executable}"
: "${EXP04_STORE:?Set EXP04_STORE to a new persistent pilot directory outside the package}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
if [[ -n "${SIMULATION_GUARD_MARKER:-}" || "${PYTHONPATH:-}" == *no_simulation_guard* ]]; then
    echo "Remove the offline no-simulation guard only after pilot approval." >&2
    exit 2
fi
"$EXP04_PYTHON" -B scripts/verify_package.py --check-dependencies
mkdir -p "$EXP04_STORE/logs"
ATTEMPT="$(mktemp -d "$EXP04_STORE/logs/pilot.XXXXXXXX")"
for group in TRD RC GW AD AC; do
    /usr/bin/time -v "$EXP04_PYTHON" -B experiments/EXP04_individual_parameters/run_exp04.py morris \
        --dataset BPIC_2012 --group "$group" --trajectories 1 --engineering-smoke \
        --sampling-seed 100 --calendar-seed 100 --cases 100 --replications 1 \
        --simulation-seed 100 --workers 2 --batch-size 2 --store "$EXP04_STORE" \
        >"$ATTEMPT/${group}.log" 2>"$ATTEMPT/${group}.time.log"
done
/usr/bin/time -v "$EXP04_PYTHON" -B experiments/EXP04_individual_parameters/run_exp04.py rn \
    --dataset BPIC_2012 --calendar-seed 100 --cases 100 --replications 1 \
    --simulation-seed 100 --workers 2 --batch-size 2 --store "$EXP04_STORE" \
    >"$ATTEMPT/RN.log" 2>"$ATTEMPT/RN.time.log"
/usr/bin/time -v "$EXP04_PYTHON" -B experiments/EXP04_individual_parameters/analyze_exp04.py \
    --store "$EXP04_STORE" --output "$ATTEMPT/reports" \
    >"$ATTEMPT/analysis.log" 2>"$ATTEMPT/analysis.time.log"
echo "Pilot finished. Inspect diagnostics, recovery reuse, and reports before acceptance."
