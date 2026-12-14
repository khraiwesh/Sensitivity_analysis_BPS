#!/usr/bin/env bash
# Batch 5 — decisions in Samira's emails of 2026-12-13 (~13:30):
#   PART A  EXP04 validation of the corrected package (commit 7305bb7), per the package's STUDENT_GUIDE.md and
#           experiments/EXP04_paired_validation.md:
#           A1 separate copy of the corrected package (c936d30 package, venv and pilot outputs stay unchanged)
#           A2 Linux regression tests (guarded, no simulation), incl. POSIX-symlink importer test and the
#              EXP03-source integration test (clean EXP03 checkout at 9ec6516)
#           A3 recovery validation on a COPY of the pilot store (must execute 0 simulations) + corrected reanalysis
#           A4 corrected screening importer on a real completed EXP03 job (stage1_bpic2012_n4, 100 cases), guarded
#           A5 paired execution-equivalence validation: prepare (guarded) + compare (14 simulations, approved by
#              Samira, email 2026-12-12 18:17)
#   PART B  EXP03 Sobol ladders on the frozen package 9ec6516, one dataset at a time, nested extensions of
#           stage3_pilots_acr_bpic2017_n16, with memory and disk guards:
#           B1 ACR  N32 -> N64 -> N128 (memory-limited: ~6.6 MB RAM per ACR configuration, all configurations are
#              loaded at once, so N256 would need ~21 GB of the 17 GiB RAM — see the batch-5 audit)
#           B2 BPIC_2017 N32 -> ... -> N1024
#   Export + ~/batch5_results.tar.gz. Part A never blocks Part B. Re-running the same command resumes.
set -uo pipefail
USER=${USER:-$(id -un)}; export USER
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH" GIT_TERMINAL_PROMPT=0
R=$HOME/exp03-runs; B=$R/batch5; mkdir -p "$B/logs" "$R/plans"
exec > >(tee -a "$B/logs/console.txt") 2>&1
OLD=$HOME/exp03-package; PY=$OLD/.venv/bin/python; PKG=$OLD; L=$R/lrz_job_exp03_lf.sh
# Overridable only for Claude's local dry run; defaults = the real campaign.
TEMPLATE=${TEMPLATE:-sobol_initial_bpic2012_n16.template.json}
LADDER_ACR=${LADDER_ACR:-32 64 128}; LADDER_B17=${LADDER_B17:-32 64 128 256 512 1024}
LADDER_SOURCE=${LADDER_SOURCE:-stage3_pilots_acr_bpic2017_n16}; IMPORT_STAGE=${IMPORT_STAGE:-stage1_bpic2012_n4}
MEM_FACTOR=${MEM_FACTOR:-2.5}  # predicted next peak = factor x last stage peak (BPIC 2012 job-start peaks grew 1.7x and 2.1x per doubling)
E4_COMMIT=7305bb72c0d12109ec0fce3206377b08ba5a4468; E3_COMMIT=9ec6516930eef2eb96448707a7721d325afa8e15
E4_REPO=${E4_REPO:-https://github.com/khraiwesh/Sensitivity_analysis_BPS.git}
SRC4=$HOME/exp04-src-v2; PKG4=$HOME/EXP04_Standalone_v2; PY4=$HOME/venvs/exp04/bin/python
E3SRC=$HOME/published-exp03-9ec6516; V=$HOME/exp04-validation-v2
PILOT_STORE=$HOME/exp04-results/bpic2012-server-pilot
APPROVAL="Samira Khraiwesh, email 2026-12-12 18:17: paired validation with 14 simulations approved"
echo "== BATCH5 START $(date -u '+%F %T') UTC"
if pgrep -u "$USER" -f "run_job.py|run_exp04.py|exp04_paired_validation.py" > /dev/null; then echo "== REFUSED: another job is running"; exit 1; fi
df -h "$HOME" | tail -1; free -m | head -2
MEMTOTAL_MB=$(free -m | awk '/Mem:/{print $2}')

[ -f "$B/logs/memory_samples.csv" ] || echo "epoch,system_used_mb,python_rss_mb" > "$B/logs/memory_samples.csv"
( while true; do echo "$(date +%s),$(free -m | awk '/Mem:/{print $3}'),$(ps -u "$USER" -o rss=,comm= | awk '$2 ~ /^python/ {s+=$1} END{print int(s/1024)}')"; sleep 5; done ) >> "$B/logs/memory_samples.csv" &
SAMPLER=$!
trap 'kill $SAMPLER 2>/dev/null || true' EXIT
peak_since() { awk -F, -v t="$1" 'NR>1 && $1>=t {if($2>m)m=$2} END{print m+0}' "$B/logs/memory_samples.csv"; }
declare -A STATUS

# ======================= PART A: EXP04 validation =======================
if [ -f "$B/logs/status_partA.txt" ]; then
  echo "== PART A already done (status_partA.txt exists) — skipped"; cat "$B/logs/status_partA.txt"
else
echo "== PART A EXP04 validation $(date -u +%T) UTC"
mkdir -p "$V/logs"
guard_env() {  # prints the guarded environment as exports for a subshell
  echo "export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH='$PKG4/scripts/no_simulation_guard:$PKG4/backend' SIMULATION_GUARD_MARKER='$V/no_simulation_$1.marker'"
}
a_setup() {
  if [ ! -d "$SRC4/.git" ]; then git clone -q --no-hardlinks --no-checkout "$HOME/exp04-src" "$SRC4" || return 1; fi
  git -C "$SRC4" cat-file -e "$E4_COMMIT^{commit}" 2>/dev/null \
    || timeout 300 git -C "$SRC4" fetch -q "$E4_REPO" configuration-g-exp04-standalone || return 1
  git -C "$SRC4" checkout -q --detach "$E4_COMMIT" || return 1
  [ "$(git -C "$SRC4" rev-parse HEAD)" = "$E4_COMMIT" ] && [ -z "$(git -C "$SRC4" status --porcelain)" ] || { echo "EXP04 source not clean at $E4_COMMIT"; return 1; }
  if [ ! -d "$PKG4" ]; then cp -a "$SRC4/EXP04_Standalone" "$PKG4" || return 1; fi
  diff -r -q "$SRC4/EXP04_Standalone" "$PKG4" || { echo "package copy differs from commit"; return 1; }
  if [ ! -d "$E3SRC/.git" ]; then git clone -q --no-hardlinks "$OLD" "$E3SRC" || return 1; git -C "$E3SRC" checkout -q --detach "$E3_COMMIT" || return 1; fi
  [ "$(git -C "$E3SRC" rev-parse HEAD)" = "$E3_COMMIT" ] && [ -z "$(git -C "$E3SRC" status --porcelain)" ] || { echo "EXP03 source not clean at $E3_COMMIT"; return 1; }
  echo "EXP04 corrected package $PKG4 @ $E4_COMMIT; EXP03 clean source $E3SRC @ $E3_COMMIT; python $($PY4 -VV)"
}
if a_setup > "$V/logs/A1_setup.txt" 2>&1; then STATUS[A1_setup]=ok; else STATUS[A1_setup]=FAILED; fi
cat "$V/logs/A1_setup.txt"

if [ "${STATUS[A1_setup]}" = ok ]; then
  # ---- A2 Linux regression tests (guarded). The EXP03 checkout stays writable here: the integration test copies it
  #      (copytree keeps modes) and writes into the copy. It is made read-only afterwards (before A5).
  chmod -R u+w "$E3SRC"
  rm -f "$V"/logs/A2_*.txt "$V"/no_simulation_A2*.marker
  declare -A A2RC
  a2() {  # name, command... (guarded, run from the package copy)
    ( cd "$PKG4" && eval "$(guard_env A2)" && "${@:2}" ) > "$V/logs/A2_$1.txt" 2>&1; A2RC[$1]=$?
  }
  a2 pip_check "$PY4" -m pip check
  a2 verify_package "$PY4" -B scripts/verify_package.py --check-dependencies
  a2 generation_preflight "$PY4" -B experiments/EXP04_individual_parameters/validate_generation.py
  a2 tests_exp04 env EXP03_SOURCE_PACKAGE="$E3SRC" "$PY4" -B -m unittest discover -s backend/tests -p 'test_exp04*.py'
  a2 tests_completion "$PY4" -B -m unittest discover -s backend/tests -p 'test_completion_diagnostics.py'
  a2 tests_paired "$PY4" -B -m unittest backend.tests.test_exp04_paired_validation -v
  # test_exp04_paired_validation's lock-policy test reads the EXP03 lock from the package's PARENT directory
  # (repository layout); a separate package copy has no such file. Run that module also from the clean checkout.
  ( cd "$SRC4/EXP04_Standalone" && export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
      PYTHONPATH="$SRC4/EXP04_Standalone/scripts/no_simulation_guard:$SRC4/EXP04_Standalone/backend" \
      SIMULATION_GUARD_MARKER="$V/no_simulation_A2b.marker" &&
    "$PY4" -B -m unittest backend.tests.test_exp04_paired_validation -v ) > "$V/logs/A2_tests_paired_in_checkout.txt" 2>&1
  A2RC[tests_paired_in_checkout]=$?
  [ -z "$(git -C "$SRC4" status --porcelain)" ] || A2RC[tests_paired_in_checkout]=99
  chmod -R a-w "$E3SRC"
  for k in "${!A2RC[@]}"; do echo "A2 $k exit=${A2RC[$k]}: $(grep -E '^(Ran |OK|FAILED|No broken|Verified|All pinned)' "$V/logs/A2_$k.txt" | tr '\n' ' ')"; done | sort | tee "$V/logs/A2_summary.txt"
  only_lock_error() {  # log: exactly one error, the repository-layout lock test
    grep -qx "FAILED (errors=1)" "$1" && [ "$(grep -cE '^(ERROR|FAIL):' "$1")" -eq 1 ] \
      && grep -qE '^ERROR: test_published_dependency_lock_differences_are_explicit' "$1"
  }
  ok=1
  for k in pip_check verify_package generation_preflight tests_completion tests_paired_in_checkout; do [ "${A2RC[$k]}" -eq 0 ] || ok=0; done
  for k in tests_exp04 tests_paired; do
    [ "${A2RC[$k]}" -eq 0 ] && grep -qE '^OK' "$V/logs/A2_$k.txt" && continue
    only_lock_error "$V/logs/A2_$k.txt" || ok=0
  done
  grep -qE '^Ran [1-9][0-9]* test' "$V/logs/A2_tests_exp04.txt" || ok=0
  ls "$V"/no_simulation_A2*.marker > /dev/null 2>&1 && ok=0
  if [ $ok = 1 ]; then
    if [ "${A2RC[tests_exp04]}" -eq 0 ] && [ "${A2RC[tests_paired]}" -eq 0 ]; then STATUS[A2_tests]=passed
    else STATUS[A2_tests]="passed (lock-layout test passes only in the repository checkout)"; fi
  else STATUS[A2_tests]=FAILED; fi

  # ---- A3 recovery validation on a copy of the pilot store + corrected reanalysis ----
  if [ -d "$PILOT_STORE" ]; then
    ( cd "$PILOT_STORE" && find . -type f -print0 | sort -z | xargs -0 sha256sum ) > "$V/logs/A3_original_store_before.sha256"
    rm -rf "$V/pilot_store_copy"
    if cp -a "$PILOT_STORE" "$V/pilot_store_copy" && ( cd "$V/pilot_store_copy" && sha256sum --quiet -c "$V/logs/A3_original_store_before.sha256" ); then
      ls -d "$V"/pilot_store_copy/logs/pilot.* > "$V/logs/A3_attempts_before.txt"
      s=$(date +%s)
      ( unset SIMULATION_GUARD_MARKER PYTHONPATH; export EXP04_PYTHON="$PY4" EXP04_STORE="$V/pilot_store_copy"
        bash "$PKG4/scripts/server_pilot.sh" --execute-approved ) > "$V/logs/A3_recovery_rerun.txt" 2>&1 \
        && STATUS[A3_recovery]=finished || STATUS[A3_recovery]=FAILED
      echo "A3 wall $(( $(date +%s)-s )) s"; tail -2 "$V/logs/A3_recovery_rerun.txt"
      NEW=$(ls -d "$V"/pilot_store_copy/logs/pilot.* | grep -vxF -f "$V/logs/A3_attempts_before.txt")
      echo "new attempt: $NEW"
      "$PY4" - "$NEW" > "$V/logs/A3_reuse_check.txt" 2>&1 <<'PY'
import json, re, sys
from pathlib import Path
d = Path(sys.argv[1]); total = 0; ok = True
for g in ("TRD", "RC", "GW", "AD", "AC", "RN"):
    text = (d / f"{g}.log").read_text()
    ex = [int(x) for x in re.findall(r'"executed_replications":\s*(\d+)', text)]
    ru = [int(x) for x in re.findall(r'"reused_replications":\s*(\d+)', text)]
    print(g, "executed", ex, "reused", ru)
    if not ex: ok = False
    total += sum(ex)
print("TOTAL_EXECUTED", total)
sys.exit(0 if ok and total == 0 else 1)
PY
      [ $? -eq 0 ] && STATUS[A3_zero_new_simulations]=yes || STATUS[A3_zero_new_simulations]=NO
      cat "$V/logs/A3_reuse_check.txt"
    else STATUS[A3_recovery]="FAILED (copy of the pilot store incomplete)"; fi
    ( cd "$PILOT_STORE" && find . -type f -print0 | sort -z | xargs -0 sha256sum ) > "$V/logs/A3_original_store_after.sha256"
    cmp -s "$V/logs/A3_original_store_before.sha256" "$V/logs/A3_original_store_after.sha256" \
      && STATUS[A3_original_store_unchanged]=yes || STATUS[A3_original_store_unchanged]=NO
  else STATUS[A3_recovery]="SKIPPED (no pilot store)"; fi

  # ---- A4 corrected screening importer on a real completed EXP03 job (offline, guarded) ----
  for v in with without; do
    J="BPIC_2012_sobol_s100_${v}_gateway"
    cat > "$V/exp03_import_${v}.json" <<EOF
{
  "schema_version": 1,
  "format": "exp03_recovery_job",
  "source_package": "$OLD",
  "source_python": "$OLD/.venv/bin/python",
  "jobs_manifest": "$R/$IMPORT_STAGE/jobs/jobs.json",
  "job_id": "$J"
}
EOF
    rm -rf "$V/reports_with_exp03_import_$v"
    ( cd "$PKG4" && eval "$(guard_env A4_$v)" && rm -f "$SIMULATION_GUARD_MARKER" &&
      "$PY4" -B experiments/EXP04_individual_parameters/analyze_exp04.py --store "$V/pilot_store_copy" \
        --output "$V/reports_with_exp03_import_$v" --screening-results "$V/exp03_import_${v}.json" &&
      [ ! -e "$SIMULATION_GUARD_MARKER" ] ) > "$V/logs/A4_import_$v.txt" 2>&1 \
      && STATUS[A4_import_$v]=ok || STATUS[A4_import_$v]=FAILED
    tail -3 "$V/logs/A4_import_$v.txt"
  done

  # ---- A5 paired validation: prepare (guarded), then compare (14 simulations, approved) ----
  rm -rf "$V/paired"
  ( cd "$PKG4" && eval "$(guard_env A5)" && rm -f "$SIMULATION_GUARD_MARKER" &&
    "$PY4" -B scripts/exp04_paired_validation.py prepare --package-root "$PKG4" --output "$V/paired/prepared" \
      --dataset ACR --cases 100 --simulation-seed 100 --sampling-seed 100 --calendar-seed 100 \
      --start '2023-01-01T00:00:00+02:00' && [ ! -e "$SIMULATION_GUARD_MARKER" ] ) > "$V/logs/A5_prepare.txt" 2>&1 \
    && STATUS[A5_prepare]=ok || STATUS[A5_prepare]=FAILED
  tail -3 "$V/logs/A5_prepare.txt"
  if [ "${STATUS[A5_prepare]}" = ok ]; then
    s=$(date +%s)
    ( unset SIMULATION_GUARD_MARKER PYTHONPATH; export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
      "$PY4" -B "$PKG4/scripts/exp04_paired_validation.py" compare --package-root "$PKG4" --source-root "$E3SRC" \
        --prepared "$V/paired/prepared" --output "$V/paired/results" --allow-simulation \
        --approval-reference "$APPROVAL" --accept-known-lock-difference ) > "$V/logs/A5_compare.txt" 2>&1 \
      && STATUS[A5_compare]=ok || STATUS[A5_compare]=FAILED
    echo "A5 compare wall $(( $(date +%s)-s )) s"
    grep -E '"(accepted_pair_count|all_pairs_accepted|completed)"' "$V/logs/A5_compare.txt" | tail -3
    grep -q '"all_pairs_accepted": true' "$V/logs/A5_compare.txt" && STATUS[A5_all_pairs_accepted]=yes || STATUS[A5_all_pairs_accepted]=NO
  fi
fi
for k in "${!STATUS[@]}"; do echo "$k=${STATUS[$k]}"; done | sort | tee "$B/logs/status_partA.txt"
( cd "$HOME" && tar czf batch5_partA_exp04_validation.tar.gz --exclude='pilot_store_copy/records' \
    --exclude='pilot_store_copy/analysis_views' "$(basename "$V")" exp03-runs/batch5/logs 2>/dev/null )
ls -la "$HOME/batch5_partA_exp04_validation.tar.gz"
fi

# ======================= PART B: ladders (9ec6516) =======================
echo "== PART B $(date -u +%T) UTC"; df -h "$HOME" | tail -1
[ -f "$B/logs/walltime.csv" ] || echo "stage,job,scheduled,reused,newly_executed,wall_seconds,peak_system_mb" > "$B/logs/walltime.csv"
prepare() {  # plan stage (re-run safe)
  if [ -f "$R/$2/jobs/jobs.json" ]; then echo "== PREPARE $2: exists, reused"; return 0; fi
  "$PY" -B "$PKG/experiments/EXP03_morris_vs_sobol/prepare_jobs.py" --plan "$1" --models "$PKG/models/models.json" \
    --jobs "$R/$2/jobs" --outputs "$R/$2/outputs" > "$B/logs/prepare_$2.txt" 2>&1 || { echo "== PREPARE $2 FAILED"; tail -5 "$B/logs/prepare_$2.txt"; return 1; }
  echo "== PREPARE $2: $(tail -1 "$B/logs/prepare_$2.txt")"
}
preflight_pair() {  # stage dataset
  local M="$R/$1/jobs/jobs.json" EXP="$PKG/experiments/EXP03_morris_vs_sobol" v
  for v in with without; do
    if [ -f "$R/$1/outputs/${2}_sobol_s100_${v}_gateway/preflight.json" ]; then echo "== PREFLIGHT $1 $2 $v: exists, reused"; continue; fi
    "$PY" -B "$EXP/run_job.py" --manifest "$M" --job-id "${2}_sobol_s100_${v}_gateway" --phase preflight --workers 2 \
      > "$B/logs/preflight_$1_${2}_$v.txt" 2>&1 || { echo "== PREFLIGHT $1 $2 $v FAILED"; tail -5 "$B/logs/preflight_$1_${2}_$v.txt"; return 1; }
    echo "== PREFLIGHT $1 $2 $v passed"
  done
  "$PY" -B "$EXP/validate_preflight_pairs.py" --manifest "$M" --with-id "${2}_sobol_s100_with_gateway" \
    --without-id "${2}_sobol_s100_without_gateway" > "$B/logs/pair_$1_$2.txt" 2>&1 || { echo "== PAIR $1 $2 FAILED"; cat "$B/logs/pair_$1_$2.txt"; return 1; }
  echo "== PAIR $1 $2: $(tr -d ' \n' < "$B/logs/pair_$1_$2.txt" | grep -o '{.*}')"
}
extend() {  # source_stage target_stage job_id
  "$PY" -B "$PKG/experiments/EXP03_morris_vs_sobol/prepare_extension.py" --source-manifest "$R/$1/jobs/jobs.json" --source-job-id "$3" \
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
LAST_PEAK=0; LAST_SIZE_KB=0; STOP_REASON=""
ladder_step() {  # dataset stage_prefix prev_stage n
  local D=$1 S=$2_n$4 PREV=$3 n=$4 v t0 free_kb need_kb pred st
  if [ "$(exec_status "$R/$S/outputs/${D}_sobol_s100_with_gateway/execution.json")" = "finished 0" ] \
     && [ "$(exec_status "$R/$S/outputs/${D}_sobol_s100_without_gateway/execution.json")" = "finished 0" ]; then
    echo "== STEP $S already finished — skipped"; LAST_SIZE_KB=$(du -sk "$R/$S" | cut -f1); return 0; fi
  pred=$(awk -v p="$LAST_PEAK" -v f="$MEM_FACTOR" 'BEGIN{printf "%d", p*f}')
  if [ "$LAST_PEAK" -gt 0 ] && [ "$pred" -gt $(( MEMTOTAL_MB - 1500 )) ]; then
    STOP_REASON="memory guard: predicted peak ${pred} MB for N$n > RAM ${MEMTOTAL_MB} MB - 1500 MB (last peak ${LAST_PEAK} MB)"; return 2; fi
  free_kb=$(df -k --output=avail "$HOME" | tail -1); need_kb=$(( LAST_SIZE_KB * 2 + LAST_SIZE_KB / 5 + 10485760 ))
  if [ "$free_kb" -lt "$need_kb" ]; then STOP_REASON="disk guard: free ${free_kb} KB < estimated ${need_kb} KB for N$n"; return 2; fi
  t0=$(date +%s)
  prepare "$R/plans/$(echo "$D" | tr 'A-Z' 'a-z')_s100_n$n.json" $S || return 1
  preflight_pair $S $D || return 1
  for v in with without; do
    st=$(exec_status "$R/$S/outputs/${D}_sobol_s100_${v}_gateway/execution.json")
    case "$st" in none|extension_preparing*) extend $PREV $S "${D}_sobol_s100_${v}_gateway" || return 1;;
      *) echo "== EXTENSION $S $v: adopted earlier ($st), resuming";; esac
  done
  for v in with without; do
    [ "$(exec_status "$R/$S/outputs/${D}_sobol_s100_${v}_gateway/execution.json")" = "finished 0" ] && { echo "== $S $v already finished"; continue; }
    simulate $S "${D}_sobol_s100_${v}_gateway" || return 1
  done
  LAST_PEAK=$(peak_since "$t0"); LAST_SIZE_KB=$(du -sk "$R/$S" | cut -f1)
  echo "== STEP $S done: stage size $(du -sh "$R/$S" | cut -f1), peak system memory ${LAST_PEAK} MB" | tee -a "$B/logs/disk.txt"
  df -h "$HOME" | tail -1 | tee -a "$B/logs/disk.txt"
}
run_ladder() {  # dataset stage_prefix "ladder"
  local D=$1 P=$2 n prev=$LADDER_SOURCE rc
  LAST_PEAK=0; LAST_SIZE_KB=0; STOP_REASON=""
  "$PY" -c "
import json, sys
base = json.load(open(sys.argv[1]))
for n in map(int, sys.argv[3].split()): json.dump(dict(base, datasets=[sys.argv[4]], sobol_n=n), open(f'{sys.argv[2]}/{sys.argv[4].lower()}_s100_n{n}.json', 'w'), indent=2)
" "$OLD/experiments/EXP03_morris_vs_sobol/$TEMPLATE" "$R/plans" "$3" "$D"
  echo "== LADDER $D: N $3 $(date -u +%T) UTC"
  for n in $3; do
    ladder_step "$D" "$P" "$prev" "$n"; rc=$?
    if [ $rc -ne 0 ]; then
      [ $rc -eq 2 ] && echo "== LADDER $D STOPPED BEFORE N$n — $STOP_REASON" || echo "== LADDER $D STOPPED at N$n (failure)"
      STATUS[ladder_$D]="STOPPED at N$n: ${STOP_REASON:-failure}"; return 1
    fi
    prev=${P}_n$n
  done
  STATUS[ladder_$D]="completed (N $3)"
}
run_ladder ACR stage6_acr "$LADDER_ACR"
run_ladder BPIC_2017 stage7_bpic2017 "$LADDER_B17"

