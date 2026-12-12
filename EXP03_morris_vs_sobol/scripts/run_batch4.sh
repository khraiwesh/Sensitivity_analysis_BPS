#!/usr/bin/env bash
# EXP03 batch 4 — decisions in Samira's email of 2026-12-12 16:58:
#   0  disk/volume check (200 GB allocation vs 97 GB filesystem)
#   1  storage validation: archive + restore vs recovery, verification and extension (storage_test.sh)
#   2  fixes package (branch configuration-g-standalone-v1.1-fixes) in a SEPARATE folder, offline tests
#   3  regression: BPIC 2012 N16 with the fixes package vs stage2 (9ec6516) — must be identical
#   4  Sepsis N16 with the fixes package (only if 3 is identical)
#   5  part-1 results tarball (~/batch4_part1_results.tar.gz) — can be fetched while the ladder runs
#   6  BPIC 2012 ladder N256 -> N512 -> N1024 on the frozen package 9ec6516 (nested extensions)
#   7  export of all stages + final tarball (~/batch4_results.tar.gz)
# Steps 0-4 log failures and continue; a ladder failure stops the script.
# Nothing in ~/exp03-package or in earlier stage folders is modified.
set -uo pipefail
USER=${USER:-$(id -un)}; export USER
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
R=$HOME/exp03-runs; B=$R/batch4; mkdir -p "$B/logs" "$R/plans"
exec > >(tee -a "$B/logs/console.txt") 2>&1
OLD=$HOME/exp03-package; FIX=$HOME/exp03-package-fixes; L=$R/lrz_job_exp03_lf.sh
FIX_BRANCH=configuration-g-standalone-v1.1-fixes
FIX_COMMIT=a0d0259010d30fafe050ebf21d8df7609825a7f0
FIX_MANIFEST=ebdb75b976f692888575e17311cabf4eb9b8564dfc4b30a9e495103203ea1e05
BUNDLE=$R/exp03_branches.bundle
# Overridable only for Claude's local dry run (small template, short ladder); defaults = the real campaign.
TEMPLATE=${TEMPLATE:-sobol_initial_bpic2012_n16.template.json}; LADDER=${LADDER:-256 512 1024}
LADDER_SOURCE=${LADDER_SOURCE:-stage4_bpic2012_n128}; REFERENCE=${REFERENCE:-stage2_bpic2012_n16}
echo "== BATCH4 START $(date -u '+%F %T') UTC"
if pgrep -u "$USER" -f "run_job.py|run_exp04.py" > /dev/null; then echo "== REFUSED: another EXP03/EXP04 job is running"; exit 1; fi
git -C "$OLD" log -1 --oneline; sha256sum "$L"

echo "epoch,system_used_mb,python_rss_mb" > "$B/logs/memory_samples.csv"
( while true; do echo "$(date +%s),$(free -m | awk '/Mem:/{print $3}'),$(ps -u "$USER" -o rss=,comm= | awk '$2 ~ /^python/ {s+=$1} END{print int(s/1024)}')"; sleep 5; done ) >> "$B/logs/memory_samples.csv" &
SAMPLER=$!
trap 'kill $SAMPLER 2>/dev/null || true' EXIT
echo "stage,job,scheduled,reused,newly_executed,wall_seconds" > "$B/logs/walltime.csv"
declare -A STATUS

