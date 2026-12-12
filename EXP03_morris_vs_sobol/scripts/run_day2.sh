#!/usr/bin/env bash
# Day 2 (2026-12-12): (1) EXP03 batch-3 status + read-only export of verified Sobol indices,
# (2) EXP04 Linux install + offline preflight (no simulation),
# (3) EXP04 approved small server pilot (BPIC_2012, T1, 100 cases, 304 assignments) + recovery rerun.
# Stops before EXP04 if EXP03 is still running or batch 3 is not finished (EXP03 has priority).
set -o pipefail
R=~/exp03-runs; D=$R/day2; mkdir -p "$D"
exec > >(tee -a "$D/console.txt") 2>&1
stop() { echo "== STOPPED: $*"; echo "== DAY2 END $(date -u '+%F %T') UTC"; exit 1; }
echo "== DAY2 START $(date -u '+%F %T') UTC"

# ---------- (1) EXP03 ----------
echo "== EXP03 BATCH3 CONSOLE (last 25 lines)"; tail -25 "$R/batch3/logs/console.txt"
echo "== EXP03 WALLTIME"; cat "$R/batch3/logs/walltime.csv" 2>/dev/null
echo "== EXP03 DISK"; cat "$R/batch3/logs/disk.txt" 2>/dev/null
RUNNING=$(ps -u "$USER" -o cmd= | grep -E "run_job.py|lrz_job|run_batch" | grep -v grep | wc -l)
echo "== EXP03 PROCESSES RUNNING: $RUNNING"
[ "$RUNNING" -eq 0 ] || stop "EXP03 processes are still running"
grep -q "== ALL DONE" "$R/batch3/logs/console.txt" || stop "batch 3 did not finish (no ALL DONE)"

STAGES=$(cd "$R" && ls -d stage2_bpic2012_n16 stage3_* stage4_* 2>/dev/null | while read s; do [ -f "$R/$s/jobs/jobs.json" ] && echo "$s"; done | tr '\n' ' ')
EXPORT="$R/exports/exp03_sobol_export_$(date -u +%Y%m%dT%H%M%SZ).json"
echo "== EXP03 EXPORT stages: $STAGES"
s=$(date +%s)
~/exp03-package/.venv/bin/python -B "$R/export_indices.py" --runs "$R" --output "$EXPORT" $STAGES > "$D/exp03_export.log" 2>&1
rc=$?; grep "== EXPORT\|== WROTE" "$D/exp03_export.log"; echo "== EXP03 EXPORT exit=$rc ($(( $(date +%s)-s ))s)"
sha256sum "$EXPORT" 2>/dev/null

# ---------- (2) EXP04 install + offline preflight ----------
echo "== EXP04 SETUP $(date -u +%T) UTC"
source ~/.local/bin/env
SRC=~/exp04-src; PKG=~/EXP04_Standalone; VENV=~/venvs/exp04; PY=$VENV/bin/python
if [ ! -d "$SRC" ]; then
  git clone -q --branch configuration-g-exp04-standalone https://github.com/khraiwesh/Sensitivity_analysis_BPS.git "$SRC" || stop "git clone failed"
fi
git -C "$SRC" checkout -q c936d30 || stop "commit c936d30 not available"
echo "== EXP04 COMMIT: $(git -C "$SRC" log -1 --oneline) | branch head: $(git -C "$SRC" log -1 --oneline origin/configuration-g-exp04-standalone)"
[ -d "$PKG" ] || cp -r "$SRC/EXP04_Standalone" "$PKG"
diff -rq "$SRC/EXP04_Standalone" "$PKG" && echo "== EXP04 package copy identical to commit"
[ -x "$PY" ] || uv venv --python 3.11 --seed "$VENV" || stop "venv creation failed"
"$PY" --version
"$PY" -m pip install -q -r "$PKG/backend/requirements-lock.txt" > "$D/exp04_pip.log" 2>&1 || { tail -20 "$D/exp04_pip.log"; stop "EXP04 pip install failed"; }
"$PY" -m pip check || stop "EXP04 pip check failed"

