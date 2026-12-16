#!/usr/bin/env bash
# Batch 6 (EXP03 Sobol, frozen package 9ec6516): independent sampling seeds 200 and 300 for ACR, BPIC_2012 and
# BPIC_2017, with and without gateways, nested ladder N16 -> N32 -> N64 -> N128 (Samira Khraiwesh, email
# 2026-12-14 13:19: start with N16-N128, keep the nested sampling so that larger N can be added later).
# Same settings as seed 100 except the sampling seed (calendar seed 100, allocation seed 7, simulation seed 100,
# 3,000 cases, K1, WORKERS=2). Order: seed 200 (ACR, BPIC_2012, BPIC_2017), then seed 300 (same order).
# Each N16 stage is prepared from scratch; N32..N128 are nested extensions of the previous rung (prepare_extension).
# Memory and disk guards as in batch 5. Export + ~/batch6_results.tar.gz. Re-running the same command resumes.
set -uo pipefail
USER=${USER:-$(id -un)}; export USER
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
R=$HOME/exp03-runs; B=$R/batch6; mkdir -p "$B/logs" "$R/plans"
exec 9>"$R/.batch.lock"; flock -n 9 || { echo "== REFUSED: another batch holds $R/.batch.lock"; exit 1; }
exec > >(tee -a "$B/logs/console.txt") 2>&1
OLD=$HOME/exp03-package; PY=$OLD/.venv/bin/python; PKG=$OLD; L=$R/lrz_job_exp03_lf.sh
EXP=$PKG/experiments/EXP03_morris_vs_sobol
# Overridable only for Claude's local dry run; defaults = the real campaign.
TEMPLATE=${TEMPLATE:-sobol_initial_bpic2012_n16.template.json}
SEEDS=${SEEDS:-200 300}; DATASETS=${DATASETS:-ACR BPIC_2012 BPIC_2017}; LADDER=${LADDER:-16 32 64 128}
MEM_FACTOR=${MEM_FACTOR:-2.2}  # seed 100: ACR N64->N128 peak ratios 1.93/1.74 (BPIC 2012/2017 at >=2 GB: 1.83-2.09)
E3_COMMIT=9ec6516930eef2eb96448707a7721d325afa8e15
echo "== BATCH6 START $(date -u '+%F %T') UTC — seeds: $SEEDS; datasets: $DATASETS; N: $LADDER"
if pgrep -u "$USER" -f "run_job.py|run_exp04.py|exp04_paired_validation.py" > /dev/null; then echo "== REFUSED: another job is running"; exit 1; fi
[ "$(git -C "$OLD" rev-parse HEAD 2>/dev/null)" = "$E3_COMMIT" ] || { echo "== REFUSED: $OLD is not at $E3_COMMIT"; exit 1; }
df -h "$HOME" | tail -1; free -m | head -2
MEMTOTAL_MB=$(free -m | awk '/Mem:/{print $2}')

[ -f "$B/logs/memory_samples.csv" ] || echo "epoch,system_used_mb,python_rss_mb" > "$B/logs/memory_samples.csv"
( while true; do echo "$(date +%s),$(free -m | awk '/Mem:/{print $3}'),$(ps -u "$USER" -o rss=,comm= | awk '$2 ~ /^python/ {s+=$1} END{print int(s/1024)}')"; sleep 5; done ) >> "$B/logs/memory_samples.csv" &
SAMPLER=$!
trap 'kill $SAMPLER 2>/dev/null || true' EXIT
peak_since() { awk -F, -v t="$1" 'NR>1 && $1>=t {if($2>m)m=$2} END{print m+0}' "$B/logs/memory_samples.csv"; }
declare -A STATUS
[ -f "$B/logs/walltime.csv" ] || echo "stage,job,scheduled,reused,newly_executed,wall_seconds,peak_system_mb" > "$B/logs/walltime.csv"

