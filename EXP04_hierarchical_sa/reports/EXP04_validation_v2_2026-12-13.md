# EXP04 — server validation of the corrected revision 7305bb7 (2026-12-13, audited)

Run as Part A of `scripts/run_batch5.sh` on the LRZ VM (finished 14:47 UTC). Corrected package copied into a separate directory (`~/EXP04_Standalone_v2`, commit 7305bb72c0d1…); EXP03 source = separate clean checkout at 9ec6516 (read-only during A5); Python 3.11.18. The c936d30 package, its environment and the original pilot store were not modified. All outputs are in `validation_v2_2026-12-13/`. Independent audit 2026-12-13: all claims verified.

## A2 — Linux regression tests (guarded, no simulation)
- `pip check` clean; `verify_package.py --check-dependencies`: 80 files verified, all pins match; generation preflight exit 0; completion-diagnostics tests 5 OK.
- EXP04 suite: 45 tests with exactly 1 error, `test_published_dependency_lock_differences_are_explicit`, which read the EXP03 lockfile from the package's parent directory (repository layout) and therefore failed in a separate copy. The same module passes in the repository checkout (6 OK).
- Fixed afterwards (2026-12-14) on branch `exp04-standalone-test-fix`, commit 66bb2a6: the test uses a bundled byte copy of the published EXP03 lock (hash-checked); in a standalone copy all 45 tests pass. No change to simulation, analysis or reporting code.

## A3 — recovery validation on a copy of the pilot store
- Recovery rerun on a copy: 0 replications executed; all reused (TRD 192, RC 47, GW 12, AD 2, AC 2, RN 48). Original store: 1,339 files with identical SHA-256 before and after.
- Corrected reanalysis (reporting v2, `pilot_store_copy/logs/pilot.MGycLqVe/reports`) vs the original pilot report: all 753 ranking rows identical (0 rank and 0 tie-flag differences); mu* and mu = 0.9 × old values in all 627 non-zero rows (to within 3.3e-16), consistent with the normalization correction; 126 rows zero in both; sigma/CIs empty (one trajectory per parameter in the T1 pilot).

## A4 — corrected EXP03-screening importer (ISSUE-4 fix)
- Run on the completed EXP03 job `stage1_bpic2012_n4` (with and without gateways) with the EXP03 venv interpreter (symlink): offline, `"simulations_executed": false`; hierarchical comparison produced (12 rows each).

## A5 — paired execution-equivalence validation (approved: Samira Khraiwesh, email 2026-12-12 18:17)
- ACR, 100 cases, seeds 100, 7 configurations (baseline + one representative each for TRD, AD, RC, AC, GW, RN), 14 simulation invocations, 1,400 cases.
- All 7 pairs accepted, 10/10 criteria each (identical inputs, no errors, ACT/APT/AWT equal, warnings match, per-case IDs/timestamps/KPIs match, join diagnostics). Residual tokens not measured (stated by the tool).