cd "$PKG" || stop "no package dir"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PKG/scripts/no_simulation_guard:$PKG/backend"
export SIMULATION_GUARD_MARKER="$HOME/exp04_preflight_simulation_attempt.txt"
test ! -e "$SIMULATION_GUARD_MARKER" || stop "existing simulation-guard marker"
"$PY" -B scripts/verify_package.py --check-dependencies || stop "verify_package failed"
s=$(date +%s)
"$PY" -B experiments/EXP04_individual_parameters/validate_generation.py > "$D/exp04-generation-preflight.txt" 2>"$D/exp04-generation-preflight.err" || { tail -20 "$D/exp04-generation-preflight.err"; stop "validate_generation failed"; }
echo "== EXP04 GENERATION PREFLIGHT ok ($(( $(date +%s)-s ))s)"
# EXP03 integration test skipped on purpose: the importer resolves the venv python symlink (ISSUE-4)
"$PY" -B -m unittest discover -s backend/tests -p 'test_exp04*.py' > "$D/exp04_tests.txt" 2>&1; rc=$?
echo "== EXP04 TESTS exit=$rc: $(grep -m1 '^Ran' "$D/exp04_tests.txt") $(tail -1 "$D/exp04_tests.txt")"
"$PY" -B -m unittest discover -s backend/tests -p 'test_completion_diagnostics.py' > "$D/exp04_tests_diag.txt" 2>&1; rc2=$?
echo "== EXP04 DIAG TESTS exit=$rc2: $(grep -m1 '^Ran' "$D/exp04_tests_diag.txt") $(tail -1 "$D/exp04_tests_diag.txt")"
test ! -e "$SIMULATION_GUARD_MARKER" || stop "simulator was attempted during preflight"
[ $rc -eq 0 ] && [ $rc2 -eq 0 ] || stop "EXP04 offline tests failed"
echo "== EXP04 PREFLIGHT PASSED"

# ---------- (3) EXP04 approved small pilot ----------
unset SIMULATION_GUARD_MARKER PYTHONPATH
export EXP04_PACKAGE="$PKG" EXP04_PYTHON="$PY" EXP04_STORE="$HOME/exp04-results/bpic2012-server-pilot"
PILOT="$PKG/scripts/server_pilot.sh"
if [ ! -x /usr/bin/time ]; then
  # /usr/bin/time is not installed (no sudo): copy outside the package with a minimal wall-time wrapper
  printf '%s\n' '#!/usr/bin/env bash' 's=$EPOCHREALTIME; "$@"; rc=$?' 'echo "wall_seconds=$(awk "BEGIN{print $EPOCHREALTIME-$s}") exit=$rc" >&2' 'exit $rc' > ~/exp04-timewrap.sh
  chmod +x ~/exp04-timewrap.sh
  sed "s#/usr/bin/time -v #$HOME/exp04-timewrap.sh #" "$PILOT" > ~/exp04-runs-server_pilot_notime.sh
  sed -i "s#ROOT=\"\$(cd \"\$(dirname \"\${BASH_SOURCE\[0\]}\")/..\" \&\& pwd)\"#ROOT=\"$PKG\"#" ~/exp04-runs-server_pilot_notime.sh
  PILOT=~/exp04-runs-server_pilot_notime.sh
  echo "== /usr/bin/time missing: using copy without time wrapper"; diff "$PKG/scripts/server_pilot.sh" "$PILOT"
fi
echo "epoch,system_used_mb,python_rss_mb" > "$D/exp04_memory_samples.csv"
( while true; do echo "$(date +%s),$(free -m | awk '/Mem:/{print $3}'),$(ps -u "$USER" -o rss=,comm= | awk '$2 ~ /^python/ {s+=$1} END{print int(s/1024)}')"; sleep 2; done ) >> "$D/exp04_memory_samples.csv" &
SAMPLER=$!; trap 'kill $SAMPLER 2>/dev/null || true' EXIT
for attempt in first recovery_rerun; do
  s=$(date +%s); echo "== EXP04 PILOT $attempt START $(date -u +%T) UTC"
  bash "$PILOT" --execute-approved > "$D/exp04_pilot_$attempt.log" 2>&1; rc=$?
  echo "== EXP04 PILOT $attempt exit=$rc wall=$(( $(date +%s)-s ))s"; tail -3 "$D/exp04_pilot_$attempt.log"
  [ $rc -eq 0 ] || { ls -t "$EXP04_STORE/logs" | head -1 | xargs -I{} sh -c 'tail -20 "$EXP04_STORE/logs/{}"/*.log'; stop "pilot $attempt failed"; }
  echo "== EXP04 STORE BYTES after $attempt: $(du -sb "$EXP04_STORE" | cut -f1)"
done
kill $SAMPLER 2>/dev/null
awk -F, 'NR>1{if($2>a)a=$2; if($3>b)b=$3} END{print "== EXP04 PEAK MEMORY MB system_used="a, "python_rss="b}' "$D/exp04_memory_samples.csv"
echo "== EXP04 ATTEMPT LOG TAILS"; for f in "$EXP04_STORE"/logs/*/*.log; do echo "-- $f"; tail -4 "$f"; done
cd ~ && tar czf ~/day2_results.tar.gz -C ~ exp03-runs/day2 exp03-runs/exports exp03-runs/batch3/logs exp04-results 2>/dev/null
ls -lh ~/day2_results.tar.gz
echo "== DAY2 ALL DONE $(date -u '+%F %T') UTC"
