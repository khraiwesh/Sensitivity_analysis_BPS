#!/usr/bin/env bash
# EXP03 storage validation (requested by Samira 2026-12-12): does archiving the generated
# configuration folders (preflight/, recovery_attempts/) and restoring them affect
# recovery, result verification or sample-size extension?
#   Test A (isolated, scratch dir, BPIC_2012, 100 cases): N4 run -> archive -> verify
#          without files -> restore (byte-identical) -> verify -> recovery rerun ->
#          extension N4->N8 from the restored stage -> verify N8 with N4 archived -> restore.
#   Test B (real data, read-only): archive + extract the ACR N16 with-gateway folders into a
#          scratch copy and compare every file hash; real stage folders are not modified.
# Writes $T/storage_test_summary.json. Scratch dir $T is deleted at the start.
set -uo pipefail
PKG=${PKG:-$HOME/exp03-package}; PY=${PY:-$PKG/.venv/bin/python}
EXP=$PKG/experiments/EXP03_morris_vs_sobol; R=${R:-$HOME/exp03-runs}; L=${L:-$R/lrz_job_exp03_lf.sh}
T=$R/storage_test; B=BPIC_2012_sobol_s100; SUMMARY=$T/storage_test_summary.json
rm -rf "$T"; mkdir -p "$T/plans" "$T/logs" "$T/hold"
declare -A RES
fail() { echo "== STORAGE TEST FAILED: $*"; RES[failed_step]="$*"; write_summary; exit 1; }
write_summary() {
  { echo "{"; local first=1; for k in "${!RES[@]}"; do [ $first -eq 1 ] || echo ","; first=0; printf '  "%s": "%s"' "$k" "${RES[$k]}"; done; echo; echo "}"; } > "$SUMMARY"
}
counts() { "$PY" -c "import json,sys;e=json.load(open(sys.argv[1]));print(e['status'],e['scheduled'],e['reused'],e['newly_executed'],e['failed'],e['invalidated'],e['pending'])" "$1"; }
simulate() {  # stage job
  PACKAGE="$PKG" MANIFEST="$T/$1/jobs/jobs.json" JOB_ID="$2" PHASE=simulate WORKERS=2 APPROVE_SIMULATION=YES \
    bash "$L" > "$T/logs/simulate_$1_$2_$(date +%s%N).log" 2>&1
}
export_stage() {  # output stage...
  local out=$1; shift
  "$PY" -B "$R/export_indices.py" --package "$PKG" --runs "$T" --output "$out" "$@" > "$out.log" 2>&1
}
archive_job() {  # jobdir -> creates config_archive.tar.gz + files.sha256 + tar sha, moves originals to hold
  local d=$1 name; name=$(basename "$(dirname "$(dirname "$d")")")_$(basename "$d")
  ( cd "$d" && find preflight recovery_attempts -type f -print0 | sort -z | xargs -0 sha256sum > config_files.sha256 \
      && tar czf config_archive.tar.gz preflight recovery_attempts && sha256sum config_archive.tar.gz > config_archive.tar.gz.sha256 \
      && tar tzf config_archive.tar.gz > /dev/null ) || return 1
  mkdir -p "$T/hold/$name" && mv "$d/preflight" "$d/recovery_attempts" "$T/hold/$name/"
}
restore_job() {  # jobdir
  local d=$1 name; name=$(basename "$(dirname "$(dirname "$d")")")_$(basename "$d")
  ( cd "$d" && sha256sum -c --quiet config_archive.tar.gz.sha256 && tar xzf config_archive.tar.gz && sha256sum -c --quiet config_files.sha256 ) || return 1
  rm -rf "$T/hold/$name" "$d/config_archive.tar.gz" "$d/config_archive.tar.gz.sha256" "$d/config_files.sha256"
}
same_export() {  # a b -> identical except timing of the export itself
  "$PY" - "$1" "$2" <<'PY'
import json, sys
a, b = (json.load(open(p)) for p in sys.argv[1:3])
strip = lambda d: [{k: v for k, v in j.items() if k != "export_seconds"} for j in d["jobs"]]
sys.exit(0 if strip(a) == strip(b) and not a["errors"] and not b["errors"] else 1)
PY
}