# ---------- helpers (PKG and PY must be set by the caller) ----------
prepare() {  # plan stage   (re-run safe: an existing stage is reused, prepare_jobs refuses to overwrite)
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
simulate() {  # stage job_id launcher
  local s w
  s=$(date +%s); echo "== START $1 $2 $(date -u +%T) UTC"
  if ! PACKAGE="$PKG" MANIFEST="$R/$1/jobs/jobs.json" JOB_ID="$2" PHASE=simulate WORKERS=2 APPROVE_SIMULATION=YES \
       bash "$3" > "$B/logs/simulate_$1_$2.txt" 2>&1; then
    echo "== SIMULATION FAILED $1 $2"; tail -15 "$B/logs/simulate_$1_$2.txt"; return 1
  fi
  w=$(( $(date +%s) - s ))
  "$PY" -c "import json,sys;e=json.load(open(sys.argv[1]));print('== END $1 $2 wall=${w}s', {k:e.get(k) for k in ['status','scheduled','reused','newly_executed','failed','invalidated','pending']});open(sys.argv[2],'a').write(f\"$1,$2,{e['scheduled']},{e['reused']},{e['newly_executed']},$w\n\")" \
    "$R/$1/outputs/$2/execution.json" "$B/logs/walltime.csv"
}
small_files() {  # stage... -> list of small per-job files (no configurations, no per-sample records)
  local s
  for s in "$@"; do
    [ -d "$R/$s" ] || continue
    find "$R/$s/jobs" -name '*.json' 2>/dev/null
    find "$R/$s/outputs" -maxdepth 2 -type f \( -name execution.json -o -name preflight.json -o -name preflight_config.json \
      -o -name simulation_config.json -o -name expected_design.json -o -name preflight.log -o -name extension_ledger.json \) 2>/dev/null
  done
}

# ---------- 0 disk / volume check ----------
echo "== STEP 0 disk check $(date -u +%T) UTC"
{
  echo "### date"; date -u
  echo "### df -hT"; df -hT
  echo "### df -h home tmp"; df -h "$HOME" /tmp
  echo "### lsblk"; lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT 2>&1
  echo "### /proc/partitions"; cat /proc/partitions
  echo "### findmnt --real"; findmnt --real 2>&1
  echo "### network/remote mounts"; mount | grep -Ei 'nfs|cifs|ceph|fuse|gpfs|lustre' || echo "(none)"
  echo "### /etc/fstab"; cat /etc/fstab 2>&1
  echo "### candidate folders"; ls -la /mnt /media /srv /data /scratch /dss 2>&1
  echo "### quota"; (quota -s 2>&1 || echo "quota command not available")
  echo "### disk usage of home folders"; du -sh "$HOME"/* 2>/dev/null | sort -h | tail -15
  echo "### OpenStack metadata (devices and availability zone only)"
  curl -s -m 5 http://169.254.169.254/openstack/latest/meta_data.json 2>/dev/null | python3 -c \
    "import json,sys;d=json.load(sys.stdin);print({'devices':d.get('devices'),'availability_zone':d.get('availability_zone')})" 2>&1 \
    || echo "metadata service not reachable"
} > "$B/logs/disk_check.txt" 2>&1
STATUS[disk_check]="done"; grep -A12 '### lsblk' "$B/logs/disk_check.txt"

# ---------- 1 storage validation ----------
echo "== STEP 1 storage validation $(date -u +%T) UTC"
if PKG=$OLD PY=$OLD/.venv/bin/python R=$R bash "$R/storage_test.sh" > "$B/logs/storage_test.txt" 2>&1; then STATUS[storage_test]=passed; else STATUS[storage_test]=FAILED; fi
tail -25 "$B/logs/storage_test.txt"
mkdir -p "$B/storage_test" && cp "$R/storage_test/storage_test_summary.json" "$B/storage_test/" 2>/dev/null
cp -r "$R/storage_test/logs" "$B/storage_test/" 2>/dev/null; cp "$R"/storage_test/export_*.json* "$B/storage_test/" 2>/dev/null

# ---------- 2 fixes package ----------
echo "== STEP 2 fixes package $(date -u +%T) UTC"
fixes_setup() {
  if [ ! -d "$FIX/.git" ]; then git clone -q --no-hardlinks --no-checkout "$OLD" "$FIX" || return 1; fi
  git -C "$FIX" bundle verify "$BUNDLE" > "$B/logs/bundle_verify.txt" 2>&1 || { cat "$B/logs/bundle_verify.txt"; return 1; }
  if [ "$(git -C "$FIX" rev-parse -q --verify HEAD 2>/dev/null)" != "$FIX_COMMIT" ]; then
    git -C "$FIX" fetch -q "$BUNDLE" "$FIX_BRANCH" || return 1
    git -C "$FIX" checkout -q --detach FETCH_HEAD || return 1
  fi
  [ "$(git -C "$FIX" rev-parse HEAD)" = "$FIX_COMMIT" ] || { echo "unexpected commit $(git -C "$FIX" rev-parse HEAD)"; return 1; }
  [ -z "$(git -C "$FIX" status --porcelain)" ] || { echo "working tree not clean"; return 1; }
  git -C "$FIX" log -2 --format='%H %an %s'
  [ -x "$FIX/.venv/bin/python" ] || uv venv -q --python 3.11.18 --seed "$FIX/.venv" || return 1
  "$FIX/.venv/bin/python" -m pip install -q -r "$FIX/backend/requirements.txt" > "$B/logs/fixes_pip.txt" 2>&1 || { tail -20 "$B/logs/fixes_pip.txt"; return 1; }
  # requirements.txt pins only direct dependencies: pin the rest to the exact 9ec6516 environment
  "$OLD/.venv/bin/python" -m pip freeze --all > "$B/logs/old_env_pip_freeze.txt"
  "$FIX/.venv/bin/python" -m pip install -q -r "$B/logs/old_env_pip_freeze.txt" >> "$B/logs/fixes_pip.txt" 2>&1 || { tail -20 "$B/logs/fixes_pip.txt"; return 1; }
  # remove packages the 9ec6516 environment does not have (e.g. wheel added by the venv seed)
  local extra
  extra=$(comm -13 <(cut -d= -f1 "$B/logs/old_env_pip_freeze.txt" | tr 'A-Z_' 'a-z-' | sort) \
                   <("$FIX/.venv/bin/python" -m pip freeze --all | cut -d= -f1 | tr 'A-Z_' 'a-z-' | sort))
  [ -z "$extra" ] || { echo "removing packages not in the 9ec6516 environment: $extra"; "$FIX/.venv/bin/python" -m pip uninstall -q -y $extra || return 1; }
  "$FIX/.venv/bin/python" -m pip check || return 1
  [ "$("$FIX/.venv/bin/python" -c 'import sys;print(sys.version)')" = "$("$OLD/.venv/bin/python" -c 'import sys;print(sys.version)')" ] \
    || { echo "Python builds differ"; return 1; }
  echo "Python build identical: $("$FIX/.venv/bin/python" -c 'import sys;print(sys.version)')"
  diff "$B/logs/old_env_pip_freeze.txt" <("$FIX/.venv/bin/python" -m pip freeze --all) > "$B/logs/fixes_pip_freeze_diff.txt" \
    || { echo "installed packages differ from the 9ec6516 environment:"; cat "$B/logs/fixes_pip_freeze_diff.txt"; return 1; }
  echo "installed packages identical to the 9ec6516 environment (pip freeze --all, incl. pip/setuptools/wheel)"
  local m
  m=$(cd "$FIX" && PYTHONPATH="$FIX/experiments/EXP01_independent_seeds:$FIX/backend" "$FIX/.venv/bin/python" -B -c \
      "from experiment_common import check_package_and_baseline; print(check_package_and_baseline()['package_manifest_sha256'])" 2>&1 | tail -1)
  echo "package manifest: $m"; [ "$m" = "$FIX_MANIFEST" ] || return 1
  ( cd "$FIX" && export PYTHONPATH="$FIX/scripts/no_simulation_guard:$FIX/backend" \
      SIMULATION_GUARD_MARKER="/tmp/exp03-fixes-no-simulation-$USER-$$" && rc=0 && \
    for d in experiments/EXP01_independent_seeds experiments/EXP02_gateway_inclusion experiments/EXP03_morris_vs_sobol backend/tests; do
      "$FIX/.venv/bin/python" -B -m unittest discover -s "$d" -p 'test_*.py' > "$B/logs/fixes_tests_$(basename "$d").txt" 2>&1 || rc=1
      echo "tests $d: $(tail -1 "$B/logs/fixes_tests_$(basename "$d").txt")"
    done; [ ! -e "$SIMULATION_GUARD_MARKER" ] || { echo "guard marker present"; rc=1; }; exit $rc ) || return 1
}
if fixes_setup > "$B/logs/fixes_setup.txt" 2>&1; then STATUS[fixes_setup]=passed; else STATUS[fixes_setup]=FAILED; fi
cat "$B/logs/fixes_setup.txt"; echo "== fixes setup: ${STATUS[fixes_setup]}"

# ---------- 3 regression BPIC 2012 N16 (fixes) vs stage2 (9ec6516) ----------
STATUS[regression]=skipped; STATUS[sepsis_n16]=skipped
if [ "${STATUS[fixes_setup]}" = passed ]; then
  echo "== STEP 3 regression $(date -u +%T) UTC"
  PKG=$FIX; PY=$FIX/.venv/bin/python; S=fixes_regression_bpic2012_n16; FL=$FIX/experiments/EXP03_morris_vs_sobol/lrz_job.sh
  cp "$FIX/experiments/EXP03_morris_vs_sobol/$TEMPLATE" "$R/plans/fixes_regression_bpic2012_s100_n16.json"
  ok=1
  prepare "$R/plans/fixes_regression_bpic2012_s100_n16.json" $S && preflight_pair $S BPIC_2012 || ok=0
  if [ $ok = 1 ]; then for v in with without; do simulate $S "BPIC_2012_sobol_s100_${v}_gateway" "$FL" || ok=0; done; fi
  if [ $ok = 1 ]; then
    for v in with without; do
      j="BPIC_2012_sobol_s100_${v}_gateway"
      "$PY" - "$R/$REFERENCE/jobs/$j.json" "$R/$S/jobs/$j.json" <<'PY' || ok=0
import json, sys
a, b = (json.load(open(p)) for p in sys.argv[1:3])
drop = lambda d: {k: v for k, v in d.items() if k not in ("output_dir", "model")}
same = drop(a) == drop(b) and a["model"]["bpmn_sha256"] == b["model"]["bpmn_sha256"] and a["model"]["json_sha256"] == b["model"]["json_sha256"]
print("job settings and model hashes identical:", same); sys.exit(0 if same else 1)
PY
      "$PY" -B "$R/compare_regression.py" "$R/$REFERENCE/outputs/$j" "$R/$S/outputs/$j" --out "$B/logs/regression_$v.json" || ok=0
    done
  fi
  if [ $ok = 1 ]; then STATUS[regression]=identical; else STATUS[regression]=NOT_IDENTICAL_OR_FAILED; fi
  echo "== regression: ${STATUS[regression]}"

  # ---------- 4 Sepsis N16 (fixes) ----------
  if [ "${STATUS[regression]}" = identical ]; then
    echo "== STEP 4 Sepsis N16 $(date -u +%T) UTC"
    S=fixes_sepsis_n16; ok=1
    "$PY" -c "import json,sys;b=json.load(open(sys.argv[1]));json.dump(dict(b,datasets=['Sepsis']),open(sys.argv[2],'w'),indent=2)" \
      "$FIX/experiments/EXP03_morris_vs_sobol/$TEMPLATE" "$R/plans/fixes_sepsis_s100_n16.json"
    prepare "$R/plans/fixes_sepsis_s100_n16.json" $S && preflight_pair $S Sepsis || ok=0
    if [ $ok = 1 ]; then for v in with without; do simulate $S "Sepsis_sobol_s100_${v}_gateway" "$FL" || ok=0; done; fi
    if [ $ok = 1 ]; then STATUS[sepsis_n16]=completed; else STATUS[sepsis_n16]=FAILED; fi
    echo "== Sepsis N16: ${STATUS[sepsis_n16]}"
  fi
  "$PY" -B "$R/export_indices.py" --package "$FIX" --runs "$R" --output "$R/exports/exp03_fixes_export_$(date -u +%Y%m%dT%H%M%SZ).json" \
    fixes_regression_bpic2012_n16 $( [ -d "$R/fixes_sepsis_n16/outputs" ] && echo fixes_sepsis_n16 ) > "$B/logs/fixes_export.txt" 2>&1 \
    && STATUS[fixes_export]="done" || STATUS[fixes_export]=FAILED
  tail -3 "$B/logs/fixes_export.txt"
fi

# ---------- 5 part-1 tarball ----------
for k in "${!STATUS[@]}"; do echo "$k=${STATUS[$k]}"; done | sort > "$B/logs/status_part1.txt"
echo "== STEP 5 part-1 results"; cat "$B/logs/status_part1.txt"
du -sh "$R"/fixes_* 2>/dev/null | tee "$B/logs/disk_fixes_stages.txt"
( cd "$HOME" && tar czf batch4_part1_results.tar.gz exp03-runs/batch4 exp03-runs/exports/exp03_fixes_export_* \
    $(small_files fixes_regression_bpic2012_n16 fixes_sepsis_n16 | sed "s|^$HOME/||") 2>/dev/null )
ls -la "$HOME/batch4_part1_results.tar.gz"

# ---------- 6 BPIC 2012 ladder N256 -> N1024 on 9ec6516 ----------
echo "== STEP 6 ladder $(date -u +%T) UTC"; df -h "$HOME" | tail -1
PKG=$OLD; PY=$OLD/.venv/bin/python
"$PY" -c "
import json, sys
base = json.load(open(sys.argv[1]))
for n in map(int, sys.argv[3].split()): json.dump(dict(base, sobol_n=n), open(f'{sys.argv[2]}/bpic2012_s100_n{n}.json', 'w'), indent=2)
" "$OLD/experiments/EXP03_morris_vs_sobol/$TEMPLATE" "$R/plans" "$LADDER"
sha256sum "$R"/plans/bpic2012_s100_n*.json
PREV=$LADDER_SOURCE; LADDER_OK=1
ladder_step() {  # n
  local S=stage5_bpic2012_n$1 v
  prepare "$R/plans/bpic2012_s100_n$1.json" $S || return 1
  preflight_pair $S BPIC_2012 || return 1
  for v in with without; do
    # an execution record means the extension was adopted earlier (re-run after an interruption)
    if [ -f "$R/$S/outputs/BPIC_2012_sobol_s100_${v}_gateway/execution.json" ]; then echo "== EXTENSION $S $v: adopted earlier, resuming"; continue; fi
    extend $PREV $S "BPIC_2012_sobol_s100_${v}_gateway" || return 1
  done
  for v in with without; do simulate $S "BPIC_2012_sobol_s100_${v}_gateway" "$L" || return 1; done
  du -sh "$R/$S" | tee -a "$B/logs/disk.txt"; df -h "$HOME" | tail -1 | tee -a "$B/logs/disk.txt"
}
for n in $LADDER; do
  if ! ladder_step $n; then echo "== LADDER STOPPED at N$n (completed rungs are still exported below)"; LADDER_OK=0; break; fi
  PREV=stage5_bpic2012_n$n
done
STATUS[ladder]=$([ $LADDER_OK = 1 ] && echo completed || echo STOPPED)

# ---------- 7 export + final tarball ----------
echo "== STEP 7 export $(date -u +%T) UTC"
EXPORT=$R/exports/exp03_sobol_export_$(date -u +%Y%m%dT%H%M%SZ).json
STAGES=""; for s in stage2_bpic2012_n16 stage3_pilots_acr_bpic2017_n16 stage4_bpic2012_n32 stage4_bpic2012_n64 stage4_bpic2012_n128 \
  stage5_bpic2012_n256 stage5_bpic2012_n512 stage5_bpic2012_n1024 $(for n in $LADDER; do echo stage5_bpic2012_n$n; done); do
  [ -d "$R/$s/outputs" ] && case " $STAGES " in *" $s "*) ;; *) STAGES="$STAGES $s";; esac
done; echo "export stages:$STAGES"
"$PY" -B "$R/export_indices.py" --package "$OLD" --runs "$R" --output "$EXPORT" $STAGES \
  > "$B/logs/export.txt" 2>&1 && echo "== EXPORT OK $(sha256sum "$EXPORT")" || echo "== EXPORT FAILED"
tail -3 "$B/logs/export.txt"
echo "== DISK"; du -sh "$R"/stage* "$R"/fixes_* | tee -a "$B/logs/disk.txt"; df -h "$HOME" | tail -1 | tee -a "$B/logs/disk.txt"
echo "== PEAK MEMORY (MB)"; awk -F, 'NR>1{if($2>a)a=$2; if($3>b)b=$3} END{print "system_used_peak="a, "python_rss_peak="b}' "$B/logs/memory_samples.csv" | tee -a "$B/logs/disk.txt"
echo "== WALLTIME"; cat "$B/logs/walltime.csv"
echo "== BATCH4 END $(date -u '+%F %T') UTC — ladder ${STATUS[ladder]}"
for k in "${!STATUS[@]}"; do echo "$k=${STATUS[$k]}"; done | sort | tee "$B/logs/status_final.txt"
( cd "$HOME" && tar czf batch4_results.tar.gz exp03-runs/batch4 exp03-runs/exports exp03-runs/plans \
    $(small_files stage1_bpic2012_n4 stage2_bpic2012_n16 stage3_pilots_acr_bpic2017_n16 stage4_bpic2012_n32 stage4_bpic2012_n64 stage4_bpic2012_n128 $(for n in $LADDER; do echo stage5_bpic2012_n$n; done) fixes_regression_bpic2012_n16 fixes_sepsis_n16 | sed "s|^$HOME/||") )
ls -la "$HOME/batch4_results.tar.gz"
[ $LADDER_OK = 1 ] || exit 1