job() { echo "${1}_sobol_s${2}_${3}_gateway"; }   # dataset seed with|without
prepare() {  # plan stage (re-run safe)
  if [ -f "$R/$2/jobs/jobs.json" ]; then echo "== PREPARE $2: exists, reused"; return 0; fi
  "$PY" -B "$EXP/prepare_jobs.py" --plan "$1" --models "$PKG/models/models.json" \
    --jobs "$R/$2/jobs" --outputs "$R/$2/outputs" > "$B/logs/prepare_$2.txt" 2>&1 || { echo "== PREPARE $2 FAILED"; tail -5 "$B/logs/prepare_$2.txt"; return 1; }
  echo "== PREPARE $2: $(tail -1 "$B/logs/prepare_$2.txt")"
}
preflight_pair() {  # stage dataset seed
  local M="$R/$1/jobs/jobs.json" v
  for v in with without; do
    if [ -f "$R/$1/outputs/$(job $2 $3 $v)/preflight.json" ]; then echo "== PREFLIGHT $1 $v: exists, reused"; continue; fi
    "$PY" -B "$EXP/run_job.py" --manifest "$M" --job-id "$(job $2 $3 $v)" --phase preflight --workers 2 \
      > "$B/logs/preflight_$1_$v.txt" 2>&1 || { echo "== PREFLIGHT $1 $v FAILED"; tail -5 "$B/logs/preflight_$1_$v.txt"; return 1; }
    echo "== PREFLIGHT $1 $v passed"
  done
  "$PY" -B "$EXP/validate_preflight_pairs.py" --manifest "$M" --with-id "$(job $2 $3 with)" \
    --without-id "$(job $2 $3 without)" > "$B/logs/pair_$1.txt" 2>&1 || { echo "== PAIR $1 FAILED"; cat "$B/logs/pair_$1.txt"; return 1; }
  echo "== PAIR $1: $(tr -d ' \n' < "$B/logs/pair_$1.txt" | grep -o '{.*}')"
}
extend() {  # source_stage target_stage job_id
  "$PY" -B "$EXP/prepare_extension.py" --source-manifest "$R/$1/jobs/jobs.json" --source-job-id "$3" \
    --target-manifest "$R/$2/jobs/jobs.json" --target-job-id "$3" > "$B/logs/extension_$2_$3.txt" 2>&1 \
    || { echo "== EXTENSION $1 -> $2 $3 FAILED"; tail -5 "$B/logs/extension_$2_$3.txt"; return 1; }
  echo "== EXTENSION $1 -> $2 $3: $(tail -1 "$B/logs/extension_$2_$3.txt")"
}
exec_status() {  # execution.json -> "status pending" ("none" if missing)
  [ -f "$1" ] || { echo none; return; }
  "$PY" -c "import json,sys;e=json.load(open(sys.argv[1]));print(e.get('status'), e.get('pending'))" "$1"
}
simulate() {  # stage job_id
  local s w pk
  s=$(date +%s); echo "== START $1 $2 $(date -u +%T) UTC"
  if ! PACKAGE="$PKG" MANIFEST="$R/$1/jobs/jobs.json" JOB_ID="$2" PHASE=simulate WORKERS=2 APPROVE_SIMULATION=YES \
       bash "$L" > "$B/logs/simulate_$1_$2.txt" 2>&1; then
    echo "== SIMULATION FAILED $1 $2"; tail -15 "$B/logs/simulate_$1_$2.txt"; return 1
  fi
  w=$(( $(date +%s) - s )); pk=$(peak_since "$s")
  "$PY" -c "import json,sys;e=json.load(open(sys.argv[1]));print('== END $1 $2 wall=${w}s peak_system_mb=$pk', {k:e.get(k) for k in ['status','scheduled','reused','newly_executed','failed','invalidated','pending']});open(sys.argv[2],'a').write(f\"$1,$2,{e['scheduled']},{e['reused']},{e['newly_executed']},$w,$pk\n\")" \
    "$R/$1/outputs/$2/execution.json" "$B/logs/walltime.csv"
}
LAST_PEAK=0; LAST_SIZE_KB=0; STOP_REASON=""; ALL_STAGES=""
ladder_step() {  # dataset seed stage prev_stage(or "-") n
  local D=$1 SEED=$2 S=$3 PREV=$4 n=$5 v t0 free_kb need_kb pred st
  ALL_STAGES="$ALL_STAGES $S"
  if [ "$(exec_status "$R/$S/outputs/$(job $D $SEED with)/execution.json")" = "finished 0" ] \
     && [ "$(exec_status "$R/$S/outputs/$(job $D $SEED without)/execution.json")" = "finished 0" ]; then
    echo "== STEP $S already finished — skipped"; LAST_SIZE_KB=$(du -sk "$R/$S" | cut -f1)
    LAST_PEAK=$(awk -F, -v s="$S" '$1==s {if($7>m)m=$7} END{print m+0}' "$B/logs/walltime.csv"); return 0; fi
  pred=$(awk -v p="$LAST_PEAK" -v f="$MEM_FACTOR" 'BEGIN{printf "%d", p*f}')
  if [ "$LAST_PEAK" -gt 0 ] && [ "$pred" -gt $(( MEMTOTAL_MB - 1500 )) ]; then
    STOP_REASON="memory guard: predicted peak ${pred} MB for N$n > RAM ${MEMTOTAL_MB} MB - 1500 MB (last peak ${LAST_PEAK} MB)"; return 2; fi
  free_kb=$(df -k --output=avail "$HOME" | tail -1); need_kb=$(( LAST_SIZE_KB * 2 + LAST_SIZE_KB / 5 + 10485760 ))
  if [ "$free_kb" -lt "$need_kb" ]; then STOP_REASON="disk guard: free ${free_kb} KB < estimated ${need_kb} KB for N$n"; return 2; fi
  t0=$(date +%s)
  prepare "$R/plans/$(echo "$D" | tr 'A-Z' 'a-z')_s${SEED}_n$n.json" $S || return 1
  preflight_pair $S $D $SEED || return 1
  if [ "$PREV" != "-" ]; then
    for v in with without; do
      st=$(exec_status "$R/$S/outputs/$(job $D $SEED $v)/execution.json")
      case "$st" in none|extension_preparing*) extend $PREV $S "$(job $D $SEED $v)" || return 1;;
        *) echo "== EXTENSION $S $v: adopted earlier ($st), resuming";; esac
    done
  fi
  for v in with without; do
    [ "$(exec_status "$R/$S/outputs/$(job $D $SEED $v)/execution.json")" = "finished 0" ] && { echo "== $S $v already finished"; continue; }
    simulate $S "$(job $D $SEED $v)" || return 1
  done
  LAST_PEAK=$(peak_since "$t0"); LAST_SIZE_KB=$(du -sk "$R/$S" | cut -f1)
  echo "== STEP $S done: stage size $(du -sh "$R/$S" | cut -f1), peak system memory ${LAST_PEAK} MB" | tee -a "$B/logs/disk.txt"
  df -h "$HOME" | tail -1 | tee -a "$B/logs/disk.txt"
}
run_ladder() {  # dataset seed
  local D=$1 SEED=$2 n prev="-" rc P
  P=stage8_s${SEED}_$(echo "$D" | tr 'A-Z' 'a-z')
  LAST_PEAK=0; LAST_SIZE_KB=0; STOP_REASON=""
  "$PY" -c "
import json, sys
base = json.load(open(sys.argv[1]))
for n in map(int, sys.argv[3].split()):
    json.dump(dict(base, datasets=[sys.argv[4]], sampling_seeds=[int(sys.argv[5])], sobol_n=n),
              open(f'{sys.argv[2]}/{sys.argv[4].lower()}_s{sys.argv[5]}_n{n}.json', 'w'), indent=2)
" "$EXP/$TEMPLATE" "$R/plans" "$LADDER" "$D" "$SEED"
  echo "== LADDER $D seed $SEED: N $LADDER $(date -u +%T) UTC"
  for n in $LADDER; do
    ladder_step "$D" "$SEED" "${P}_n$n" "$prev" "$n"; rc=$?
    if [ $rc -ne 0 ]; then
      [ $rc -eq 2 ] && echo "== LADDER $D s$SEED STOPPED BEFORE N$n — $STOP_REASON" || echo "== LADDER $D s$SEED STOPPED at N$n (failure)"
      STATUS[ladder_${D}_s$SEED]="STOPPED at N$n: ${STOP_REASON:-failure}"; return 1
    fi
    prev=${P}_n$n
  done
  STATUS[ladder_${D}_s$SEED]="completed (N $LADDER)"
}
for seed in $SEEDS; do for d in $DATASETS; do run_ladder "$d" "$seed"; done; done