echo "== STORAGE TEST A (scratch: $T) $(date -u +%T) UTC"
"$PY" - "$EXP" "$T" <<'PY'
import json, sys
exp, t = sys.argv[1:3]
base = json.load(open(f"{exp}/sobol_server_validation_bpic2012_n4.template.json"))
json.dump(base, open(f"{t}/plans/n4.json", "w"), indent=2)
json.dump(dict(base, sobol_n=8), open(f"{t}/plans/n8.json", "w"), indent=2)
PY
for n in 4 8; do
  "$PY" -B "$EXP/prepare_jobs.py" --plan "$T/plans/n$n.json" --models "$PKG/models/models.json" --jobs "$T/n$n/jobs" --outputs "$T/n$n/outputs" > "$T/logs/prepare_n$n.log" 2>&1 || fail "prepare n$n"
done
for v in with without; do
  "$PY" -B "$EXP/run_job.py" --manifest "$T/n4/jobs/jobs.json" --job-id "${B}_${v}_gateway" --phase preflight --workers 2 > "$T/logs/preflight_n4_$v.log" 2>&1 || fail "preflight n4 $v"
done
"$PY" -B "$EXP/validate_preflight_pairs.py" --manifest "$T/n4/jobs/jobs.json" --with-id "${B}_with_gateway" --without-id "${B}_without_gateway" > "$T/logs/pair_n4.log" 2>&1 || fail "pair check n4"
for v in with without; do simulate n4 "${B}_${v}_gateway" || fail "simulate n4 $v"; done
RES[n4_first_run]="$(counts "$T/n4/outputs/${B}_with_gateway/execution.json") | $(counts "$T/n4/outputs/${B}_without_gateway/execution.json")"
export_stage "$T/export_n4_before.json" n4 || fail "export n4 before archiving"
for v in with without; do archive_job "$T/n4/outputs/${B}_${v}_gateway" || fail "archive n4 $v"; done
RES[n4_archive_bytes]=$(du -cb "$T"/n4/outputs/*/config_archive.tar.gz | tail -1 | cut -f1)
RES[n4_original_bytes]=$(du -sb "$T/hold" | cut -f1)
if export_stage "$T/export_n4_archived.json" n4; then RES[verify_while_archived]="passed (files not needed)"; else RES[verify_while_archived]="fails as expected: $(grep -m1 -o 'ERROR.*' "$T/export_n4_archived.json.log" | cut -c1-160 | tr '"' "'")"; fi
for v in with without; do restore_job "$T/n4/outputs/${B}_${v}_gateway" || fail "restore n4 $v"; done
RES[restore_byte_identical]="yes (sha256sum -c of every file)"
export_stage "$T/export_n4_restored.json" n4 || fail "export n4 after restore"
same_export "$T/export_n4_before.json" "$T/export_n4_restored.json" && RES[verify_after_restore]="identical indices, KPIs and diagnostics" || fail "export after restore differs"
for v in with without; do simulate n4 "${B}_${v}_gateway" || fail "recovery rerun n4 $v"; done
RES[recovery_rerun_after_restore]="$(counts "$T/n4/outputs/${B}_with_gateway/execution.json") | $(counts "$T/n4/outputs/${B}_without_gateway/execution.json")"
for v in with without; do
  "$PY" -B "$EXP/run_job.py" --manifest "$T/n8/jobs/jobs.json" --job-id "${B}_${v}_gateway" --phase preflight --workers 2 > "$T/logs/preflight_n8_$v.log" 2>&1 || fail "preflight n8 $v"
done
"$PY" -B "$EXP/validate_preflight_pairs.py" --manifest "$T/n8/jobs/jobs.json" --with-id "${B}_with_gateway" --without-id "${B}_without_gateway" > "$T/logs/pair_n8.log" 2>&1 || fail "pair check n8"
for v in with without; do
  "$PY" -B "$EXP/prepare_extension.py" --source-manifest "$T/n4/jobs/jobs.json" --source-job-id "${B}_${v}_gateway" \
    --target-manifest "$T/n8/jobs/jobs.json" --target-job-id "${B}_${v}_gateway" > "$T/logs/extension_n8_$v.log" 2>&1 || fail "extension n4->n8 $v from restored stage"
  simulate n8 "${B}_${v}_gateway" || fail "simulate n8 $v"
done
RES[extension_from_restored_n4_to_n8]="$(counts "$T/n8/outputs/${B}_with_gateway/execution.json") | $(counts "$T/n8/outputs/${B}_without_gateway/execution.json")"
export_stage "$T/export_n8.json" n8 || fail "export n8"
for v in with without; do archive_job "$T/n4/outputs/${B}_${v}_gateway" || fail "archive n4 again $v"; done
if export_stage "$T/export_n8_source_archived.json" n8 && same_export "$T/export_n8.json" "$T/export_n8_source_archived.json"; then
  RES[verify_later_stage_while_source_archived]="passed (identical export)"
else
  RES[verify_later_stage_while_source_archived]="fails: $(grep -m1 -o 'ERROR.*' "$T/export_n8_source_archived.json.log" | cut -c1-160 | tr '"' "'")"
fi
# extension FROM an archived source stage (expected to fail: prepare_extension reads the source's preflight files)
"$PY" -B "$EXP/prepare_jobs.py" --plan "$T/plans/n8.json" --models "$PKG/models/models.json" --jobs "$T/n8b/jobs" --outputs "$T/n8b/outputs" > "$T/logs/prepare_n8b.log" 2>&1 || fail "prepare n8b"
for v in with without; do
  "$PY" -B "$EXP/run_job.py" --manifest "$T/n8b/jobs/jobs.json" --job-id "${B}_${v}_gateway" --phase preflight --workers 2 > "$T/logs/preflight_n8b_$v.log" 2>&1 || fail "preflight n8b $v"
done
if "$PY" -B "$EXP/prepare_extension.py" --source-manifest "$T/n4/jobs/jobs.json" --source-job-id "${B}_with_gateway" \
     --target-manifest "$T/n8b/jobs/jobs.json" --target-job-id "${B}_with_gateway" > "$T/logs/extension_n8b_from_archived.log" 2>&1; then
  RES[extension_while_source_archived]="passed (source files not needed)"
else
  RES[extension_while_source_archived]="fails as expected: $(grep -m1 -oE '[A-Za-z]*Error.*' "$T/logs/extension_n8b_from_archived.log" | cut -c1-160 | tr '"' "'")"
fi
for v in with without; do restore_job "$T/n4/outputs/${B}_${v}_gateway" || fail "restore n4 again $v"; done
"$PY" -B "$EXP/prepare_extension.py" --source-manifest "$T/n4/jobs/jobs.json" --source-job-id "${B}_with_gateway" \
  --target-manifest "$T/n8b/jobs/jobs.json" --target-job-id "${B}_with_gateway" > "$T/logs/extension_n8b_after_restore.log" 2>&1 \
  && RES[extension_after_second_restore]="passed" || RES[extension_after_second_restore]="FAILED"
echo "== STORAGE TEST A done $(date -u +%T) UTC"

echo "== STORAGE TEST B (real ACR N16 with-gateway folders, read-only) $(date -u +%T) UTC"
SRC=$R/stage3_pilots_acr_bpic2017_n16/outputs/ACR_sobol_s100_with_gateway; RB=$T/real_b; mkdir -p "$RB/restore"
( cd "$SRC" && find preflight recovery_attempts -type f -print0 | sort -z | xargs -0 sha256sum ) > "$RB/files.sha256" || fail "hash real files"
s=$(date +%s); tar czf "$RB/acr_config_archive.tar.gz" -C "$SRC" preflight recovery_attempts || fail "tar real"; RES[real_archive_seconds]=$(( $(date +%s)-s ))
s=$(date +%s); tar xzf "$RB/acr_config_archive.tar.gz" -C "$RB/restore" || fail "untar real"; RES[real_extract_seconds]=$(( $(date +%s)-s ))
( cd "$RB/restore" && sha256sum -c --quiet "$RB/files.sha256" ) && RES[real_restore_byte_identical]="yes ($(wc -l < "$RB/files.sha256") files)" || fail "real restore not identical"
RES[real_original_bytes]=$(du -sb "$RB/restore" | cut -f1); RES[real_archive_bytes]=$(stat -c %s "$RB/acr_config_archive.tar.gz")
rm -rf "$RB/restore"
RES[status]="completed"
write_summary; cat "$SUMMARY"
echo "== STORAGE TEST END $(date -u +%T) UTC"
