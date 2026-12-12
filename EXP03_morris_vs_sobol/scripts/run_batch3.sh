#!/usr/bin/env bash
# EXP03 Sobol batch 3 (approved by Samira 2026-12-11 16:46):
#   (a) N16 cost pilots for ACR and BPIC_2017 (seed 100, both gateway variants)
#   (b) BPIC_2012 seed-100 sample-size ladder N16 -> N32 -> N64 -> N128 by nested extension
# Sepsis is not included: commit 9ec6516 has no Sepsis entry in model_fingerprints.json (ISSUE-3).
cd ~/exp03-package && . .venv/bin/activate
set -eo pipefail
PKG=$PWD; EXP=$PKG/experiments/EXP03_morris_vs_sobol; R=~/exp03-runs; L=$R/lrz_job_exp03_lf.sh
B=$R/batch3; mkdir -p "$B/logs" "$R/plans"
exec > >(tee -a "$B/logs/console.txt") 2>&1
trap 'echo "== FAILED at line $LINENO"' ERR
echo "== BATCH START $(date -u '+%F %T') UTC"; git -C "$PKG" log -1 --oneline; sha256sum "$L"

python - <<'PY'
import json, os
R = os.path.expanduser("~/exp03-runs")
base = json.load(open(os.path.expanduser(
    "~/exp03-package/experiments/EXP03_morris_vs_sobol/sobol_initial_bpic2012_n16.template.json")))
json.dump(dict(base, datasets=["ACR", "BPIC_2017"]), open(f"{R}/plans/pilots_acr_bpic2017_s100_n16.json", "w"), indent=2)
for n in (32, 64, 128):
    json.dump(dict(base, sobol_n=n), open(f"{R}/plans/bpic2012_s100_n{n}.json", "w"), indent=2)
PY
sha256sum "$R"/plans/*.json

echo "epoch,system_used_mb,python_rss_mb" > "$B/logs/memory_samples.csv"
( while true; do echo "$(date +%s),$(free -m | awk '/Mem:/{print $3}'),$(ps -u "$USER" -o rss=,comm= | awk '$2 ~ /^python/ {s+=$1} END{print int(s/1024)}')"; sleep 5; done ) >> "$B/logs/memory_samples.csv" &
SAMPLER=$!
trap 'kill $SAMPLER 2>/dev/null || true' EXIT
echo "stage,job,scheduled,reused,newly_executed,wall_seconds" > "$B/logs/walltime.csv"

prepare() {  # plan stage
  python -B "$EXP/prepare_jobs.py" --plan "$1" --models "$PKG/models/models.json" \
    --jobs "$R/$2/jobs" --outputs "$R/$2/outputs" > "$B/logs/prepare_$2.txt" 2>&1
  echo "== PREPARE $2: $(tail -1 "$B/logs/prepare_$2.txt")"
}

preflight_pair() {  # stage dataset
  local M="$R/$1/jobs/jobs.json"
  for v in with without; do
    python -B "$EXP/run_job.py" --manifest "$M" --job-id "${2}_sobol_s100_${v}_gateway" \
      --phase preflight --workers 2 > "$B/logs/preflight_$1_${2}_$v.txt" 2>&1
    echo "== PREFLIGHT $1 $2 $v passed"
  done
  python -B "$EXP/validate_preflight_pairs.py" --manifest "$M" --with-id "${2}_sobol_s100_with_gateway" \
    --without-id "${2}_sobol_s100_without_gateway" > "$B/logs/pair_$1_$2.txt" 2>&1
  echo "== PAIR $1 $2: $(tr -d ' \n' < "$B/logs/pair_$1_$2.txt" | grep -o '{.*}')"
}

extend() {  # source_stage target_stage job_id
  python -B "$EXP/prepare_extension.py" --source-manifest "$R/$1/jobs/jobs.json" --source-job-id "$3" \
    --target-manifest "$R/$2/jobs/jobs.json" --target-job-id "$3" > "$B/logs/extension_$2_$3.txt" 2>&1
  echo "== EXTENSION $1 -> $2 $3: $(tail -1 "$B/logs/extension_$2_$3.txt")"
}

simulate() {  # stage job_id
  local s w
  s=$(date +%s); echo "== START $1 $2 $(date -u +%T) UTC"
  if ! PACKAGE="$PKG" MANIFEST="$R/$1/jobs/jobs.json" JOB_ID="$2" PHASE=simulate WORKERS=2 APPROVE_SIMULATION=YES \
       bash "$L" > "$B/logs/simulate_$1_$2.txt" 2>&1; then
    echo "== STOPPED: simulation failed for $1 $2"; tail -15 "$B/logs/simulate_$1_$2.txt"; exit 1
  fi
  w=$(( $(date +%s) - s ))
  python -c "import json,sys;e=json.load(open(sys.argv[1]));print('== END $1 $2 wall=${w}s', {k:e.get(k) for k in ['status','scheduled','reused','newly_executed','failed','invalidated','pending']});open(sys.argv[2],'a').write(f\"$1,$2,{e['scheduled']},{e['reused']},{e['newly_executed']},$w\n\")" \
    "$R/$1/outputs/$2/execution.json" "$B/logs/walltime.csv"
}

# (a) cost pilots: ACR and BPIC_2017, N16
P=stage3_pilots_acr_bpic2017_n16
prepare "$R/plans/pilots_acr_bpic2017_s100_n16.json" $P
for d in ACR BPIC_2017; do
  preflight_pair $P $d
  for v in with without; do simulate $P "${d}_sobol_s100_${v}_gateway"; done
done

# (b) BPIC_2012 ladder N16 -> N32 -> N64 -> N128 (nested extensions, seed 100)
PREV=stage2_bpic2012_n16
for n in 32 64 128; do
  S=stage4_bpic2012_n$n
  prepare "$R/plans/bpic2012_s100_n$n.json" $S
  preflight_pair $S BPIC_2012
  for v in with without; do extend $PREV $S "BPIC_2012_sobol_s100_${v}_gateway"; done
  for v in with without; do simulate $S "BPIC_2012_sobol_s100_${v}_gateway"; done
  PREV=$S
done

echo "== DISK"; du -sh "$R"/stage3_* "$R"/stage4_* | tee "$B/logs/disk.txt"; df -h "$HOME" | tail -1 | tee -a "$B/logs/disk.txt"
echo "== PEAK MEMORY (MB)"; awk -F, 'NR>1{if($2>a)a=$2; if($3>b)b=$3} END{print "system_used_peak="a, "python_rss_peak="b}' "$B/logs/memory_samples.csv" | tee -a "$B/logs/disk.txt"
echo "== WALLTIME"; cat "$B/logs/walltime.csv"
echo "== ALL DONE $(date -u '+%F %T') UTC"