echo "== EXPORT $(date -u +%T) UTC"
STAGES=""; for s in $ALL_STAGES; do [ -d "$R/$s/outputs" ] && STAGES="$STAGES $s"; done
EXPORT=$R/exports/exp03_sobol_export_seeds200_300_$(date -u +%Y%m%dT%H%M%SZ).json
"$PY" -B "$R/export_indices.py" --package "$OLD" --runs "$R" --output "$EXPORT" $STAGES > "$B/logs/export.txt" 2>&1 \
  && echo "== EXPORT OK $(sha256sum "$EXPORT")" || echo "== EXPORT FAILED (unfinished stages are reported in export.txt)"
tail -3 "$B/logs/export.txt"
echo "== DISK"; du -sh $(for s in $STAGES; do echo "$R/$s"; done) 2>/dev/null | tee -a "$B/logs/disk.txt"; df -h "$HOME" | tail -1 | tee -a "$B/logs/disk.txt"
echo "== WALLTIME"; cat "$B/logs/walltime.csv"
small_files() {
  local s
  for s in "$@"; do
    [ -d "$R/$s" ] || continue
    find "$R/$s/jobs" -name '*.json' 2>/dev/null
    find "$R/$s/outputs" -maxdepth 2 -type f \( -name execution.json -o -name preflight.json -o -name preflight_config.json \
      -o -name simulation_config.json -o -name expected_design.json -o -name preflight.log -o -name extension_ledger.json \) 2>/dev/null
  done
}
for k in "${!STATUS[@]}"; do echo "$k=${STATUS[$k]}"; done | sort | tee "$B/logs/status.txt"
( cd "$HOME" && tar czf batch6_results.tar.gz exp03-runs/batch6 exp03-runs/exports exp03-runs/plans \
    $(small_files $STAGES | sed "s|^$HOME/||") 2>/dev/null )
ls -la "$HOME/batch6_results.tar.gz"
echo "== BATCH6 END $(date -u '+%F %T') UTC — $(for k in $(echo "${!STATUS[@]}" | tr ' ' '\n' | sort); do printf '%s: %s; ' "$k" "${STATUS[$k]}"; done)"
