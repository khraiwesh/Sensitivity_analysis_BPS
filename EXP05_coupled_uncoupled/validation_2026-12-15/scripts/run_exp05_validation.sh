#!/usr/bin/env bash
# EXP05 offline Linux validation (Samira Khraiwesh, email 2026-12-15: "follow the included instructions to perform the
# Linux validation and share the validation results with me. Do not execute any simulations for EXP05").
# Runs the package's own run_offline_validation.sh unchanged (VALIDATION_HANDOVER.md), with three documented
# adaptations for this host:
#  1. The shipped run_offline_validation.sh has Windows (CRLF) line endings, so bash cannot run it directly
#     ("set: pipefail: invalid option name"). It is run as  bash -c "$(tr -d '\r' < run_offline_validation.sh)"
#     from the package directory (no package file is modified; $0 becomes "bash", so ROOT = package directory).
#  2. The LRZ VM has no scheduler: wall time and peak RSS are measured with /usr/bin/time -v instead of Slurm.
#  3. python3.11 is the uv-managed CPython 3.11.18 already used for EXP03/EXP04 (put first on PATH if needed).
# Runs at lowest CPU priority (nice 19) because the EXP04 full run is using the VM; the suite takes ~1-2 min.
set -uo pipefail
B=$HOME/exp05-validation; mkdir -p "$B"
exec > >(tee -a "$B/console.txt") 2>&1
ZIP=$B/EXP05_Linux_Validation.zip
ZIP_SHA=${ZIP_SHA:-67aed3d9cae62c9592364d5a281c5a308af86d8ea189d7cb73a2ca39ec6d72bf}
echo "== EXP05 VALIDATION START $(date -u '+%F %T') UTC"
[ -f "$ZIP" ] || { echo "== STOP: $ZIP missing"; exit 1; }
echo "$ZIP_SHA  $ZIP" | sha256sum -c - || { echo "== STOP: archive SHA-256 differs from the GitHub copy (branch exp07-coma-validation @ 6dc7527)"; exit 1; }
PKG=$B/pkg_$(date -u +%Y%m%dT%H%M%SZ); mkdir -p "$PKG"
# extract (no `unzip` on the VM -> Python's zipfile module)
if command -v unzip > /dev/null; then ( cd "$PKG" && unzip -q "$ZIP" )
else ( cd "$PKG" && "$(command -v python3 || echo "$HOME/exp03-package/.venv/bin/python")" -m zipfile -e "$ZIP" . ); fi \
  || { echo "== STOP: extraction failed"; exit 1; }
P=$PKG/EXP05_Linux_Validation; cd "$P" || exit 1
# python3.11
if ! command -v python3.11 > /dev/null; then
  for cand in "$(uv python find 3.11 2>/dev/null)" "$(awk -F' = ' '/^home/ {print $2}' "$HOME/exp03-package/.venv/pyvenv.cfg" 2>/dev/null)/python3.11"; do
    if [ -x "$cand" ]; then mkdir -p "$B/bin"; ln -sf "$cand" "$B/bin/python3.11"; export PATH="$B/bin:$PATH"; break; fi
  done
fi
command -v python3.11 > /dev/null || { echo "== STOP: python3.11 not found"; exit 1; }
echo "python3.11 = $(command -v python3.11) -> $(readlink -f "$(command -v python3.11)"); $(python3.11 --version)"
mkdir -p "$B/scratch"; export SCRATCH=$B/scratch
echo "== HOST"; uname -a; lscpu | grep -E '^CPU\(s\)|^Model name'; free -m | head -2; df -T "$SCRATCH" | tail -1
echo "== OTHER LOAD: EXP04 python processes: $(pgrep -c -u "$(id -un)" -f run_exp04.py || true); load average: $(cut -d' ' -f1-3 /proc/loadavg)"
grep -c $'\r' run_offline_validation.sh | sed 's/^/CRLF lines in run_offline_validation.sh: /'
nice -n 19 /usr/bin/time -v -o "$B/time_validation.txt" bash -c "$(tr -d '\r' < run_offline_validation.sh)"; rc=$?
echo "== VALIDATION SCRIPT exit=$rc"
RUN=$(ls -dt "$SCRATCH"/exp-validation.* 2>/dev/null | head -1)
echo "evidence directory: $RUN"
grep -E "Elapsed \(wall|Maximum resident" "$B/time_validation.txt"
if [ -n "$RUN" ]; then
  echo "== checksums: $(grep -c ': OK$' "$RUN/checksums.log") OK, $(grep -vc ': OK$' "$RUN/checksums.log") not OK"
  echo "== pip check: $(cat "$RUN/pip-check.log" 2>/dev/null)"
  echo "== python: $(cat "$RUN/python-version.txt" 2>/dev/null)"
  echo "== preflight status: $(grep -m1 '"status"' "$RUN/preflight.json" 2>/dev/null)"
  echo "== tests: $(grep -E '^Ran |^OK|^FAILED' "$RUN/tests.log" | tr '\n' ' ')"
  grep -E "skipped '" "$RUN/tests.log" | sed 's/^/   skip: /'
  echo "== guard marker present: $([ -e "$RUN/simulation-attempted.txt" ] && echo YES || echo no)"
  echo "== evidence size: $(du -sh "$RUN" | cut -f1) (venv $(du -sh "$RUN/venv" | cut -f1))"
  ( cd "$(dirname "$RUN")" && tar czf "$HOME/exp05_validation_evidence.tar.gz" --exclude="$(basename "$RUN")/venv" --exclude="$(basename "$RUN")/tmp" "$(basename "$RUN")" ) || echo "== TAR evidence FAILED"
  ( cd "$HOME" && tar czf exp05_validation_logs.tar.gz exp05-validation/console.txt exp05-validation/time_validation.txt )
  ls -la "$HOME"/exp05_validation_evidence.tar.gz "$HOME"/exp05_validation_logs.tar.gz
fi
echo "== EXP05 VALIDATION END $(date -u '+%F %T') UTC — exit=$rc"
