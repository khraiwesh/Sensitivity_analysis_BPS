# EXP03 batch 4 — part 1 results (2026-12-12, 20:00–20:40 UTC)

Independently audited 2026-12-12: all claims verified; caveats noted inline.

## Regression check of the fixes branch (a0d0259) against 9ec6516
- BPIC 2012 N16 re-run with the fixes: with gateways 128/128 new, 0 failed, 333 s; without 112/112, 277 s (stage2: 335 s / 282 s).
- `compare_regression.py`: all 128 + 112 samples identical (configuration hash, seed, full stored result incl. KPI rows and completion summary); preflight configuration hashes identical.
- In the export: all Sobol indices and confidence intervals, per-sample KPI means and the design are identical to stage2. Only runtime and provenance hashes differ (paths and package provenance).
- Environment identical (Python 3.11.18 build, `pip freeze --all`); manifest ebdb75b9…; tests EXP01 10 OK, EXP02 2 OK, EXP03 55 OK (5 skipped), backend 102 OK.
- The fixes change only: Sepsis hashes in the model fingerprint list, one flaky test, the line endings of `lrz_job.sh`, the package manifest. No model or simulation code is changed.

## Storage test (compress / restore)
- Scratch N4 (100 cases):
  - Packing `preflight/` + `recovery_attempts/`: 21.3 MB → 1.7 MB.
  - Re-check (export) while packed fails (missing files). After restore: every file byte-identical (sha256), export identical.
  - Recovery rerun: 0 new simulations. Extension N4 → N8 from the restored stage: 32/28 reused, 32/28 new.
  - Re-check of N8 works while N4 is packed.
  - Extension FROM a packed stage fails (needs the source's `preflight/` files); it works after restore.
- Real ACR N16 job (copy; originals untouched): 510.1 MB → 13.4 MB (38.1×); 187 files restored byte-identical; ~3 s to pack and ~3 s to unpack.
- Rule: pack a stage only once it is no longer the source of a later extension; restore it before re-checking it.

## Disk
- Virtual disk 200 GiB; root partition 99.9 GiB (97 GB usable); about 100 GiB unpartitioned; no other volume or mount.
- Extension needs administrator rights (to be done by the project admin after the runs).

## Sepsis N16 (fixes branch) — results invalid
- 128 + 112 simulations, 0 failed (545 s / 483 s). But only 761 of 384,000 (with gateways) and 687 of 336,000 (without) simulated cases reach the end event (0.2%).
- Unchanged model: 1/500 (seed 100), 1/500 (seed 7), 0/500 (seed 2024) and 6/3,000 cases reach the end. ACR, BPIC 2012 and BPIC 2017 complete 500/500.
- Cause:
  - The Sepsis model has 7 inclusive (OR) joins; the other models have none.
  - Prosimos fires an OR-join only when no token remains anywhere structurally upstream. In this cyclic model the OR-joins wait for each other.
  - Effects: "ER Triage" and "IV Liquid" never occur, and the OR-join before the end event fires about once per 500 cases.
  - Plain Prosimos 2.0.6 (without pipeline patches) gives the same result.
  - Audit test: when all OR-joins were replaced by XOR-joins, all cases complete. This was a diagnostic only, not a repair.
- Mean simulated cycle time ≈ 409 days, a second plausibility issue.
- Consequence: Sepsis indices would describe a simulation artefact. All Sepsis experiments are suspended; the model is being investigated.