echo "== EXPORT $(date -u +%T) UTC"
STAGES=""; for s in $LADDER_SOURCE $(for n in $LADDER_ACR; do echo stage6_acr_n$n; done) $(for n in $LADDER_B17; do echo stage7_bpic2017_n$n; done); do
  [ -d "$R/$s/outputs" ] && STAGES="$STAGES $s"; done
EXPORT=$R/exports/exp03_sobol_export_acr_bpic2017_$(date -u +%Y%m%dT%H%M%SZ).json
"$PY" -B "$R/export_indices.py" --package "$OLD" --runs "$R" --output "$EXPORT" $STAGES > "$B/logs/export.txt" 2>&1 \
  && echo "== EXPORT OK $(sha256sum "$EXPORT")" || echo "== EXPORT FAILED (unfinished stages are reported in export.txt)"
tail -3 "$B/logs/export.txt"
echo "== DISK"; du -sh "$R"/stage6_* "$R"/stage7_* 2>/dev/null | tee -a "$B/logs/disk.txt"; df -h "$HOME" | tail -1 | tee -a "$B/logs/disk.txt"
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
for k in "${!STATUS[@]}"; do echo "$k=${STATUS[$k]}"; done | sort | tee "$B/logs/status_partB.txt"
( cd "$HOME" && tar czf batch5_results.tar.gz --exclude='pilot_store_copy/records' --exclude='pilot_store_copy/analysis_views' \
    exp03-runs/batch5 exp03-runs/exports exp03-runs/plans "$(basename "$V")" \
    $(small_files $STAGES | sed "s|^$HOME/||") 2>/dev/null )
ls -la "$HOME/batch5_results.tar.gz"
echo "== BATCH5 END $(date -u '+%F %T') UTC — ACR: ${STATUS[ladder_ACR]:-?}; BPIC_2017: ${STATUS[ladder_BPIC_2017]:-?}"
